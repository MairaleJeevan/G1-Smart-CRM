"""Notification views (LLD 3.8.14)."""

from datetime import datetime
from uuid import UUID

from g1crm.modules.notifications.domain.records import NotificationType
from g1crm.shared.fields import View
from g1crm.shared.records import RecordType, UserRef


class NotificationTarget(View):
    """As ``RecordLink``, but a record the recipient cannot see any more has no label: a
    notification must not reveal it (D3-26, stricter than VIS-09)."""

    type: RecordType
    id: UUID
    label: str | None
    visible: bool
    archived: bool


class NotificationView(View):
    id: UUID
    type: NotificationType
    actor: UserRef | None
    target: NotificationTarget | None
    created_at: datetime
    read_at: datetime | None
