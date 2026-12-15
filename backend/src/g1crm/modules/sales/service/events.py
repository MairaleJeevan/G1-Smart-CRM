"""Events published by the sales module (LLD 1.3, 1.9)."""

from dataclasses import dataclass
from uuid import UUID

from g1crm.shared.events import DomainEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class OpportunityOwnerChanged(DomainEvent):
    opportunity_id: UUID
    previous_owner_id: UUID
    new_owner_id: UUID
