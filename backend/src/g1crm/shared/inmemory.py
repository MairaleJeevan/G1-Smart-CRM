"""In-memory record tables. **Demo only**: process memory, no persistence, no database.

Module repositories of the demo keep their records in an ``InMemoryTable``. Records are
frozen dataclasses with ``organization_id`` and ``id``, keyed by both, so a lookup can never
cross organizations. ``snapshot``/``restore`` let the demo composition root make a whole
request all-or-nothing (LEAD-12) without a database transaction. Never wired outside demo
mode; the production repositories are the SQL ``ScopedRepository`` classes (LLD 1.7).
"""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import Any, Protocol
from uuid import UUID

from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.pagination import PageRequest, SortDirection, SortSpec


class TenantRecord(Protocol):
    @property
    def organization_id(self) -> UUID: ...

    @property
    def id(self) -> UUID: ...


class InMemoryTable[R: TenantRecord]:
    def __init__(self, records: Iterable[R] = ()) -> None:
        self._rows: dict[tuple[UUID, UUID], R] = {}
        for record in records:
            self.insert(record)

    def get(self, organization_id: UUID, record_id: UUID) -> R | None:
        return self._rows.get((organization_id, record_id))

    def rows(self, organization_id: UUID) -> Iterator[R]:
        return (row for row in self._rows.values() if row.organization_id == organization_id)

    def insert(self, record: R) -> R:
        key = (record.organization_id, record.id)
        if key in self._rows:
            raise ScopeViolation("A record with this ID already exists.")
        self._rows[key] = record
        return record

    def replace(self, record: R) -> R:
        key = (record.organization_id, record.id)
        if key not in self._rows:
            raise ScopeViolation("Only an existing record can be saved.")
        self._rows[key] = record
        return record

    def remove(self, organization_id: UUID, record_id: UUID) -> None:
        if self._rows.pop((organization_id, record_id), None) is None:
            raise ScopeViolation("Only an existing record can be deleted.")

    def snapshot(self) -> dict[tuple[UUID, UUID], R]:
        return dict(self._rows)  # records are frozen: a shallow copy is a full snapshot

    def restore(self, snapshot: dict[tuple[UUID, UUID], R]) -> None:
        self._rows = dict(snapshot)


def sort_and_page[R: TenantRecord](
    rows: Iterable[R],
    sort: SortSpec,
    keys: Mapping[str, Callable[[R], Any]],
    page: PageRequest,
) -> tuple[Sequence[R], int]:
    """LLD 3.6: one sort field, then ``id`` as the tie-breaker; empty values sort last."""
    key = keys[sort.field]
    reverse = sort.direction is SortDirection.DESC

    def sort_key(row: R) -> tuple[bool, Any, Any]:
        value = key(row)
        missing = value is None
        # Empty values go last in both directions.
        return (missing != reverse, value if not missing else 0, row.id)

    ordered = sorted(rows, key=sort_key, reverse=reverse)
    return ordered[page.offset : page.offset + page.limit], len(ordered)
