"""Public reporting service (LLD 1.8.3, 3.8.13). The first parameter is always ``ctx``.

Reporting reads only through the public services of leads, sales, work and organization
(R-6 reporting boundary): it has no repository and no table of its own.
"""

from datetime import date
from typing import Protocol
from uuid import UUID

from g1crm.modules.reporting.service.dtos import (
    DashboardView,
    LeadReport,
    OwnershipSummary,
    PerformanceReport,
    PipelineReport,
    RangeName,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.pagination import SortSpec
from g1crm.shared.readonly import read_only


class ReportingService(Protocol):
    @read_only
    async def ownership_summary(self, ctx: RequestContext, user_id: UUID) -> OwnershipSummary:
        """USR-API-10: Org Admin only; ``NotFound`` for a user who does not exist."""
        ...

    @read_only
    async def dashboard(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None = None,
        end: date | None = None,
        user_id: UUID | None = None,
    ) -> DashboardView: ...

    @read_only
    async def sales_performance(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None,
        end: date | None,
        sort: SortSpec,
    ) -> PerformanceReport: ...

    @read_only
    async def sales_performance_csv(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None,
        end: date | None,
        sort: SortSpec,
    ) -> str: ...

    @read_only
    async def lead_report(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None = None,
        end: date | None = None,
        user_id: UUID | None = None,
    ) -> LeadReport: ...

    @read_only
    async def pipeline_report(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None = None,
        end: date | None = None,
        user_id: UUID | None = None,
    ) -> PipelineReport: ...
