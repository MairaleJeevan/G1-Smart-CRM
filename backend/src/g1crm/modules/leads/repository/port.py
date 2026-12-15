"""The lead repository interface (LLD 1.7). Async.

``LeadServiceImpl`` depends on ``LeadStore``. Two implementations:

- ``memory.py``: the in-memory demo repository (``g1crm.shared.inmemory``);
- ``sql.py``: PostgreSQL over the ``leads`` table (LLD 2.3.4, revision 0006).

Every read or write on behalf of a user takes the caller's ``VisibilityScope`` first.
``get(for_update=True)`` locks a row that will change, ``get(for_share=True)`` a row that is
being linked: until commit, and re-read (LLD 2.7.1, 3.9.1).
Duplicate checks take an ``OrgScope`` with ``OrgScopePurpose.DUPLICATE_CHECK`` (T-ARCH-08).

``label_of`` (``LINKED_RECORD_LABEL``, VIS-09) reads across the organization without record
visibility; it returns a label, never a lead.
"""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.shared.records import LinkedLabel
from g1crm.shared.visibility import OrgScope, VisibilityScope


class LeadStore(Protocol):
    async def get(
        self,
        scope: VisibilityScope,
        lead_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
    ) -> LeadRecord | None:
        """The lead if it exists and is visible in ``scope`` (archived included)."""
        ...

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[LeadRecord]: ...

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[LeadRecord]:
        """Lock the visible records among ``record_ids`` until commit, in ascending ID order,
        and re-read them. The others are left out, whatever the reason (LLD 3.8.7)."""
        ...

    async def find_duplicates(
        self,
        scope: OrgScope,
        *,
        email: str | None,
        phone_e164: str | None,
        exclude_id: UUID | None = None,
    ) -> list[LeadRecord]:
        """LEAD-07: active leads with the same email (ignoring case) or normalized phone."""
        ...

    async def add(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord: ...

    async def save(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        """Replace a visible lead with a changed copy."""
        ...

    async def label_of(self, scope: OrgScope, lead_id: UUID) -> LinkedLabel | None:
        """VIS-09: names one linked lead, visible or not (``LINKED_RECORD_LABEL``)."""
        ...


__all__ = ["LeadRecord", "LeadStore"]
