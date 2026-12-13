"""Lead routes (LLD 3.8.7 LEAD-API-01 to 08, 10, 11, 13; 3.3.2 envelopes).

Routers are thin (LLD 3.1 A5): validate the HTTP schema, take the context, call one service
method, wrap the result. ``build_router`` receives the context and service dependencies from
the composition root, because modules never import ``g1crm.api`` (contract C9).
"""

from collections.abc import Callable
from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from g1crm.modules.audit.service import AuditEntryView
from g1crm.modules.leads.domain.status import LeadSource, LeadStatus
from g1crm.modules.leads.service.dtos import (
    LEAD_SORTS,
    Assignment,
    ConversionRequest,
    ConversionResult,
    LeadCreate,
    LeadDuplicateCheck,
    LeadFilter,
    LeadSummary,
    LeadUpdate,
    LeadView,
    StatusChange,
)
from g1crm.modules.leads.service.interface import LeadService
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope, PagedEnvelope, Warning, paged
from g1crm.shared.http import page_request, search_text, sort_param
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.record_rules import ArchivedFilter

Sort = Annotated[SortSpec, Depends(sort_param(LEAD_SORTS, "-created_at"))]
Paging = Annotated[PageRequest, Depends(page_request)]
Search = Annotated[str | None, Depends(search_text)]
View = DataEnvelope[LeadView]


def build_router(context: Callable[..., Any], leads: Callable[..., Any]) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Service = Annotated[LeadService, Depends(leads)]  # noqa: N806 - type alias
    router = APIRouter()

    @router.get("/leads", response_model=PagedEnvelope[LeadSummary])
    async def list_leads(
        ctx: Ctx,
        service: Service,
        page: Paging,
        sort: Sort,
        q: Search,
        status_filter: Annotated[list[LeadStatus], Query(alias="status", max_length=50)] = [],  # noqa: B006
        owner_id: Annotated[list[UUID], Query(max_length=50)] = [],  # noqa: B006
        unassigned: bool = False,
        source: Annotated[list[LeadSource], Query(max_length=10)] = [],  # noqa: B006
        customer_id: UUID | None = None,
        converted_contact_id: UUID | None = None,
        created_from: date | None = None,
        created_to: date | None = None,
        archived: ArchivedFilter = ArchivedFilter.EXCLUDE,
    ) -> PagedEnvelope[LeadSummary]:
        filters = LeadFilter(
            statuses=frozenset(status_filter),
            owner_ids=frozenset(owner_id),
            unassigned=unassigned,
            sources=frozenset(source),
            customer_id=customer_id,
            converted_contact_id=converted_contact_id,
            created_from=created_from,
            created_to=created_to,
            q=q,
            archived=archived,
        )
        return paged(await service.list(ctx, filters, page, sort))

    @router.post("/leads/duplicate-check", response_model=DataEnvelope[list[Warning]])
    async def duplicate_check(
        ctx: Ctx, service: Service, body: LeadDuplicateCheck
    ) -> DataEnvelope[list[Warning]]:
        warnings = await service.check_duplicates(ctx, body.email, body.phone, body.exclude_lead_id)
        return DataEnvelope[list[Warning]](data=warnings)

    @router.post("/leads", status_code=status.HTTP_201_CREATED, response_model=View)
    async def create_lead(ctx: Ctx, service: Service, body: LeadCreate) -> View:
        view, warnings = await service.create(ctx, body)
        return View(data=view, warnings=warnings)

    @router.get("/leads/{lead_id}", response_model=View)
    async def get_lead(ctx: Ctx, service: Service, lead_id: UUID) -> View:
        return View(data=await service.get(ctx, lead_id))

    @router.patch("/leads/{lead_id}", response_model=View)
    async def update_lead(ctx: Ctx, service: Service, lead_id: UUID, body: LeadUpdate) -> View:
        view, warnings = await service.update(ctx, lead_id, body, body.expected_updated_at)
        return View(data=view, warnings=warnings)

    @router.post("/leads/{lead_id}/status", response_model=View)
    async def change_status(ctx: Ctx, service: Service, lead_id: UUID, body: StatusChange) -> View:
        view = await service.change_status(
            ctx, lead_id, body.status, body.lost_reason, body.expected_updated_at
        )
        return View(data=view)

    @router.post("/leads/{lead_id}/assign", response_model=View)
    async def assign(ctx: Ctx, service: Service, lead_id: UUID, body: Assignment) -> View:
        view = await service.assign(ctx, lead_id, body.owner_id, body.expected_updated_at)
        return View(data=view)

    @router.post("/leads/{lead_id}/convert", response_model=DataEnvelope[ConversionResult])
    async def convert(
        ctx: Ctx, service: Service, lead_id: UUID, body: ConversionRequest
    ) -> DataEnvelope[ConversionResult]:
        result = await service.convert(ctx, lead_id, body)
        return DataEnvelope[ConversionResult](data=result, warnings=result.warnings)

    @router.post("/leads/{lead_id}/archive", response_model=View)
    async def archive(ctx: Ctx, service: Service, lead_id: UUID) -> View:
        return View(data=await service.archive(ctx, lead_id))

    @router.post("/leads/{lead_id}/restore", response_model=View)
    async def restore(ctx: Ctx, service: Service, lead_id: UUID) -> View:
        return View(data=await service.restore(ctx, lead_id))

    @router.get("/leads/{lead_id}/history", response_model=DataEnvelope[list[AuditEntryView]])
    async def history(
        ctx: Ctx, service: Service, lead_id: UUID
    ) -> DataEnvelope[list[AuditEntryView]]:
        return DataEnvelope[list[AuditEntryView]](data=await service.history(ctx, lead_id))

    return router
