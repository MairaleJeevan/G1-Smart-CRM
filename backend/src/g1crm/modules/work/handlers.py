"""Event handlers of the work module (LLD 1.9). Registered in ``api/events_wiring.py``.

L1-2: tasks and activities store ``related_owner_id``, the owner of their related record.
When that owner changes, these handlers store the new owner, so R-3 visibility follows the
record. They run in the transaction of the owner change (R-5): an error rolls both back.

They write through the acting user's own ``VisibilityScope`` (Project Owner decision
2026-12-16, option A): no organization-wide scope and no new ``OrgScopePurpose``. Whoever may
change a record's owner sees that record, so they see its tasks and activities, which still
carry its previous owner. Rows outside that scope are left unchanged.
"""

from typing import Protocol, cast
from uuid import UUID

from g1crm.modules.customers.service import ContactOwnerChanged, CustomerOwnerChanged
from g1crm.modules.leads.service import LeadOwnerChanged
from g1crm.modules.sales.service import OpportunityOwnerChanged
from g1crm.modules.work.service import ActivityService, TaskService
from g1crm.shared.context import RequestContext
from g1crm.shared.events import ServiceContainerProtocol
from g1crm.shared.records import RecordKey, RecordType


class _Services(Protocol):
    @property
    def tasks(self) -> TaskService: ...
    @property
    def activities(self) -> ActivityService: ...


async def _sync(
    ctx: RequestContext, container: ServiceContainerProtocol, key: RecordKey, owner: UUID | None
) -> None:
    services = cast(_Services, container)
    await services.tasks.sync_related_owner(ctx, key, owner)
    await services.activities.sync_related_owner(ctx, key, owner)


async def lead_owner_changed(
    ctx: RequestContext, container: ServiceContainerProtocol, event: LeadOwnerChanged
) -> None:
    await _sync(ctx, container, RecordKey(RecordType.LEAD, event.lead_id), event.new_owner_id)


async def customer_owner_changed(
    ctx: RequestContext, container: ServiceContainerProtocol, event: CustomerOwnerChanged
) -> None:
    key = RecordKey(RecordType.CUSTOMER, event.customer_id)
    await _sync(ctx, container, key, event.new_owner_id)


async def contact_owner_changed(
    ctx: RequestContext, container: ServiceContainerProtocol, event: ContactOwnerChanged
) -> None:
    key = RecordKey(RecordType.CONTACT, event.contact_id)
    await _sync(ctx, container, key, event.new_owner_id)


async def opportunity_owner_changed(
    ctx: RequestContext, container: ServiceContainerProtocol, event: OpportunityOwnerChanged
) -> None:
    key = RecordKey(RecordType.OPPORTUNITY, event.opportunity_id)
    await _sync(ctx, container, key, event.new_owner_id)
