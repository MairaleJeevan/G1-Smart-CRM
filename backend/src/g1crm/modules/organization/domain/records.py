"""Organization records (LLD 2.3.1 ``organizations``, ``users``, ``teams``,
``pipeline_stages``). Plain values: no I/O."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.shared.context import OrganizationStatus, Role, UserStatus, ViewerScope


@dataclass(frozen=True, slots=True, kw_only=True)
class OrganizationRecord:
    id: UUID
    name: str
    business_email: str
    contact_number: str
    default_country: str
    currency: str
    default_timezone: str
    viewer_scope: ViewerScope
    ai_enabled: bool
    ideal_customer_profile: str | None
    status: OrganizationStatus
    status_reason: str | None
    ai_monthly_token_limit: int
    updated_at: datetime
    closure_requested_at: datetime | None = None
    closure_requested_by: UUID | None = None
    closure_due_at: datetime | None = None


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
    invited_by: UUID | None = None
    activated_at: datetime | None = None
    deactivated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class TeamRecord:
    organization_id: UUID
    id: UUID
    name: str
    manager_id: UUID
    created_at: datetime
    updated_at: datetime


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
