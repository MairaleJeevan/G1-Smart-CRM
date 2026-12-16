"""In-memory task and activity repositories. **Demo only** (``g1crm.shared.inmemory``).

The methods match ``port.TaskStore`` and ``port.ActivityStore`` (async) and behave like
``sql.py``: each row keeps its ``related_owner_id`` (L1-2), and visibility (R-3) is applied
from that stored value, never from the related record's live owner. A row whose related
owner was never recorded matches no owner (fail-closed) until it is set.

Owner changes match ``sql.py``: ``set_related_owner`` changes only the stored owner of the
visible rows linked to the record; ``has_other_related_owner`` answers yes or no under
``LINKED_RECORD_INTEGRITY``.

``WorkTables`` keeps the shape the demo composition root uses (``tasks`` and ``activities``
with ``rows``, ``snapshot`` and ``restore``), so one request stays all-or-nothing (LEAD-12)
with the stored owners included.
"""

import dataclasses
from collections.abc import Callable, Iterable, Iterator
from typing import Final
from uuid import UUID

from g1crm.modules.work.domain.records import ActivityRecord, TaskRecord
from g1crm.modules.work.repository.port import KeepRelatedOwner, RelatedOwnerWrite
from g1crm.shared.db.scoped import ScopeViolation, require_purpose
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.inmemory import InMemoryTable, TenantRecord
from g1crm.shared.records import RecordKey
from g1crm.shared.visibility import (
    RB03_PD7,
    OrgScope,
    OrgScopePurpose,
    ScopeKind,
    UndecidedVisibilityRule,
    VisibilityScope,
    activity_visible,
    task_visible,
)

_READ_ONLY: Final = "This action is not allowed."

# Stands for a related owner that was never recorded: nobody's ID, so it matches no scope.
_UNRECORDED: Final = UUID(int=0)

type _Key = tuple[UUID, UUID]


@dataclasses.dataclass(frozen=True, slots=True)
class OwnedSnapshot[R: TenantRecord]:
    rows: dict[_Key, R]
    owners: dict[_Key, UUID | None]


class OwnedTable[R: TenantRecord]:
    """An ``InMemoryTable`` plus the stored ``related_owner_id`` of each row."""

    def __init__(self, records: Iterable[R] = ()) -> None:
        self._table: InMemoryTable[R] = InMemoryTable(records)
        self._owners: dict[_Key, UUID | None] = {}

    def get(self, organization_id: UUID, record_id: UUID) -> R | None:
        return self._table.get(organization_id, record_id)

    def rows(self, organization_id: UUID) -> Iterator[R]:
        return self._table.rows(organization_id)

    def related_owner(self, organization_id: UUID, record_id: UUID) -> UUID | None:
        return self._owners.get((organization_id, record_id), _UNRECORDED)

    def insert(self, record: R, related_owner_id: UUID | None) -> R:
        self._table.insert(record)
        self._owners[(record.organization_id, record.id)] = related_owner_id
        return record

    def replace(self, record: R, related_owner_id: UUID | None) -> R:
        self._table.replace(record)
        self._owners[(record.organization_id, record.id)] = related_owner_id
        return record

    def set_related_owner(self, organization_id: UUID, record_id: UUID, owner: UUID | None) -> None:
        """Demo seeding only: record the owner of a row inserted without one."""
        if self._table.get(organization_id, record_id) is None:
            raise ScopeViolation("Only an existing record has a related owner.")
        self._owners[(organization_id, record_id)] = owner

    def snapshot(self) -> OwnedSnapshot[R]:
        return OwnedSnapshot(self._table.snapshot(), dict(self._owners))

    def restore(self, snapshot: OwnedSnapshot[R]) -> None:
        self._table.restore(snapshot.rows)
        self._owners = dict(snapshot.owners)


class WorkTables:
    def __init__(
        self, tasks: Iterable[TaskRecord] = (), activities: Iterable[ActivityRecord] = ()
    ) -> None:
        self.tasks: OwnedTable[TaskRecord] = OwnedTable(tasks)
        self.activities: OwnedTable[ActivityRecord] = OwnedTable(activities)

    def seed_related_owners(
        self, organization_id: UUID, owner_of: Callable[[RecordKey], UUID | None]
    ) -> None:
        """Demo seeding only: record the current owner of every row's related record."""
        for task in list(self.tasks.rows(organization_id)):
            if task.related is not None:
                self.tasks.set_related_owner(organization_id, task.id, owner_of(task.related))
            else:
                self.tasks.set_related_owner(organization_id, task.id, None)
        for activity in list(self.activities.rows(organization_id)):
            self.activities.set_related_owner(
                organization_id, activity.id, owner_of(activity.related)
            )


def _check_write(scope: VisibilityScope, organization_id: UUID) -> None:
    if scope.read_only:
        raise PermissionDenied(_READ_ONLY)
    if organization_id != scope.organization_id:
        raise ScopeViolation("The record belongs to another organization.")


def _task_query(scope: VisibilityScope) -> None:
    """As ``shared.db.scoped``: no task query is built for a scope of kind ``NONE``."""
    if scope.kind is ScopeKind.NONE:
        raise UndecidedVisibilityRule(RB03_PD7)


def _sync_scope(scope: VisibilityScope) -> None:
    if not isinstance(scope, VisibilityScope):
        raise ScopeViolation("A record write needs a VisibilityScope.")
    if scope.read_only:
        raise PermissionDenied(_READ_ONLY)


def _other_owner[R: TenantRecord](
    table: OwnedTable[R],
    linked: Callable[[R], bool],
    scope: OrgScope,
    owner_id: UUID | None,
) -> bool:
    """``LINKED_RECORD_INTEGRITY``: a yes or no, never which row."""
    require_purpose(scope, OrgScopePurpose.LINKED_RECORD_INTEGRITY)
    return any(
        linked(r) and table.related_owner(scope.organization_id, r.id) != owner_id
        for r in table.rows(scope.organization_id)
    )


class InMemoryTaskRepository:
    def __init__(self, tables: WorkTables) -> None:
        self._table = tables.tasks

    def _visible(self, scope: VisibilityScope, record: TaskRecord) -> bool:
        if record.organization_id != scope.organization_id:
            return False
        return task_visible(
            scope,
            related_type=record.related.type.value if record.related else None,
            related_owner_id=self._table.related_owner(record.organization_id, record.id),
            assignee_id=record.assignee_id,
        )

    async def get(self, scope: VisibilityScope, task_id: UUID) -> TaskRecord | None:
        _task_query(scope)
        record = self._table.get(scope.organization_id, task_id)
        return record if record is not None and self._visible(scope, record) else None

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[TaskRecord]:
        _task_query(scope)
        rows = [
            r
            for r in self._table.rows(scope.organization_id)
            if self._visible(scope, r) and (include_archived or r.archived_at is None)
        ]
        return sorted(rows, key=lambda r: (r.due_at, r.id))

    async def add(
        self, scope: VisibilityScope, record: TaskRecord, *, related_owner_id: UUID | None
    ) -> TaskRecord:
        _check_write(scope, record.organization_id)
        if record.related is None and related_owner_id is not None:
            raise ScopeViolation("A task without a related record has no related owner.")
        return self._table.insert(record, related_owner_id)

    async def save(
        self, scope: VisibilityScope, record: TaskRecord, *, related_owner_id: RelatedOwnerWrite
    ) -> TaskRecord:
        _check_write(scope, record.organization_id)
        before = await self.get(scope, record.id)
        if before is None:
            raise ScopeViolation("Only a visible, existing task can be saved.")
        if isinstance(related_owner_id, KeepRelatedOwner):
            if before.related != record.related:
                raise ScopeViolation("A new related record needs its owner.")
            owner = self._table.related_owner(record.organization_id, record.id)
        else:
            owner = related_owner_id
        if record.related is None and owner is not None:
            raise ScopeViolation("A task without a related record has no related owner.")
        return self._table.replace(record, owner)

    async def set_related_owner(
        self, scope: VisibilityScope, related: RecordKey, owner_id: UUID | None
    ) -> int:
        """As the SQL conditional UPDATE: visible rows linked to ``related``, archived
        included; only the stored owner changes."""
        _sync_scope(scope)
        _task_query(scope)
        linked = [
            r
            for r in self._table.rows(scope.organization_id)
            if r.related == related and self._visible(scope, r)
        ]
        for record in linked:
            self._table.replace(record, owner_id)
        return len(linked)

    async def has_other_related_owner(
        self, scope: OrgScope, related: RecordKey, owner_id: UUID | None
    ) -> bool:
        return _other_owner(self._table, lambda r: r.related == related, scope, owner_id)


class InMemoryActivityRepository:
    def __init__(self, tables: WorkTables) -> None:
        self._table = tables.activities

    def _visible(self, scope: VisibilityScope, record: ActivityRecord) -> bool:
        if record.organization_id != scope.organization_id:
            return False
        return activity_visible(
            scope,
            related_type=record.related.type.value,
            related_owner_id=self._table.related_owner(record.organization_id, record.id),
        )

    async def get(self, scope: VisibilityScope, activity_id: UUID) -> ActivityRecord | None:
        record = self._table.get(scope.organization_id, activity_id)
        return record if record is not None and self._visible(scope, record) else None

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[ActivityRecord]:
        rows = [
            r
            for r in self._table.rows(scope.organization_id)
            if self._visible(scope, r) and (include_archived or r.archived_at is None)
        ]
        return sorted(rows, key=lambda r: (-r.occurred_at.timestamp(), r.id))

    async def add(
        self, scope: VisibilityScope, record: ActivityRecord, *, related_owner_id: UUID | None
    ) -> ActivityRecord:
        _check_write(scope, record.organization_id)
        return self._table.insert(record, related_owner_id)

    async def save(
        self, scope: VisibilityScope, record: ActivityRecord, *, related_owner_id: UUID | None
    ) -> ActivityRecord:
        _check_write(scope, record.organization_id)
        before = await self.get(scope, record.id)
        if before is None:
            raise ScopeViolation("Only a visible, existing activity can be saved.")
        if before.related != record.related:
            raise ScopeViolation("The related record of an activity cannot change.")
        return self._table.replace(record, related_owner_id)

    async def set_related_owner(
        self, scope: VisibilityScope, related: RecordKey, owner_id: UUID | None
    ) -> int:
        _sync_scope(scope)
        linked = [
            r
            for r in self._table.rows(scope.organization_id)
            if r.related == related and self._visible(scope, r)
        ]
        for record in linked:
            self._table.replace(record, owner_id)
        return len(linked)

    async def has_other_related_owner(
        self, scope: OrgScope, related: RecordKey, owner_id: UUID | None
    ) -> bool:
        return _other_owner(self._table, lambda r: r.related == related, scope, owner_id)
