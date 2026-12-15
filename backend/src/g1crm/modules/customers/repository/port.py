"""The customer and contact repository interfaces (LLD 1.7). Async.

``CustomerServiceImpl`` and ``ContactServiceImpl`` depend on these. Two implementations:

- ``memory.py``: the in-memory demo repositories (``g1crm.shared.inmemory``);
- ``sql.py``: PostgreSQL over the ``customers`` and ``contacts`` tables (revision 0005).

Every read or write on behalf of a user takes the caller's ``VisibilityScope`` first.
``get(for_update=True)`` locks a row that will change, ``get(for_share=True)`` a row that is
being linked: until commit, and re-read (LLD 2.7.1, 3.9.1).
Duplicate checks take an ``OrgScope`` with ``OrgScopePurpose.DUPLICATE_CHECK`` (T-ARCH-08).

``label_of`` and ``belongs_to_customer`` read across the organization without record
visibility, for ``LINKED_RECORD_LABEL`` (VIS-09) and ``LINKED_RECORD_INTEGRITY`` only; they
return a label or a yes/no answer, never a record.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.customers.domain.records import ContactRecord, CustomerRecord
from g1crm.shared.records import LinkedLabel
from g1crm.shared.visibility import OrgScope, VisibilityScope


class CustomerStore(Protocol):
    async def get(
        self,
        scope: VisibilityScope,
        customer_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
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

    async def label_of(self, scope: OrgScope, customer_id: UUID) -> LinkedLabel | None:
        """VIS-09: names one linked customer, visible or not (``LINKED_RECORD_LABEL``)."""
        ...


class ContactStore(Protocol):
    async def get(
        self,
        scope: VisibilityScope,
        contact_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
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

    async def label_of(self, scope: OrgScope, contact_id: UUID) -> LinkedLabel | None:
        """VIS-09: names one linked contact, visible or not (``LINKED_RECORD_LABEL``)."""
        ...

    async def belongs_to_customer(
        self, scope: OrgScope, contact_id: UUID, customer_id: UUID
    ) -> bool:
        """Whether the contact exists and is of the customer (``LINKED_RECORD_INTEGRITY``). A
        yes locks the contact ``FOR SHARE`` until commit (LLD 3.9.1)."""
        ...

    async def reassign_owner(
        self,
        scope: VisibilityScope,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
        now: datetime,
    ) -> list[ContactRecord]:
        """CUST-07: the customer's visible contacts owned by ``previous_owner_id`` are locked
        and move to the new owner. Returns the contacts as they were before the move."""
        ...


__all__ = [
    "ContactStore",
    "CustomerStore",
]
