"""In-memory notifications. **Demo and tests only** (``g1crm.shared.inmemory``)."""

import dataclasses
from collections.abc import Iterable, Sequence
from datetime import datetime
from uuid import UUID

from g1crm.modules.notifications.domain.records import NotificationRecord
from g1crm.modules.notifications.repository.port import require_personal
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.inmemory import InMemoryTable
from g1crm.shared.pagination import PageRequest
from g1crm.shared.visibility import VisibilityScope


class InMemoryNotificationRepository:
    def __init__(self, records: Iterable[NotificationRecord] = ()) -> None:
        self.table: InMemoryTable[NotificationRecord] = InMemoryTable(records)

    def _mine(self, scope: VisibilityScope) -> list[NotificationRecord]:
        require_personal(scope)
        return [
            r for r in self.table.rows(scope.organization_id) if r.recipient_id in scope.owner_ids
        ]

    async def add(self, scope: VisibilityScope, record: NotificationRecord) -> None:
        require_personal(scope)
        if record.organization_id != scope.organization_id:
            raise ScopeViolation("The notification belongs to another organization.")
        self.table.insert(record)

    async def page(
        self, scope: VisibilityScope, page: PageRequest, *, unread_only: bool
    ) -> tuple[Sequence[NotificationRecord], int]:
        rows = [r for r in self._mine(scope) if r.read_at is None or not unread_only]
        rows.sort(key=lambda r: (r.created_at, r.id), reverse=True)
        return rows[page.offset : page.offset + page.limit], len(rows)

    async def unread_count(self, scope: VisibilityScope) -> int:
        return sum(1 for r in self._mine(scope) if r.read_at is None)

    async def mark_read(self, scope: VisibilityScope, notification_id: UUID, at: datetime) -> bool:
        record = next((r for r in self._mine(scope) if r.id == notification_id), None)
        if record is None:
            return False
        if record.read_at is None:
            self.table.replace(dataclasses.replace(record, read_at=at))
        return True

    async def mark_all_read(self, scope: VisibilityScope, at: datetime) -> None:
        for record in self._mine(scope):
            if record.read_at is None:
                self.table.replace(dataclasses.replace(record, read_at=at))


__all__ = ["InMemoryNotificationRepository"]
