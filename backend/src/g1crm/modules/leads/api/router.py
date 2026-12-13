"""Lead HTTP routes (LLD 3.8 LEAD-API-01, -03, -04, -06, -07; 3.3.2 envelopes).

Routers are thin (LLD 3.1 A5): validate the HTTP schema, take the context, call one service
method, wrap the result. ``build_router`` receives the context and service dependencies from
the composition root, because modules never import ``g1crm.api`` (contract C9).
"""

from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from g1crm.modules.leads.api.schemas import DataEnvelope, PagedEnvelope, PageMeta
from g1crm.modules.leads.domain.status import LeadStatus
from g1crm.modules.leads.service.dtos import (
    Assignment,
    LeadCreate,
    LeadFilter,
    LeadStatusCounts,
    LeadSummary,
    LeadView,
    StatusChange,
)
from g1crm.modules.leads.service.interface import LeadService
from g1crm.shared.context import RequestContext
from g1crm.shared.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageRequest


def build_router(
    context_dependency: Callable[..., Any], service_dependency: Callable[..., Any]
) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context_dependency)]  # noqa: N806 - type alias
    Service = Annotated[LeadService, Depends(service_dependency)]  # noqa: N806 - type alias
    router = APIRouter()

    @router.get("/leads", response_model=PagedEnvelope[LeadSummary])
    async def list_leads(
        ctx: Ctx,
        service: Service,
        status_filter: Annotated[list[LeadStatus], Query(alias="status", max_length=50)] = [],  # noqa: B006
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    ) -> PagedEnvelope[LeadSummary]:
        result = await service.list(
            ctx,
            LeadFilter(statuses=frozenset(status_filter)),
            PageRequest(page=page, page_size=page_size),
        )
        return PagedEnvelope[LeadSummary](
            data=list(result.items),
            meta=PageMeta(
                page=result.page,
                page_size=result.page_size,
                total_items=result.total_items,
                total_pages=result.total_pages,
            ),
        )

    @router.post(
        "/leads", status_code=status.HTTP_201_CREATED, response_model=DataEnvelope[LeadView]
    )
    async def create_lead(ctx: Ctx, service: Service, body: LeadCreate) -> DataEnvelope[LeadView]:
        return DataEnvelope[LeadView](data=await service.create(ctx, body))

    @router.get("/leads/{lead_id}", response_model=DataEnvelope[LeadView])
    async def get_lead(ctx: Ctx, service: Service, lead_id: UUID) -> DataEnvelope[LeadView]:
        return DataEnvelope[LeadView](data=await service.get(ctx, lead_id))

    @router.post("/leads/{lead_id}/status", response_model=DataEnvelope[LeadView])
    async def change_status(
        ctx: Ctx, service: Service, lead_id: UUID, body: StatusChange
    ) -> DataEnvelope[LeadView]:
        view = await service.change_status(ctx, lead_id, body.status, body.lost_reason)
        return DataEnvelope[LeadView](data=view)

    @router.post("/leads/{lead_id}/assign", response_model=DataEnvelope[LeadView])
    async def assign(
        ctx: Ctx, service: Service, lead_id: UUID, body: Assignment
    ) -> DataEnvelope[LeadView]:
        return DataEnvelope[LeadView](data=await service.assign(ctx, lead_id, body.owner_id))

    @router.get("/dashboard", response_model=DataEnvelope[LeadStatusCounts])
    async def dashboard(ctx: Ctx, service: Service) -> DataEnvelope[LeadStatusCounts]:
        return DataEnvelope[LeadStatusCounts](data=await service.status_counts(ctx))

    return router
