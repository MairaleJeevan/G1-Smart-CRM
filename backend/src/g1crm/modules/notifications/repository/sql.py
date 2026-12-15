"""PostgreSQL notifications (LLD 2.3.8, revision 0008). Async; flushes but never commits.

Every query starts from ``ScopedRepository._select`` with the recipient as the owner column.
``read_at`` is the only column ever updated (LLD 2.5.5). Row-level security filters every
statement again by organization.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any, Final
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.notifications.domain.records import NotificationRecord, NotificationType
from g1crm.modules.notifications.repository.models import Notification
from g1crm.modules.notifications.repository.port import require_personal
from g1crm.shared.db.scoped import ScopedRepository, visibility_condition
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.visibility import ScopeRule, VisibilityScope

NOTIFICATION_RULE: Final = ScopeRule(
    owner_column="recipient_id",
    unassigned_is_lead=False,
    related_owner_column=None,
    related_type_column=None,
    assignee_column=None,
)
RECORD_COLUMNS: Final = {
    RecordType.LEAD: "lead_id",
    RecordType.CUSTOMER: "customer_id",
    RecordType.CONTACT: "contact_id",
    RecordType.OPPORTUNITY: "opportunity_id",
    RecordType.TASK: "task_id",
}


def notification_record(row: Notification) -> NotificationRecord:
    target = next(
        (
            RecordKey(kind, record_id)
            for kind, column in RECORD_COLUMNS.items()
            if (record_id := getattr(row, column)) is not None
        ),
        None,
    )
    return NotificationRecord(
        organization_id=row.organization_id,
        id=row.id,
        recipient_id=row.recipient_id,
        type=NotificationType(row.type),
        actor_id=row.actor_id,
        target=target,
        created_at=row.created_at,
        read_at=row.read_at,
    )


def notification_row(record: NotificationRecord) -> Notification:
    target: dict[str, Any] = {}
    if record.target is not None:
        target[RECORD_COLUMNS[record.target.type]] = record.target.id
    return Notification(
        organization_id=record.organization_id,
        id=record.id,
        recipient_id=record.recipient_id,
        type=record.type.value,
        actor_id=record.actor_id,
        created_at=record.created_at,
        **target,
    )


class _NotificationRows(ScopedRepository[Notification]):
    model = Notification
    rule = NOTIFICATION_RULE


class SqlNotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._rows = _NotificationRows(session)
        self._session = session

    async def add(self, scope: VisibilityScope, record: NotificationRecord) -> None:
        require_personal(scope)
        await self._rows.add(scope, notification_row(record))
        await self._session.flush()

    async def page(
        self, scope: VisibilityScope, page: PageRequest, *, unread_only: bool
    ) -> tuple[Sequence[NotificationRecord], int]:
        require_personal(scope)
        statement = self._rows._select(scope)
        if unread_only:
            statement = statement.where(Notification.read_at.is_(None))
        total = await self._session.execute(select(func.count()).select_from(statement.subquery()))
        result = await self._session.execute(
            statement.order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset(page.offset)
            .limit(page.limit)
        )
        return [notification_record(row) for row in result.scalars().all()], total.scalar_one()

    async def unread_count(self, scope: VisibilityScope) -> int:
        require_personal(scope)
        unread = self._rows._select(scope).where(Notification.read_at.is_(None))
        result = await self._session.execute(select(func.count()).select_from(unread.subquery()))
        return result.scalar_one()

    async def mark_read(self, scope: VisibilityScope, notification_id: UUID, at: datetime) -> bool:
        require_personal(scope)
        row = await self._rows.get(scope, notification_id, for_update=True)
        if row is None:
            return False
        if row.read_at is None:
            row.read_at = at
            await self._session.flush()
        return True

    async def mark_all_read(self, scope: VisibilityScope, at: datetime) -> None:
        require_personal(scope)
        await self._session.flush()
        await self._session.execute(
            update(Notification)
            .where(
                Notification.organization_id == scope.organization_id,
                visibility_condition(Notification, NOTIFICATION_RULE, scope),
                Notification.read_at.is_(None),
            )
            .values(read_at=at)
        )


__all__ = ["SqlNotificationRepository", "notification_record", "notification_row"]
