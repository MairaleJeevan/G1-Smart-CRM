"""Events published by the customers module (LLD 1.3)."""

from dataclasses import dataclass
from uuid import UUID

from g1crm.shared.events import DomainEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class CustomerOwnerChanged(DomainEvent):
    """CUST-07: when ``cascade``, handlers move the customer's contacts and open
    opportunities that had ``previous_owner_id`` (CUST-API-06, K5)."""

    customer_id: UUID
    previous_owner_id: UUID
    new_owner_id: UUID
    cascade: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactOwnerChanged(DomainEvent):
    """Assignment, a CUST-07 cascade or a bulk reassignment (ORG-04)."""

    contact_id: UUID
    previous_owner_id: UUID
    new_owner_id: UUID
