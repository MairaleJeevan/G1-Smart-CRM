"""Customer and contact tools (LLD 6.8.2). UI "Companies" are LLD customers."""

from pydantic import BaseModel

from g1crm.modules.ai.tools.definitions.common import (
    STRICT_ARGS,
    HandleRef,
    Limit,
    OwnerRef,
    RecordOut,
    Text,
    UserOut,
    clip,
    limit_of,
    local_day,
    money,
    owner_filter,
    record_out,
    resolve_record,
    user_out,
)
from g1crm.modules.ai.tools.handles import HandleKind
from g1crm.modules.ai.tools.registry import ServiceCall, ToolInvocation, ToolResult, ToolSpec
from g1crm.modules.customers.service import (
    ContactFilter,
    ContactService,
    ContactSummary,
    CustomerFilter,
    CustomerService,
)
from g1crm.modules.sales.service import OpportunityFilter, OpportunityService
from g1crm.shared.pagination import PageRequest, SortSpec


class SearchCustomersArgs(BaseModel):
    model_config = STRICT_ARGS
    text: Text | None = None
    owner: OwnerRef | None = None
    industry: Text | None = None
    limit: Limit | None = None


class CustomerRow(BaseModel):
    ref: str
    name: str
    industry: str | None
    company_size: str | None
    owner: UserOut | None


class CustomerRows(ToolResult):
    total_matching: int
    rows: list[CustomerRow]


async def search_customers(inv: ToolInvocation[SearchCustomersArgs]) -> ToolResult:
    a = inv.args
    owner = owner_filter(a.owner, "owner", inv.ctx, inv.handles)
    page = await inv.services.customers.list(
        inv.ctx,
        CustomerFilter(owner_ids=owner.ids, industry=a.industry, q=a.text),
        PageRequest(page_size=limit_of(a.limit)),
        SortSpec("name"),
    )
    return CustomerRows(
        total_matching=page.total_items,
        rows=[
            CustomerRow(
                ref=inv.handles.issue(HandleKind.CUSTOMER, c.id, c.name, archived=c.archived),
                name=c.name,
                industry=c.industry,
                company_size=c.company_size,
                owner=user_out(c.owner, inv.handles),
            )
            for c in page.items
        ],
    )


class CustomerDetailsArgs(BaseModel):
    model_config = STRICT_ARGS
    customer: HandleRef


class ContactBrief(BaseModel):
    ref: str
    name: str
    designation: str | None


class OpportunityBrief(BaseModel):
    ref: str
    name: str
    stage: str
    value: str | None
    expected_close_date: str
    owner: UserOut | None


class CustomerDetails(ToolResult):
    ref: str
    name: str
    industry: str | None
    company_size: str | None
    owner: UserOut | None
    contacts: list[ContactBrief]
    opportunities: list[OpportunityBrief]


def _contact_name(contact: ContactSummary) -> str:
    return f"{contact.first_name} {contact.last_name}"


async def get_customer_details(inv: ToolInvocation[CustomerDetailsArgs]) -> ToolResult:
    _, customer_id = resolve_record(inv.args.customer, HandleKind.CUSTOMER, "customer", inv.handles)
    customer = await inv.services.customers.get(inv.ctx, customer_id)
    contacts = await inv.services.contacts.list(
        inv.ctx, ContactFilter(customer_id=customer_id), PageRequest(page_size=20), SortSpec("name")
    )
    deals = await inv.services.opportunities.list(
        inv.ctx,
        OpportunityFilter(customer_id=customer_id),
        PageRequest(page_size=20),
        SortSpec("expected_close_date"),
    )
    return CustomerDetails(
        ref=inv.handles.issue(
            HandleKind.CUSTOMER, customer.id, customer.name, archived=customer.archived
        ),
        name=customer.name,
        industry=customer.industry,
        company_size=customer.company_size,
        owner=user_out(customer.owner, inv.handles),
        contacts=[
            ContactBrief(
                ref=inv.handles.issue(HandleKind.CONTACT, c.id, _contact_name(c)),
                name=_contact_name(c),
                designation=c.designation,
            )
            for c in contacts.items
        ],
        opportunities=[
            OpportunityBrief(
                ref=inv.handles.issue(HandleKind.OPPORTUNITY, o.id, o.name),
                name=o.name,
                stage=o.stage.name,
                value=money(o.value),
                expected_close_date=o.expected_close_date.isoformat(),
                owner=user_out(o.owner, inv.handles),
            )
            for o in deals.items
        ],
    )


class SearchContactsArgs(BaseModel):
    model_config = STRICT_ARGS
    text: Text | None = None
    owner: OwnerRef | None = None
    customer: HandleRef | None = None
    limit: Limit | None = None


class ContactRow(BaseModel):
    ref: str
    name: str
    designation: str | None
    customer: RecordOut | None
    owner: UserOut | None


class ContactRows(ToolResult):
    total_matching: int
    rows: list[ContactRow]


async def search_contacts(inv: ToolInvocation[SearchContactsArgs]) -> ToolResult:
    a = inv.args
    owner = owner_filter(a.owner, "owner", inv.ctx, inv.handles)
    customer_id = (
        resolve_record(a.customer, HandleKind.CUSTOMER, "customer", inv.handles)[1]
        if a.customer
        else None
    )
    page = await inv.services.contacts.list(
        inv.ctx,
        ContactFilter(owner_ids=owner.ids, customer_id=customer_id, q=a.text),
        PageRequest(page_size=limit_of(a.limit)),
        SortSpec("name"),
    )
    return ContactRows(
        total_matching=page.total_items,
        rows=[
            ContactRow(
                ref=inv.handles.issue(
                    HandleKind.CONTACT, c.id, _contact_name(c), archived=c.archived
                ),
                name=_contact_name(c),
                designation=c.designation,
                customer=record_out(c.customer, inv.handles),
                owner=user_out(c.owner, inv.handles),
            )
            for c in page.items
        ],
    )


class ContactDetailsArgs(BaseModel):
    model_config = STRICT_ARGS
    contact: HandleRef


class ContactDetails(ToolResult):
    ref: str
    name: str
    designation: str | None
    customer: RecordOut | None
    owner: UserOut | None
    notes: str | None
    created_at: str


async def get_contact_details(inv: ToolInvocation[ContactDetailsArgs]) -> ToolResult:
    _, contact_id = resolve_record(inv.args.contact, HandleKind.CONTACT, "contact", inv.handles)
    c = await inv.services.contacts.get(inv.ctx, contact_id)
    name = f"{c.first_name} {c.last_name}"
    return ContactDetails(
        ref=inv.handles.issue(HandleKind.CONTACT, c.id, name, archived=c.archived),
        name=name,
        designation=c.designation,
        customer=record_out(c.customer, inv.handles),
        owner=user_out(c.owner, inv.handles),
        notes=clip(c.notes, 1000),
        created_at=local_day(c.created_at, inv.ctx),
    )


TOOLS = (
    ToolSpec(
        name="search_customers",
        description=(
            "Search the customers (companies) the user can see. Filters: text, owner ('me', "
            "'unassigned' or a user ref), industry, limit (1-50, default 20)."
        ),
        arguments=SearchCustomersArgs,
        calls=(ServiceCall(CustomerService, "list"),),
        run=search_customers,
    ),
    ToolSpec(
        name="get_customer_details",
        description=(
            "Details of one customer by its ref (for example C1), with up to 20 contacts and "
            "20 opportunities."
        ),
        arguments=CustomerDetailsArgs,
        calls=(
            ServiceCall(CustomerService, "get"),
            ServiceCall(ContactService, "list"),
            ServiceCall(OpportunityService, "list"),
        ),
        run=get_customer_details,
    ),
    ToolSpec(
        name="search_contacts",
        description=(
            "Search the contacts the user can see. Filters: text, owner ('me' or a user ref), "
            "customer (a customer ref), limit (1-50, default 20). No email or phone is returned."
        ),
        arguments=SearchContactsArgs,
        calls=(ServiceCall(ContactService, "list"),),
        run=search_contacts,
    ),
    ToolSpec(
        name="get_contact_details",
        description="Details of one contact by its ref (for example K1), including notes.",
        arguments=ContactDetailsArgs,
        calls=(ServiceCall(ContactService, "get"),),
        run=get_contact_details,
    ),
)
