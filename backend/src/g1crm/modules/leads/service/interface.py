"""Public lead service (LLD 1.8.3, 3.8.7). The first parameter is always ``ctx``.

The leads module also implements two ports declared by lower modules (R-15), wired by the
composition root: ``LeadDuplicatePort`` of customers (contact duplicate checks, LEAD-07) and
``LeadReferencePort`` of sales (``associated_lead_id`` checks).

Additions to the LLD Protocol for the demo dashboard and reports: ``status_counts`` and
``metrics`` (the LLD lists ``metrics``; ``status_counts`` is a convenience over it).

Not here: ``set_scoring_state`` and ``record_ai_score`` (AI-C9). They are the only AI write
path of the LLD and need the security functions of revision 0012 (RB-05).
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.audit.service import AuditEntryView
from g1crm.modules.leads.domain.status import LeadStatus
from g1crm.modules.leads.service.dtos import (
    BulkLeadChange,
    BulkResult,
    ConversionRequest,
    ConversionResult,
    LeadCreate,
    LeadFilter,
    LeadFollowUpInput,
    LeadMetrics,
    LeadScoringInput,
    LeadStatusCounts,
    LeadSummary,
    LeadUpdate,
    LeadView,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import Warning
from g1crm.shared.pagination import Page, PageRequest, SortSpec
from g1crm.shared.readonly import read_only
from g1crm.shared.records import DateRange, RecordLink, RecordRef

type Warnings = list[Warning]
type History = list[AuditEntryView]
type LeadSummaries = list[LeadSummary]
type LeadRefs = list[RecordRef]


class LeadService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, lead_id: UUID) -> LeadView:
        """``NotFound`` if the lead does not exist or is not visible."""
        ...

    @read_only
    async def list(
        self, ctx: RequestContext, filters: LeadFilter, page: PageRequest, sort: SortSpec
    ) -> Page[LeadSummary]: ...

    @read_only
    async def search(self, ctx: RequestContext, text: str, limit: int = 20) -> LeadSummaries:
        """Visible leads that are not archived and match every word, newest first."""
        ...

    @read_only
    async def get_ref(self, ctx: RequestContext, lead_id: UUID) -> RecordRef: ...

    @read_only
    async def find_by_converted_contact(self, ctx: RequestContext, contact_id: UUID) -> LeadRefs:
        """The visible leads that were converted into this contact (CUST-03, LEAD-13)."""
        ...

    @read_only
    async def get_scoring_input(self, ctx: RequestContext, lead_id: UUID) -> LeadScoringInput:
        """FRD AI-03 fields only: no name, email or phone. Needs ``ai.score``."""
        ...

    @read_only
    async def get_followup_input(self, ctx: RequestContext, lead_id: UUID) -> LeadFollowUpInput:
        """FRD AI-22 fields only: first name, no email or phone. Needs ``ai.followup``."""
        ...

    @read_only
    async def status_counts(self, ctx: RequestContext) -> LeadStatusCounts: ...

    @read_only
    async def metrics(
        self, ctx: RequestContext, period: DateRange, owner_ids: frozenset[UUID] = frozenset()
    ) -> LeadMetrics: ...

    @read_only
    async def history(self, ctx: RequestContext, lead_id: UUID) -> History: ...

    @read_only
    async def check_duplicates(
        self,
        ctx: RequestContext,
        email: str | None,
        phone: str | None,
        exclude_lead_id: UUID | None = None,
    ) -> Warnings: ...

    @read_only
    async def link(self, ctx: RequestContext, lead_id: UUID) -> RecordLink: ...

    @read_only
    async def owner_of(self, ctx: RequestContext, lead_id: UUID) -> UUID | None: ...

    async def require_linkable_lead(
        self, ctx: RequestContext, lead_id: UUID, field: str
    ) -> RecordLink:
        """Visible and not archived, or 404/422 naming ``field``. The lead is locked
        ``FOR SHARE`` until commit, so it stays linkable (LLD 3.9.1)."""
        ...

    async def create(self, ctx: RequestContext, data: LeadCreate) -> tuple[LeadView, Warnings]: ...

    async def update(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        data: LeadUpdate,
        expected_updated_at: datetime,
    ) -> tuple[LeadView, Warnings]: ...

    async def assign(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        owner_id: UUID | None,
        expected_updated_at: datetime,
    ) -> LeadView: ...

    async def change_status(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        status: LeadStatus,
        lost_reason: str | None,
        expected_updated_at: datetime,
    ) -> LeadView: ...

    async def bulk_update(
        self, ctx: RequestContext, ids: Sequence[UUID], change: BulkLeadChange
    ) -> BulkResult:
        """LEAD-API-09 (LEAD-15): Org Admin and Manager, 1 to 100 different leads. A lead that
        fails its own checks is skipped and reported. Whether a batch may partly succeed is
        still an open Project Owner decision (D3-38); this is the behaviour the LLD specifies."""
        ...

    async def reassign_owned(
        self, ctx: RequestContext, from_user_id: UUID, to_user_id: UUID
    ) -> int:
        """ORG-04: Org Admin; the number of leads moved. Converted leads are read-only
        (LEAD-14) and, like archived ones, keep their owner."""
        ...

    async def convert(
        self, ctx: RequestContext, lead_id: UUID, data: ConversionRequest
    ) -> ConversionResult:
        """LEAD-10 to LEAD-14. All-or-nothing is the caller's unit of work (LEAD-12)."""
        ...

    async def archive(self, ctx: RequestContext, lead_id: UUID) -> LeadView: ...

    async def restore(self, ctx: RequestContext, lead_id: UUID) -> LeadView: ...
