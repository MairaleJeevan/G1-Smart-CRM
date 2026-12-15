"""Public opportunity service (LLD 1.8.3, 3.8.10). The first parameter is always ``ctx``.

``LeadReferencePort`` (LLD 3.15.2, R-15): sales sits below leads (LLD 1.13), so the
visibility of an ``associated_lead_id`` is checked through this port, which the leads
module implements and the composition root connects.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.audit.service import AuditEntryView
from g1crm.modules.sales.service.dtos import (
    OpportunityAssign,
    OpportunityCreate,
    OpportunityFilter,
    OpportunitySummary,
    OpportunityUpdate,
    OpportunityView,
    PipelineSummary,
    SalesMetrics,
    StageMove,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.pagination import Page, PageRequest, SortSpec
from g1crm.shared.readonly import read_only
from g1crm.shared.records import DateRange, RecordLink, RecordRef


class LeadReferencePort(Protocol):
    @read_only
    async def lead_link(self, ctx: RequestContext, lead_id: UUID) -> RecordLink: ...

    async def require_linkable_lead(
        self, ctx: RequestContext, lead_id: UUID, field: str
    ) -> RecordLink:
        """Visible to the caller, or ``NotFound`` naming ``field`` (VIS-10). Locks the lead."""
        ...


class OpportunityService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, opportunity_id: UUID) -> OpportunityView: ...

    @read_only
    async def get_ref(self, ctx: RequestContext, opportunity_id: UUID) -> RecordRef: ...

    @read_only
    async def list(
        self,
        ctx: RequestContext,
        filters: OpportunityFilter,
        page: PageRequest,
        sort: SortSpec,
    ) -> Page[OpportunitySummary]: ...

    @read_only
    async def pipeline_summary(
        self,
        ctx: RequestContext,
        owner_ids: frozenset[UUID] = frozenset(),
        customer_id: UUID | None = None,
    ) -> PipelineSummary:
        """OPP-11 Kanban columns: count and total value per Open stage."""
        ...

    @read_only
    async def metrics(
        self, ctx: RequestContext, period: DateRange, owner_ids: frozenset[UUID] = frozenset()
    ) -> SalesMetrics: ...

    @read_only
    async def history(self, ctx: RequestContext, opportunity_id: UUID) -> Sequence[AuditEntryView]:
        """OPP-14: stage changes and field history, after a visibility check."""
        ...

    @read_only
    async def link(self, ctx: RequestContext, opportunity_id: UUID) -> RecordLink: ...

    async def require_linkable(
        self, ctx: RequestContext, opportunity_id: UUID, field: str
    ) -> RecordLink:
        """Visible and not archived, or 404/422 naming ``field``. Locked ``FOR SHARE``."""
        ...

    @read_only
    async def owner_of(self, ctx: RequestContext, opportunity_id: UUID) -> UUID | None: ...

    @read_only
    async def has_open_for_customer(self, ctx: RequestContext, customer_id: UUID) -> bool: ...

    @read_only
    async def contact_used_with_other_customer(
        self, ctx: RequestContext, contact_id: UUID, customer_id: UUID | None
    ) -> bool: ...

    async def create(
        self, ctx: RequestContext, data: OpportunityCreate, *, owner_id: UUID | None = None
    ) -> OpportunityView:
        """``owner_id`` (keyword) is set by lead conversion (LEAD-13), never from a request."""
        ...

    async def update(
        self,
        ctx: RequestContext,
        opportunity_id: UUID,
        data: OpportunityUpdate,
        expected_updated_at: datetime,
    ) -> OpportunityView: ...

    async def move_stage(
        self, ctx: RequestContext, opportunity_id: UUID, data: StageMove
    ) -> OpportunityView: ...

    async def assign(
        self, ctx: RequestContext, opportunity_id: UUID, data: OpportunityAssign
    ) -> OpportunityView: ...

    async def archive(self, ctx: RequestContext, opportunity_id: UUID) -> OpportunityView: ...

    async def restore(self, ctx: RequestContext, opportunity_id: UUID) -> OpportunityView: ...

    async def remove_stage(
        self, ctx: RequestContext, stage_id: UUID, move_to_stage_id: UUID | None = None
    ) -> None:
        """STG-API-05 (OPP-03): Org Admin. Moves every opportunity of the stage, archived ones
        included, to another Open stage (D3-19) and removes the stage."""
        ...

    async def reassign_owned(
        self, ctx: RequestContext, from_user_id: UUID, to_user_id: UUID
    ) -> int:
        """ORG-04: Org Admin; the number of open, not archived opportunities moved. Closed ones
        stay with the user they were won or lost by (FRD D2)."""
        ...

    async def reassign_open_for_customer(
        self,
        ctx: RequestContext,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
    ) -> int:
        """CUST-07 handler: Open-stage opportunities that had the previous owner move."""
        ...
