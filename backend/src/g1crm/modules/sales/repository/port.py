"""The opportunity repository interface (LLD 1.7). Async.

``OpportunityServiceImpl`` depends on ``OpportunityStore``. Two implementations:

- ``memory.py``: the in-memory demo repository (``g1crm.shared.inmemory``);
- ``sql.py``: PostgreSQL over the ``opportunities`` table (LLD 2.3.5, revision 0006).

Every read or write on behalf of a user takes the caller's ``VisibilityScope`` first.
``get(for_update=True)`` locks a row that will change, ``get(for_share=True)`` a row that is
being linked: until commit, and re-read (LLD 2.7.1, 3.9.1).

``label_of`` (``LINKED_RECORD_LABEL``, VIS-09) and the AUD-11 and OQ-3 checks
(``LINKED_RECORD_INTEGRITY``) read across the organization without record visibility; they
return a label or a yes/no answer, never an opportunity.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.sales.domain.records import OpportunityRecord
from g1crm.shared.records import LinkedLabel
from g1crm.shared.visibility import OrgScope, VisibilityScope


class OpportunityStore(Protocol):
    async def get(
        self,
        scope: VisibilityScope,
        record_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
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

    async def label_of(self, scope: OrgScope, record_id: UUID) -> LinkedLabel | None:
        """VIS-09: names one linked opportunity, visible or not (``LINKED_RECORD_LABEL``)."""
        ...

    async def has_open_for_customer(self, scope: OrgScope, customer_id: UUID) -> bool:
        """An open, not archived opportunity of the customer exists (AUD-11)."""
        ...

    async def contact_used_with_other_customer(
        self, scope: OrgScope, contact_id: UUID, customer_id: UUID | None
    ) -> bool:
        """The contact is the primary contact of an opportunity of another customer (OQ-3)."""
        ...

    async def reassign_open_for_customer(
        self,
        scope: VisibilityScope,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
        now: datetime,
    ) -> list[OpportunityRecord]:
        """CUST-07: the customer's visible open opportunities of the previous owner are locked
        and move. Returns the records as they were before the move."""
        ...


__all__ = ["OpportunityRecord", "OpportunityStore"]
