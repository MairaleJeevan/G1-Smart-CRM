"""The SQL written by F6 Part 1 stores, offline: locks, updates, deletes and notifications.

A fake session compiles each statement and returns canned rows. Behaviour against PostgreSQL
(grants, row-level security, real locks) is in ``tests/integration/shared/db``.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.audit.domain.entries import AuditAction, AuditQuery
from g1crm.modules.audit.repository.sql import SqlAuditRepository
from g1crm.modules.customers.repository.sql import SqlContactRepository, SqlCustomerRepository
from g1crm.modules.leads.repository.sql import SqlLeadRepository
from g1crm.modules.notifications.domain.records import NotificationRecord, NotificationType
from g1crm.modules.notifications.repository.memory import InMemoryNotificationRepository
from g1crm.modules.notifications.repository.models import Notification
from g1crm.modules.notifications.repository.port import personal_scope
from g1crm.modules.notifications.repository.sql import (
    RECORD_COLUMNS,
    SqlNotificationRepository,
    notification_record,
    notification_row,
)
from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.domain.records import StageRecord
from g1crm.modules.organization.repository.models import PipelineStage
from g1crm.modules.organization.repository.sql_writes import (
    ORGANIZATION_UPDATE_COLUMNS,
    STAGE_UPDATE_COLUMNS,
    TEAM_UPDATE_COLUMNS,
    USER_UPDATE_COLUMNS,
    SqlOrganizationWriter,
)
from g1crm.modules.sales.repository.sql import SqlOpportunityRepository
from g1crm.shared.context import Role
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, VisibilityPolicy
from tests.factories import user_context
from tests.support.fake_session import FakeResult, FakeSession

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
ORG, OTHER_ORG = uuid4(), uuid4()
ME, ACTOR = uuid4(), uuid4()
CONFIG = OrgScope(ORG, OrgScopePurpose.ORGANIZATION_CONFIG)
CTX = user_context(Role.SALES_MANAGER, user_id=ME, organization_id=ORG)


class Result(FakeResult):
    def scalar_one(self) -> Any:
        return self._rows[0] if self._rows else 0


class Session(FakeSession):
    """Adds what writes use. ``log`` is the order of everything the store did."""

    def __init__(self, rows: Sequence[Any] = ()) -> None:
        super().__init__(rows)
        self.log: list[str] = []
        self.deleted: list[Any] = []

    async def execute(self, statement: Any) -> Result:
        await super().execute(statement)
        self.log.append("execute")
        return Result(self.rows)

    async def flush(self) -> None:
        self.log.append("flush")

    async def delete(self, row: Any) -> None:
        self.deleted.append(row)


def fake(*rows: Any) -> tuple[Session, AsyncSession]:
    session = Session(rows)
    return session, cast(AsyncSession, session)


# ---------------------------------------------------------------- record locks (LLD 3.9.1)

STORES = [SqlLeadRepository, SqlCustomerRepository, SqlContactRepository, SqlOpportunityRepository]


@pytest.mark.parametrize("store", STORES)
@pytest.mark.asyncio
async def test_a_locked_read_flushes_first_and_keeps_the_scope(store: Any) -> None:
    session, db = fake()
    scope = VisibilityPolicy().scope_for(CTX)

    assert await store(db).get(scope, uuid4()) is None
    assert session.log == ["execute"] and "FOR UPDATE" not in session.statements[0]

    assert await store(db).get(scope, uuid4(), for_update=True) is None
    assert session.log == ["execute", "flush", "execute"]
    assert session.statements[1].endswith("FOR UPDATE")

    assert await store(db).get(scope, uuid4(), for_share=True) is None
    assert session.log[3:] == ["flush", "execute"]
    assert session.statements[2].endswith("FOR SHARE")
    for statement in session.statements:
        assert "organization_id = " in statement and "owner_id IN" in statement


@pytest.mark.parametrize("store", STORES)
@pytest.mark.asyncio
async def test_many_records_are_locked_by_one_statement_in_id_order(store: Any) -> None:
    session, db = fake()
    scope = VisibilityPolicy().scope_for(CTX)
    ids = [uuid4() for _ in range(3)]

    assert await store(db).lock_many(scope, [*ids, ids[0]]) == []

    (statement,), (params,) = session.statements, session.params
    assert statement.endswith("FOR UPDATE")
    assert "ORDER BY" in statement and statement.index("ORDER BY") > statement.index("owner_id IN")
    assert sorted(ids) in params.values()
    assert await store(db).lock_many(scope, []) == [] and len(session.statements) == 1


# ---------------------------------------------------------------- organization writer


def stage_row(position: int = 0) -> PipelineStage:
    return PipelineStage(
        organization_id=ORG,
        id=uuid4(),
        name="New",
        position=position,
        type="open",
        created_at=T0,
        updated_at=T0,
    )


def stage_record(id: UUID, org: UUID = ORG, name: str = "Renamed") -> StageRecord:
    return StageRecord(
        organization_id=org,
        id=id,
        name=name,
        position=4,
        type=PipelineStageType.WON,
        updated_at=T0,
    )


@pytest.mark.asyncio
async def test_user_locks_are_shared_unless_the_users_are_changed() -> None:
    session, db = fake()
    writer = SqlOrganizationWriter(db)

    await writer.lock_users(CONFIG, frozenset({ME}))
    await writer.lock_users(CONFIG, frozenset({ME}), team_id=uuid4(), exclusive=True)
    await writer.lock_organization(CONFIG)

    shared, exclusive, organization = session.statements
    assert shared.endswith("FOR SHARE") and "ORDER BY" in shared
    assert exclusive.endswith("FOR UPDATE") and "users.team_id = " in exclusive
    assert organization.endswith("FOR UPDATE") and "FROM organizations" in organization


@pytest.mark.asyncio
async def test_a_stage_save_never_changes_the_type_opp_02() -> None:
    row = stage_row()
    _, db = fake(row)

    await SqlOrganizationWriter(db).save_stages(CONFIG, [stage_record(row.id)])

    assert (row.name, row.position, row.type) == ("Renamed", 4, "open")


@pytest.mark.asyncio
async def test_only_existing_rows_of_the_organization_are_written() -> None:
    session, db = fake()
    writer = SqlOrganizationWriter(db)

    with pytest.raises(ScopeViolation):
        await writer.save_stages(CONFIG, [stage_record(uuid4())])
    with pytest.raises(ScopeViolation):
        await writer.add_stage(CONFIG, stage_record(uuid4(), OTHER_ORG))
    with pytest.raises(ScopeViolation):
        await writer.delete_stage(CONFIG, uuid4())
    with pytest.raises(ScopeViolation):
        await writer.lock_organization(OrgScope(ORG, OrgScopePurpose.AUDIT_READ))
    assert session.added == [] == session.deleted


@pytest.mark.asyncio
async def test_a_stage_is_deleted_after_the_moved_opportunities_are_sent() -> None:
    row = stage_row()
    session, db = fake(row)

    await SqlOrganizationWriter(db).delete_stage(CONFIG, row.id)

    assert session.deleted == [row]
    assert session.log == ["flush", "execute", "flush"]


def test_no_writer_touches_identity_or_platform_columns() -> None:
    written = {
        *ORGANIZATION_UPDATE_COLUMNS,
        *USER_UPDATE_COLUMNS,
        *TEAM_UPDATE_COLUMNS,
        *STAGE_UPDATE_COLUMNS,
    }
    assert not written & {
        "organization_id",
        "id",
        "email",
        "activated_at",
        "invited_by",
        "status_reason",
        "ai_monthly_token_limit",
        "closure_requested_at",
        "closure_due_at",
        "type",
        "created_by",
        "created_at",
    }
    assert "status" not in ORGANIZATION_UPDATE_COLUMNS


# ---------------------------------------------------------------- audit search


@pytest.mark.asyncio
async def test_an_audit_search_filters_in_sql_and_needs_the_audit_purpose() -> None:
    session, db = fake()
    repository = SqlAuditRepository(db)
    query = AuditQuery(
        actor_user_id=ME,
        record_types=frozenset({RecordType.LEAD}),
        actions=frozenset({AuditAction.DELETED}),
        since=T0,
        before=T0,
    )

    items, total = await repository.search(
        OrgScope(ORG, OrgScopePurpose.AUDIT_READ), query, PageRequest(page=2), newest_first=True
    )

    assert (items, total) == ([], 0)
    count, page = session.statements
    for part in ("organization_id = ", "actor_user_id = ", "record_type IN", "action IN"):
        assert part in count and part in page
    assert "occurred_at >= " in page and "occurred_at < " in page
    assert "OFFSET" in page and "ORDER BY" in page
    with pytest.raises(ScopeViolation):
        await repository.search(CONFIG, query, PageRequest(), newest_first=True)


# ---------------------------------------------------------------- notifications


def notification(
    target: RecordKey | None, *, recipient: UUID = ME, org: UUID = ORG
) -> NotificationRecord:
    return NotificationRecord(
        organization_id=org,
        id=uuid4(),
        recipient_id=recipient,
        type=NotificationType.RECORD_ASSIGNED,
        actor_id=ACTOR,
        target=target,
        created_at=T0,
    )


@pytest.mark.parametrize("kind", [*RECORD_COLUMNS, None])
def test_a_notification_survives_the_round_trip(kind: RecordType | None) -> None:
    record = notification(RecordKey(kind, uuid4()) if kind else None)
    row = notification_row(record)

    assert notification_record(row) == record
    filled = [column for column in RECORD_COLUMNS.values() if getattr(row, column) is not None]
    assert filled == ([RECORD_COLUMNS[kind]] if kind else [])


@pytest.mark.asyncio
async def test_every_notification_query_names_one_recipient() -> None:
    session, db = fake()
    store, scope = SqlNotificationRepository(db), personal_scope(CTX)

    await store.page(scope, PageRequest(), unread_only=True)
    await store.unread_count(scope)
    assert await store.mark_read(scope, uuid4(), T0) is False
    await store.mark_all_read(scope, T0)

    assert len(session.statements) == 5
    for statement, params in zip(session.statements, session.params, strict=True):
        assert "notifications.organization_id = " in statement
        assert "notifications.recipient_id IN" in statement
        assert [ME] in params.values() and ORG in params.values()
    assert session.statements[-1].startswith("UPDATE notifications SET read_at=")


@pytest.mark.parametrize("make", [SqlNotificationRepository, None], ids=["sql", "memory"])
@pytest.mark.asyncio
async def test_a_team_or_organization_scope_is_refused(make: Any) -> None:
    session, db = fake()
    store = make(db) if make else InMemoryNotificationRepository()
    for role in (Role.ORG_ADMIN, Role.SALES_MANAGER):
        context = user_context(
            role, user_id=ME, organization_id=ORG, team_member_ids=frozenset({ME, ACTOR})
        )
        scope = VisibilityPolicy().scope_for(context)
        with pytest.raises(ScopeViolation):
            await store.unread_count(scope)
        with pytest.raises(ScopeViolation):
            await store.add(scope, notification(None))
    with pytest.raises(ScopeViolation):
        await store.add(personal_scope(CTX), notification(None, org=OTHER_ORG))
    assert session.statements == [] == session.added


@pytest.mark.asyncio
async def test_a_first_reading_time_is_kept() -> None:
    row: Notification = notification_row(notification(None))
    session, db = fake(row)
    store, scope = SqlNotificationRepository(db), personal_scope(CTX)
    later = T0.replace(day=2)

    assert await store.mark_read(scope, row.id, T0)
    assert await store.mark_read(scope, row.id, later)
    assert row.read_at == T0
    assert session.log.count("flush") == 3  # one per lock, one for the only change
