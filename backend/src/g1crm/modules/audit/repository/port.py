"""The audit trail interface (LLD 1.7, 2.3.9). Async; append-only (AUD-01).

``AuditServiceImpl`` depends on ``AuditRepository``. Two implementations:

- ``memory.py``: the in-memory demo table;
- ``sql.py``: PostgreSQL over ``audit_entries`` (revision 0009).

Entries have no owner, so reads are organization-wide: they take an ``OrgScope`` with
``OrgScopePurpose.AUDIT_READ``. Callers check that the record itself is visible before
asking for its history (LEAD-08, OPP-14).
"""

from typing import Protocol
from uuid import UUID

from g1crm.modules.audit.domain.entries import AuditEntryView, AuditQuery
from g1crm.shared.context import ActorKind
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey
from g1crm.shared.visibility import OrgScope


class AuditRepository(Protocol):
    async def append(
        self, organization_id: UUID, entry: AuditEntryView, *, actor_kind: ActorKind
    ) -> None:
        """Add one entry. There is no update and no delete."""
        ...

    async def history(self, scope: OrgScope, record: RecordKey) -> list[AuditEntryView]:
        """The record's entries, newest first; same instant: last recorded first."""
        ...

    async def search(
        self, scope: OrgScope, query: AuditQuery, page: PageRequest, *, newest_first: bool
    ) -> tuple[list[AuditEntryView], int]:
        """One page of the matching entries by time, then ID, and the total count."""
        ...


__all__ = ["AuditRepository"]
