"""PostgreSQL audit trail and the async interface, offline (no database, no network).

Checks the translation of domain values to the LLD codes, the ``changes`` array, the
AUDIT_READ purpose on reads, the order of the history, that the trail is append-only, and
that the demo table behaves the same. Behaviour against PostgreSQL is not proven here.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from g1crm.modules.audit.domain.entries import AuditAction, AuditEntryView, FieldChange
from g1crm.modules.audit.repository.memory import AuditTable
from g1crm.modules.audit.repository.port import AuditRepository
from g1crm.modules.audit.repository.sql import SqlAuditRepository, audit_entry, audit_row
from g1crm.modules.audit.service import impl as audit_service
from g1crm.modules.audit.service.dtos import AuditEntryCreate
from g1crm.modules.audit.service.impl import AuditServiceImpl
from g1crm.shared import clock as clock_module
from g1crm.shared.clock import SystemClock
from g1crm.shared.context import ActorKind, Role
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.visibility import OrgScope, OrgScopePurpose
from tests.factories import user_context
from tests.support.fake_session import FakeSession

ORG = UUID("0190a000-0000-7000-8000-000000000001")
USER = UUID("0190a000-0000-7000-8000-0000000000a1")
LEAD = RecordKey(RecordType.LEAD, uuid4())
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def entry(action: AuditAction = AuditAction.STATUS_CHANGED, *, at: datetime = T0) -> AuditEntryView:
    return AuditEntryView(
        id=uuid4(),
        record=LEAD,
        action=action,
        changes=(FieldChange("status", "new", "contacted"),),
        actor_id=USER,
        occurred_at=at,
    )


def audit_scope(purpose: OrgScopePurpose = OrgScopePurpose.AUDIT_READ) -> OrgScope:
    return OrgScope(organization_id=ORG, purpose=purpose)


def test_both_implementations_fit_the_interface() -> None:
    demo: AuditRepository = AuditTable()
    sql: AuditRepository = SqlAuditRepository(FakeSession())  # type: ignore[arg-type]
    assert demo is not None and sql is not None


def test_the_trail_is_append_only() -> None:
    for name in ("save", "update", "delete", "remove"):
        assert not hasattr(SqlAuditRepository, name), name


@pytest.mark.parametrize("action", list(AuditAction))
def test_rows_carry_the_lld_codes_and_map_back(action: AuditAction) -> None:
    original = entry(action)
    row = audit_row(ORG, original, actor_kind=ActorKind.USER)

    assert (
        row.action
        == {
            "created": "create",
            "updated": "update",
            "status_changed": "status_change",
            "stage_changed": "stage_change",
            "assigned": "assign",
            "converted": "convert",
            "archived": "archive",
            "restored": "restore",
            "deleted": "delete",
            "settings_changed": "settings_change",
        }[action.value]
    )
    assert (row.record_type, row.actor_kind) == ("lead", "user")
    assert row.changes == [{"field": "status", "old": "new", "new": "contacted"}]
    assert audit_entry(row) == original


def test_a_user_entry_must_name_its_user() -> None:
    nobody = AuditEntryView(
        id=uuid4(),
        record=LEAD,
        action=AuditAction.CREATED,
        changes=(),
        actor_id=None,
        occurred_at=T0,
    )
    with pytest.raises(ScopeViolation):
        audit_row(ORG, nobody, actor_kind=ActorKind.USER)
    assert audit_row(ORG, nobody, actor_kind=ActorKind.SYSTEM).actor_kind == "system"


@pytest.mark.asyncio
async def test_append_adds_one_row() -> None:
    session = FakeSession()
    await SqlAuditRepository(session).append(  # type: ignore[arg-type]
        ORG, entry(), actor_kind=ActorKind.USER
    )
    assert len(session.added) == 1 and session.added[0].organization_id == ORG


@pytest.mark.asyncio
async def test_history_reads_one_record_newest_first() -> None:
    session = FakeSession()

    await SqlAuditRepository(session).history(audit_scope(), LEAD)  # type: ignore[arg-type]

    sql, params = session.statements[0], session.params[0]
    assert "audit_entries.organization_id = " in sql
    assert "audit_entries.record_type = " in sql
    assert "audit_entries.record_id = " in sql
    assert "ORDER BY audit_entries.occurred_at DESC, audit_entries.id DESC" in sql
    assert {ORG, "lead", LEAD.id} <= set(params.values())


@pytest.mark.parametrize(
    "purpose", [p for p in OrgScopePurpose if p is not OrgScopePurpose.AUDIT_READ]
)
@pytest.mark.asyncio
async def test_reads_need_the_audit_read_purpose(purpose: OrgScopePurpose) -> None:
    sql_repo = SqlAuditRepository(FakeSession())  # type: ignore[arg-type]
    for repo in (sql_repo, AuditTable()):
        with pytest.raises(ScopeViolation):
            await repo.history(audit_scope(purpose), LEAD)


@pytest.mark.asyncio
async def test_demo_history_matches_the_sql_order() -> None:
    table = AuditTable()
    first, second, later = (
        entry(),
        entry(AuditAction.ASSIGNED),
        entry(at=datetime(2026, 12, 2, tzinfo=UTC)),
    )
    for e in (first, second, later):
        await table.append(ORG, e, actor_kind=ActorKind.USER)
    await table.append(uuid4(), entry(), actor_kind=ActorKind.USER)  # another organization

    assert await table.history(audit_scope(), LEAD) == [later, second, first]


@pytest.mark.asyncio
async def test_history_follows_the_recording_order_when_the_os_clock_stands_still(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression (PostgreSQL ``test_a_customer_lives_through_every_workflow``): archive and
    restore recorded within one coarse OS clock step came back in the wrong order, because
    equal times left the order to the random bits of the IDs (LLD 2.1.3). With the OS clock
    frozen and IDs handed out in descending order (the worst case), the SQL order
    (``occurred_at DESC, id DESC``) and the demo table both give the reverse recording order
    that ``AuditService.history`` documents."""
    monkeypatch.setattr(clock_module, "datetime", _FrozenOsClock)
    monkeypatch.setattr(SystemClock, "_last", None)
    descending = iter(UUID(int=n) for n in range(1000, 0, -1))
    monkeypatch.setattr(audit_service, "new_id", lambda: next(descending))
    table = AuditTable()
    service = AuditServiceImpl(table, SystemClock())
    ctx = user_context(Role.ORG_ADMIN, user_id=USER, organization_id=ORG)
    recorded = [AuditAction.CREATED, AuditAction.UPDATED, AuditAction.ARCHIVED]
    recorded.append(AuditAction.RESTORED)
    for action in recorded:
        await service.record(ctx, AuditEntryCreate(LEAD, action))

    stored = await table.history(audit_scope(), LEAD)
    sql_order = sorted(stored, key=lambda e: (e.occurred_at, e.id), reverse=True)

    expected = list(reversed(recorded))
    assert [e.action for e in sql_order] == expected
    assert [e.action for e in stored] == expected
    assert len({e.occurred_at for e in stored}) == len(recorded)


class _FrozenOsClock:
    @staticmethod
    def now(tz: Any = None) -> datetime:
        return T0
