"""Public notification service (LLD 3.8.14). The first parameter is always ``ctx``.

Everybody reads and marks their own notifications only. Not here: the 90-day retention, the
overdue scan and the import, export and AI-limit notifications (jobs, F7 and later), and task
assignment (the ``work`` module waits for RB-03).
"""

from typing import Protocol
from uuid import UUID

from g1crm.modules.notifications.service.dtos import NotificationView
from g1crm.shared.context import RequestContext
from g1crm.shared.pagination import Page, PageRequest
from g1crm.shared.readonly import read_only
from g1crm.shared.records import RecordKey


class NotificationService(Protocol):
    @read_only
    async def list(
        self, ctx: RequestContext, unread_only: bool, page: PageRequest
    ) -> Page[NotificationView]:
        """NOTIF-API-01, newest first. Target labels follow the caller's visibility now."""
        ...

    @read_only
    async def unread_count(self, ctx: RequestContext) -> int: ...

    async def mark_read(self, ctx: RequestContext, notification_id: UUID) -> None:
        """``NotFound`` for another user's notification. Marking twice changes nothing."""
        ...

    async def mark_all_read(self, ctx: RequestContext) -> None: ...

    async def notify_assigned(
        self, ctx: RequestContext, recipient_id: UUID | None, record: RecordKey
    ) -> None:
        """NOTIF-02: "assigned to you by someone else". Called by the event handlers. Does
        nothing for an unassigned lead or when the caller assigned it to themselves."""
        ...
