"""Lead DTOs (LLD 3.8.7; FRD §3.5, §6.3): frozen, strict inputs and the views services return."""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import ClassVar, Final
from uuid import UUID

from pydantic import Field, model_validator

from g1crm.modules.customers.service import CompanySize, ContactCreate, CustomerCreate
from g1crm.modules.leads.domain.status import DecisionMaker, LeadSource, LeadStatus, LeadTimeline
from g1crm.shared.envelopes import Warning
from g1crm.shared.fields import (
    Input,
    Money,
    Name,
    Notes,
    OptionalEmail,
    OptionalPhone,
    OptionalText60,
    OptionalText100,
    OptionalText120,
    OptionalText500,
    PatchInput,
    Text120,
    View,
)
from g1crm.shared.record_rules import ArchivedFilter
from g1crm.shared.records import RecordLink, UserRef

LEAD_SORTS: Final = frozenset({"name", "created_at", "status", "owner"})


class LeadCreate(Input):
    first_name: Name
    last_name: Name
    email: OptionalEmail = None
    phone: OptionalPhone = None
    customer_id: UUID | None = None
    company_name: OptionalText120 = None
    job_title: OptionalText100 = None
    source: LeadSource
    industry: OptionalText60 = None
    company_size: CompanySize | None = None
    estimated_budget: Money | None = None
    requirements: Notes = None
    timeline: LeadTimeline = LeadTimeline.UNKNOWN
    decision_maker: DecisionMaker = DecisionMaker.UNKNOWN
    notes: Notes = None
    owner_id: UUID | None = None  # Org Admin only (LEAD-01, D3-24)


class LeadUpdate(PatchInput):
    """The create fields except owner; status and owner change through their actions."""

    required_fields: ClassVar[tuple[str, ...]] = (
        "first_name",
        "last_name",
        "source",
        "timeline",
        "decision_maker",
    )

    first_name: Name | None = None
    last_name: Name | None = None
    email: OptionalEmail = None
    phone: OptionalPhone = None
    customer_id: UUID | None = None
    company_name: OptionalText120 = None
    job_title: OptionalText100 = None
    source: LeadSource | None = None
    industry: OptionalText60 = None
    company_size: CompanySize | None = None
    estimated_budget: Money | None = None
    requirements: Notes = None
    timeline: LeadTimeline | None = None
    decision_maker: DecisionMaker | None = None
    notes: Notes = None


class StatusChange(Input):
    status: LeadStatus
    lost_reason: OptionalText500 = None
    expected_updated_at: datetime


class Assignment(Input):
    owner_id: UUID | None  # null unassigns: Org Admin only (D3-21)
    expected_updated_at: datetime


MAX_BULK_LEADS: Final = 100  # LEAD-15


class BulkLeadAction(StrEnum):
    ASSIGN = "assign"
    CHANGE_STATUS = "change_status"


class BulkLeadChange(Input):
    """LEAD-API-09. ``owner_id: null`` unassigns (Org Admin only, D3-21), so for ``assign`` it
    must be sent explicitly: leaving it out is never read as "unassign these leads"."""

    action: BulkLeadAction
    owner_id: UUID | None = None
    status: LeadStatus | None = None
    lost_reason: OptionalText500 = None

    @model_validator(mode="after")
    def _complete(self) -> "BulkLeadChange":
        if self.action is BulkLeadAction.ASSIGN:
            if "owner_id" not in self.model_fields_set:
                raise ValueError("owner_id is required to assign leads.")
            if self.status is not None or self.lost_reason is not None:
                raise ValueError("status and lost_reason do not apply to an assignment.")
        else:
            if self.status is None:
                raise ValueError("status is required to change the status.")
            if self.owner_id is not None:
                raise ValueError("owner_id does not apply to a status change.")
        return self


class BulkOutcome(StrEnum):
    UPDATED = "updated"
    FAILED = "failed"


class BulkLeadResult(View):
    lead_id: UUID
    outcome: BulkOutcome
    error_code: str | None = None


class BulkResult(View):
    """One result per requested lead, in request order."""

    results: list[BulkLeadResult]
    updated: int
    failed: int


class LinkedCustomerInput(View):
    industry: str | None
    company_size: CompanySize | None


class LeadScoringInput(View):
    """The FRD AI-03 lead fields (LLD 6.6.2). By construction there is no name, email, phone,
    owner, creator or database ID."""

    company_name: str | None
    job_title: str | None
    industry: str | None
    company_size: CompanySize | None
    source: LeadSource
    estimated_budget: Money | None
    requirements: str | None
    timeline: LeadTimeline
    decision_maker: DecisionMaker
    status: LeadStatus
    notes: str | None
    linked_customer: LinkedCustomerInput | None
    lead_age_days: int


class LeadFollowUpInput(View):
    """The FRD AI-22 lead fields (LLD 6.6.4): the first name, but no last name, email, phone
    or owner."""

    first_name: str
    job_title: str | None
    company_name: str | None
    industry: str | None
    requirements: str | None
    status: LeadStatus


class LeadDuplicateCheck(Input):
    email: OptionalEmail = None
    phone: OptionalPhone = None
    exclude_lead_id: UUID | None = None


class CustomerAction(StrEnum):
    USE_LEAD_CUSTOMER = "use_lead_customer"
    LINK = "link"
    CREATE = "create"
    NONE = "none"


class ContactAction(StrEnum):
    CREATE = "create"
    LINK = "link"


class ConversionCustomer(Input):
    action: CustomerAction
    customer_id: UUID | None = None
    new: CustomerCreate | None = None

    @model_validator(mode="after")
    def _complete(self) -> "ConversionCustomer":
        if self.action is CustomerAction.LINK and self.customer_id is None:
            raise ValueError("customer_id is required to link a customer.")
        if self.action is CustomerAction.CREATE and self.new is None:
            raise ValueError("new is required to create a customer.")
        return self


class ConversionContact(Input):
    action: ContactAction
    contact_id: UUID | None = None
    new: ContactCreate | None = None

    @model_validator(mode="after")
    def _complete(self) -> "ConversionContact":
        if self.action is ContactAction.LINK and self.contact_id is None:
            raise ValueError("contact_id is required to link a contact.")
        if self.action is ContactAction.CREATE and self.new is None:
            raise ValueError("new is required to create a contact.")
        return self


class ConversionOpportunity(Input):
    create: bool = False
    name: Text120 | None = None
    value: Money | None = None
    stage_id: UUID | None = None
    expected_close_date: date | None = None
    lost_reason: OptionalText500 = None

    @model_validator(mode="after")
    def _complete(self) -> "ConversionOpportunity":
        if self.create and (
            self.name is None
            or self.value is None
            or self.stage_id is None
            or self.expected_close_date is None
        ):
            raise ValueError("name, value, stage_id and expected_close_date are required.")
        return self


class ConversionRequest(Input):
    customer: ConversionCustomer
    contact: ConversionContact
    opportunity: ConversionOpportunity = ConversionOpportunity()
    expected_updated_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadFilter:
    statuses: frozenset[LeadStatus] = field(default_factory=frozenset)
    owner_ids: frozenset[UUID] = field(default_factory=frozenset)
    unassigned: bool = False
    sources: frozenset[LeadSource] = field(default_factory=frozenset)
    customer_id: UUID | None = None
    converted_contact_id: UUID | None = None
    created_from: date | None = None
    created_to: date | None = None
    q: str | None = None
    archived: ArchivedFilter = ArchivedFilter.EXCLUDE


class LeadAI(View):
    """The lead's own AI columns (LLD 3.8.7). The demo does not score: always not scored."""

    score: int | None = None
    category: str | None = None
    status: str = "not_scored"
    stale: bool = False
    scored_at: datetime | None = None


class LeadConversion(View):
    customer: RecordLink | None
    contact: RecordLink | None
    opportunity: RecordLink | None
    converted_at: datetime | None
    converted_by: UserRef | None


class LeadSummary(View):
    id: UUID
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    status: LeadStatus
    source: LeadSource
    owner: UserRef | None
    ai_score: int | None = None
    ai_category: str | None = None
    ai_score_status: str = "not_scored"
    created_at: datetime
    archived: bool


class LeadView(View):
    id: UUID
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    phone_e164: str | None
    customer: RecordLink | None
    company_name: str | None
    job_title: str | None
    source: LeadSource
    industry: str | None
    company_size: CompanySize | None
    estimated_budget: Money | None
    requirements: str | None
    timeline: LeadTimeline
    decision_maker: DecisionMaker
    notes: str | None
    status: LeadStatus
    lost_reason: str | None
    owner: UserRef | None
    ai: LeadAI
    conversion: LeadConversion
    allowed_actions: list[str]
    archived: bool
    archived_at: datetime | None
    created_at: datetime
    created_by: UserRef
    updated_at: datetime


class ConversionResult(View):
    lead: LeadView
    customer: RecordLink | None
    contact: RecordLink
    opportunity: RecordLink | None
    warnings: list[Warning] = Field(default_factory=list)


class LeadStatusCounts(View):
    total: int
    new: int
    contacted: int
    qualified: int
    unqualified: int
    lost: int
    converted: int


@dataclass(frozen=True, slots=True)
class SourceRow:
    source: LeadSource
    created: int
    converted: int


@dataclass(frozen=True, slots=True)
class LeadMetrics:
    """FRD §9.1 lead metrics for one scope and period (LLD 1.8.3 ``LeadService.metrics``)."""

    total: int  # created in the period
    qualified: int  # created in the period, now Qualified or Converted
    converted: int  # created in the period, now Converted
    status_counts: LeadStatusCounts  # created in the period, by current status
    by_source: tuple[SourceRow, ...]
    owned_by: dict[UUID | None, int]  # created in the period, by current owner
    converted_by: dict[UUID | None, int]
