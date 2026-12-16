"""What the AI orchestrator stores (LLD 2.3.10; AI-6): conversations, usage, score records
and AI logs. Two implementations: ``memory`` (demo mode, the evaluation harness) and ``sql``
(PostgreSQL, the authenticated API). The SQL ones open their own short unit of work for each
call, so no transaction is ever open during a Claude call (AIP8).
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from g1crm.modules.ai.usage.meter import Reservation, UsageSnapshot

Links = tuple[tuple[str, UUID], ...]


@dataclass(slots=True)
class StoredMessage:
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    record_links: Links
    created_at: datetime


@dataclass(slots=True)
class StoredConversation:
    id: UUID
    organization_id: UUID
    user_id: UUID
    title: str
    created_at: datetime
    last_message_at: datetime
    messages: list[StoredMessage] = field(default_factory=list)


class ConversationRepository(Protocol):
    """Each conversation is private to its user: another user's is not found."""

    async def get(
        self, org_id: UUID, user_id: UUID, conversation_id: UUID
    ) -> StoredConversation | None: ...

    async def create(
        self, org_id: UUID, user_id: UUID, title: str, now: datetime
    ) -> StoredConversation: ...

    async def add_message(
        self,
        row: StoredConversation,
        role: Literal["user", "assistant"],
        content: str,
        links: Links,
        now: datetime,
    ) -> StoredMessage: ...

    async def list(self, org_id: UUID, user_id: UUID) -> list[StoredConversation]:
        """Newest first; messages are not loaded."""
        ...


class UsageMeterPort(Protocol):
    async def reserve(self, organization_id: UUID, tokens: int, now: datetime) -> Reservation: ...

    async def settle(self, reservation: Reservation, counted: int) -> None: ...

    async def snapshot(self, organization_id: UUID, now: datetime) -> UsageSnapshot: ...


@dataclass(frozen=True, slots=True)
class ScoreRecord:
    """``ai_score_records`` (LLD 2.3.10): one validated scoring result, history only. The
    lead's own score columns need ``sec.apply_ai_score`` (revision 0012, not built)."""

    lead_id: UUID
    score: int
    criteria: list[dict[str, str]]
    explanation: str
    positive_factors: list[str]
    negative_factors: list[str]
    missing_information: list[str]
    recommended_action_type: str
    recommended_action_description: str
    rubric_version: str
    prompt_version: str
    model: str


@dataclass(frozen=True, slots=True)
class LogEntry:
    """``ai_logs`` (LLD 2.3.10; AIP12): references and counts only, never content."""

    feature: Literal["lead_scoring", "followup", "assistant"]
    started_at: datetime
    duration_ms: int
    model: str
    prompt_version: str
    rubric_version: str | None
    input_record_count: int
    input_fields: tuple[str, ...]
    tokens: int
    attempts: int
    outcome: Literal[
        "success", "invalid_response", "timeout", "error", "limit_reached", "ai_disabled"
    ]
    error_code: str | None
    score_record_id: UUID | None = None
    request_id: UUID | None = None


class AIRecords(Protocol):
    async def save_score(
        self, organization_id: UUID, user_id: UUID, record: ScoreRecord
    ) -> UUID: ...

    async def log(self, organization_id: UUID, user_id: UUID, entry: LogEntry) -> None: ...
