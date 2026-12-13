"""Tasks and activities (LLD 2.3.6; FRD §3.10, §3.11, TASK-04, TASK-05). Pure: no I/O.

``related_owner_id`` (L1-2) is not stored in the demo: the work service reads the current
owner of the related record through the owning module's public service on each request, so
it is always current without owner-change event handlers. The production SQL repository
stores the column and keeps it current from ``…OwnerChanged`` events (LLD 1.6).
"""

import dataclasses
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final
from uuid import UUID

from g1crm.shared.records import RecordKey

FUTURE_SKEW: Final = timedelta(seconds=60)


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


PRIORITY_ORDER: Final = {
    TaskPriority.URGENT: 0,
    TaskPriority.HIGH: 1,
    TaskPriority.MEDIUM: 2,
    TaskPriority.LOW: 3,
}


class TaskStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


OPEN_STATUSES: Final = frozenset({TaskStatus.PENDING, TaskStatus.IN_PROGRESS})


class ActivityType(StrEnum):
    CALL = "call"
    MEETING = "meeting"
    EMAIL = "email"  # a manually logged email: the system sends nothing
    NOTE = "note"
    OTHER = "other"


TIMED_TYPES: Final = frozenset({ActivityType.CALL, ActivityType.MEETING})


class ActivitySource(StrEnum):
    MANUAL = "manual"
    AI_FOLLOWUP_DRAFT = "ai_followup_draft"  # not produced by the demo: no AI path


@dataclass(frozen=True, slots=True, kw_only=True)
class TaskRecord:
    organization_id: UUID
    id: UUID
    title: str
    description: str | None
    due_at: datetime
    priority: TaskPriority
    status: TaskStatus
    assignee_id: UUID
    related: RecordKey | None
    completed_at: datetime | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None
    archived_by: UUID | None = None

    def is_overdue(self, now: datetime) -> bool:
        """TASK-04: Pending or In Progress, and ``due_at`` in the past."""
        return self.status in OPEN_STATUSES and self.due_at < now


def with_status(task: TaskRecord, status: TaskStatus, now: datetime) -> TaskRecord:
    """TASK-05: completing sets ``completed_at``; any other status clears it."""
    completed_at = (task.completed_at or now) if status is TaskStatus.COMPLETED else None
    return dataclasses.replace(task, status=status, completed_at=completed_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class ActivityRecord:
    organization_id: UUID
    id: UUID
    type: ActivityType
    subject: str
    body: str | None
    occurred_at: datetime
    duration_minutes: int | None
    related: RecordKey
    source: ActivitySource
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None
    archived_by: UUID | None = None
