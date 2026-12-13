"""Opportunity DTOs (LLD 3.8.10, 3.8.13; FRD §3.8)."""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar, Final
from uuid import UUID

from g1crm.modules.organization.service import StageView
from g1crm.shared.fields import Input, Money, OptionalText500, PatchInput, Text120, View
from g1crm.shared.record_rules import ArchivedFilter
from g1crm.shared.records import RecordLink, UserRef

OPPORTUNITY_SORTS: Final = frozenset(
    {"name", "created_at", "value", "expected_close_date", "stage", "owner"}
)


class DealStatus(StrEnum):
    """The stage type of an opportunity, used as a list filter ("open", "won", "lost")."""

    OPEN = "open"
    WON = "won"
    LOST = "lost"


class OpportunityCreate(Input):
    name: Text120
    customer_id: UUID | None = None
    primary_contact_id: UUID | None = None
    associated_lead_id: UUID | None = None
    value: Money
    stage_id: UUID
    expected_close_date: date
    owner_id: UUID | None = None  # Org Admin only (D3-24)
    lost_reason: OptionalText500 = None


class OpportunityUpdate(PatchInput):
    """Fields only: stage and owner change through their own actions (OPP-API-05)."""

    required_fields: ClassVar[tuple[str, ...]] = ("name", "value", "expected_close_date")

    name: Text120 | None = None
    customer_id: UUID | None = None
    primary_contact_id: UUID | None = None
    associated_lead_id: UUID | None = None
    value: Money | None = None
    expected_close_date: date | None = None


class StageMove(Input):
    stage_id: UUID
    lost_reason: OptionalText500 = None
    expected_updated_at: datetime


class OpportunityAssign(Input):
    owner_id: UUID
    expected_updated_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class OpportunityFilter:
    stage_ids: frozenset[UUID] = field(default_factory=frozenset)
    statuses: frozenset[DealStatus] = field(default_factory=frozenset)
    owner_ids: frozenset[UUID] = field(default_factory=frozenset)
    customer_id: UUID | None = None
    contact_id: UUID | None = None  # opportunities where it is the primary contact (CUST-03)
    lead_id: UUID | None = None  # the associated lead
    individual_only: bool = False
    close_from: date | None = None
    close_to: date | None = None
    value_min: Decimal | None = None
    value_max: Decimal | None = None
    q: str | None = None
    archived: ArchivedFilter = ArchivedFilter.EXCLUDE


class OpportunitySummary(View):
    id: UUID
    name: str
    customer: RecordLink | None
    primary_contact: RecordLink | None
    value: Money
    stage: StageView
    expected_close_date: date
    is_close_date_overdue: bool
    owner: UserRef
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    archived: bool


class OpportunityView(OpportunitySummary):
    associated_lead: RecordLink | None
    lost_reason: str | None
    owner_at_close: UserRef | None
    allowed_actions: list[str]
    archived_at: datetime | None


class PipelineColumn(View):
    stage: StageView
    count: int
    total_value: Money


class PipelineSummary(View):
    columns: list[PipelineColumn]


@dataclass(frozen=True, slots=True)
class CountValue:
    count: int
    value: Decimal


@dataclass(frozen=True, slots=True)
class OwnerSales:
    """Won and lost deals credited to ``owner_at_close`` (FRD D2, DASH-10)."""

    won: CountValue
    lost: CountValue


@dataclass(frozen=True, slots=True)
class SalesMetrics:
    """FRD §9.1 opportunity metrics for one scope and period (LLD 1.8.3 ``metrics``)."""

    active: CountValue
    pipeline_by_stage: tuple[tuple[StageView, CountValue], ...]
    won: CountValue
    lost: CountValue
    upcoming_closes: CountValue
    next_closes: tuple[OpportunitySummary, ...]
    by_owner_at_close: dict[UUID, OwnerSales]
