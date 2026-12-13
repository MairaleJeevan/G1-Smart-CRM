"""Task and activity services (imported only by composition roots, LLD 1.8.1).

Visibility follows R-3: tasks through the related record or the assignment; activities
through the related record only. The related record's current owner is read through
``RelatedRecords`` (see ``domain.records``). Writes are audited where the FRD asks
(TASK-05 status changes).
"""

import dataclasses
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Final
from uuid import UUID

from g1crm.modules.audit.service import AuditAction, AuditEntryCreate, AuditService, diff
from g1crm.modules.organization.service import AssignPurpose, UserDirectory
from g1crm.modules.work.domain.records import (
    FUTURE_SKEW,
    OPEN_STATUSES,
    PRIORITY_ORDER,
    TIMED_TYPES,
    ActivityRecord,
    ActivitySource,
    TaskRecord,
    TaskStatus,
    with_status,
)
from g1crm.modules.work.repository.memory import WorkTables
from g1crm.modules.work.service.dtos import (
    ActivityCreate,
    ActivityLogged,
    ActivityUpdate,
    ActivityView,
    MyTaskGroup,
    MyTasksSummary,
    RelatedInput,
    TaskCreate,
    TaskFilter,
    TaskMetrics,
    TaskUpdate,
    TaskView,
    TimelineFilter,
)
from g1crm.modules.work.service.related import RelatedRecords
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext, Role
from g1crm.shared.errors import ErrorDetail, NotFound, PermissionDenied, ValidationFailed
from g1crm.shared.ids import new_id
from g1crm.shared.inmemory import sort_and_page
from g1crm.shared.pagination import Page, PageRequest, SortDirection, SortSpec
from g1crm.shared.readonly import read_only
from g1crm.shared.record_rules import (
    archived_matches,
    can_edit,
    check_archived_filter,
    require_archive_change,
    require_changeable,
    require_fresh,
    require_readable,
)
from g1crm.shared.records import DateRange, RecordKey, RecordType, UserRef, local_date
from g1crm.shared.search import matches_words
from g1crm.shared.visibility import (
    UndecidedVisibilityRule,
    VisibilityPolicy,
    activity_visible,
    task_visible,
)

TASK_NOT_FOUND: Final = "Task not found."
ACTIVITY_NOT_FOUND: Final = "Activity not found."
ASSIGNEE_FIELD: Final = "body.assignee_id"
RELATED_FIELD: Final = "body.related.id"

type Owners = dict[RecordKey, UUID | None]
type TaskViews = list[TaskView]
type ActivityViews = list[ActivityView]
type Tasks = list[TaskRecord]


def _key(related: RelatedInput | None) -> RecordKey | None:
    return RecordKey(related.type, related.id) if related else None


def _refs(names: Mapping[UUID, str], user_id: UUID) -> UserRef:
    return UserRef(id=user_id, full_name=names.get(user_id, "Unknown user"))


class _Work:
    """What both services share: the tables, owners of related records and names."""

    def __init__(
        self,
        tables: WorkTables,
        related: RelatedRecords,
        directory: UserDirectory,
        audit: AuditService,
        clock: Clock,
        policy: VisibilityPolicy | None,
    ) -> None:
        self._tables = tables
        self._related = related
        self._directory = directory
        self._audit = audit
        self._clock = clock
        self._policy = policy or VisibilityPolicy()

    async def _owners(self, ctx: RequestContext, keys: set[RecordKey]) -> Owners:
        return {k: await self._related.owner(ctx, k) for k in keys}

    def _task_visible(self, ctx: RequestContext, t: TaskRecord, owners: Owners) -> bool:
        try:
            return task_visible(
                self._policy.scope_for(ctx),
                related_type=t.related.type.value if t.related else None,
                related_owner_id=owners.get(t.related) if t.related else None,
                assignee_id=t.assignee_id,
            )
        except UndecidedVisibilityRule:
            return False  # RB-03 / PD-7 undecided: the narrower reading

    def _activity_visible(self, ctx: RequestContext, a: ActivityRecord, owners: Owners) -> bool:
        return activity_visible(
            self._policy.scope_for(ctx),
            related_type=a.related.type.value,
            related_owner_id=owners.get(a.related),
        )


class TaskServiceImpl(_Work):
    # ------------------------------------------------------------------ helpers
    async def _visible_rows(self, ctx: RequestContext) -> list[TaskRecord]:
        rows = list(self._tables.tasks.rows(ctx.organization_id))
        owners = await self._owners(ctx, {t.related for t in rows if t.related})
        return [t for t in rows if self._task_visible(ctx, t, owners)]

    async def _visible(self, ctx: RequestContext, task_id: UUID) -> TaskRecord:
        task = self._tables.tasks.get(ctx.organization_id, task_id)
        if task is None:
            raise NotFound(TASK_NOT_FOUND)
        owners = await self._owners(ctx, {task.related} if task.related else set())
        if not self._task_visible(ctx, task, owners):
            raise NotFound(TASK_NOT_FOUND)
        # AUD-13: the assignee keeps seeing their task even if it is archived.
        if task.assignee_id != ctx.user_id:
            require_readable(ctx, task.archived_at, TASK_NOT_FOUND)
        return task

    async def _can_update(self, ctx: RequestContext, t: TaskRecord) -> bool:
        """TASK-07: the assignee, the creator, or a user who can edit the related record."""
        if not ctx.has(Permission.RECORD_EDIT):
            return False
        if ctx.role is Role.ORG_ADMIN or ctx.user_id in (t.assignee_id, t.created_by):
            return True
        if t.related is None:
            return False
        return can_edit(ctx, await self._related.owner(ctx, t.related))

    async def _actions(self, ctx: RequestContext, t: TaskRecord) -> list[str]:
        if t.archived_at is not None:
            return ["restore"] if ctx.has(Permission.RECORD_ARCHIVE) else []
        actions = []
        if await self._can_update(ctx, t):
            actions.append("edit")
            actions.append("reopen" if t.status is TaskStatus.COMPLETED else "complete")
        if ctx.has(Permission.RECORD_ARCHIVE):
            actions.append("archive")
        return actions

    async def _views(self, ctx: RequestContext, rows: list[TaskRecord]) -> TaskViews:
        ids = {t.assignee_id for t in rows} | {t.created_by for t in rows}
        names = await self._directory.names(ctx, frozenset(ids))
        now = self._clock.now()
        return [
            TaskView(
                id=t.id,
                title=t.title,
                description=t.description,
                due_at=t.due_at,
                priority=t.priority,
                status=t.status,
                assignee=_refs(names, t.assignee_id),
                related=await self._related.link(ctx, t.related) if t.related else None,
                is_overdue=t.is_overdue(now),
                completed_at=t.completed_at,
                created_by=_refs(names, t.created_by),
                allowed_actions=await self._actions(ctx, t),
                archived=t.archived_at is not None,
                archived_at=t.archived_at,
                created_at=t.created_at,
                updated_at=t.updated_at,
            )
            for t in rows
        ]

    async def _view(self, ctx: RequestContext, t: TaskRecord) -> TaskView:
        return (await self._views(ctx, [t]))[0]

    def _sorted_page(
        self, rows: list[TaskRecord], sort: SortSpec, page: PageRequest
    ) -> tuple[list[TaskRecord], int]:
        keys: dict[str, Any] = {
            "due_at": lambda t: t.due_at,
            "priority": lambda t: PRIORITY_ORDER[t.priority],
            "created_at": lambda t: t.created_at,
            "status": lambda t: t.status.value,
            "completed_at": lambda t: t.completed_at,
        }
        items, total = sort_and_page(rows, sort, keys, page)
        return list(items), total

    # ------------------------------------------------------------------ reads
    @read_only
    async def get(self, ctx: RequestContext, task_id: UUID) -> TaskView:
        return await self._view(ctx, await self._visible(ctx, task_id))

    @read_only
    async def list(
        self, ctx: RequestContext, filters: TaskFilter, page: PageRequest, sort: SortSpec
    ) -> Page[TaskView]:
        check_archived_filter(ctx, filters.archived)
        f = filters
        now = self._clock.now()
        tz = ctx.timezone
        if f.related_id is not None and len(f.related_types) == 1:
            (kind,) = f.related_types
            await self._related.require_readable(ctx, RecordKey(kind, f.related_id))
        rows = [
            t
            for t in await self._visible_rows(ctx)
            if archived_matches(t.archived_at, f.archived)
            and (not f.statuses or t.status in f.statuses)
            and (not f.assignee_ids or t.assignee_id in f.assignee_ids)
            and (not f.priorities or t.priority in f.priorities)
            and (f.due_from is None or local_date(t.due_at, tz) >= f.due_from)
            and (f.due_to is None or local_date(t.due_at, tz) <= f.due_to)
            and (not f.overdue or t.is_overdue(now))
            and (
                not f.related_types or (t.related is not None and t.related.type in f.related_types)
            )
            and (f.related_id is None or (t.related is not None and t.related.id == f.related_id))
            and (f.q is None or matches_words(f.q, t.title))
        ]
        items, total = self._sorted_page(rows, sort, page)
        return Page.of(await self._views(ctx, items), page, total)

    def _group(self, ctx: RequestContext, t: TaskRecord, now: datetime) -> MyTaskGroup | None:
        """TASK-03 groups in the user's time zone. Cancelled tasks are in no group."""
        if t.status is TaskStatus.COMPLETED:
            return MyTaskGroup.COMPLETED
        if t.status not in OPEN_STATUSES:
            return None
        if t.is_overdue(now):
            return MyTaskGroup.OVERDUE
        if local_date(t.due_at, ctx.timezone) == local_date(now, ctx.timezone):
            return MyTaskGroup.TODAY
        return MyTaskGroup.UPCOMING

    def _mine(self, ctx: RequestContext) -> Tasks:
        return [
            t
            for t in self._tables.tasks.rows(ctx.organization_id)
            if t.assignee_id == ctx.user_id and t.archived_at is None
        ]

    @read_only
    async def my_tasks(
        self, ctx: RequestContext, group: MyTaskGroup, page: PageRequest
    ) -> Page[TaskView]:
        now = self._clock.now()
        rows = [t for t in self._mine(ctx) if self._group(ctx, t, now) is group]
        sort = (
            SortSpec("completed_at", SortDirection.DESC)
            if group is MyTaskGroup.COMPLETED
            else SortSpec("due_at", SortDirection.ASC)
        )
        items, total = self._sorted_page(rows, sort, page)
        return Page.of(await self._views(ctx, items), page, total)

    @read_only
    async def my_tasks_summary(self, ctx: RequestContext) -> MyTasksSummary:
        now = self._clock.now()
        counts = Counter(self._group(ctx, t, now) for t in self._mine(ctx))
        return MyTasksSummary(**{g.value: counts.get(g, 0) for g in MyTaskGroup})

    @read_only
    async def metrics(
        self, ctx: RequestContext, period: DateRange, assignee_ids: frozenset[UUID] = frozenset()
    ) -> TaskMetrics:
        """§9.1 pending (open, not yet due) and overdue (TASK-04), now; DASH-10 completions
        and on-time completions within the period, per assignee. Archived excluded."""
        now = self._clock.now()
        rows = [
            t
            for t in await self._visible_rows(ctx)
            if t.archived_at is None and (not assignee_ids or t.assignee_id in assignee_ids)
        ]
        completed = [
            t
            for t in rows
            if t.status is TaskStatus.COMPLETED
            and t.completed_at is not None
            and period.contains(t.completed_at)
        ]
        return TaskMetrics(
            pending=sum(1 for t in rows if t.status in OPEN_STATUSES and t.due_at >= now),
            overdue=sum(1 for t in rows if t.is_overdue(now)),
            completed_by=dict(Counter(t.assignee_id for t in completed)),
            on_time_by=dict(
                Counter(
                    t.assignee_id
                    for t in completed
                    if t.completed_at is not None and t.completed_at <= t.due_at
                )
            ),
        )

    # ------------------------------------------------------------------ writes
    async def create(self, ctx: RequestContext, data: TaskCreate) -> TaskView:
        ctx.require(Permission.RECORD_CREATE)
        assignee = data.assignee_id or ctx.user_id
        if assignee != ctx.user_id:  # TASK-02
            await self._directory.assert_can_assign_to(
                ctx, assignee, AssignPurpose.TASK, ASSIGNEE_FIELD
            )
        related = _key(data.related)
        if related is not None:
            await self._related.require_linkable(ctx, related, RELATED_FIELD)
        now = self._clock.now()
        task = with_status(
            TaskRecord(
                organization_id=ctx.organization_id,
                id=new_id(),
                title=data.title,
                description=data.description,
                due_at=data.due_at,
                priority=data.priority,
                status=data.status,
                assignee_id=assignee,
                related=related,
                completed_at=None,
                created_by=ctx.user_id,
                created_at=now,
                updated_at=now,
            ),
            data.status,
            now,
        )
        self._tables.tasks.insert(task)
        return await self._view(ctx, task)

    async def update(
        self,
        ctx: RequestContext,
        task_id: UUID,
        data: TaskUpdate,
        expected_updated_at: datetime,
    ) -> TaskView:
        task = await self._visible(ctx, task_id)
        require_changeable(ctx, task.archived_at, TASK_NOT_FOUND)
        if not await self._can_update(ctx, task):
            raise PermissionDenied("Only the assignee, the creator or an editor of the record.")
        require_fresh(task.updated_at, expected_updated_at)
        changes = data.changes()
        if "related" in changes:
            changes["related"] = _key(data.related)
            if changes["related"] is not None and changes["related"] != task.related:
                await self._related.require_linkable(ctx, changes["related"], RELATED_FIELD)
        if "assignee_id" in changes and changes["assignee_id"] != task.assignee_id:
            await self._directory.assert_can_assign_to(
                ctx, changes["assignee_id"], AssignPurpose.TASK, ASSIGNEE_FIELD
            )
        now = self._clock.now()
        status = changes.pop("status", task.status)
        changed = with_status(dataclasses.replace(task, **changes, updated_at=now), status, now)
        self._tables.tasks.replace(changed)
        if changed.status is not task.status:  # TASK-05: status changes are audited
            await self._audit.record(
                ctx,
                AuditEntryCreate(
                    RecordKey(RecordType.TASK, task.id),
                    AuditAction.STATUS_CHANGED,
                    diff({"status": task.status.value}, {"status": changed.status.value}),
                ),
            )
        return await self._view(ctx, changed)

    async def _set_archived(self, ctx: RequestContext, task_id: UUID, *, archive: bool) -> TaskView:
        task = await self._visible(ctx, task_id)
        require_archive_change(ctx, task.archived_at, archive=archive)
        now = self._clock.now()
        changed = dataclasses.replace(
            task,
            archived_at=now if archive else None,
            archived_by=ctx.user_id if archive else None,
            updated_at=now,
        )
        self._tables.tasks.replace(changed)
        return await self._view(ctx, changed)

    async def archive(self, ctx: RequestContext, task_id: UUID) -> TaskView:
        return await self._set_archived(ctx, task_id, archive=True)

    async def restore(self, ctx: RequestContext, task_id: UUID) -> TaskView:
        return await self._set_archived(ctx, task_id, archive=False)


class ActivityServiceImpl(_Work):
    def __init__(
        self,
        tables: WorkTables,
        related: RelatedRecords,
        directory: UserDirectory,
        audit: AuditService,
        tasks: TaskServiceImpl,
        clock: Clock,
        policy: VisibilityPolicy | None = None,
    ) -> None:
        super().__init__(tables, related, directory, audit, clock, policy)
        self._tasks = tasks

    async def _visible(self, ctx: RequestContext, activity_id: UUID) -> ActivityRecord:
        a = self._tables.activities.get(ctx.organization_id, activity_id)
        if a is None or not self._activity_visible(ctx, a, await self._owners(ctx, {a.related})):
            raise NotFound(ACTIVITY_NOT_FOUND)
        require_readable(ctx, a.archived_at, ACTIVITY_NOT_FOUND)
        return a

    def _actions(self, ctx: RequestContext, a: ActivityRecord) -> list[str]:
        if a.archived_at is not None:
            return ["restore"] if ctx.has(Permission.RECORD_ARCHIVE) else []
        actions = ["edit"] if a.created_by == ctx.user_id else []  # ACT-03
        if ctx.has(Permission.RECORD_ARCHIVE):
            actions.append("archive")
        return actions

    async def _views(self, ctx: RequestContext, rows: list[ActivityRecord]) -> ActivityViews:
        names = await self._directory.names(ctx, frozenset(a.created_by for a in rows))
        return [
            ActivityView(
                id=a.id,
                type=a.type,
                subject=a.subject,
                body=a.body,
                occurred_at=a.occurred_at,
                duration_minutes=a.duration_minutes,
                related=await self._related.link(ctx, a.related),
                source=a.source,
                ai_generated=a.source is ActivitySource.AI_FOLLOWUP_DRAFT,
                created_by=_refs(names, a.created_by),
                allowed_actions=self._actions(ctx, a),
                archived=a.archived_at is not None,
                archived_at=a.archived_at,
                created_at=a.created_at,
                updated_at=a.updated_at,
            )
            for a in rows
        ]

    def _check(self, a: ActivityRecord) -> None:
        """§3.11: not in the future (60 s skew); a duration only for calls and meetings."""
        if a.occurred_at > self._clock.now() + FUTURE_SKEW:
            raise ValidationFailed(
                "An activity cannot be in the future.",
                details=[
                    ErrorDetail(
                        "body.occurred_at", "occurred_in_future", "Choose a time in the past."
                    )
                ],
            )
        if a.duration_minutes is not None and a.type not in TIMED_TYPES:
            raise ValidationFailed(
                "Only calls and meetings have a duration.",
                details=[
                    ErrorDetail(
                        "body.duration_minutes",
                        "duration_not_allowed",
                        "Only calls and meetings have a duration.",
                    )
                ],
            )

    # ------------------------------------------------------------------ reads
    @read_only
    async def get(self, ctx: RequestContext, activity_id: UUID) -> ActivityView:
        return (await self._views(ctx, [await self._visible(ctx, activity_id)]))[0]

    @read_only
    async def timeline(
        self,
        ctx: RequestContext,
        record: RecordKey,
        filters: TimelineFilter,
        page: PageRequest,
    ) -> Page[ActivityView]:
        await self._related.require_readable(ctx, record)
        keys = await self._related.combined(ctx, record) if filters.combined else {record}
        tz = ctx.timezone
        f = filters
        rows = [
            a
            for a in self._tables.activities.rows(ctx.organization_id)
            if a.related in keys
            and a.archived_at is None
            and (not f.types or a.type in f.types)
            and (f.occurred_from is None or local_date(a.occurred_at, tz) >= f.occurred_from)
            and (f.occurred_to is None or local_date(a.occurred_at, tz) <= f.occurred_to)
        ]
        owners = await self._owners(ctx, {a.related for a in rows})
        rows = [a for a in rows if self._activity_visible(ctx, a, owners)]
        rows.sort(key=lambda a: (a.occurred_at, a.id), reverse=True)  # -occurred_at only
        items = rows[page.offset : page.offset + page.limit]
        return Page.of(await self._views(ctx, items), page, len(rows))

    @read_only
    async def recent(self, ctx: RequestContext, limit: int = 10) -> ActivityViews:
        rows = [
            a for a in self._tables.activities.rows(ctx.organization_id) if a.archived_at is None
        ]
        owners = await self._owners(ctx, {a.related for a in rows})
        rows = [a for a in rows if self._activity_visible(ctx, a, owners)]
        rows.sort(key=lambda a: (a.occurred_at, a.id), reverse=True)
        return await self._views(ctx, rows[: max(1, min(limit, 50))])

    # ------------------------------------------------------------------ writes
    async def log(self, ctx: RequestContext, data: ActivityCreate) -> ActivityLogged:
        ctx.require(Permission.RECORD_CREATE)
        related = RecordKey(data.related.type, data.related.id)
        await self._related.require_linkable(ctx, related, RELATED_FIELD)
        if data.follow_up_task is not None and data.type not in TIMED_TYPES:
            raise ValidationFailed(
                "Only calls and meetings can create a follow-up task.",
                details=[
                    ErrorDetail(
                        "body.follow_up_task",
                        "follow_up_not_allowed",
                        "Only calls and meetings can create a follow-up task.",
                    )
                ],
            )
        now = self._clock.now()
        activity = ActivityRecord(
            organization_id=ctx.organization_id,
            id=new_id(),
            type=data.type,
            subject=data.subject,
            body=data.body,
            occurred_at=data.occurred_at or now,
            duration_minutes=data.duration_minutes,
            related=related,
            source=ActivitySource.MANUAL,
            created_by=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        self._check(activity)
        self._tables.activities.insert(activity)
        follow_up = None
        if data.follow_up_task is not None:  # ACT-04: same transaction (request unit of work)
            task_data = data.follow_up_task
            if task_data.related is None:
                task_data = task_data.model_copy(update={"related": data.related})
            follow_up = await self._tasks.create(ctx, task_data)
        view = (await self._views(ctx, [activity]))[0]
        return ActivityLogged(activity=view, follow_up_task=follow_up)

    async def update(
        self,
        ctx: RequestContext,
        activity_id: UUID,
        data: ActivityUpdate,
        expected_updated_at: datetime,
    ) -> ActivityView:
        a = await self._visible(ctx, activity_id)
        require_changeable(ctx, a.archived_at, ACTIVITY_NOT_FOUND)
        if a.created_by != ctx.user_id:
            raise PermissionDenied("Only the creator can edit an activity.")  # ACT-03
        require_fresh(a.updated_at, expected_updated_at)
        changed = dataclasses.replace(a, **data.changes(), updated_at=self._clock.now())
        if changed.type not in TIMED_TYPES and "duration_minutes" not in data.changes():
            changed = dataclasses.replace(changed, duration_minutes=None)
        self._check(changed)
        self._tables.activities.replace(changed)
        return (await self._views(ctx, [changed]))[0]

    async def _set_archived(
        self, ctx: RequestContext, activity_id: UUID, *, archive: bool
    ) -> ActivityView:
        a = self._tables.activities.get(ctx.organization_id, activity_id)
        if a is None or not self._activity_visible(ctx, a, await self._owners(ctx, {a.related})):
            raise NotFound(ACTIVITY_NOT_FOUND)
        require_archive_change(ctx, a.archived_at, archive=archive)
        now = self._clock.now()
        changed = dataclasses.replace(
            a,
            archived_at=now if archive else None,
            archived_by=ctx.user_id if archive else None,
            updated_at=now,
        )
        self._tables.activities.replace(changed)
        return (await self._views(ctx, [changed]))[0]

    async def archive(self, ctx: RequestContext, activity_id: UUID) -> ActivityView:
        return await self._set_archived(ctx, activity_id, archive=True)

    async def restore(self, ctx: RequestContext, activity_id: UUID) -> ActivityView:
        return await self._set_archived(ctx, activity_id, archive=False)
