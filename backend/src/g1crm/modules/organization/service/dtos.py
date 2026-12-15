"""Organization DTOs (LLD 3.8.1 ``OrganizationSummary``, 3.8.3 ``OrganizationView``,
3.8.4 ``UserView``/``UserSummary``, 3.8.5 ``TeamView``, 3.8.6 ``StageView``)."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.shared.context import OrganizationStatus, Role, UserStatus, ViewerScope
from g1crm.shared.records import UserRef


class _View(BaseModel):
    model_config = ConfigDict(frozen=True)


class AssignPurpose(StrEnum):
    """USR-API-03 ``purpose``: owners of records (LEAD-04, CUST-05) or task assignees (TASK-02)."""

    RECORD = "record"
    TASK = "task"


class OrganizationSummary(_View):
    """What every role may read (D3-15)."""

    id: UUID
    name: str
    currency: str
    default_country: str
    default_timezone: str
    status: OrganizationStatus
    ai_enabled: bool


class OrganizationView(OrganizationSummary):
    """Org Admin only (ORG-API-01)."""

    business_email: str
    contact_number: str
    viewer_scope: ViewerScope
    ideal_customer_profile: str | None
    ai_monthly_token_limit: int
    status_reason: str | None
    updated_at: datetime


class UserSummary(_View):
    id: UUID
    full_name: str
    role: Role
    team_id: UUID | None


class UserView(UserSummary):
    email: str
    timezone: str
    status: UserStatus
    invited_by: UserRef | None
    activated_at: datetime | None
    deactivated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TeamView(_View):
    id: UUID
    name: str
    manager: UserRef
    member_count: int
    created_at: datetime
    updated_at: datetime


class TeamDetail(TeamView):
    members: list[UserSummary]


class StageView(_View):
    id: UUID
    name: str
    position: int
    type: PipelineStageType
    updated_at: datetime


__all__ = [
    "AssignPurpose",
    "OrganizationSummary",
    "OrganizationView",
    "PipelineStageType",
    "StageView",
    "TeamDetail",
    "TeamView",
    "UserRef",
    "UserSummary",
    "UserView",
]
