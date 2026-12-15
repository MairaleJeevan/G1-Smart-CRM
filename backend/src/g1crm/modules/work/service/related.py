"""Related records of tasks and activities, read through the owning modules' public services.

The work module sits above leads, sales and customers (LLD 1.13), so it may call their
``service`` packages (C2). Not part of the public package: used by ``impl`` only.
"""

from collections.abc import Awaitable, Callable
from typing import Final, Protocol
from uuid import UUID

from g1crm.modules.customers.service import ContactFilter, ContactService, CustomerService
from g1crm.modules.leads.service import LeadFilter, LeadService
from g1crm.modules.sales.service import OpportunityFilter, OpportunityService
from g1crm.shared.context import RequestContext
from g1crm.shared.errors import NotFound
from g1crm.shared.pagination import MAX_PAGE_SIZE, Page, PageRequest, SortDirection, SortSpec
from g1crm.shared.records import RecordKey, RecordLink, RecordType

# Stands for the owner of a record outside the caller's scope: nobody's ID, so no visibility or
# edit rule can match it. (None would read as "unassigned lead", which some roles may see.)
HIDDEN_OWNER: Final = UUID(int=0)

_BY_ID: Final = SortSpec("created_at", SortDirection.ASC)


class _HasId(Protocol):
    @property
    def id(self) -> UUID: ...


async def _all_ids[T: _HasId](fetch: Callable[[PageRequest], Awaitable[Page[T]]]) -> set[UUID]:
    ids: set[UUID] = set()
    page_number = 1
    while True:
        page = await fetch(PageRequest(page=page_number, page_size=MAX_PAGE_SIZE))
        ids |= {item.id for item in page.items}
        if page_number >= page.total_pages:
            return ids
        page_number += 1


class RelatedRecords:
    def __init__(
        self,
        leads: LeadService,
        customers: CustomerService,
        contacts: ContactService,
        opportunities: OpportunityService,
    ) -> None:
        self._leads = leads
        self._customers = customers
        self._contacts = contacts
        self._opportunities = opportunities

    async def owner(self, ctx: RequestContext, key: RecordKey) -> UUID | None:
        """The current owner (``related_owner_id``), or ``HIDDEN_OWNER`` if the caller cannot
        see the record."""
        try:
            return await self._owner(ctx, key)
        except NotFound:
            return HIDDEN_OWNER

    async def _owner(self, ctx: RequestContext, key: RecordKey) -> UUID | None:
        match key.type:
            case RecordType.LEAD:
                return await self._leads.owner_of(ctx, key.id)
            case RecordType.CUSTOMER:
                return await self._customers.owner_of(ctx, key.id)
            case RecordType.CONTACT:
                return await self._contacts.owner_of(ctx, key.id)
            case RecordType.OPPORTUNITY:
                return await self._opportunities.owner_of(ctx, key.id)
            case _:
                raise NotFound("Record not found.")

    async def link(self, ctx: RequestContext, key: RecordKey) -> RecordLink:
        match key.type:
            case RecordType.LEAD:
                return await self._leads.link(ctx, key.id)
            case RecordType.CUSTOMER:
                return await self._customers.link(ctx, key.id)
            case RecordType.CONTACT:
                return await self._contacts.link(ctx, key.id)
            case RecordType.OPPORTUNITY:
                return await self._opportunities.link(ctx, key.id)
            case _:
                raise NotFound("Record not found.")

    async def require_linkable(self, ctx: RequestContext, key: RecordKey, field: str) -> None:
        """Visible and not archived (VIS-10, CUST-06), or 404/422 naming ``field``."""
        match key.type:
            case RecordType.LEAD:
                await self._leads.require_linkable_lead(ctx, key.id, field)
            case RecordType.CUSTOMER:
                await self._customers.require_linkable(ctx, key.id, field)
            case RecordType.CONTACT:
                await self._contacts.require_linkable(ctx, key.id, field)
            case RecordType.OPPORTUNITY:
                await self._opportunities.require_linkable(ctx, key.id, field)
            case _:
                raise NotFound("Record not found.")

    async def require_readable(self, ctx: RequestContext, key: RecordKey) -> None:
        """The record's own read rules (visibility, D3-20), or ``NotFound``."""
        match key.type:
            case RecordType.LEAD:
                await self._leads.get(ctx, key.id)
            case RecordType.CUSTOMER:
                await self._customers.get(ctx, key.id)
            case RecordType.CONTACT:
                await self._contacts.get(ctx, key.id)
            case RecordType.OPPORTUNITY:
                await self._opportunities.get(ctx, key.id)
            case _:
                raise NotFound("Record not found.")

    async def combined(self, ctx: RequestContext, key: RecordKey) -> set[RecordKey]:
        """ACT-API-01 ``combined``: a customer adds its contacts and opportunities (CUST-02);
        a contact adds the lead it was converted from (CUST-03, LEAD-13). Only records
        visible to the caller are added."""
        keys = {key}
        if key.type is RecordType.CUSTOMER:
            contacts = await _all_ids(
                lambda p: self._contacts.list(ctx, ContactFilter(customer_id=key.id), p, _BY_ID)
            )
            deals = await _all_ids(
                lambda p: self._opportunities.list(
                    ctx, OpportunityFilter(customer_id=key.id), p, _BY_ID
                )
            )
            keys |= {RecordKey(RecordType.CONTACT, i) for i in contacts}
            keys |= {RecordKey(RecordType.OPPORTUNITY, i) for i in deals}
        elif key.type is RecordType.CONTACT:
            leads = await _all_ids(
                lambda p: self._leads.list(ctx, LeadFilter(converted_contact_id=key.id), p, _BY_ID)
            )
            keys |= {RecordKey(RecordType.LEAD, i) for i in leads}
        return keys
