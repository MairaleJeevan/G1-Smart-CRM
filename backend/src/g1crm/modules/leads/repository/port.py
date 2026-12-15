"""The lead repository interface (LLD 1.7). Async.

``LeadServiceImpl`` depends on ``LeadRepository``. Two implementations:

- ``memory.py``: the in-memory demo repository (``g1crm.shared.inmemory``);
- ``sql.py``: PostgreSQL over the ``leads`` table (LLD 2.3.4, revision 0006).

Every read or write on behalf of a user takes the caller's ``VisibilityScope`` first.
``get(for_update=True)`` locks the row until commit and re-reads it (LLD 3.9.1).
Duplicate checks take an ``OrgScope`` with ``OrgScopePurpose.DUPLICATE_CHECK`` (T-ARCH-08).

``LeadLookup.peek`` reads across the organization without record visibility (to name a
linked lead the caller cannot see, VIS-09, or read its owner). It has no approved
``OrgScopePurpose``: the demo implements it; ``sql.py`` does not, until the Project Owner
decides how it is scoped. Until then the PostgreSQL repository cannot replace the demo one.
"""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.shared.visibility import OrgScope, VisibilityScope


class LeadStore(Protocol):
    async def get(
        self, scope: VisibilityScope, lead_id: UUID, *, for_update: bool = False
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


class LeadLookup(Protocol):
    """Organization-wide read without visibility (VIS-09). Scope undecided: demo only."""

    async def peek(self, organization_id: UUID, lead_id: UUID) -> LeadRecord | None: ...


class LeadRepository(LeadStore, LeadLookup, Protocol):
    """What the lead service needs: the store and the (demo-only) lookup."""


__all__ = ["LeadLookup", "LeadRecord", "LeadRepository", "LeadStore"]
