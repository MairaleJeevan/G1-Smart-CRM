"""Event handlers of the leads module (LLD 1.9). Registered in ``api/events_wiring.py``."""

from typing import Protocol, cast

from g1crm.modules.leads.service import LeadService
from g1crm.modules.organization.service import ReassignableType, UserRecordsReassignmentRequested
from g1crm.shared.context import RequestContext
from g1crm.shared.events import ServiceContainerProtocol


class _Services(Protocol):
    @property
    def leads(self) -> LeadService: ...


async def reassign_user_records(
    ctx: RequestContext,
    container: ServiceContainerProtocol,
    event: UserRecordsReassignmentRequested,
) -> None:
    """ORG-04 (USR-API-11)."""
    if ReassignableType.LEAD in event.record_types:
        await cast(_Services, container).leads.reassign_owned(
            ctx, event.from_user_id, event.to_user_id
        )
