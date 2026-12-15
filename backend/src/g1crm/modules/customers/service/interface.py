"""Public customer and contact services (LLD 1.8.3, 3.8.8, 3.8.9). ``ctx`` comes first.

Ports (LLD 3.15.2, R-15). The customers module sits below sales and leads (LLD 1.13), so it
cannot import them. What it needs from them it declares here, and the composition root
connects the implementations:

- ``OpenOpportunityPort`` (sales): the AUD-11 archive check, and the OQ-3 rule that a
  contact's customer cannot change while it is the primary contact of an opportunity of
  another customer (CON-API-05 ``contact_in_use_by_opportunity``).
- ``LeadDuplicatePort`` (leads): leads that match a contact's email or phone (CUST-04 → LEAD-07).
"""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.audit.service import AuditEntryView
from g1crm.modules.customers.service.dtos import (
    ContactAssign,
    ContactCreate,
    ContactFilter,
    ContactPoint,
    ContactSummary,
    ContactUpdate,
    ContactView,
    CustomerAssign,
    CustomerCreate,
    CustomerFilter,
    CustomerSummary,
    CustomerUpdate,
    CustomerView,
)
from g1crm.modules.customers.service.events import ContactOwnerChanged, CustomerOwnerChanged
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DuplicateMatch, Warning
from g1crm.shared.pagination import Page, PageRequest, SortSpec
from g1crm.shared.readonly import read_only
from g1crm.shared.records import RecordLink, RecordRef

__all__ = [
    "ContactOwnerChanged",
    "ContactService",
    "CustomerOwnerChanged",
    "CustomerService",
    "LeadDuplicatePort",
    "OpenOpportunityPort",
]

# Module-level aliases: inside the classes ``list`` is the LLD method name.
type Warnings = list[Warning]
type Matches = list[DuplicateMatch]
type History = list[AuditEntryView]


class OpenOpportunityPort(Protocol):
    @read_only
    async def has_open_for_customer(self, ctx: RequestContext, customer_id: UUID) -> bool: ...

    @read_only
    async def contact_used_with_other_customer(
        self, ctx: RequestContext, contact_id: UUID, customer_id: UUID | None
    ) -> bool: ...


class LeadDuplicatePort(Protocol):
    @read_only
    async def duplicate_matches(
        self, ctx: RequestContext, point: ContactPoint, exclude_lead_id: UUID | None = None
    ) -> Matches:
        """Matches among leads; a match the caller cannot see has ``visible=False`` (D9)."""
        ...


class CustomerService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, customer_id: UUID) -> CustomerView: ...

    @read_only
    async def get_ref(self, ctx: RequestContext, customer_id: UUID) -> RecordRef: ...

    @read_only
    async def history(self, ctx: RequestContext, customer_id: UUID) -> History:
        """Field and assignment history (AUD-01) after a visibility check."""
        ...

    @read_only
    async def list(
        self, ctx: RequestContext, filters: CustomerFilter, page: PageRequest, sort: SortSpec
    ) -> Page[CustomerSummary]: ...

    @read_only
    async def link(self, ctx: RequestContext, customer_id: UUID) -> RecordLink:
        """Names a customer for another record (VIS-09); ``NotFound`` if it does not exist."""
        ...

    async def require_linkable(
        self, ctx: RequestContext, customer_id: UUID, field: str
    ) -> RecordLink:
        """CUST-06 and VIS-10: visible and not archived, or 404/422 naming ``field``. The
        customer is locked ``FOR SHARE`` until commit, so it stays linkable. Callers follow the
        lock order of LLD 3.9.1."""
        ...

    @read_only
    async def owner_of(self, ctx: RequestContext, customer_id: UUID) -> UUID | None:
        """The owner of a visible customer (for related tasks and activities, R-3), or
        ``NotFound``. A hidden record's owner is never disclosed."""
        ...

    @read_only
    async def check_duplicates(
        self,
        ctx: RequestContext,
        name: str | None,
        website: str | None,
        exclude_id: UUID | None = None,
    ) -> Warnings: ...

    async def create(
        self, ctx: RequestContext, data: CustomerCreate, *, owner_id: UUID | None = None
    ) -> tuple[CustomerView, Warnings]:
        """``owner_id`` (keyword) is set by lead conversion (LEAD-13), never from a request."""
        ...

    async def update(
        self,
        ctx: RequestContext,
        customer_id: UUID,
        data: CustomerUpdate,
        expected_updated_at: datetime,
    ) -> tuple[CustomerView, Warnings]: ...

    async def assign(
        self, ctx: RequestContext, customer_id: UUID, data: CustomerAssign
    ) -> CustomerView:
        """Publishes ``CustomerOwnerChanged`` (CUST-07)."""
        ...

    async def archive(self, ctx: RequestContext, customer_id: UUID) -> CustomerView: ...

    async def restore(self, ctx: RequestContext, customer_id: UUID) -> CustomerView: ...

    async def reassign_owned(
        self, ctx: RequestContext, from_user_id: UUID, to_user_id: UUID
    ) -> int:
        """ORG-04: Org Admin; the number of records moved. Called by the event handler."""
        ...


class ContactService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, contact_id: UUID) -> ContactView: ...

    @read_only
    async def get_ref(self, ctx: RequestContext, contact_id: UUID) -> RecordRef: ...

    @read_only
    async def history(self, ctx: RequestContext, contact_id: UUID) -> History: ...

    @read_only
    async def list(
        self, ctx: RequestContext, filters: ContactFilter, page: PageRequest, sort: SortSpec
    ) -> Page[ContactSummary]: ...

    @read_only
    async def link(self, ctx: RequestContext, contact_id: UUID) -> RecordLink: ...

    async def require_linkable(
        self, ctx: RequestContext, contact_id: UUID, field: str
    ) -> RecordLink:
        """As for customers; the contact is locked ``FOR SHARE`` until commit."""
        ...

    async def belongs_to_customer(
        self, ctx: RequestContext, contact_id: UUID, customer_id: UUID
    ) -> bool:
        """FRD 3.8: a yes or no, also for a linked contact the caller cannot see. A yes locks
        the contact ``FOR SHARE``, so it stays true until commit."""
        ...

    @read_only
    async def owner_of(self, ctx: RequestContext, contact_id: UUID) -> UUID | None: ...

    @read_only
    async def duplicate_matches(
        self, ctx: RequestContext, point: ContactPoint, exclude_contact_id: UUID | None = None
    ) -> Matches:
        """Matches among contacts; hidden ones have ``visible=False`` (D9)."""
        ...

    @read_only
    async def check_duplicates(
        self, ctx: RequestContext, email: str | None, phone: str | None, exclude_id: UUID | None
    ) -> Warnings:
        """Contacts and leads (CUST-04 → LEAD-07)."""
        ...

    async def create(
        self, ctx: RequestContext, data: ContactCreate, *, owner_id: UUID | None = None
    ) -> tuple[ContactView, Warnings]: ...

    async def update(
        self,
        ctx: RequestContext,
        contact_id: UUID,
        data: ContactUpdate,
        expected_updated_at: datetime,
    ) -> tuple[ContactView, Warnings]: ...

    async def assign(
        self, ctx: RequestContext, contact_id: UUID, data: ContactAssign
    ) -> ContactView: ...

    async def archive(self, ctx: RequestContext, contact_id: UUID) -> ContactView: ...

    async def restore(self, ctx: RequestContext, contact_id: UUID) -> ContactView: ...

    async def reassign_owned(
        self, ctx: RequestContext, from_user_id: UUID, to_user_id: UUID
    ) -> int:
        """ORG-04: Org Admin; the number of records moved. Called by the event handler."""
        ...

    async def reassign_for_customer(
        self,
        ctx: RequestContext,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
    ) -> int:
        """CUST-07: moves the customer's contacts that had the previous owner."""
        ...
