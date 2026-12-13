"""Task and activity tools: ``get_pending_tasks``, ``list_activities`` (LLD 6.8.2).

``list_activities`` needs a record (G6-3): no approved ``@read_only`` method lists
activities across records by date.
"""

from datetime import date

from pydantic import BaseModel

from g1crm.modules.ai.tools.definitions.common import (
    STRICT_ARGS,
    HandleRef,
    Limit,
    OwnerRef,
    RecordOut,
    UserOut,
    clip,
    dates,
    limit_of,
    local_day,
    owner_filter,
    record_out,
    resolve_record,
    user_out,
)
from g1crm.modules.ai.tools.handles import HandleKind
from g1crm.modules.ai.tools.registry import ServiceCall, ToolInvocation, ToolResult, ToolSpec
from g1crm.modules.work.service import (
    ActivityService,
    ActivityType,
    TaskFilter,
    TaskService,
    TaskStatus,
    TimelineFilter,
)
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.records import RecordKey, RecordType


class PendingTasksArgs(BaseModel):
    model_config = STRICT_ARGS
    assignee: OwnerRef | None = None
    due_from: date | None = None
    due_to: date | None = None
    overdue_only: bool | None = None
    limit: Limit | None = None


class TaskRow(BaseModel):
    ref: str
    title: str
    due_at: str
    overdue: bool
    priority: str
    status: str
    assignee: UserOut | None
    related: RecordOut | None


class TaskRows(ToolResult):
    total_matching: int
    rows: list[TaskRow]


async def get_pending_tasks(inv: ToolInvocation[PendingTasksArgs]) -> ToolResult:
    a = inv.args
    assignee = owner_filter(a.assignee, "assignee", inv.ctx, inv.handles)
    start, end = dates(a.due_from, a.due_to)
    page = await inv.services.tasks.list(
        inv.ctx,
        TaskFilter(
            statuses=frozenset({TaskStatus.PENDING, TaskStatus.IN_PROGRESS}),
            assignee_ids=assignee.ids,
            due_from=start,
            due_to=end,
            overdue=bool(a.overdue_only),
        ),
        PageRequest(page_size=limit_of(a.limit)),
        SortSpec("due_at"),
    )
    return TaskRows(
        total_matching=page.total_items,
        rows=[
            TaskRow(
                ref=inv.handles.issue(HandleKind.TASK, t.id, t.title, archived=t.archived),
                title=clip(t.title, 200) or "",
                due_at=local_day(t.due_at, inv.ctx),
                overdue=t.is_overdue,
                priority=t.priority,
                status=t.status,
                assignee=user_out(t.assignee, inv.handles),
                related=record_out(t.related, inv.handles),
            )
            for t in page.items
        ],
    )


_RECORD_TYPES = {
    HandleKind.LEAD: RecordType.LEAD,
    HandleKind.CUSTOMER: RecordType.CUSTOMER,
    HandleKind.CONTACT: RecordType.CONTACT,
    HandleKind.OPPORTUNITY: RecordType.OPPORTUNITY,
}


class ListActivitiesArgs(BaseModel):
    model_config = STRICT_ARGS
    record: HandleRef
    from_date: date | None = None
    to_date: date | None = None
    type: list[ActivityType] | None = None
    limit: Limit | None = None


class ActivityRow(BaseModel):
    ref: str
    type: str
    date: str
    subject: str
    body_excerpt: str | None
    related: RecordOut | None


class ActivityRows(ToolResult):
    total_matching: int
    rows: list[ActivityRow]


async def list_activities(inv: ToolInvocation[ListActivitiesArgs]) -> ToolResult:
    a = inv.args
    kind, record_id = resolve_record(a.record, frozenset(_RECORD_TYPES), "record", inv.handles)
    start, end = dates(a.from_date, a.to_date)
    page = await inv.services.activities.timeline(
        inv.ctx,
        RecordKey(_RECORD_TYPES[kind], record_id),
        TimelineFilter(types=frozenset(a.type or ()), occurred_from=start, occurred_to=end),
        PageRequest(page_size=limit_of(a.limit)),
    )
    return ActivityRows(
        total_matching=page.total_items,
        rows=[
            ActivityRow(
                ref=inv.handles.issue(HandleKind.ACTIVITY, x.id, x.subject),
                type=x.type,
                date=local_day(x.occurred_at, inv.ctx),
                subject=clip(x.subject, 200) or "",
                body_excerpt=clip(x.body, 300),
                related=record_out(x.related, inv.handles),
            )
            for x in page.items
        ],
    )


TOOLS = (
    ToolSpec(
        name="get_pending_tasks",
        description=(
            "Open (pending or in progress) tasks the user can see. Filters: assignee ('me' or "
            "a user ref), due_from/due_to (ISO dates), overdue_only, limit (1-50)."
        ),
        arguments=PendingTasksArgs,
        calls=(ServiceCall(TaskService, "list"),),
        run=get_pending_tasks,
    ),
    ToolSpec(
        name="list_activities",
        description=(
            "Activities (calls, meetings, emails, notes) of one record: record is a lead, "
            "customer, contact or opportunity ref. Filters: from_date/to_date (ISO dates), "
            "type, limit (1-50). Activities across all records cannot be listed."
        ),
        arguments=ListActivitiesArgs,
        calls=(ServiceCall(ActivityService, "timeline"),),
        run=list_activities,
    ),
)
