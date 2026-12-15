"""Event handlers of the sales module (LLD 1.9). Registered in ``api/events_wiring.py``."""

from typing import Protocol, cast

from g1crm.modules.customers.service import CustomerOwnerChanged
from g1crm.modules.organization.service import ReassignableType, UserRecordsReassignmentRequested
from g1crm.modules.sales.service import OpportunityService
from g1crm.shared.context import RequestContext
from g1crm.shared.events import ServiceContainerProtocol


class _Services(Protocol):
    @property
    def opportunities(self) -> OpportunityService: ...


async def move_open_opportunities_with_customer(
    ctx: RequestContext, container: ServiceContainerProtocol, event: CustomerOwnerChanged
) -> None:
    """CUST-07: the customer's Open-stage opportunities that had the previous owner."""
    if event.cascade:
        await cast(_Services, container).opportunities.reassign_open_for_customer(
            ctx, event.customer_id, event.previous_owner_id, event.new_owner_id
        )


async def reassign_user_records(
    ctx: RequestContext,
    container: ServiceContainerProtocol,
    event: UserRecordsReassignmentRequested,
) -> None:
    """ORG-04 (USR-API-11)."""
    if ReassignableType.OPPORTUNITY in event.record_types:
        await cast(_Services, container).opportunities.reassign_owned(
            ctx, event.from_user_id, event.to_user_id
        )
