"""PostgreSQL task and activity repositories (LLD 1.7, 2.3.6). Async; never commit.

Visibility (R-3) is applied in SQL through ``ScopedRepository._select``:

- tasks: path 1 (the related record is visible, through ``related_owner_id`` and
  ``related_type``) or path 2 (assigned to the caller). A Viewer whose scope is ``NONE``
  meets the undecided RB-03 / PD-7 case: ``UndecidedVisibilityRule`` is raised
  (fail-closed), exactly as ``shared.visibility.task_visible`` does;
- activities: path 3 only (the related record is visible).

``related_owner_id`` is the denormalized owner of the related record (L1-2). The caller
passes it on every write: the work service resolves it through the owning module's public
service. Keeping it current when that owner changes is the job of the LLD 1.9
``…OwnerChanged`` handlers (``modules/work/handlers.py``), through two methods (Project Owner
decisions 2026-12-16):

- ``set_related_owner``: ``UPDATE … SET related_owner_id WHERE <linked to the record> AND
  <visible under the acting user's VisibilityScope>``, one statement per table, archived rows
  included. Under READ COMMITTED, PostgreSQL re-evaluates that condition on the newest row
  version after waiting for a concurrent change, so a row moved to another record meanwhile
  is skipped, and only ``related_owner_id`` is written: a concurrent edit is never reverted.
  There is no organization-wide write.
- ``has_other_related_owner``: a yes or no under ``OrgScopePurpose.LINKED_RECORD_INTEGRITY``
  (``OrgRepository._holds``): whether a row linked to the record stores another owner.

``save`` loads the visible row first and copies only the revision ``0007_work`` UPDATE
grants the domain record carries. ``tasks.overdue_notified_for`` belongs to the overdue job
(TASK-04 notifications) and is never written here. Row-level security filters every
statement again in the database (HLD 6.1).
"""

from typing import Any, ClassVar, Final
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.work.domain.records import (
    ActivityRecord,
    ActivitySource,
    ActivityType,
    TaskPriority,
    TaskRecord,
    TaskStatus,
)
from g1crm.modules.work.repository.models import Activity, Task
from g1crm.modules.work.repository.port import KeepRelatedOwner, RelatedOwnerWrite
from g1crm.shared.db.scoped import (
    OrgRepository,
    ScopedRepository,
    ScopeViolation,
    visibility_condition,
)
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.visibility import OrgScope, ScopeRule, VisibilityScope

TASK_RULE: Final = ScopeRule(
    owner_column=None,
    unassigned_is_lead=False,
    related_owner_column="related_owner_id",
    related_type_column="related_type",
    assignee_column="assignee_id",
)
ACTIVITY_RULE: Final = ScopeRule(
    owner_column=None,
    unassigned_is_lead=False,
    related_owner_column="related_owner_id",
    related_type_column="related_type",
    assignee_column=None,
)

# One foreign-key column per related record type (LLD 2.3.6; at most one is set).
RELATED_COLUMNS: Final = {
    RecordType.LEAD: "lead_id",
    RecordType.CONTACT: "contact_id",
    RecordType.CUSTOMER: "customer_id",
    RecordType.OPPORTUNITY: "opportunity_id",
}

# The revision 0007 UPDATE grants the records carry (overdue_notified_for: the overdue job).
TASK_UPDATE_COLUMNS: Final = (
    "title",
    "description",
    "due_at",
    "priority",
    "status",
    "assignee_id",
    "lead_id",
    "contact_id",
    "customer_id",
    "opportunity_id",
    "related_owner_id",
    "completed_at",
    "archived_at",
    "archived_by",
    "updated_at",
)
TASK_JOB_COLUMNS: Final = ("overdue_notified_for",)
ACTIVITY_UPDATE_COLUMNS: Final = (
    "type",
    "subject",
    "body",
    "occurred_at",
    "duration_minutes",
    "related_owner_id",
    "archived_at",
    "archived_by",
    "updated_at",
)

_READ_ONLY: Final = "This action is not allowed."


# ---------------------------------------------------------------------- mapping


def _related_key(row: Task | Activity) -> RecordKey | None:
    keys = [
        RecordKey(record_type, getattr(row, column))
        for record_type, column in RELATED_COLUMNS.items()
        if getattr(row, column) is not None
    ]
    if len(keys) > 1:
        raise ScopeViolation("A task or activity relates to at most one record.")
    return keys[0] if keys else None


def _related_values(related: RecordKey | None) -> dict[str, UUID | None]:
    values: dict[str, UUID | None] = dict.fromkeys(RELATED_COLUMNS.values())
    if related is not None:
        values[RELATED_COLUMNS[related.type]] = related.id
    return values


def task_record(row: Task) -> TaskRecord:
    return TaskRecord(
        organization_id=row.organization_id,
        id=row.id,
        title=row.title,
        description=row.description,
        due_at=row.due_at,
        priority=TaskPriority(row.priority),
        status=TaskStatus(row.status),
        assignee_id=row.assignee_id,
        related=_related_key(row),
        completed_at=row.completed_at,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        archived_at=row.archived_at,
        archived_by=row.archived_by,
    )


def _task_values(record: TaskRecord, related_owner_id: UUID | None) -> dict[str, Any]:
    if record.related is None and related_owner_id is not None:
        raise ScopeViolation("A task without a related record has no related owner.")
    return {
        "title": record.title,
        "description": record.description,
        "due_at": record.due_at,
        "priority": record.priority.value,
        "status": record.status.value,
        "assignee_id": record.assignee_id,
        **_related_values(record.related),
        "related_owner_id": related_owner_id,
        "completed_at": record.completed_at,
        "archived_at": record.archived_at,
        "archived_by": record.archived_by,
        "updated_at": record.updated_at,
    }


def task_row(record: TaskRecord, related_owner_id: UUID | None) -> Task:
    return Task(
        organization_id=record.organization_id,
        id=record.id,
        created_by=record.created_by,
        created_at=record.created_at,
        **_task_values(record, related_owner_id),
    )


def activity_record(row: Activity) -> ActivityRecord:
    related = _related_key(row)
    if related is None:
        raise ScopeViolation("An activity always relates to a record.")
    return ActivityRecord(
        organization_id=row.organization_id,
        id=row.id,
        type=ActivityType(row.type),
        subject=row.subject,
        body=row.body,
        occurred_at=row.occurred_at,
        duration_minutes=row.duration_minutes,
        related=related,
        source=ActivitySource(row.source),
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        archived_at=row.archived_at,
        archived_by=row.archived_by,
    )


def _activity_values(record: ActivityRecord, related_owner_id: UUID | None) -> dict[str, Any]:
    return {
        "type": record.type.value,
        "subject": record.subject,
        "body": record.body,
        "occurred_at": record.occurred_at,
        "duration_minutes": record.duration_minutes,
        "related_owner_id": related_owner_id,
        "archived_at": record.archived_at,
        "archived_by": record.archived_by,
        "updated_at": record.updated_at,
    }


def activity_row(record: ActivityRecord, related_owner_id: UUID | None) -> Activity:
    return Activity(
        organization_id=record.organization_id,
        id=record.id,
        created_by=record.created_by,
        created_at=record.created_at,
        source=record.source.value,
        **_related_values(record.related),
        **_activity_values(record, related_owner_id),
    )


# ---------------------------------------------------------------------- rows


class TaskRows(ScopedRepository[Task]):
    model = Task
    rule = TASK_RULE


class ActivityRows(ScopedRepository[Activity]):
    model = Activity
    rule = ACTIVITY_RULE


def _linked_to(model: type[Task] | type[Activity], related: RecordKey) -> Any:
    column = getattr(model, RELATED_COLUMNS[related.type], None)
    if column is None:
        raise ScopeViolation("Tasks and activities link to leads, contacts, customers, deals.")
    return column == related.id


async def _set_related_owner(
    session: AsyncSession,
    model: type[Task] | type[Activity],
    rule: ScopeRule,
    scope: VisibilityScope,
    related: RecordKey,
    owner_id: UUID | None,
) -> int:
    """One conditional UPDATE of ``related_owner_id`` (module docstring). Pending changes are
    sent first; the identity map is refreshed from RETURNING."""
    if not isinstance(scope, VisibilityScope):
        raise ScopeViolation("A record write needs a VisibilityScope.")
    if scope.read_only:
        raise PermissionDenied(_READ_ONLY)
    statement = (
        update(model)
        .where(
            model.organization_id == scope.organization_id,
            _linked_to(model, related),
            visibility_condition(model, rule, scope),  # archived rows included
        )
        # ``updated_at`` is set to itself: the model's ``onupdate`` would otherwise stamp the
        # row, and a sync is not an edit (clients' ``expected_updated_at`` stays valid).
        .values(related_owner_id=owner_id, updated_at=model.updated_at)
        .returning(model.id)
        .execution_options(synchronize_session="fetch")
    )
    await session.flush()
    result = await session.execute(statement)
    return len(result.scalars().all())


class _TaskOrgRows(OrgRepository[Task]):
    """``LINKED_RECORD_INTEGRITY`` yes-or-no checks only (``_holds``): no record is read."""

    model = Task

    async def has_other_related_owner(
        self, scope: OrgScope, related: RecordKey, owner_id: UUID | None
    ) -> bool:
        return await self._holds(
            scope, _linked_to(Task, related), Task.related_owner_id.is_distinct_from(owner_id)
        )


class _ActivityOrgRows(OrgRepository[Activity]):
    """``LINKED_RECORD_INTEGRITY`` yes-or-no checks only (``_holds``): no record is read."""

    model = Activity

    async def has_other_related_owner(
        self, scope: OrgScope, related: RecordKey, owner_id: UUID | None
    ) -> bool:
        return await self._holds(
            scope,
            _linked_to(Activity, related),
            Activity.related_owner_id.is_distinct_from(owner_id),
        )


def _check_write(scope: VisibilityScope, organization_id: UUID) -> None:
    if not isinstance(scope, VisibilityScope):
        raise ScopeViolation("A record write needs a VisibilityScope.")
    if scope.read_only:
        raise PermissionDenied(_READ_ONLY)
    if organization_id != scope.organization_id:
        raise ScopeViolation("The record belongs to another organization.")


# ---------------------------------------------------------------------- repositories


class SqlTaskRepository:
    """Tasks in PostgreSQL, with R-3 visibility in SQL."""

    update_columns: ClassVar[tuple[str, ...]] = TASK_UPDATE_COLUMNS

    def __init__(self, session: AsyncSession) -> None:
        self._rows = TaskRows(session)
        self._org_rows = _TaskOrgRows(session)
        self._session = session

    async def set_related_owner(
        self, scope: VisibilityScope, related: RecordKey, owner_id: UUID | None
    ) -> int:
        return await _set_related_owner(self._session, Task, TASK_RULE, scope, related, owner_id)

    async def has_other_related_owner(
        self, scope: OrgScope, related: RecordKey, owner_id: UUID | None
    ) -> bool:
        return await self._org_rows.has_other_related_owner(scope, related, owner_id)

    async def get(self, scope: VisibilityScope, task_id: UUID) -> TaskRecord | None:
        row = await self._rows.get(scope, task_id, include_archived=True)
        return task_record(row) if row is not None else None

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[TaskRecord]:
        statement = self._rows._select(scope, include_archived=include_archived).order_by(
            Task.due_at, Task.id
        )
        result = await self._session.execute(statement)
        return [task_record(row) for row in result.scalars().all()]

    async def add(
        self, scope: VisibilityScope, record: TaskRecord, *, related_owner_id: UUID | None
    ) -> TaskRecord:
        _check_write(scope, record.organization_id)
        await self._rows.add(scope, task_row(record, related_owner_id))
        await self._session.flush()  # sessions do not autoflush: later reads must see it
        return record

    async def save(
        self, scope: VisibilityScope, record: TaskRecord, *, related_owner_id: RelatedOwnerWrite
    ) -> TaskRecord:
        """A task visible before the change (a reassignment may move it out of scope).
        ``KEEP_RELATED_OWNER`` keeps the stored owner; the related record must not change."""
        _check_write(scope, record.organization_id)
        row = await self._rows.get(scope, record.id, include_archived=True)
        if row is None:
            raise ScopeViolation("Only a visible, existing task can be saved.")
        if isinstance(related_owner_id, KeepRelatedOwner):
            if _related_key(row) != record.related:
                raise ScopeViolation("A new related record needs its owner.")
            related_owner_id = row.related_owner_id
        values = _task_values(record, related_owner_id)
        for column in self.update_columns:
            setattr(row, column, values[column])
        await self._session.flush()
        return record


class SqlActivityRepository:
    """Activities in PostgreSQL, visible only through their related record (R-3 path 3)."""

    update_columns: ClassVar[tuple[str, ...]] = ACTIVITY_UPDATE_COLUMNS

    def __init__(self, session: AsyncSession) -> None:
        self._rows = ActivityRows(session)
        self._org_rows = _ActivityOrgRows(session)
        self._session = session

    async def set_related_owner(
        self, scope: VisibilityScope, related: RecordKey, owner_id: UUID | None
    ) -> int:
        return await _set_related_owner(
            self._session, Activity, ACTIVITY_RULE, scope, related, owner_id
        )

    async def has_other_related_owner(
        self, scope: OrgScope, related: RecordKey, owner_id: UUID | None
    ) -> bool:
        return await self._org_rows.has_other_related_owner(scope, related, owner_id)

    async def get(self, scope: VisibilityScope, activity_id: UUID) -> ActivityRecord | None:
        row = await self._rows.get(scope, activity_id, include_archived=True)
        return activity_record(row) if row is not None else None

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[ActivityRecord]:
        statement = self._rows._select(scope, include_archived=include_archived).order_by(
            Activity.occurred_at.desc(), Activity.id
        )
        result = await self._session.execute(statement)
        return [activity_record(row) for row in result.scalars().all()]

    async def add(
        self, scope: VisibilityScope, record: ActivityRecord, *, related_owner_id: UUID | None
    ) -> ActivityRecord:
        _check_write(scope, record.organization_id)
        await self._rows.add(scope, activity_row(record, related_owner_id))
        await self._session.flush()
        return record

    async def save(
        self, scope: VisibilityScope, record: ActivityRecord, *, related_owner_id: UUID | None
    ) -> ActivityRecord:
        """The related record never changes (not granted); the rest of the grants do."""
        _check_write(scope, record.organization_id)
        row = await self._rows.get(scope, record.id, include_archived=True)
        if row is None:
            raise ScopeViolation("Only a visible, existing activity can be saved.")
        if _related_key(row) != record.related:
            raise ScopeViolation("The related record of an activity cannot change.")
        values = _activity_values(record, related_owner_id)
        for column in self.update_columns:
            setattr(row, column, values[column])
        await self._session.flush()
        return record


__all__ = [
    "ACTIVITY_RULE",
    "ACTIVITY_UPDATE_COLUMNS",
    "TASK_RULE",
    "TASK_UPDATE_COLUMNS",
    "SqlActivityRepository",
    "SqlTaskRepository",
    "activity_record",
    "activity_row",
    "task_record",
    "task_row",
]
