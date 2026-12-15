"""The stored notification (LLD 2.3.8). Pure: no I/O.

It holds no text and no record name: the target is read again, with the recipient's current
visibility, each time it is shown (NOTIF-03).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from g1crm.shared.records import RecordKey


class NotificationType(StrEnum):
    RECORD_ASSIGNED = "record_assigned"
    TASK_ASSIGNED = "task_assigned"
    TASK_OVERDUE = "task_overdue"
    IMPORT_FINISHED = "import_finished"
    LARGE_EXPORT = "large_export"
    AI_LIMIT_80 = "ai_limit_80"
    AI_LIMIT_100 = "ai_limit_100"


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationRecord:
    """``target`` is empty for imports and exports: their module does not exist yet."""

    organization_id: UUID
    id: UUID
    recipient_id: UUID
    type: NotificationType
    actor_id: UUID | None
    target: RecordKey | None
    created_at: datetime
    read_at: datetime | None = None
