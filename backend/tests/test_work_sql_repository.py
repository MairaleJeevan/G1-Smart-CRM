"""PostgreSQL task and activity repositories, offline (no database, no network).

Checks the R-3 visibility paths in SQL (related record, assignee, activities only through
the related record), the fail-closed RB-03 / PD-7 case, mapping of the related record to
its foreign-key column, the revision 0007 grants and write refusals. Behaviour against
PostgreSQL (RLS, grants, indexes) is not proven here.
"""

import dataclasses
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from g1crm.modules.work.domain.records import (
    ActivityRecord,
    ActivitySource,
    ActivityType,
    TaskPriority,
    TaskRecord,
    TaskStatus,
)
from g1crm.modules.work.repository.port import KEEP_RELATED_OWNER
from g1crm.modules.work.repository.sql import (
    ACTIVITY_UPDATE_COLUMNS,
    TASK_UPDATE_COLUMNS,
    SqlActivityRepository,
    SqlTaskRepository,
    activity_record,
    activity_row,
    task_record,
    task_row,
)
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.visibility import (
    OrgScope,
    OrgScopePurpose,
    ScopeKind,
    UndecidedVisibilityRule,
    VisibilityScope,
)
from tests.support.fake_session import FakeSession, set_columns
from tests.test_migration_revisions import load

ORG = UUID("0190a000-0000-7000-8000-000000000001")
OTHER_ORG = UUID("0190a000-0000-7000-8000-000000000002")
ME = UUID("0190a000-0000-7000-8000-0000000000a1")
OWNER = UUID("0190a000-0000-7000-8000-0000000000a2")
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
T1 = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


def scope(
    kind: ScopeKind = ScopeKind.ORGANIZATION,
    *,
    owners: frozenset[UUID] = frozenset(),
    unassigned: bool = False,
    read_only: bool = False,
) -> VisibilityScope:
    return VisibilityScope(
        organization_id=ORG,
        kind=kind,
        owner_ids=owners,
        include_unassigned_leads=unassigned,
        assignee_id=ME,
        read_only=read_only,
    )


def task(**changes: Any) -> TaskRecord:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": uuid4(),
        "title": "Call back",
        "description": None,
        "due_at": T1,
        "priority": TaskPriority.HIGH,
        "status": TaskStatus.PENDING,
        "assignee_id": ME,
        "related": RecordKey(RecordType.LEAD, uuid4()),
        "completed_at": None,
        "created_by": ME,
        "created_at": T0,
        "updated_at": T0,
    }
    values.update(changes)
    return TaskRecord(**values)


def activity(**changes: Any) -> ActivityRecord:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": uuid4(),
        "type": ActivityType.CALL,
        "subject": "Intro call",
        "body": None,
        "occurred_at": T0,
        "duration_minutes": 15,
        "related": RecordKey(RecordType.OPPORTUNITY, uuid4()),
        "source": ActivitySource.MANUAL,
        "created_by": ME,
        "created_at": T0,
        "updated_at": T0,
    }
    values.update(changes)
    return ActivityRecord(**values)


def tasks(session: FakeSession) -> SqlTaskRepository:
    return SqlTaskRepository(session)  # type: ignore[arg-type]


def activities(session: FakeSession) -> SqlActivityRepository:
    return SqlActivityRepository(session)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- mapping


@pytest.mark.parametrize("related_type", list(RecordType)[:4])
def test_task_related_record_maps_to_its_own_column(related_type: RecordType) -> None:
    record = task(related=RecordKey(related_type, uuid4()))
    row = task_row(record, related_owner_id=OWNER)

    set_fk = {
        c for c in ("lead_id", "contact_id", "customer_id", "opportunity_id") if getattr(row, c)
    }
    assert set_fk == {f"{related_type.value}_id"}
    assert row.related_owner_id == OWNER
    assert task_record(row) == record


def test_a_standalone_task_has_no_related_owner() -> None:
    record = task(related=None)
    assert task_record(task_row(record, related_owner_id=None)) == record
    with pytest.raises(ScopeViolation):
        task_row(record, related_owner_id=OWNER)


def test_activity_maps_both_ways() -> None:
    record = activity(archived_at=T1, archived_by=ME)
    assert activity_record(activity_row(record, related_owner_id=OWNER)) == record


# --------------------------------------------------------------------------- grants


def test_update_columns_are_the_revision_0007_grants() -> None:
    revision = load("0007_work")
    assert set(TASK_UPDATE_COLUMNS) == set(revision.TASKS_UPDATE) - {"overdue_notified_for"}
    assert set(ACTIVITY_UPDATE_COLUMNS) == set(revision.ACTIVITIES_UPDATE)


def test_inserted_columns_are_within_the_revision_0007_grants() -> None:
    revision = load("0007_work")
    assert set_columns(task_row(task(), related_owner_id=OWNER)) <= set(revision.TASKS_INSERT)
    assert set_columns(activity_row(activity(), related_owner_id=OWNER)) <= set(
        revision.ACTIVITIES_INSERT
    )


# --------------------------------------------------------------------------- visibility


@pytest.mark.asyncio
async def test_tasks_are_visible_through_the_related_record_or_the_assignee() -> None:
    session = FakeSession()

    await tasks(session).visible(scope(ScopeKind.OWNERS, owners=frozenset({OWNER})))

    sql = session.statements[0]
    assert "tasks.organization_id = " in sql
    assert "tasks.related_owner_id IN" in sql  # path 1
    assert "tasks.assignee_id = " in sql  # path 2
    assert ME in session.params[0].values()


@pytest.mark.asyncio
async def test_unassigned_lead_tasks_follow_the_scope() -> None:
    session = FakeSession()

    await tasks(session).visible(scope(ScopeKind.OWNERS, owners=frozenset({ME}), unassigned=True))

    assert "tasks.related_owner_id IS NULL" in session.statements[0]


@pytest.mark.asyncio
async def test_activities_are_visible_only_through_the_related_record() -> None:
    session = FakeSession()

    await activities(session).visible(scope(ScopeKind.OWNERS, owners=frozenset({OWNER})))

    sql = session.statements[0]
    assert "activities.related_owner_id IN" in sql
    assert "assignee" not in sql


@pytest.mark.asyncio
async def test_a_none_scope_is_fail_closed_for_tasks_and_empty_for_activities() -> None:
    with pytest.raises(UndecidedVisibilityRule):  # RB-03 / PD-7 undecided
        await tasks(FakeSession()).visible(scope(ScopeKind.NONE, read_only=True))

    session = FakeSession()
    await activities(session).visible(scope(ScopeKind.NONE, read_only=True))
    assert "false" in session.statements[0].lower()


# --------------------------------------------------------------------------- writes


@pytest.mark.asyncio
async def test_writes_refuse_read_only_scopes_other_orgs_and_invisible_rows() -> None:
    repo = tasks(FakeSession([task_row(task(), related_owner_id=OWNER)]))
    with pytest.raises(PermissionDenied):
        await repo.add(scope(read_only=True), task(), related_owner_id=OWNER)
    with pytest.raises(ScopeViolation):
        await repo.add(scope(), task(organization_id=OTHER_ORG), related_owner_id=OWNER)
    with pytest.raises(ScopeViolation):
        await tasks(FakeSession()).save(scope(), task(), related_owner_id=OWNER)
    with pytest.raises(ScopeViolation):
        await activities(FakeSession()).save(scope(), activity(), related_owner_id=OWNER)


@pytest.mark.asyncio
async def test_task_save_writes_granted_columns_and_never_the_overdue_marker() -> None:
    original = task()
    row = task_row(original, related_owner_id=OWNER)
    row.overdue_notified_for = T0  # set by the overdue job
    changed = dataclasses.replace(
        original, status=TaskStatus.COMPLETED, completed_at=T1, updated_at=T1, created_by=OWNER
    )

    await tasks(FakeSession([row])).save(scope(), changed, related_owner_id=OWNER)

    assert (row.status, row.completed_at, row.updated_at) == ("completed", T1, T1)
    assert row.overdue_notified_for == T0
    assert row.created_by == ME


@pytest.mark.asyncio
async def test_an_activity_keeps_its_related_record() -> None:
    original = activity()
    row = activity_row(original, related_owner_id=OWNER)
    moved = dataclasses.replace(original, related=RecordKey(RecordType.LEAD, uuid4()))

    with pytest.raises(ScopeViolation):
        await activities(FakeSession([row])).save(scope(), moved, related_owner_id=OWNER)

    edited = dataclasses.replace(original, subject="Follow-up call", updated_at=T1)
    await activities(FakeSession([row])).save(scope(), edited, related_owner_id=OWNER)
    assert (row.subject, row.updated_at) == ("Follow-up call", T1)


@pytest.mark.asyncio
async def test_task_save_can_keep_the_stored_related_owner() -> None:
    """An assignee who cannot see the related record keeps its stored owner (L1-2)."""
    original = task()
    row = task_row(original, related_owner_id=OWNER)
    done = dataclasses.replace(original, status=TaskStatus.COMPLETED, completed_at=T1)

    await tasks(FakeSession([row])).save(scope(), done, related_owner_id=KEEP_RELATED_OWNER)

    assert (row.status, row.related_owner_id) == ("completed", OWNER)


@pytest.mark.asyncio
async def test_keeping_the_owner_is_refused_when_the_related_record_changes() -> None:
    original = task()
    row = task_row(original, related_owner_id=OWNER)
    moved = dataclasses.replace(original, related=RecordKey(RecordType.CUSTOMER, uuid4()))

    with pytest.raises(ScopeViolation):
        await tasks(FakeSession([row])).save(scope(), moved, related_owner_id=KEEP_RELATED_OWNER)
    assert row.related_owner_id == OWNER and row.lead_id == original.related.id  # type: ignore[union-attr]


@pytest.mark.asyncio
async def test_task_save_stores_a_new_related_owner() -> None:
    original = task()
    row = task_row(original, related_owner_id=OWNER)

    await tasks(FakeSession([row])).save(scope(), original, related_owner_id=ME)

    assert row.related_owner_id == ME


@pytest.mark.asyncio
async def test_every_write_is_flushed_so_later_reads_in_the_request_see_it() -> None:
    """Sessions are built with ``autoflush=False``: without a flush, a task created in a
    request is missing from the next query of that request (the dashboard's pending count)."""
    session = FakeSession()
    await tasks(session).add(scope(), task(), related_owner_id=OWNER)
    await activities(session).add(scope(), activity(), related_owner_id=OWNER)
    assert len(session.added) == 2 and session.flushes == 2

    original = task()
    session = FakeSession([task_row(original, related_owner_id=OWNER)])
    await tasks(session).save(scope(), original, related_owner_id=KEEP_RELATED_OWNER)
    assert session.flushes == 1

    noted = activity()
    session = FakeSession([activity_row(noted, related_owner_id=OWNER)])
    await activities(session).save(scope(), noted, related_owner_id=OWNER)
    assert session.flushes == 1


# --------------------------------------------------------------------------- owner changes

CUSTOMER = RecordKey(RecordType.CUSTOMER, uuid4())


def integrity(purpose: OrgScopePurpose = OrgScopePurpose.LINKED_RECORD_INTEGRITY) -> OrgScope:
    return OrgScope(organization_id=ORG, purpose=purpose)


def set_clause(sql: str) -> str:
    return sql.split(" SET ", 1)[1].split(" WHERE ", 1)[0]


@pytest.mark.parametrize("repo", [tasks, activities])
@pytest.mark.asyncio
async def test_the_sync_is_one_conditional_update_of_the_owner_only(repo: Any) -> None:
    session = FakeSession([uuid4(), uuid4()])
    owners = scope(ScopeKind.OWNERS, owners=frozenset({ME}))

    moved = await repo(session).set_related_owner(owners, CUSTOMER, OWNER)

    assert moved == 2
    (sql,) = session.statements
    (params,) = session.params
    assert sql.startswith("UPDATE ")
    table = sql.split()[1]
    # Only the owner changes; ``updated_at`` keeps the row's own value (no ``onupdate``).
    assert set_clause(sql) == (
        f"related_owner_id=%(related_owner_id)s::UUID, updated_at={table}.updated_at"
    )
    where = sql.split(" WHERE ", 1)[1]
    assert "organization_id = " in where and "customer_id = " in where
    assert "related_owner_id IN " in where  # the actor's scope, as for reads
    assert "archived_at" not in where  # archived rows are synced too
    assert "RETURNING" in sql and "FOR UPDATE" not in sql
    assert params["related_owner_id"] == OWNER and CUSTOMER.id in params.values()
    assert ORG in params.values()


@pytest.mark.asyncio
async def test_the_sync_refuses_read_only_none_and_organization_scopes() -> None:
    with pytest.raises(PermissionDenied):
        await tasks(FakeSession()).set_related_owner(scope(read_only=True), CUSTOMER, OWNER)
    with pytest.raises(UndecidedVisibilityRule):  # RB-03: never silently skipped
        await tasks(FakeSession()).set_related_owner(scope(ScopeKind.NONE), CUSTOMER, OWNER)
    with pytest.raises(ScopeViolation):
        await activities(FakeSession()).set_related_owner(integrity(), CUSTOMER, OWNER)  # type: ignore[arg-type]
    assert (
        await activities(FakeSession()).set_related_owner(scope(ScopeKind.NONE), CUSTOMER, OWNER)
        == 0
    )


@pytest.mark.parametrize("repo", [tasks, activities])
@pytest.mark.asyncio
async def test_the_integrity_check_is_a_yes_or_no_under_its_purpose(repo: Any) -> None:
    session = FakeSession([True])

    assert await repo(session).has_other_related_owner(integrity(), CUSTOMER, OWNER) is True
    (sql,) = session.statements
    assert sql.startswith("SELECT EXISTS")
    assert "related_owner_id IS DISTINCT FROM" in sql and "customer_id = " in sql
    assert "organization_id = " in sql
    for purpose in set(OrgScopePurpose) - {OrgScopePurpose.LINKED_RECORD_INTEGRITY}:
        with pytest.raises(ScopeViolation):
            await repo(FakeSession()).has_other_related_owner(integrity(purpose), CUSTOMER, OWNER)
    with pytest.raises(ScopeViolation):
        await repo(FakeSession()).has_other_related_owner(scope(), CUSTOMER, OWNER)
    assert (
        await repo(FakeSession([False])).has_other_related_owner(integrity(), CUSTOMER, None)
        is False
    )
