"""Opportunity routes (LLD 3.8.10 OPP-API-01 to 10). UI "Deals" are opportunities."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from g1crm.modules.audit.service import AuditEntryView
from g1crm.modules.sales.service import (
    OPPORTUNITY_SORTS,
    DealStatus,
    OpportunityAssign,
    OpportunityCreate,
    OpportunityFilter,
    OpportunityService,
    OpportunitySummary,
    OpportunityUpdate,
    OpportunityView,
    PipelineSummary,
    StageMove,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope, PagedEnvelope, paged
from g1crm.shared.http import page_request, search_text, sort_param
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.record_rules import ArchivedFilter

Sort = Annotated[SortSpec, Depends(sort_param(OPPORTUNITY_SORTS, "expected_close_date"))]
Paging = Annotated[PageRequest, Depends(page_request)]
Search = Annotated[str | None, Depends(search_text)]
View = DataEnvelope[OpportunityView]


def build_router(context: Callable[..., Any], opportunities: Callable[..., Any]) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Service = Annotated[OpportunityService, Depends(opportunities)]  # noqa: N806
    router = APIRouter()

    @router.get("/opportunities", response_model=PagedEnvelope[OpportunitySummary])
    async def list_opportunities(
        ctx: Ctx,
        service: Service,
        page: Paging,
        sort: Sort,
        q: Search,
        stage_id: Annotated[list[UUID], Query(max_length=50)] = [],  # noqa: B006
        stage_type: Annotated[list[DealStatus], Query(max_length=3)] = [],  # noqa: B006
        owner_id: Annotated[list[UUID], Query(max_length=50)] = [],  # noqa: B006
        customer_id: UUID | None = None,
        contact_id: UUID | None = None,
        lead_id: UUID | None = None,
        individual_only: bool = False,
        close_from: date | None = None,
        close_to: date | None = None,
        value_min: Annotated[Decimal | None, Query(ge=0)] = None,
        value_max: Annotated[Decimal | None, Query(ge=0)] = None,
        archived: ArchivedFilter = ArchivedFilter.EXCLUDE,
    ) -> PagedEnvelope[OpportunitySummary]:
        filters = OpportunityFilter(
            stage_ids=frozenset(stage_id),
            statuses=frozenset(stage_type),
            owner_ids=frozenset(owner_id),
            customer_id=customer_id,
            contact_id=contact_id,
            lead_id=lead_id,
            individual_only=individual_only,
            close_from=close_from,
            close_to=close_to,
            value_min=value_min,
            value_max=value_max,
            q=q,
            archived=archived,
        )
        return paged(await service.list(ctx, filters, page, sort))

    @router.get("/opportunities/pipeline", response_model=DataEnvelope[PipelineSummary])
    async def pipeline(
        ctx: Ctx,
        service: Service,
        owner_id: Annotated[list[UUID], Query(max_length=50)] = [],  # noqa: B006
        customer_id: UUID | None = None,
    ) -> DataEnvelope[PipelineSummary]:
        summary = await service.pipeline_summary(ctx, frozenset(owner_id), customer_id)
        return DataEnvelope[PipelineSummary](data=summary)

    @router.post("/opportunities", status_code=status.HTTP_201_CREATED, response_model=View)
    async def create(ctx: Ctx, service: Service, body: OpportunityCreate) -> View:
        return View(data=await service.create(ctx, body))

    @router.get("/opportunities/{opportunity_id}", response_model=View)
    async def get(ctx: Ctx, service: Service, opportunity_id: UUID) -> View:
        return View(data=await service.get(ctx, opportunity_id))

    @router.patch("/opportunities/{opportunity_id}", response_model=View)
    async def update(
        ctx: Ctx, service: Service, opportunity_id: UUID, body: OpportunityUpdate
    ) -> View:
        return View(data=await service.update(ctx, opportunity_id, body, body.expected_updated_at))

    @router.post("/opportunities/{opportunity_id}/stage", response_model=View)
    async def move_stage(ctx: Ctx, service: Service, opportunity_id: UUID, body: StageMove) -> View:
        return View(data=await service.move_stage(ctx, opportunity_id, body))

    @router.post("/opportunities/{opportunity_id}/assign", response_model=View)
    async def assign(
        ctx: Ctx, service: Service, opportunity_id: UUID, body: OpportunityAssign
    ) -> View:
        return View(data=await service.assign(ctx, opportunity_id, body))

    @router.post("/opportunities/{opportunity_id}/archive", response_model=View)
    async def archive(ctx: Ctx, service: Service, opportunity_id: UUID) -> View:
        return View(data=await service.archive(ctx, opportunity_id))

    @router.post("/opportunities/{opportunity_id}/restore", response_model=View)
    async def restore(ctx: Ctx, service: Service, opportunity_id: UUID) -> View:
        return View(data=await service.restore(ctx, opportunity_id))

    @router.get(
        "/opportunities/{opportunity_id}/history",
        response_model=DataEnvelope[list[AuditEntryView]],
    )
    async def history(
        ctx: Ctx, service: Service, opportunity_id: UUID
    ) -> DataEnvelope[list[AuditEntryView]]:
        entries = list(await service.history(ctx, opportunity_id))
        return DataEnvelope[list[AuditEntryView]](data=entries)

    return router
