"""Customer and contact routes (LLD 3.8.8 CUST-API, 3.8.9 CON-API). UI "Companies" are
customers. Thin: parse, call one service method, wrap (LLD 3.1 A5)."""

from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from g1crm.modules.audit.service import AuditEntryView
from g1crm.modules.customers.service import (
    CONTACT_SORTS,
    CUSTOMER_SORTS,
    CompanySize,
    ContactAssign,
    ContactCreate,
    ContactFilter,
    ContactService,
    ContactSummary,
    ContactUpdate,
    ContactView,
    CustomerAssign,
    CustomerCreate,
    CustomerDuplicateCheck,
    CustomerFilter,
    CustomerService,
    CustomerSummary,
    CustomerUpdate,
    CustomerView,
    DuplicateCheck,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope, PagedEnvelope, Warning, paged
from g1crm.shared.http import page_request, search_text, sort_param
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.record_rules import ArchivedFilter

CustomerSort = Annotated[SortSpec, Depends(sort_param(CUSTOMER_SORTS, "name"))]
ContactSort = Annotated[SortSpec, Depends(sort_param(CONTACT_SORTS, "name"))]
Paging = Annotated[PageRequest, Depends(page_request)]
Search = Annotated[str | None, Depends(search_text)]


def build_router(
    context: Callable[..., Any],
    customers: Callable[..., Any],
    contacts: Callable[..., Any],
) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Customers = Annotated[CustomerService, Depends(customers)]  # noqa: N806
    Contacts = Annotated[ContactService, Depends(contacts)]  # noqa: N806
    router = APIRouter()

    # ------------------------------------------------------------ customers
    @router.get("/customers", response_model=PagedEnvelope[CustomerSummary])
    async def list_customers(
        ctx: Ctx,
        service: Customers,
        page: Paging,
        sort: CustomerSort,
        q: Search,
        owner_id: Annotated[list[UUID], Query(max_length=50)] = [],  # noqa: B006
        industry: Annotated[str | None, Query(max_length=60)] = None,
        company_size: Annotated[list[CompanySize], Query(max_length=5)] = [],  # noqa: B006
        archived: ArchivedFilter = ArchivedFilter.EXCLUDE,
    ) -> PagedEnvelope[CustomerSummary]:
        filters = CustomerFilter(
            owner_ids=frozenset(owner_id),
            industry=industry or None,
            company_sizes=frozenset(company_size),
            q=q,
            archived=archived,
        )
        return paged(await service.list(ctx, filters, page, sort))

    @router.post("/customers/duplicate-check", response_model=DataEnvelope[list[Warning]])
    async def customer_duplicates(
        ctx: Ctx, service: Customers, body: CustomerDuplicateCheck
    ) -> DataEnvelope[list[Warning]]:
        warnings = await service.check_duplicates(ctx, body.name, body.website, body.exclude_id)
        return DataEnvelope[list[Warning]](data=warnings)

    @router.post(
        "/customers",
        status_code=status.HTTP_201_CREATED,
        response_model=DataEnvelope[CustomerView],
    )
    async def create_customer(
        ctx: Ctx, service: Customers, body: CustomerCreate
    ) -> DataEnvelope[CustomerView]:
        view, warnings = await service.create(ctx, body)
        return DataEnvelope[CustomerView](data=view, warnings=warnings)

    @router.get("/customers/{customer_id}", response_model=DataEnvelope[CustomerView])
    async def get_customer(
        ctx: Ctx, service: Customers, customer_id: UUID
    ) -> DataEnvelope[CustomerView]:
        return DataEnvelope[CustomerView](data=await service.get(ctx, customer_id))

    @router.patch("/customers/{customer_id}", response_model=DataEnvelope[CustomerView])
    async def update_customer(
        ctx: Ctx, service: Customers, customer_id: UUID, body: CustomerUpdate
    ) -> DataEnvelope[CustomerView]:
        view, warnings = await service.update(ctx, customer_id, body, body.expected_updated_at)
        return DataEnvelope[CustomerView](data=view, warnings=warnings)

    @router.post("/customers/{customer_id}/assign", response_model=DataEnvelope[CustomerView])
    async def assign_customer(
        ctx: Ctx, service: Customers, customer_id: UUID, body: CustomerAssign
    ) -> DataEnvelope[CustomerView]:
        return DataEnvelope[CustomerView](data=await service.assign(ctx, customer_id, body))

    @router.post("/customers/{customer_id}/archive", response_model=DataEnvelope[CustomerView])
    async def archive_customer(
        ctx: Ctx, service: Customers, customer_id: UUID
    ) -> DataEnvelope[CustomerView]:
        return DataEnvelope[CustomerView](data=await service.archive(ctx, customer_id))

    @router.post("/customers/{customer_id}/restore", response_model=DataEnvelope[CustomerView])
    async def restore_customer(
        ctx: Ctx, service: Customers, customer_id: UUID
    ) -> DataEnvelope[CustomerView]:
        return DataEnvelope[CustomerView](data=await service.restore(ctx, customer_id))

    @router.get(
        "/customers/{customer_id}/history", response_model=DataEnvelope[list[AuditEntryView]]
    )
    async def customer_history(
        ctx: Ctx, service: Customers, customer_id: UUID
    ) -> DataEnvelope[list[AuditEntryView]]:
        return DataEnvelope[list[AuditEntryView]](data=await service.history(ctx, customer_id))

    # ------------------------------------------------------------ contacts
    @router.get("/contacts", response_model=PagedEnvelope[ContactSummary])
    async def list_contacts(
        ctx: Ctx,
        service: Contacts,
        page: Paging,
        sort: ContactSort,
        q: Search,
        owner_id: Annotated[list[UUID], Query(max_length=50)] = [],  # noqa: B006
        customer_id: UUID | None = None,
        individual_only: bool = False,
        archived: ArchivedFilter = ArchivedFilter.EXCLUDE,
    ) -> PagedEnvelope[ContactSummary]:
        filters = ContactFilter(
            owner_ids=frozenset(owner_id),
            customer_id=customer_id,
            individual_only=individual_only,
            q=q,
            archived=archived,
        )
        return paged(await service.list(ctx, filters, page, sort))

    @router.post("/contacts/duplicate-check", response_model=DataEnvelope[list[Warning]])
    async def contact_duplicates(
        ctx: Ctx, service: Contacts, body: DuplicateCheck
    ) -> DataEnvelope[list[Warning]]:
        warnings = await service.check_duplicates(ctx, body.email, body.phone, body.exclude_id)
        return DataEnvelope[list[Warning]](data=warnings)

    @router.post(
        "/contacts", status_code=status.HTTP_201_CREATED, response_model=DataEnvelope[ContactView]
    )
    async def create_contact(
        ctx: Ctx, service: Contacts, body: ContactCreate
    ) -> DataEnvelope[ContactView]:
        view, warnings = await service.create(ctx, body)
        return DataEnvelope[ContactView](data=view, warnings=warnings)

    @router.get("/contacts/{contact_id}", response_model=DataEnvelope[ContactView])
    async def get_contact(
        ctx: Ctx, service: Contacts, contact_id: UUID
    ) -> DataEnvelope[ContactView]:
        return DataEnvelope[ContactView](data=await service.get(ctx, contact_id))

    @router.patch("/contacts/{contact_id}", response_model=DataEnvelope[ContactView])
    async def update_contact(
        ctx: Ctx, service: Contacts, contact_id: UUID, body: ContactUpdate
    ) -> DataEnvelope[ContactView]:
        view, warnings = await service.update(ctx, contact_id, body, body.expected_updated_at)
        return DataEnvelope[ContactView](data=view, warnings=warnings)

    @router.post("/contacts/{contact_id}/assign", response_model=DataEnvelope[ContactView])
    async def assign_contact(
        ctx: Ctx, service: Contacts, contact_id: UUID, body: ContactAssign
    ) -> DataEnvelope[ContactView]:
        return DataEnvelope[ContactView](data=await service.assign(ctx, contact_id, body))

    @router.post("/contacts/{contact_id}/archive", response_model=DataEnvelope[ContactView])
    async def archive_contact(
        ctx: Ctx, service: Contacts, contact_id: UUID
    ) -> DataEnvelope[ContactView]:
        return DataEnvelope[ContactView](data=await service.archive(ctx, contact_id))

    @router.post("/contacts/{contact_id}/restore", response_model=DataEnvelope[ContactView])
    async def restore_contact(
        ctx: Ctx, service: Contacts, contact_id: UUID
    ) -> DataEnvelope[ContactView]:
        return DataEnvelope[ContactView](data=await service.restore(ctx, contact_id))

    @router.get("/contacts/{contact_id}/history", response_model=DataEnvelope[list[AuditEntryView]])
    async def contact_history(
        ctx: Ctx, service: Contacts, contact_id: UUID
    ) -> DataEnvelope[list[AuditEntryView]]:
        return DataEnvelope[list[AuditEntryView]](data=await service.history(ctx, contact_id))

    return router
