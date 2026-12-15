"""The notification store (LLD 1.7, 2.3.8). Async; never commits.

Every method takes the caller's **own** scope (``personal_scope``): a notification belongs to
its recipient alone, so not even an Org Admin reads another user's.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.notifications.domain.records import NotificationRecord
from g1crm.shared.context import RequestContext
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.pagination import PageRequest
from g1crm.shared.visibility import ScopeKind, VisibilityScope


def personal_scope(ctx: RequestContext) -> VisibilityScope:
    """The caller and nobody else, whatever their role. Viewers may mark their own
    notifications as read, so the scope is not read-only."""
    return VisibilityScope(
        organization_id=ctx.organization_id,
        kind=ScopeKind.OWNERS,
        owner_ids=frozenset({ctx.user_id}),
        include_unassigned_leads=False,
        assignee_id=None,
        read_only=False,
    )


def require_personal(scope: VisibilityScope) -> None:
    if (
        not isinstance(scope, VisibilityScope)
        or scope.kind is not ScopeKind.OWNERS
        or len(scope.owner_ids) != 1
    ):
        raise ScopeViolation("Notifications are read for one recipient only.")


class NotificationStore(Protocol):
    async def add(self, scope: VisibilityScope, record: NotificationRecord) -> None:
        """Any recipient of the scope's organization: the actor writes it for someone else."""
        ...

    async def page(
        self, scope: VisibilityScope, page: PageRequest, *, unread_only: bool
    ) -> tuple[Sequence[NotificationRecord], int]:
        """The recipient's notifications, newest first, and how many there are."""
        ...

    async def unread_count(self, scope: VisibilityScope) -> int: ...

    async def mark_read(self, scope: VisibilityScope, notification_id: UUID, at: datetime) -> bool:
        """False if the recipient has no such notification. A first reading time is kept."""
        ...

    async def mark_all_read(self, scope: VisibilityScope, at: datetime) -> None: ...


__all__ = ["NotificationStore", "personal_scope", "require_personal"]
