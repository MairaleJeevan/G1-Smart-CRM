"""Task and activity DTOs (LLD 3.8.11, 3.8.12; FRD §3.10, §3.11)."""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, ClassVar, Final
from uuid import UUID

from pydantic import Field, field_validator

from g1crm.modules.work.domain.records import (
    ActivitySource,
    ActivityType,
    TaskPriority,
    TaskStatus,
)
from g1crm.shared.fields import (
    Input,
    OptionalText2000,
    OptionalText10000,
    PatchInput,
    Text200,
    View,
)
from g1crm.shared.record_rules import ArchivedFilter
from g1crm.shared.records import RELATED_TYPES, RecordLink, RecordType, UserRef

TASK_SORTS: Final = frozenset({"due_at", "priority", "created_at", "status"})
Duration = Annotated[int, Field(ge=0, le=1440)]


class RelatedInput(Input):
    type: RecordType
    id: UUID

    @field_validator("type")
    @classmethod
    def _relatable(cls, value: RecordType) -> RecordType:
        if value not in RELATED_TYPES:
            raise ValueError("A task or activity relates to a lead, contact, customer or deal.")
        return value


class MyTaskGroup(StrEnum):
    OVERDUE = "overdue"
    TODAY = "today"
    UPCOMING = "upcoming"
    COMPLETED = "completed"


class TaskCreate(Input):
    title: Text200
    description: OptionalText2000 = None
    due_at: datetime
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.PENDING
    assignee_id: UUID | None = None  # defaults to the creator
    related: RelatedInput | None = None


class TaskUpdate(PatchInput):
    required_fields: ClassVar[tuple[str, ...]] = (
        "title",
        "due_at",
        "priority",
        "status",
        "assignee_id",
    )

    title: Text200 | None = None
    description: OptionalText2000 = None
    due_at: datetime | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    assignee_id: UUID | None = None
    related: RelatedInput | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TaskFilter:
    statuses: frozenset[TaskStatus] = field(default_factory=frozenset)
    assignee_ids: frozenset[UUID] = field(default_factory=frozenset)
    priorities: frozenset[TaskPriority] = field(default_factory=frozenset)
    due_from: date | None = None
    due_to: date | None = None
    overdue: bool = False
    related_types: frozenset[RecordType] = field(default_factory=frozenset)
    related_id: UUID | None = None
    q: str | None = None
    archived: ArchivedFilter = ArchivedFilter.EXCLUDE


class TaskView(View):
    id: UUID
    title: str
    description: str | None
    due_at: datetime
    priority: TaskPriority
    status: TaskStatus
    assignee: UserRef
    related: RecordLink | None
    is_overdue: bool
    completed_at: datetime | None
    created_by: UserRef
    allowed_actions: list[str]
    archived: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MyTasksSummary(View):
    overdue: int
    today: int
    upcoming: int
    completed: int


class ActivityCreate(Input):
    type: ActivityType
    subject: Text200
    body: OptionalText10000 = None
    occurred_at: datetime | None = None  # default now
    duration_minutes: Duration | None = None
    related: RelatedInput
    follow_up_task: TaskCreate | None = None  # calls and meetings only (ACT-04)


class ActivityUpdate(PatchInput):
    required_fields: ClassVar[tuple[str, ...]] = ("type", "subject", "occurred_at")

    type: ActivityType | None = None
    subject: Text200 | None = None
    body: OptionalText10000 = None
    occurred_at: datetime | None = None
    duration_minutes: Duration | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TimelineFilter:
    types: frozenset[ActivityType] = field(default_factory=frozenset)
    combined: bool = True
    occurred_from: date | None = None
    occurred_to: date | None = None


class ActivityView(View):
    id: UUID
    type: ActivityType
    subject: str
    body: str | None
    occurred_at: datetime
    duration_minutes: int | None
    related: RecordLink
    source: ActivitySource
    ai_generated: bool
    created_by: UserRef
    allowed_actions: list[str]
    archived: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ActivityLogged(View):
    activity: ActivityView
    follow_up_task: TaskView | None


@dataclass(frozen=True, slots=True)
class TaskMetrics:
    """FRD §9.1 task metrics (current) and DASH-10 completions (in the period)."""

    pending: int
    overdue: int
    completed_by: dict[UUID, int]
    on_time_by: dict[UUID, int]
