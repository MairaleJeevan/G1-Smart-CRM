"""Public organization services (LLD 1.8.3 ``UserDirectory``; 3.8.5 ``TeamService``;
3.8.6 ``PipelineService``). The first parameter is always ``ctx``.

The demo implements the read side only. User invitations, role changes, team changes and
stage management need authentication or are Org Admin settings that are out of the demo's
scope; they keep the LLD 3.8.4 to 3.8.6 signatures for the production phases.
"""

from collections.abc import Mapping
from typing import Protocol
from uuid import UUID

from g1crm.modules.organization.service.dtos import (
    AssignPurpose,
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
    async def list_users(self, ctx: RequestContext) -> list[UserView]: ...

    @read_only
    async def get_user(self, ctx: RequestContext, user_id: UUID) -> UserView: ...

    @read_only
    async def names(self, ctx: RequestContext, user_ids: frozenset[UUID]) -> Mapping[UUID, str]:
        """Display names of users of the caller's organization (for ``UserRef``)."""
        ...

    @read_only
    async def team_member_ids(self, ctx: RequestContext, team_id: UUID) -> frozenset[UUID]: ...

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
