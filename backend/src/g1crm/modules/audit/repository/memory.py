"""In-memory audit trail. **Demo only** (see ``g1crm.shared.inmemory``).

Entries are append-only: there is no update and no delete (AUD-01).
"""

from collections.abc import Iterator
from uuid import UUID

from g1crm.modules.audit.domain.entries import AuditEntryView


class AuditTable:
    def __init__(self) -> None:
        self._rows: list[tuple[UUID, AuditEntryView]] = []

    def insert(self, entry: AuditEntryView, *, organization_id: UUID) -> None:
        self._rows.append((organization_id, entry))

    def rows(self, organization_id: UUID) -> Iterator[AuditEntryView]:
        return (entry for org, entry in self._rows if org == organization_id)

    def snapshot(self) -> list[tuple[UUID, AuditEntryView]]:
        return list(self._rows)

    def restore(self, snapshot: list[tuple[UUID, AuditEntryView]]) -> None:
        self._rows = list(snapshot)
