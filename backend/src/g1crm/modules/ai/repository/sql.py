"""PostgreSQL storage of the AI module (LLD 2.3.10; AI-6) over the grants of revision 0010:
``crm_tenant`` may read and insert conversations, messages, score records, logs and usage,
and update only the listed columns.

Every call opens its own short ``crm_app`` unit of work through ``unit(organization_id,
user_id)``, supplied by the composition root (modules never begin or end transactions), and
it is committed before the call returns. So no transaction is open during a Claude call
(AIP8), and a reservation is visible to concurrent requests at once.

Row-level security applies to every statement: the tenant policies, and for conversations and
messages the restrictive per-user policy.
"""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import date, datetime
from typing import Any, Final, Literal
from uuid import UUID, uuid4

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.ai.repository.models import (
    AIConversation,
    AILog,
    AIMessage,
    AIScoreRecord,
    AIUsage,
)
from g1crm.modules.ai.repository.port import (
    AIRecords,
    ConversationRepository,
    Links,
    LogEntry,
    ScoreRecord,
    StoredConversation,
    StoredMessage,
    UsageMeterPort,
)
from g1crm.modules.ai.usage.meter import Reservation, UsageSnapshot
from g1crm.shared.errors import AILimitReached

Unit = Callable[[UUID, UUID | None], AbstractAsyncContextManager[AsyncSession]]

TITLE_MAX: Final = 200


def _month(now: datetime) -> date:
    return date(now.year, now.month, 1)


def _links_to_db(links: Links) -> list[dict[str, str]]:
    return [{"type": kind, "id": str(record_id)} for kind, record_id in links]


def _links_from_db(rows: list[dict[str, Any]]) -> Links:
    return tuple((str(row["type"]), UUID(str(row["id"]))) for row in rows)


class SqlConversationStore(ConversationRepository):
    def __init__(self, unit: Unit) -> None:
        self._unit = unit

    async def get(
        self, org_id: UUID, user_id: UUID, conversation_id: UUID
    ) -> StoredConversation | None:
        async with self._unit(org_id, user_id) as session:
            row = (
                await session.execute(
                    select(AIConversation).where(
                        AIConversation.organization_id == org_id,
                        AIConversation.user_id == user_id,
                        AIConversation.id == conversation_id,
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            messages = (
                (
                    await session.execute(
                        select(AIMessage)
                        .where(
                            AIMessage.organization_id == org_id,
                            AIMessage.conversation_id == conversation_id,
                        )
                        .order_by(AIMessage.created_at, AIMessage.id)
                    )
                )
                .scalars()
                .all()
            )
            return StoredConversation(
                id=row.id,
                organization_id=row.organization_id,
                user_id=row.user_id,
                title=row.title,
                created_at=row.created_at,
                last_message_at=row.last_message_at,
                messages=[
                    StoredMessage(
                        id=m.id,
                        role="assistant" if m.role == "assistant" else "user",
                        content=m.content,
                        record_links=_links_from_db(m.record_links),
                        created_at=m.created_at,
                    )
                    for m in messages
                ],
            )

    async def create(
        self, org_id: UUID, user_id: UUID, title: str, now: datetime
    ) -> StoredConversation:
        conversation_id = uuid4()
        title = title.strip()[:TITLE_MAX] or "Conversation"
        async with self._unit(org_id, user_id) as session:
            await session.execute(
                insert(AIConversation).values(
                    organization_id=org_id,
                    id=conversation_id,
                    user_id=user_id,
                    title=title,
                    last_message_at=now,
                    created_at=now,
                )
            )
        return StoredConversation(conversation_id, org_id, user_id, title, now, now)

    async def add_message(
        self,
        row: StoredConversation,
        role: Literal["user", "assistant"],
        content: str,
        links: Links,
        now: datetime,
    ) -> StoredMessage:
        message = StoredMessage(uuid4(), role, content, links, now)
        async with self._unit(row.organization_id, row.user_id) as session:
            await session.execute(
                insert(AIMessage).values(
                    organization_id=row.organization_id,
                    id=message.id,
                    conversation_id=row.id,
                    user_id=row.user_id,
                    role=role,
                    content=content,
                    record_links=_links_to_db(links),
                    created_at=now,
                )
            )
            await session.execute(
                update(AIConversation)
                .where(
                    AIConversation.organization_id == row.organization_id,
                    AIConversation.id == row.id,
                )
                .values(last_message_at=now)
            )
        row.messages.append(message)
        row.last_message_at = now
        return message

    async def list(self, org_id: UUID, user_id: UUID) -> list[StoredConversation]:
        async with self._unit(org_id, user_id) as session:
            rows = (
                (
                    await session.execute(
                        select(AIConversation)
                        .where(
                            AIConversation.organization_id == org_id,
                            AIConversation.user_id == user_id,
                        )
                        .order_by(AIConversation.last_message_at.desc(), AIConversation.id)
                        .limit(50)
                    )
                )
                .scalars()
                .all()
            )
        return [
            StoredConversation(
                r.id, r.organization_id, r.user_id, r.title, r.created_at, r.last_message_at
            )
            for r in rows
        ]


_ENSURE_MONTH: Final = text(
    "INSERT INTO public.ai_usage (organization_id, month) VALUES (:org, :month) "
    "ON CONFLICT (organization_id, month) DO NOTHING"
)


class SqlUsageMeter(UsageMeterPort):
    """``ai_usage`` per organization and month (LLD 6.12; AIP7). A reservation succeeds only if
    used + reserved + new stays within the limit, checked in one conditional UPDATE, so
    concurrent requests cannot overrun it."""

    def __init__(self, unit: Unit, monthly_limit: int) -> None:
        self._unit = unit
        self._limit = monthly_limit

    async def reserve(self, organization_id: UUID, tokens: int, now: datetime) -> Reservation:
        month = _month(now)
        async with self._unit(organization_id, None) as session:
            await session.execute(_ENSURE_MONTH, {"org": organization_id, "month": month})
            reserved = (
                await session.execute(
                    update(AIUsage)
                    .where(
                        AIUsage.organization_id == organization_id,
                        AIUsage.month == month,
                        AIUsage.tokens_used + AIUsage.tokens_reserved + tokens <= self._limit,
                    )
                    .values(tokens_reserved=AIUsage.tokens_reserved + tokens, updated_at=func.now())
                    .returning(AIUsage.tokens_reserved)
                )
            ).first()
        if reserved is None:
            raise AILimitReached("The monthly AI limit has been reached.")
        return Reservation(organization_id, month.strftime("%Y-%m"), tokens)

    async def settle(self, reservation: Reservation, counted: int) -> None:
        """Replace the reservation with the counted tokens (may exceed it, AI-50)."""
        year, month = (int(part) for part in reservation.month.split("-"))
        async with self._unit(reservation.organization_id, None) as session:
            await session.execute(
                update(AIUsage)
                .where(
                    AIUsage.organization_id == reservation.organization_id,
                    AIUsage.month == date(year, month, 1),
                )
                .values(
                    tokens_reserved=func.greatest(AIUsage.tokens_reserved - reservation.tokens, 0),
                    tokens_used=AIUsage.tokens_used + counted,
                    requests=AIUsage.requests + 1,
                    updated_at=func.now(),
                )
            )

    async def snapshot(self, organization_id: UUID, now: datetime) -> UsageSnapshot:
        month = _month(now)
        async with self._unit(organization_id, None) as session:
            used = (
                await session.execute(
                    select(AIUsage.tokens_used).where(
                        AIUsage.organization_id == organization_id, AIUsage.month == month
                    )
                )
            ).scalar_one_or_none()
        return UsageSnapshot(month.strftime("%Y-%m"), int(used or 0), self._limit)


class SqlAIRecords(AIRecords):
    """``ai_score_records`` and ``ai_logs``: append-only from the application."""

    def __init__(self, unit: Unit) -> None:
        self._unit = unit

    async def save_score(self, organization_id: UUID, user_id: UUID, record: ScoreRecord) -> UUID:
        record_id = uuid4()
        async with self._unit(organization_id, user_id) as session:
            await session.execute(
                insert(AIScoreRecord).values(
                    organization_id=organization_id,
                    id=record_id,
                    lead_id=record.lead_id,
                    score=record.score,
                    criteria=record.criteria,
                    explanation=record.explanation,
                    positive_factors=record.positive_factors,
                    negative_factors=record.negative_factors,
                    missing_information=record.missing_information,
                    recommended_action_type=record.recommended_action_type,
                    recommended_action_description=record.recommended_action_description,
                    rubric_version=record.rubric_version,
                    prompt_version=record.prompt_version,
                    model=record.model,
                    trigger="reanalyse",
                    requested_by=user_id,
                )
            )
        return record_id

    async def log(self, organization_id: UUID, user_id: UUID, entry: LogEntry) -> None:
        """No content: counts, versions, the outcome and references (AIP12). Input tokens
        hold the counted total; the gateway does not split input and output here."""
        async with self._unit(organization_id, user_id) as session:
            await session.execute(
                insert(AILog).values(
                    organization_id=organization_id,
                    id=uuid4(),
                    user_id=user_id,
                    feature=entry.feature,
                    started_at=entry.started_at,
                    duration_ms=entry.duration_ms,
                    model=entry.model,
                    prompt_version=entry.prompt_version,
                    rubric_version=entry.rubric_version,
                    input_records=[],
                    input_fields=list(entry.input_fields),
                    input_tokens=max(entry.tokens, 0),
                    attempts=min(max(entry.attempts, 1), 32767),
                    outcome=entry.outcome,
                    error_code=entry.error_code,
                    score_record_id=entry.score_record_id,
                    request_id=entry.request_id,
                )
            )
