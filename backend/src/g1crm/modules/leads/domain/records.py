"""The stored lead (LLD 2.3.4; FRD §3.5). Pure: no I/O.

AI score columns are not part of the demo record: AI scoring is not implemented (the demo
has no AI write path), so a lead always reads "Not scored".
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from g1crm.modules.leads.domain.status import DecisionMaker, LeadSource, LeadStatus, LeadTimeline


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadRecord:
    organization_id: UUID
    id: UUID
    first_name: str
    last_name: str
    email: str | None
    phone_raw: str | None
    phone_e164: str | None
    customer_id: UUID | None
    company_name: str | None
    job_title: str | None
    source: LeadSource
    industry: str | None
    company_size: str | None
    estimated_budget: Decimal | None
    requirements: str | None
    timeline: LeadTimeline
    decision_maker: DecisionMaker
    notes: str | None
    status: LeadStatus
    lost_reason: str | None
    owner_id: UUID | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    converted_customer_id: UUID | None = None
    converted_contact_id: UUID | None = None
    converted_opportunity_id: UUID | None = None
    converted_at: datetime | None = None
    converted_by: UUID | None = None
    archived_at: datetime | None = None
    archived_by: UUID | None = None

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
