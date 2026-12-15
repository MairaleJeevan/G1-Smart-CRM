"""The opportunity repository interface (LLD 1.7). Async.

``OpportunityServiceImpl`` depends on ``OpportunityRepository``. Two implementations:

- ``memory.py``: the in-memory demo repository (``g1crm.shared.inmemory``);
- ``sql.py``: PostgreSQL over the ``opportunities`` table (LLD 2.3.5, revision 0006).

Every read or write on behalf of a user takes the caller's ``VisibilityScope`` first.
``get(for_update=True)`` locks the row until commit and re-reads it (LLD 3.9.1).

``OpportunityLookup`` reads or writes across the organization without record visibility:
naming a linked deal the caller cannot see (VIS-09), the integrity checks of AUD-11 / OQ-3
and the CUST-07 handler. None has an approved ``OrgScopePurpose`` (T-ARCH-08): the demo
implements them; ``sql.py`` does not, until the Project Owner decides how they are scoped.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.sales.domain.records import OpportunityRecord
from g1crm.shared.visibility import VisibilityScope


class OpportunityStore(Protocol):
    async def get(
        self, scope: VisibilityScope, record_id: UUID, *, for_update: bool = False
    ) -> OpportunityRecord | None:
        """The opportunity if it exists and is visible (archived included); otherwise None."""
        ...

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[OpportunityRecord]: ...

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[OpportunityRecord]:
        """Lock the visible records among ``record_ids`` until commit, in ascending ID order,
        and re-read them. The others are left out, whatever the reason (LLD 3.8.7)."""
        ...

    async def add(self, scope: VisibilityScope, record: OpportunityRecord) -> OpportunityRecord: ...

    async def save(self, scope: VisibilityScope, record: OpportunityRecord) -> OpportunityRecord:
        """Replace a visible opportunity with a changed copy."""
        ...


class OpportunityLookup(Protocol):
    """Organization-wide reads and the CUST-07 write. Scope undecided: demo only."""

    async def peek(self, organization_id: UUID, record_id: UUID) -> OpportunityRecord | None: ...

    async def has_open_for_customer(self, organization_id: UUID, customer_id: UUID) -> bool:
        """An open, not archived opportunity of the customer exists."""
        ...

    async def contact_used_with_other_customer(
        self, organization_id: UUID, contact_id: UUID, customer_id: UUID | None
    ) -> bool: ...

    async def reassign_open_for_customer(
        self,
        organization_id: UUID,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
        now: datetime,
    ) -> list[OpportunityRecord]:
        """CUST-07: move the customer's open opportunities of the previous owner. Returns
        the records as they were before the move."""
        ...


class OpportunityRepository(OpportunityStore, OpportunityLookup, Protocol):
    """What the opportunity service needs: the store and the (demo-only) lookup."""


__all__ = ["OpportunityLookup", "OpportunityRecord", "OpportunityRepository", "OpportunityStore"]
