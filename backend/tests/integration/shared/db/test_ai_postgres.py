"""AI-6 storage on real PostgreSQL (LLD 2.3.10; revision 0010 grants), as ``crm_app`` under
RLS, each call in its own short unit of work (AIP8). Throwaway database only."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from g1crm.modules.ai.repository.port import LogEntry, ScoreRecord
from g1crm.modules.ai.repository.sql import (
    SqlAIRecords,
    SqlConversationStore,
    SqlUsageMeter,
    Unit,
)
from g1crm.shared.db.engine import DbIdentity, build_identity_url, create_identity_engine
from g1crm.shared.errors import AILimitReached
from g1crm.shared.settings import Settings
from tests.integration.shared.db.conftest import credentials
from tests.integration.shared.db.support import REAL_POSTGRES, Tenant, as_owner, make_uow

pytestmark = REAL_POSTGRES

type Tenants = tuple[Tenant, Tenant]
NOW = datetime.now(UTC)


def unit_for(app_engine: AsyncEngine) -> Unit:
    @asynccontextmanager
    async def unit(org: UUID, user: UUID | None) -> AsyncIterator[AsyncSession]:
        uow = make_uow(app_engine)
        await uow.begin(org, user)
        try:
            yield uow.session
        except BaseException:
            await uow.rollback()
            raise
        await uow.commit()

    return unit


@pytest_asyncio.fixture
async def clean_ai(tenants: Tenants, owner_engine: AsyncEngine) -> AsyncIterator[Tenants]:
    """The rows these tests add, removed before the tenants are (crm_owner)."""
    try:
        yield tenants
    finally:
        async with owner_engine.begin() as connection:
            await as_owner(connection)
            for tenant in tenants:
                for table in (
                    "ai_logs",
                    "ai_score_records",
                    "ai_messages",
                    "ai_conversations",
                    "ai_usage",
                ):
                    await connection.execute(
                        text(f"DELETE FROM public.{table} WHERE organization_id = :org"),  # noqa: S608
                        {"org": tenant.id},
                    )


@pytest.mark.asyncio
async def test_usage_reservations_never_exceed_the_limit(
    clean_ai: Tenants, app_engine: AsyncEngine
) -> None:
    acme, _ = clean_ai
    meter = SqlUsageMeter(unit_for(app_engine), monthly_limit=1000)

    first = await meter.reserve(acme.id, 600, NOW)
    with pytest.raises(AILimitReached):
        await meter.reserve(acme.id, 500, NOW)
    await meter.settle(first, 450)  # the counted tokens replace the reservation
    second = await meter.reserve(acme.id, 500, NOW)
    await meter.settle(second, 500)

    snapshot = await meter.snapshot(acme.id, NOW)
    assert (snapshot.tokens_used, snapshot.limit) == (950, 1000)
    with pytest.raises(AILimitReached):
        await meter.reserve(acme.id, 51, NOW)


@pytest.mark.asyncio
async def test_concurrent_reservations_cannot_overrun_the_limit(
    clean_ai: Tenants, settings: Settings
) -> None:
    """Five reservations at once on five connections: the conditional UPDATE lets exactly
    three of 300 tokens through a limit of 1000."""
    acme, _ = clean_ai
    url = build_identity_url(settings, credentials(settings, "crm_app"))
    engine = create_identity_engine(url, DbIdentity.APP, settings)
    try:
        meter = SqlUsageMeter(unit_for(engine), monthly_limit=1000)
        await meter.snapshot(acme.id, NOW)  # warm one connection

        async def attempt() -> bool:
            try:
                await meter.reserve(acme.id, 300, NOW)
            except AILimitReached:
                return False
            return True

        results = await asyncio.gather(*(attempt() for _ in range(5)))
    finally:
        await engine.dispose()
    assert results.count(True) == 3


@pytest.mark.asyncio
async def test_a_conversation_is_private_to_its_user(
    clean_ai: Tenants, app_engine: AsyncEngine
) -> None:
    acme, rival = clean_ai
    store = SqlConversationStore(unit_for(app_engine))

    row = await store.create(acme.id, acme.executive, "Pipeline this month?", NOW)
    await store.add_message(row, "user", "Pipeline this month?", (), NOW)
    # Later than the question: messages with equal times are ordered by their random IDs.
    answered = NOW + timedelta(seconds=1)
    await store.add_message(
        row, "assistant", "Two open deals.", (("customer", acme.customer),), answered
    )

    mine = await store.get(acme.id, acme.executive, row.id)
    assert mine is not None
    assert [m.role for m in mine.messages] == ["user", "assistant"]
    assert mine.messages[1].record_links == (("customer", acme.customer),)
    assert [c.id for c in await store.list(acme.id, acme.executive)] == [row.id]

    assert await store.get(acme.id, acme.admin, row.id) is None  # same org, another user
    seeded = acme.row("ai_conversations")["id"]  # the admin's own, from the tenant fixture
    admins = [c.id for c in await store.list(acme.id, acme.admin)]
    assert admins == [seeded]
    assert row.id not in admins
    assert await store.get(rival.id, rival.admin, row.id) is None  # another organization


@pytest.mark.asyncio
async def test_score_records_and_logs_are_stored_for_the_callers_organization(
    clean_ai: Tenants, app_engine: AsyncEngine
) -> None:
    acme, rival = clean_ai
    records = SqlAIRecords(unit_for(app_engine))
    criteria = [
        {"criterion": name, "rating": "partial", "reason": "Test."}
        for name in ("budget", "authority", "need", "timeline", "fit", "engagement")
    ]
    record_id = await records.save_score(
        acme.id,
        acme.executive,
        ScoreRecord(
            lead_id=acme.lead,
            score=64,
            criteria=criteria,
            explanation="Reasonable fit.",
            positive_factors=["Budget stated."],
            negative_factors=[],
            missing_information=["Timeline."],
            recommended_action_type="call",
            recommended_action_description="Call to confirm the timeline.",
            rubric_version="v1",
            prompt_version="v1",
            model="test-model",
        ),
    )
    await records.log(
        acme.id,
        acme.executive,
        LogEntry(
            feature="lead_scoring",
            started_at=NOW,
            duration_ms=1200,
            model="test-model",
            prompt_version="v1",
            rubric_version="v1",
            input_record_count=2,
            input_fields=("company_name", "estimated_budget"),
            tokens=900,
            attempts=1,
            outcome="success",
            error_code=None,
            score_record_id=record_id,
        ),
    )

    async with app_engine.begin() as connection:
        await connection.execute(
            text("SELECT set_config('app.org_id', :o, true), set_config('app.user_id', '', true)"),
            {"o": str(acme.id)},
        )
        score = (
            await connection.execute(
                text("SELECT score, category FROM public.ai_score_records WHERE id = :id"),
                {"id": record_id},
            )
        ).one()
        logged = (
            await connection.execute(
                text("SELECT outcome FROM public.ai_logs WHERE score_record_id = :id"),
                {"id": record_id},
            )
        ).scalar_one()
    assert tuple(score) == (64, "medium") and logged == "success"

    async with app_engine.begin() as connection:
        await connection.execute(
            text("SELECT set_config('app.org_id', :o, true), set_config('app.user_id', '', true)"),
            {"o": str(rival.id)},
        )
        hidden = (
            await connection.execute(
                text("SELECT count(*) FROM public.ai_score_records WHERE id = :id"),
                {"id": record_id},
            )
        ).scalar_one()
    assert hidden == 0  # RLS: another organization sees nothing
