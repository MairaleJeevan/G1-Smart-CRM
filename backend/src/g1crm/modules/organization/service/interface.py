"""Public organization services (LLD 1.8.3 ``UserDirectory`` and ``OrganizationService``;
3.8.5 ``TeamService``; 3.8.6 ``PipelineService``). The first parameter is always ``ctx``.

Only the read side exists. User invitations, role changes, team changes and
stage management need authentication or are Org Admin settings that are out of the demo's
scope; they keep the LLD 3.8.4 to 3.8.6 signatures for the production phases.
"""

from collections.abc import Mapping
from typing import Protocol
from uuid import UUID

from g1crm.modules.organization.service.dtos import (
    AssignPurpose,
    OrganizationSummary,
    OrganizationView,
    StageView,
    TeamDetail,
    TeamView,
    UserSummary,
    UserView,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.readonly import read_only


class UserDirectory(Protocol):
    @read_only
    async def list_users(self, ctx: RequestContext) -> list[UserView | UserSummary]:
        """USR-API-01: ``UserView`` of every user for an Org Admin; for other roles
        ``UserSummary`` of the active users in their visibility scope."""
        ...

    @read_only
    async def get_user(self, ctx: RequestContext, user_id: UUID) -> UserView | UserSummary:
        """USR-API-02: ``UserView`` for an Org Admin and for the caller's own user
        (ME-API-01); ``UserSummary`` for others in scope; otherwise ``NotFound`` (VIS-08)."""
        ...

    @read_only
    async def names(self, ctx: RequestContext, user_ids: frozenset[UUID]) -> Mapping[UUID, str]:
        """Display names for ``UserRef``: one entry per requested ID, active or not.

        A user outside the caller's visibility reads "Unknown user", exactly like an ID
        that does not exist, so the result never confirms that a user exists."""
        ...

    @read_only
    async def team_member_ids(self, ctx: RequestContext, team_id: UUID) -> frozenset[UUID]:
        """The team's members that are in the caller's visibility scope."""
        ...

    @read_only
    async def assignable_users(
        self, ctx: RequestContext, purpose: AssignPurpose = AssignPurpose.RECORD
    ) -> list[UserSummary]:
        """LEAD-04, CUST-05, TASK-02: Org Admin anyone active; Manager self and team;
        Executive self; Viewer nobody."""
        ...

    async def assert_can_assign_to(
        self,
        ctx: RequestContext,
        target_user_id: UUID,
        purpose: AssignPurpose = AssignPurpose.RECORD,
        field: str = "body.owner_id",
    ) -> None:
        """``NotFound`` naming ``field`` when the target is outside the caller's scope (VIS-10)."""
        ...


class OrganizationService(Protocol):
    @read_only
    async def settings(self, ctx: RequestContext) -> OrganizationView | OrganizationSummary:
        """ORG-API-01: every field for an Org Admin, the summary for other roles (D3-15)."""
        ...


class TeamService(Protocol):
    @read_only
    async def list_teams(self, ctx: RequestContext) -> list[TeamView]: ...

    @read_only
    async def get_team(self, ctx: RequestContext, team_id: UUID) -> TeamDetail: ...


class PipelineService(Protocol):
    @read_only
    async def list_stages(self, ctx: RequestContext) -> list[StageView]:
        """In ``position`` order (OPP-01)."""
        ...

    @read_only
    async def get_stage(self, ctx: RequestContext, stage_id: UUID) -> StageView: ...
