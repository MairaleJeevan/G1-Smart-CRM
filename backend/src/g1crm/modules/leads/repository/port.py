"""The lead repository interface.

``LeadRepository`` is what the lead service depends on. In the demo it is implemented by the
in-memory repository (``memory.py``). The PostgreSQL implementation (a ``ScopedRepository``
over the ``leads`` table of LLD 2.3.4, F3/F6) will implement the same methods. Every method
that reads or writes on behalf of a user takes the caller's ``VisibilityScope`` first
(LLD 1.7). ``all_rows`` and ``peek`` are organization-wide and serve only integrity checks
and labels of linked records (LEAD-07 duplicates, VIS-09 links).
"""

from collections.abc import Iterator
from typing import Protocol
from uuid import UUID

from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.shared.visibility import VisibilityScope


class LeadRepository(Protocol):
    def get(self, scope: VisibilityScope, lead_id: UUID) -> LeadRecord | None:
        """The lead if it exists and is visible in ``scope``; otherwise ``None``."""
        ...

    def visible(self, scope: VisibilityScope) -> Iterator[LeadRecord]: ...

    def peek(self, organization_id: UUID, lead_id: UUID) -> LeadRecord | None: ...

    def all_rows(self, organization_id: UUID) -> Iterator[LeadRecord]: ...

    def add(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord: ...

    def save(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        """Replace a visible lead with a changed copy."""
        ...


__all__ = ["LeadRecord", "LeadRepository"]
