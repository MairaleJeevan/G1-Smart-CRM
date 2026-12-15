"""Events published by the organization module (LLD 1.3, 1.9; USR-API-11)."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from g1crm.shared.context import Role
from g1crm.shared.events import DomainEvent


class ReassignableType(StrEnum):
    """USR-API-11 ``record_types``. The LLD also lists ``task``: the ``work`` module is not
    in service until RB-03 is decided, so asking for it is refused, not silently ignored."""

    LEAD = "lead"
    CUSTOMER = "customer"
    CONTACT = "contact"
    OPPORTUNITY = "opportunity"


@dataclass(frozen=True, slots=True, kw_only=True)
class UserDeactivated(DomainEvent):
    """The identity module ends the user's sessions (F5). Until then nothing subscribes; a
    deactivated user is refused on their next request anyway (VIS-11)."""

    user_id: UUID


@dataclass(frozen=True, slots=True, kw_only=True)
class UserRoleChanged(DomainEvent):
    user_id: UUID
    previous_role: Role
    new_role: Role


@dataclass(frozen=True, slots=True, kw_only=True)
class TeamMembershipChanged(DomainEvent):
    user_id: UUID
    previous_team_id: UUID | None
    new_team_id: UUID | None


@dataclass(frozen=True, slots=True, kw_only=True)
class UserRecordsReassignmentRequested(DomainEvent):
    """ORG-04: leads, customers and sales each move their own records, in this transaction."""

    from_user_id: UUID
    to_user_id: UUID
    record_types: frozenset[ReassignableType]
