"""The customer and contact repository interfaces (LLD 1.7). Async.

``CustomerServiceImpl`` and ``ContactServiceImpl`` depend on these. Two implementations:

- ``memory.py``: the in-memory demo repositories (``g1crm.shared.inmemory``);
- ``sql.py``: PostgreSQL over the ``customers`` and ``contacts`` tables (revision 0005).

Every read or write on behalf of a user takes the caller's ``VisibilityScope`` first.
``get(for_update=True)`` locks the row until commit and re-reads it (LLD 3.9.1).
Duplicate checks take an ``OrgScope`` with ``OrgScopePurpose.DUPLICATE_CHECK`` (T-ARCH-08).

Two operations read or write across the organization without record visibility and have
no approved ``OrgScopePurpose``: ``peek`` (to name a linked record the caller cannot see,
VIS-09, or read its owner or customer) and ``ContactStore.reassign_owner`` (the CUST-07
handler). The demo implements them; ``sql.py`` does not, until the Project Owner decides
how they are scoped. Until then the PostgreSQL repositories cannot replace the demo ones.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.customers.domain.records import ContactRecord, CustomerRecord
from g1crm.shared.visibility import OrgScope, VisibilityScope


class CustomerStore(Protocol):
    async def get(
        self, scope: VisibilityScope, customer_id: UUID, *, for_update: bool = False
    ) -> CustomerRecord | None:
        """The customer if it exists and is visible (archived included); otherwise None."""
        ...

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[CustomerRecord]: ...

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[CustomerRecord]:
        """Lock the visible records among ``record_ids`` until commit, in ascending ID order,
        and re-read them. The others are left out, whatever the reason (LLD 3.8.7)."""
        ...

    async def find_duplicates(
        self,
        scope: OrgScope,
        *,
        name: str | None,
        domain: str | None,
        exclude_id: UUID | None = None,
    ) -> list[CustomerRecord]:
        """CUST-04: active customers with the same normalized name or website domain."""
        ...

    async def add(self, scope: VisibilityScope, record: CustomerRecord) -> CustomerRecord: ...

    async def save(self, scope: VisibilityScope, record: CustomerRecord) -> CustomerRecord:
        """Replace a visible customer with a changed copy."""
        ...


class CustomerLookup(Protocol):
    """Organization-wide read without visibility (VIS-09). Scope undecided: demo only."""

    async def peek(self, organization_id: UUID, customer_id: UUID) -> CustomerRecord | None: ...


class ContactStore(Protocol):
    async def get(
        self, scope: VisibilityScope, contact_id: UUID, *, for_update: bool = False
    ) -> ContactRecord | None: ...

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[ContactRecord]: ...

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[ContactRecord]:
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
    ) -> list[ContactRecord]:
        """LEAD-07 / CUST-04: active, not erased contacts with the same email or phone."""
        ...

    async def add(self, scope: VisibilityScope, record: ContactRecord) -> ContactRecord: ...

    async def save(self, scope: VisibilityScope, record: ContactRecord) -> ContactRecord: ...


class ContactLookup(Protocol):
    """Organization-wide operations without visibility. Scope undecided: demo only."""

    async def peek(self, organization_id: UUID, contact_id: UUID) -> ContactRecord | None: ...

    async def reassign_owner(
        self,
        organization_id: UUID,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
        now: datetime,
    ) -> list[ContactRecord]:
        """CUST-07: the customer's contacts owned by ``previous_owner_id`` move to the new
        owner. Returns the contacts as they were before the move."""
        ...


class CustomerRepository(CustomerStore, CustomerLookup, Protocol):
    """Everything the customer service needs."""


class ContactRepository(ContactStore, ContactLookup, Protocol):
    """Everything the contact service needs."""


__all__ = [
    "ContactLookup",
    "ContactRepository",
    "ContactStore",
    "CustomerLookup",
    "CustomerRepository",
    "CustomerStore",
]
