"""Dashboard and report routes (LLD 3.8.13 DASH-API-01 to 03).

``/reports/leads`` and ``/reports/pipeline`` are demo additions to the LLD endpoint list
(lead source, lead conversion, pipeline and won/lost reports).
"""

from collections.abc import Callable
from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from g1crm.modules.reporting.service import (
    PERFORMANCE_SORTS,
    DashboardView,
    LeadReport,
    PerformanceReport,
    PipelineReport,
    RangeName,
    ReportingService,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope
from g1crm.shared.http import sort_param
from g1crm.shared.pagination import SortSpec

Sort = Annotated[SortSpec, Depends(sort_param(PERFORMANCE_SORTS, "-won_value"))]
From = Annotated[date | None, Query(alias="from")]
To = Annotated[date | None, Query(alias="to")]


def build_router(context: Callable[..., Any], reporting: Callable[..., Any]) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Service = Annotated[ReportingService, Depends(reporting)]  # noqa: N806
    router = APIRouter()

    @router.get("/dashboard", response_model=DataEnvelope[DashboardView])
    async def dashboard(
        ctx: Ctx,
        service: Service,
        range_name: Annotated[RangeName, Query(alias="range")] = RangeName.THIS_MONTH,
        start: From = None,
        end: To = None,
        user_id: UUID | None = None,
    ) -> DataEnvelope[DashboardView]:
        view = await service.dashboard(ctx, range_name, start, end, user_id)
        return DataEnvelope[DashboardView](data=view)

    @router.get("/reports/sales-performance", response_model=DataEnvelope[PerformanceReport])
    async def sales_performance(
        ctx: Ctx,
        service: Service,
        sort: Sort,
        range_name: Annotated[RangeName, Query(alias="range")] = RangeName.THIS_MONTH,
        start: From = None,
        end: To = None,
    ) -> DataEnvelope[PerformanceReport]:
        report = await service.sales_performance(ctx, range_name, start, end, sort)
        return DataEnvelope[PerformanceReport](data=report)

    @router.get("/reports/sales-performance/export")
    async def sales_performance_export(
        ctx: Ctx,
        service: Service,
        sort: Sort,
        range_name: Annotated[RangeName, Query(alias="range")] = RangeName.THIS_MONTH,
        start: From = None,
        end: To = None,
    ) -> Response:
        body = await service.sales_performance_csv(ctx, range_name, start, end, sort)
        return Response(
            content=body,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="sales-performance.csv"'},
        )

    @router.get("/reports/leads", response_model=DataEnvelope[LeadReport])
    async def lead_report(
        ctx: Ctx,
        service: Service,
        range_name: Annotated[RangeName, Query(alias="range")] = RangeName.THIS_MONTH,
        start: From = None,
        end: To = None,
        user_id: UUID | None = None,
    ) -> DataEnvelope[LeadReport]:
        report = await service.lead_report(ctx, range_name, start, end, user_id)
        return DataEnvelope[LeadReport](data=report)

    @router.get("/reports/pipeline", response_model=DataEnvelope[PipelineReport])
    async def pipeline_report(
        ctx: Ctx,
        service: Service,
        range_name: Annotated[RangeName, Query(alias="range")] = RangeName.THIS_MONTH,
        start: From = None,
        end: To = None,
        user_id: UUID | None = None,
    ) -> DataEnvelope[PipelineReport]:
        report = await service.pipeline_report(ctx, range_name, start, end, user_id)
        return DataEnvelope[PipelineReport](data=report)

    return router
