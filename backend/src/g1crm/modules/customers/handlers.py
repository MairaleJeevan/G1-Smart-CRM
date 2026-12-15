"""Event handlers of the customers module (LLD 1.9). Registered in ``api/events_wiring.py``."""

from typing import Protocol, cast

from g1crm.modules.customers.service import ContactService, CustomerOwnerChanged, CustomerService
from g1crm.modules.organization.service import ReassignableType, UserRecordsReassignmentRequested
from g1crm.shared.context import RequestContext
from g1crm.shared.events import ServiceContainerProtocol


class _Services(Protocol):
    @property
    def customers(self) -> CustomerService: ...
    @property
    def contacts(self) -> ContactService: ...


async def move_contacts_with_customer(
    ctx: RequestContext, container: ServiceContainerProtocol, event: CustomerOwnerChanged
) -> None:
    """CUST-07: the customer's contacts that had the previous owner."""
    if event.cascade:
        await cast(_Services, container).contacts.reassign_for_customer(
            ctx, event.customer_id, event.previous_owner_id, event.new_owner_id
        )


async def reassign_user_records(
    ctx: RequestContext,
    container: ServiceContainerProtocol,
    event: UserRecordsReassignmentRequested,
) -> None:
    """ORG-04 (USR-API-11)."""
    services = cast(_Services, container)
    if ReassignableType.CUSTOMER in event.record_types:
        await services.customers.reassign_owned(ctx, event.from_user_id, event.to_user_id)
    if ReassignableType.CONTACT in event.record_types:
        await services.contacts.reassign_owned(ctx, event.from_user_id, event.to_user_id)
