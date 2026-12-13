"""Customer and contact DTOs (LLD 3.8.8, 3.8.9; FRD §3.6, §3.7)."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar, Final
from uuid import UUID

from g1crm.modules.customers.domain.records import CompanySize
from g1crm.shared.fields import (
    Input,
    Name,
    Notes,
    OptionalEmail,
    OptionalPhone,
    OptionalText60,
    OptionalText100,
    OptionalText300,
    OptionalWebsite,
    PatchInput,
    Text120,
    View,
)
from g1crm.shared.record_rules import ArchivedFilter
from g1crm.shared.records import RecordLink, UserRef

CUSTOMER_SORTS: Final = frozenset({"name", "created_at", "owner"})
CONTACT_SORTS: Final = frozenset({"name", "created_at", "owner"})


# ---------------------------------------------------------------- customers (companies)


class CustomerCreate(Input):
    name: Text120
    industry: OptionalText60 = None
    website: OptionalWebsite = None
    business_email: OptionalEmail = None
    phone: OptionalPhone = None
    address: OptionalText300 = None
    company_size: CompanySize | None = None
    owner_id: UUID | None = None  # Org Admin only (D3-24); defaults to the creator
    notes: Notes = None


class CustomerUpdate(PatchInput):
    required_fields: ClassVar[tuple[str, ...]] = ("name",)

    name: Text120 | None = None
    industry: OptionalText60 = None
    website: OptionalWebsite = None
    business_email: OptionalEmail = None
    phone: OptionalPhone = None
    address: OptionalText300 = None
    company_size: CompanySize | None = None
    notes: Notes = None


class CustomerAssign(Input):
    owner_id: UUID
    reassign_linked: bool = True  # CUST-07: selected by default
    expected_updated_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class CustomerFilter:
    owner_ids: frozenset[UUID] = field(default_factory=frozenset)
    industry: str | None = None
    company_sizes: frozenset[CompanySize] = field(default_factory=frozenset)
    q: str | None = None
    archived: ArchivedFilter = ArchivedFilter.EXCLUDE


class CustomerSummary(View):
    id: UUID
    name: str
    industry: str | None
    company_size: CompanySize | None
    website: str | None
    phone: str | None
    owner: UserRef
    contact_count: int
    created_at: datetime
    archived: bool


class CustomerView(View):
    id: UUID
    name: str
    industry: str | None
    website: str | None
    website_domain: str | None
    business_email: str | None
    phone: str | None
    phone_e164: str | None
    address: str | None
    company_size: CompanySize | None
    owner: UserRef
    notes: str | None
    contact_count: int
    allowed_actions: list[str]
    archived: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- contacts


class ContactCreate(Input):
    first_name: Name
    last_name: Name
    email: OptionalEmail = None
    phone: OptionalPhone = None
    designation: OptionalText100 = None
    customer_id: UUID | None = None
    owner_id: UUID | None = None  # Org Admin only (D3-24)
    notes: Notes = None


class ContactUpdate(PatchInput):
    required_fields: ClassVar[tuple[str, ...]] = ("first_name", "last_name")

    first_name: Name | None = None
    last_name: Name | None = None
    email: OptionalEmail = None
    phone: OptionalPhone = None
    designation: OptionalText100 = None
    customer_id: UUID | None = None
    notes: Notes = None


class ContactAssign(Input):
    owner_id: UUID
    expected_updated_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactFilter:
    owner_ids: frozenset[UUID] = field(default_factory=frozenset)
    customer_id: UUID | None = None
    individual_only: bool = False
    q: str | None = None
    archived: ArchivedFilter = ArchivedFilter.EXCLUDE


class ContactSummary(View):
    id: UUID
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    designation: str | None
    customer: RecordLink | None
    owner: UserRef
    created_at: datetime
    archived: bool


class ContactView(View):
    id: UUID
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    phone_e164: str | None
    designation: str | None
    customer: RecordLink | None
    owner: UserRef
    notes: str | None
    allowed_actions: list[str]
    archived: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DuplicateCheck(Input):
    """``POST /contacts/duplicate-check`` and the leads equivalent (LEAD-07)."""

    email: OptionalEmail = None
    phone: OptionalPhone = None
    exclude_id: UUID | None = None


class CustomerDuplicateCheck(Input):
    name: Text120 | None = None
    website: OptionalWebsite = None
    exclude_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ContactPoint:
    """What a duplicate check compares (LEAD-07): email ignoring case, normalized phone."""

    email: str | None
    phone_e164: str | None
