"""Organization DTOs (LLD 3.8.1 ``OrganizationSummary``, 3.8.3 ``OrganizationView``,
3.8.4 ``UserView``/``UserSummary``, 3.8.5 ``TeamView``, 3.8.6 ``StageView``)."""

from datetime import datetime
from enum import StrEnum
from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.service.events import ReassignableType
from g1crm.shared.context import OrganizationStatus, Role, UserStatus, ViewerScope
from g1crm.shared.fields import (
    CountryCode,
    CurrencyCode,
    Input,
    OptionalText2000,
    PatchInput,
    PersonName,
    RequiredEmail,
    RequiredPhone,
    TeamName,
    Text40,
    TimeZoneName,
)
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


class AISettingsView(_View):
    """ORG-API-03, 04: the organization's AI switch (ORG-09) and ideal customer profile."""

    ai_enabled: bool
    ideal_customer_profile: str | None
    updated_at: datetime


class AISettingsUpdate(PatchInput):
    """ORG-API-04. ``ai_enabled`` may be left out but never sent as ``null``."""

    required_fields: ClassVar[tuple[str, ...]] = ("ai_enabled",)

    ai_enabled: bool | None = None
    ideal_customer_profile: OptionalText2000 = None


class ClosureView(_View):
    """ORG-API-06. Requesting and cancelling closure need the functions of revision 0012."""

    status: OrganizationStatus
    closure_requested_at: datetime | None
    closure_requested_by: UserRef | None
    closure_due_at: datetime | None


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


# ---------------------------------------------------------------------- inputs


class OrganizationSettingsUpdate(PatchInput):
    """ORG-API-02, and the ideal customer profile of ORG-API-04. ``status``, its reason and
    the AI limit are not fields, so they cannot be sent."""

    required_fields: ClassVar[tuple[str, ...]] = (
        "name",
        "business_email",
        "contact_number",
        "default_country",
        "default_timezone",
        "viewer_scope",
        "currency",
    )

    name: PersonName | None = None
    business_email: RequiredEmail | None = None
    contact_number: RequiredPhone | None = None
    default_country: CountryCode | None = None
    default_timezone: TimeZoneName | None = None
    viewer_scope: ViewerScope | None = None
    currency: CurrencyCode | None = None
    ideal_customer_profile: OptionalText2000 = None


class UserUpdate(PatchInput):
    """USR-API-07. The email changes only through the identity module (AUTH-13)."""

    required_fields: ClassVar[tuple[str, ...]] = ("full_name", "role", "timezone")

    full_name: PersonName | None = None
    role: Role | None = None
    team_id: UUID | None = None  # null removes the user from their team
    timezone: TimeZoneName | None = None


class ProfileUpdate(Input):
    """ME-API-02 (AUTH-11): left out or ``null`` means unchanged."""

    full_name: PersonName | None = None
    timezone: TimeZoneName | None = None


class ReassignRecords(Input):
    """USR-API-11."""

    to_user_id: UUID
    record_types: frozenset[ReassignableType] = Field(min_length=1)


class TeamCreate(Input):
    name: TeamName
    manager_id: UUID


class TeamRename(Input):
    name: TeamName
    expected_updated_at: datetime


class StageCreate(Input):
    """STG-API-02: always an Open stage."""

    name: Text40
    position: int | None = Field(default=None, ge=0)


class StageRename(Input):
    name: Text40
    expected_updated_at: datetime


class StageOrder(Input):
    stage_ids: tuple[UUID, ...] = Field(min_length=1, max_length=100)


__all__ = [
    "AssignPurpose",
    "ClosureView",
    "OrganizationSettingsUpdate",
    "OrganizationSummary",
    "OrganizationView",
    "PipelineStageType",
    "ProfileUpdate",
    "ReassignRecords",
    "ReassignableType",
    "StageCreate",
    "StageOrder",
    "StageRename",
    "StageView",
    "TeamCreate",
    "TeamDetail",
    "TeamRename",
    "TeamView",
    "UserRef",
    "UserSummary",
    "UserUpdate",
    "UserView",
]
