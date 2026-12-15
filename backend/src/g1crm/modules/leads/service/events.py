"""Events published by the leads module (LLD 1.3, 1.9)."""

from dataclasses import dataclass
from uuid import UUID

from g1crm.shared.events import DomainEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadCreated(DomainEvent):
    """The ai module enqueues scoring (AI-01) once its production services exist."""

    lead_id: UUID


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadOwnerChanged(DomainEvent):
    """Leads may be unassigned (VIS-07), so either owner may be ``None``."""

    lead_id: UUID
    previous_owner_id: UUID | None
    new_owner_id: UUID | None
