"""Organization records used by the in-memory directory (LLD 2.3.1 ``users``, ``teams``,
``pipeline_stages``). Plain values: no I/O."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.shared.context import Role, UserStatus


@dataclass(frozen=True, slots=True, kw_only=True)
class UserRecord:
    organization_id: UUID
    id: UUID
    full_name: str
    email: str
    role: Role
    team_id: UUID | None
    timezone: str
    status: UserStatus
    created_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class TeamRecord:
    organization_id: UUID
    id: UUID
    name: str
    manager_id: UUID
    created_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class StageRecord:
    organization_id: UUID
    id: UUID
    name: str
    position: int
    type: PipelineStageType
    updated_at: datetime


# OPP-01: the default stages of a new organization, in order.
DEFAULT_STAGES: tuple[tuple[str, PipelineStageType], ...] = (
    ("Prospecting", PipelineStageType.OPEN),
    ("Qualification", PipelineStageType.OPEN),
    ("Needs Analysis", PipelineStageType.OPEN),
    ("Proposal", PipelineStageType.OPEN),
    ("Negotiation", PipelineStageType.OPEN),
    ("Won", PipelineStageType.WON),
    ("Lost", PipelineStageType.LOST),
)
