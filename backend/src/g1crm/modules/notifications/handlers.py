"""Event handlers of the notifications module (LLD 1.9; NOTIF-02, the first row of its table).

Registered in ``api/events_wiring.py``. They run in the transaction of the change, so a change
that is rolled back notifies nobody.
"""

from typing import Protocol, cast
from uuid import UUID

from g1crm.modules.customers.service import ContactOwnerChanged, CustomerOwnerChanged
from g1crm.modules.leads.service import LeadOwnerChanged
from g1crm.modules.notifications.service import NotificationService
from g1crm.modules.sales.service import OpportunityOwnerChanged
from g1crm.shared.context import RequestContext
from g1crm.shared.events import ServiceContainerProtocol
from g1crm.shared.records import RecordKey, RecordType


class _Services(Protocol):
    @property
    def notifications(self) -> NotificationService: ...


async def _notify(
    ctx: RequestContext,
    container: ServiceContainerProtocol,
    recipient_id: UUID | None,
    record: RecordKey,
) -> None:
    await cast(_Services, container).notifications.notify_assigned(ctx, recipient_id, record)


async def lead_assigned(
    ctx: RequestContext, container: ServiceContainerProtocol, event: LeadOwnerChanged
) -> None:
    await _notify(ctx, container, event.new_owner_id, RecordKey(RecordType.LEAD, event.lead_id))


async def customer_assigned(
    ctx: RequestContext, container: ServiceContainerProtocol, event: CustomerOwnerChanged
) -> None:
    key = RecordKey(RecordType.CUSTOMER, event.customer_id)
    await _notify(ctx, container, event.new_owner_id, key)


async def contact_assigned(
    ctx: RequestContext, container: ServiceContainerProtocol, event: ContactOwnerChanged
) -> None:
    key = RecordKey(RecordType.CONTACT, event.contact_id)
    await _notify(ctx, container, event.new_owner_id, key)


async def opportunity_assigned(
    ctx: RequestContext, container: ServiceContainerProtocol, event: OpportunityOwnerChanged
) -> None:
    key = RecordKey(RecordType.OPPORTUNITY, event.opportunity_id)
    await _notify(ctx, container, event.new_owner_id, key)
