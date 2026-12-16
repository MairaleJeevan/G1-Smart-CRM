"""Task and activity services (imported only by composition roots, LLD 1.8.1).

Visibility follows R-3 and is applied by the repositories (``repository.port``) from the
stored ``related_owner_id`` (L1-2): tasks through the related record or the assignment;
activities through the related record only. Every write stores the current owner of the
related record, read through ``RelatedRecords``; the ``…OwnerChanged`` handlers keep it
current (``sync_related_owner``): one conditional UPDATE under the acting user's own scope,
then a yes-or-no ``LINKED_RECORD_INTEGRITY`` check that no linked row still stores another
owner; on yes, ``RelatedOwnerOutOfSync`` rolls the owner change back (Project Owner
decisions 2026-12-16). RB-03 (decided 2026-12-16, option (a)): a Viewer whose scope is
``NONE`` sees no task; the repositories' fail-closed refusal is read as "nothing visible".
Writes are audited where the FRD asks (TASK-05 status changes).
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
from g1crm.modules.work.repository.port import (
    KEEP_RELATED_OWNER,
    ActivityStore,
    RelatedOwnerWrite,
    TaskStore,
)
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
from g1crm.modules.work.service.related import HIDDEN_OWNER, RelatedRecords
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
    OrgScope,
    OrgScopePurpose,
    UndecidedVisibilityRule,
    VisibilityPolicy,
    VisibilityScope,
)

TASK_NOT_FOUND: Final = "Task not found."
ACTIVITY_NOT_FOUND: Final = "Activity not found."
RELATED_NOT_FOUND: Final = "Record not found."
ASSIGNEE_FIELD: Final = "body.assignee_id"
RELATED_FIELD: Final = "body.related.id"


class RelatedOwnerOutOfSync(RuntimeError):
    """After an owner change, a task or activity linked to the record still stores another
    owner (one the acting user cannot see). Not a client error: the whole unit of work, the
    owner change included, rolls back. The message names no hidden row."""


type TaskViews = list[TaskView]
type ActivityViews = list[ActivityView]
type Tasks = list[TaskRecord]


def _key(related: RelatedInput | None) -> RecordKey | None:
    return RecordKey(related.type, related.id) if related else None


def _refs(names: Mapping[UUID, str], user_id: UUID) -> UserRef:
    return UserRef(id=user_id, full_name=names.get(user_id, "Unknown user"))


class _Work:
    """What both services share: owners of related records, names and the scope."""

    def __init__(
        self,
        related: RelatedRecords,
        directory: UserDirectory,
        audit: AuditService,
        clock: Clock,
        policy: VisibilityPolicy | None,
    ) -> None:
        self._related = related
        self._directory = directory
        self._audit = audit
        self._clock = clock
        self._policy = policy or VisibilityPolicy()

    def _scope(self, ctx: RequestContext) -> VisibilityScope:
        return self._policy.scope_for(ctx)

    def _integrity_scope(self, ctx: RequestContext) -> OrgScope:
        """``LINKED_RECORD_INTEGRITY``, extended 2026-12-16 to the owner-consistency check of
        ``sync_related_owner`` only: a yes or no, never a record."""
        return self._policy.org_scope(ctx, OrgScopePurpose.LINKED_RECORD_INTEGRITY)

    async def _related_owner(self, ctx: RequestContext, key: RecordKey | None) -> UUID | None:
        """The current owner of a related record the caller can see (``related_owner_id``).
        Never stores the placeholder of a hidden record: that fails instead."""
        if key is None:
            return None
        owner = await self._related.owner(ctx, key)
        if owner == HIDDEN_OWNER:
            raise NotFound(RELATED_NOT_FOUND)
        return owner


class TaskServiceImpl(_Work):
    def __init__(
        self,
        tasks: TaskStore,
        related: RelatedRecords,
        directory: UserDirectory,
        audit: AuditService,
        clock: Clock,
        policy: VisibilityPolicy | None = None,
    ) -> None:
        super().__init__(related, directory, audit, clock, policy)
        self._tasks = tasks

    # ------------------------------------------------------------------ helpers
    async def _visible_rows(self, ctx: RequestContext) -> list[TaskRecord]:
        try:
            return await self._tasks.visible(self._scope(ctx))
        except UndecidedVisibilityRule:
            return []  # RB-03 option (a): a Viewer with scope NONE sees no task

    async def _visible(self, ctx: RequestContext, task_id: UUID) -> TaskRecord:
        try:
            task = await self._tasks.get(self._scope(ctx), task_id)
        except UndecidedVisibilityRule:
            task = None  # RB-03 option (a)
        if task is None:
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

    async def _mine(self, ctx: RequestContext) -> Tasks:
        """Path 2 (assigned to the caller) among the visible tasks."""
        return [
            t
            for t in await self._visible_rows(ctx)
            if t.assignee_id == ctx.user_id and t.archived_at is None
        ]

    @read_only
    async def my_tasks(
        self, ctx: RequestContext, group: MyTaskGroup, page: PageRequest
    ) -> Page[TaskView]:
        now = self._clock.now()
        rows = [t for t in await self._mine(ctx) if self._group(ctx, t, now) is group]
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
        counts = Counter(self._group(ctx, t, now) for t in await self._mine(ctx))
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
        related_owner = await self._related_owner(ctx, related)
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
        await self._tasks.add(self._scope(ctx), task, related_owner_id=related_owner)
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
        # The stored owner stays unless the related record changes: the caller may see the
        # task through its assignment only, and then cannot read the related record's owner.
        related_owner: RelatedOwnerWrite = KEEP_RELATED_OWNER
        if "related" in changes:
            changes["related"] = _key(data.related)
            if changes["related"] != task.related:
                if changes["related"] is not None:
                    await self._related.require_linkable(ctx, changes["related"], RELATED_FIELD)
                related_owner = await self._related_owner(ctx, changes["related"])
        if "assignee_id" in changes and changes["assignee_id"] != task.assignee_id:
            await self._directory.assert_can_assign_to(
                ctx, changes["assignee_id"], AssignPurpose.TASK, ASSIGNEE_FIELD
            )
        now = self._clock.now()
        status = changes.pop("status", task.status)
        changed = with_status(dataclasses.replace(task, **changes, updated_at=now), status, now)
        await self._tasks.save(self._scope(ctx), changed, related_owner_id=related_owner)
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
        await self._tasks.save(self._scope(ctx), changed, related_owner_id=KEEP_RELATED_OWNER)
        return await self._view(ctx, changed)

    async def archive(self, ctx: RequestContext, task_id: UUID) -> TaskView:
        return await self._set_archived(ctx, task_id, archive=True)

    async def restore(self, ctx: RequestContext, task_id: UUID) -> TaskView:
        return await self._set_archived(ctx, task_id, archive=False)

    # ------------------------------------------------------------------ owner changes
    async def sync_related_owner(
        self, ctx: RequestContext, related: RecordKey, owner_id: UUID | None
    ) -> int:
        """L1-2: store the new owner of ``related`` on its tasks, archived included, with one
        conditional UPDATE under the acting user's scope; then refuse if a linked task still
        stores another owner. Errors propagate, so the owner change rolls back with them."""
        moved = await self._tasks.set_related_owner(self._scope(ctx), related, owner_id)
        if await self._tasks.has_other_related_owner(self._integrity_scope(ctx), related, owner_id):
            raise RelatedOwnerOutOfSync("A linked task could not take the new owner.")
        return moved


class ActivityServiceImpl(_Work):
    def __init__(
        self,
        activities: ActivityStore,
        related: RelatedRecords,
        directory: UserDirectory,
        audit: AuditService,
        tasks: TaskServiceImpl,
        clock: Clock,
        policy: VisibilityPolicy | None = None,
    ) -> None:
        super().__init__(related, directory, audit, clock, policy)
        self._activities = activities
        self._tasks = tasks

    async def _found(self, ctx: RequestContext, activity_id: UUID) -> ActivityRecord:
        a = await self._activities.get(self._scope(ctx), activity_id)
        if a is None:
            raise NotFound(ACTIVITY_NOT_FOUND)
        return a

    async def _visible(self, ctx: RequestContext, activity_id: UUID) -> ActivityRecord:
        a = await self._found(ctx, activity_id)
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
            for a in await self._activities.visible(self._scope(ctx), include_archived=False)
            if a.related in keys
            and (not f.types or a.type in f.types)
            and (f.occurred_from is None or local_date(a.occurred_at, tz) >= f.occurred_from)
            and (f.occurred_to is None or local_date(a.occurred_at, tz) <= f.occurred_to)
        ]
        rows.sort(key=lambda a: (a.occurred_at, a.id), reverse=True)  # -occurred_at only
        items = rows[page.offset : page.offset + page.limit]
        return Page.of(await self._views(ctx, items), page, len(rows))

    @read_only
    async def recent(self, ctx: RequestContext, limit: int = 10) -> ActivityViews:
        rows = await self._activities.visible(self._scope(ctx), include_archived=False)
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
        await self._activities.add(
            self._scope(ctx), activity, related_owner_id=await self._related_owner(ctx, related)
        )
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
        await self._save(ctx, changed)
        return (await self._views(ctx, [changed]))[0]

    async def _set_archived(
        self, ctx: RequestContext, activity_id: UUID, *, archive: bool
    ) -> ActivityView:
        a = await self._found(ctx, activity_id)
        require_archive_change(ctx, a.archived_at, archive=archive)
        now = self._clock.now()
        changed = dataclasses.replace(
            a,
            archived_at=now if archive else None,
            archived_by=ctx.user_id if archive else None,
            updated_at=now,
        )
        await self._save(ctx, changed)
        return (await self._views(ctx, [changed]))[0]

    async def archive(self, ctx: RequestContext, activity_id: UUID) -> ActivityView:
        return await self._set_archived(ctx, activity_id, archive=True)

    async def restore(self, ctx: RequestContext, activity_id: UUID) -> ActivityView:
        return await self._set_archived(ctx, activity_id, archive=False)

    async def _save(self, ctx: RequestContext, changed: ActivityRecord) -> None:
        """An activity is visible only through its related record, so the caller can read
        that record's current owner (path 3)."""
        owner = await self._related_owner(ctx, changed.related)
        await self._activities.save(self._scope(ctx), changed, related_owner_id=owner)

    # ------------------------------------------------------------------ owner changes
    async def sync_related_owner(
        self, ctx: RequestContext, related: RecordKey, owner_id: UUID | None
    ) -> int:
        """L1-2: as ``TaskServiceImpl.sync_related_owner``, for activities."""
        moved = await self._activities.set_related_owner(self._scope(ctx), related, owner_id)
        integrity = self._integrity_scope(ctx)
        if await self._activities.has_other_related_owner(integrity, related, owner_id):
            raise RelatedOwnerOutOfSync("A linked activity could not take the new owner.")
        return moved
