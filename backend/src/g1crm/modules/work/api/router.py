"""Task and activity routes (LLD 3.8.11 TASK-API-01 to 08, 3.8.12 ACT-API-01 to 06).

``GET /activities/recent`` (newest visible activities, for the dashboard) is a demo
addition to the LLD endpoint list.
"""

from collections.abc import Callable
from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from g1crm.modules.work.service import (
    TASK_SORTS,
    ActivityCreate,
    ActivityLogged,
    ActivityService,
    ActivityType,
    ActivityUpdate,
    ActivityView,
    MyTaskGroup,
    MyTasksSummary,
    TaskCreate,
    TaskFilter,
    TaskPriority,
    TaskService,
    TaskStatus,
    TaskUpdate,
    TaskView,
    TimelineFilter,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope, PagedEnvelope, paged
from g1crm.shared.http import page_request, search_text, sort_param
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.record_rules import ArchivedFilter
from g1crm.shared.records import RecordKey, RecordType

Sort = Annotated[SortSpec, Depends(sort_param(TASK_SORTS, "due_at"))]
Paging = Annotated[PageRequest, Depends(page_request)]
Search = Annotated[str | None, Depends(search_text)]
Task = DataEnvelope[TaskView]
Activity = DataEnvelope[ActivityView]


def build_router(
    context: Callable[..., Any], tasks: Callable[..., Any], activities: Callable[..., Any]
) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Tasks = Annotated[TaskService, Depends(tasks)]  # noqa: N806
    Activities = Annotated[ActivityService, Depends(activities)]  # noqa: N806
    router = APIRouter()

    # ------------------------------------------------------------ tasks
    @router.get("/tasks", response_model=PagedEnvelope[TaskView])
    async def list_tasks(
        ctx: Ctx,
        service: Tasks,
        page: Paging,
        sort: Sort,
        q: Search,
        status_filter: Annotated[list[TaskStatus], Query(alias="status", max_length=4)] = [],  # noqa: B006
        assignee_id: Annotated[list[UUID], Query(max_length=50)] = [],  # noqa: B006
        priority: Annotated[list[TaskPriority], Query(max_length=4)] = [],  # noqa: B006
        due_from: date | None = None,
        due_to: date | None = None,
        overdue: bool = False,
        related_type: Annotated[list[RecordType], Query(max_length=4)] = [],  # noqa: B006
        related_id: UUID | None = None,
        archived: ArchivedFilter = ArchivedFilter.EXCLUDE,
    ) -> PagedEnvelope[TaskView]:
        filters = TaskFilter(
            statuses=frozenset(status_filter),
            assignee_ids=frozenset(assignee_id),
            priorities=frozenset(priority),
            due_from=due_from,
            due_to=due_to,
            overdue=overdue,
            related_types=frozenset(related_type),
            related_id=related_id,
            q=q,
            archived=archived,
        )
        return paged(await service.list(ctx, filters, page, sort))

    @router.get("/tasks/my", response_model=PagedEnvelope[TaskView])
    async def my_tasks(
        ctx: Ctx, service: Tasks, group: MyTaskGroup, page: Paging
    ) -> PagedEnvelope[TaskView]:
        return paged(await service.my_tasks(ctx, group, page))

    @router.get("/tasks/my/summary", response_model=DataEnvelope[MyTasksSummary])
    async def my_summary(ctx: Ctx, service: Tasks) -> DataEnvelope[MyTasksSummary]:
        return DataEnvelope[MyTasksSummary](data=await service.my_tasks_summary(ctx))

    @router.post("/tasks", status_code=status.HTTP_201_CREATED, response_model=Task)
    async def create_task(ctx: Ctx, service: Tasks, body: TaskCreate) -> Task:
        return Task(data=await service.create(ctx, body))

    @router.get("/tasks/{task_id}", response_model=Task)
    async def get_task(ctx: Ctx, service: Tasks, task_id: UUID) -> Task:
        return Task(data=await service.get(ctx, task_id))

    @router.patch("/tasks/{task_id}", response_model=Task)
    async def update_task(ctx: Ctx, service: Tasks, task_id: UUID, body: TaskUpdate) -> Task:
        return Task(data=await service.update(ctx, task_id, body, body.expected_updated_at))

    @router.post("/tasks/{task_id}/archive", response_model=Task)
    async def archive_task(ctx: Ctx, service: Tasks, task_id: UUID) -> Task:
        return Task(data=await service.archive(ctx, task_id))

    @router.post("/tasks/{task_id}/restore", response_model=Task)
    async def restore_task(ctx: Ctx, service: Tasks, task_id: UUID) -> Task:
        return Task(data=await service.restore(ctx, task_id))

    # ------------------------------------------------------------ activities
    @router.get("/activities", response_model=PagedEnvelope[ActivityView])
    async def timeline(
        ctx: Ctx,
        service: Activities,
        record_type: RecordType,
        record_id: UUID,
        page: Paging,
        activity_type: Annotated[list[ActivityType], Query(alias="type", max_length=5)] = [],  # noqa: B006
        combined: bool = True,
        occurred_from: date | None = None,
        occurred_to: date | None = None,
    ) -> PagedEnvelope[ActivityView]:
        filters = TimelineFilter(
            types=frozenset(activity_type),
            combined=combined,
            occurred_from=occurred_from,
            occurred_to=occurred_to,
        )
        result = await service.timeline(ctx, RecordKey(record_type, record_id), filters, page)
        return paged(result)

    @router.get("/activities/recent", response_model=DataEnvelope[list[ActivityView]])
    async def recent(
        ctx: Ctx, service: Activities, limit: Annotated[int, Query(ge=1, le=50)] = 10
    ) -> DataEnvelope[list[ActivityView]]:
        return DataEnvelope[list[ActivityView]](data=await service.recent(ctx, limit))

    @router.post(
        "/activities",
        status_code=status.HTTP_201_CREATED,
        response_model=DataEnvelope[ActivityLogged],
    )
    async def log_activity(
        ctx: Ctx, service: Activities, body: ActivityCreate
    ) -> DataEnvelope[ActivityLogged]:
        return DataEnvelope[ActivityLogged](data=await service.log(ctx, body))

    @router.get("/activities/{activity_id}", response_model=Activity)
    async def get_activity(ctx: Ctx, service: Activities, activity_id: UUID) -> Activity:
        return Activity(data=await service.get(ctx, activity_id))

    @router.patch("/activities/{activity_id}", response_model=Activity)
    async def update_activity(
        ctx: Ctx, service: Activities, activity_id: UUID, body: ActivityUpdate
    ) -> Activity:
        return Activity(data=await service.update(ctx, activity_id, body, body.expected_updated_at))

    @router.post("/activities/{activity_id}/archive", response_model=Activity)
    async def archive_activity(ctx: Ctx, service: Activities, activity_id: UUID) -> Activity:
        return Activity(data=await service.archive(ctx, activity_id))

    @router.post("/activities/{activity_id}/restore", response_model=Activity)
    async def restore_activity(ctx: Ctx, service: Activities, activity_id: UUID) -> Activity:
        return Activity(data=await service.restore(ctx, activity_id))

    return router
