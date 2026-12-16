"""Public task and activity services (LLD 1.8.3, 3.8.11, 3.8.12). ``ctx`` is always first.

Additions to the LLD for the demo dashboard: ``TaskService.metrics`` and
``ActivityService.recent`` (newest visible activities across records).

``sync_related_owner`` serves the ``…OwnerChanged`` handlers only (LLD 1.9, L1-2): it stores
the new owner of a related record on the tasks or activities the acting user can see.
"""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.work.service.dtos import (
    ActivityCreate,
    ActivityLogged,
    ActivityUpdate,
    ActivityView,
    MyTaskGroup,
    MyTasksSummary,
    TaskCreate,
    TaskFilter,
    TaskMetrics,
    TaskUpdate,
    TaskView,
    TimelineFilter,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.pagination import Page, PageRequest, SortSpec
from g1crm.shared.readonly import read_only
from g1crm.shared.records import DateRange, RecordKey


class TaskService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, task_id: UUID) -> TaskView: ...

    @read_only
    async def list(
        self, ctx: RequestContext, filters: TaskFilter, page: PageRequest, sort: SortSpec
    ) -> Page[TaskView]: ...

    @read_only
    async def my_tasks(
        self, ctx: RequestContext, group: MyTaskGroup, page: PageRequest
    ) -> Page[TaskView]: ...

    @read_only
    async def my_tasks_summary(self, ctx: RequestContext) -> MyTasksSummary: ...

    @read_only
    async def metrics(
        self, ctx: RequestContext, period: DateRange, assignee_ids: frozenset[UUID] = frozenset()
    ) -> TaskMetrics: ...

    async def create(self, ctx: RequestContext, data: TaskCreate) -> TaskView: ...

    async def update(
        self,
        ctx: RequestContext,
        task_id: UUID,
        data: TaskUpdate,
        expected_updated_at: datetime,
    ) -> TaskView: ...

    async def archive(self, ctx: RequestContext, task_id: UUID) -> TaskView: ...

    async def restore(self, ctx: RequestContext, task_id: UUID) -> TaskView: ...

    async def sync_related_owner(
        self, ctx: RequestContext, related: RecordKey, owner_id: UUID | None
    ) -> int: ...


class ActivityService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, activity_id: UUID) -> ActivityView: ...

    @read_only
    async def timeline(
        self,
        ctx: RequestContext,
        record: RecordKey,
        filters: TimelineFilter,
        page: PageRequest,
    ) -> Page[ActivityView]: ...

    @read_only
    async def recent(self, ctx: RequestContext, limit: int = 10) -> list[ActivityView]: ...

    async def log(self, ctx: RequestContext, data: ActivityCreate) -> ActivityLogged: ...

    async def update(
        self,
        ctx: RequestContext,
        activity_id: UUID,
        data: ActivityUpdate,
        expected_updated_at: datetime,
    ) -> ActivityView: ...

    async def archive(self, ctx: RequestContext, activity_id: UUID) -> ActivityView: ...

    async def restore(self, ctx: RequestContext, activity_id: UUID) -> ActivityView: ...

    async def sync_related_owner(
        self, ctx: RequestContext, related: RecordKey, owner_id: UUID | None
    ) -> int: ...
