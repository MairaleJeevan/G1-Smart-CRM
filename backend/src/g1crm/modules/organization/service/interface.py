"""Public organization services (LLD 1.8.3 ``UserDirectory`` and ``OrganizationService``;
3.8.5 ``TeamService``; 3.8.6 ``PipelineService``). The first parameter is always ``ctx``.

Not here: invitations, ending sessions and closure requests. They need the functions of
revisions 0004 and 0012 and the identity module (RB-04, RB-05, F5).

``CurrencyUsagePort`` (LLD 3.15.2, R-15): organization sits below leads and sales, so it asks
them through this port whether any record holds an amount of money.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.organization.service.dtos import (
    AssignPurpose,
    ClosureView,
    OrganizationSettingsUpdate,
    OrganizationSummary,
    OrganizationView,
    ProfileUpdate,
    ReassignRecords,
    StageCreate,
    StageOrder,
    StageRename,
    StageView,
    TeamCreate,
    TeamDetail,
    TeamRename,
    TeamView,
    UserSummary,
    UserUpdate,
    UserView,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.readonly import read_only


class CurrencyUsagePort(Protocol):
    @read_only
    async def has_monetary_value(self, ctx: RequestContext) -> bool:
        """Any record of the organization, archived ones included, holds an amount."""
        ...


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
        """``NotFound`` naming ``field`` when the target is outside the caller's scope
        (VIS-10); 422 ``user_not_active`` for a user in scope who is not active. The target's
        row stays locked until commit (LLD 3.9.1)."""
        ...

    async def assert_context_current(
        self, ctx: RequestContext, also_lock: frozenset[UUID] = frozenset()
    ) -> None:
        """D3-43: lock the caller, and a Manager's team, and compare them with ``ctx``.
        ``ContextChanged`` if the role, status or team differs. ``also_lock`` adds users to
        the same statement, so every user row is taken in ascending ID order."""
        ...

    async def update_user(
        self, ctx: RequestContext, user_id: UUID, data: UserUpdate, expected_updated_at: datetime
    ) -> UserView:
        """USR-API-07 (ORG-02, ORG-03, ORG-08)."""
        ...

    async def update_profile(self, ctx: RequestContext, data: ProfileUpdate) -> UserView:
        """ME-API-02: the caller's own name and time zone, for every role."""
        ...

    async def deactivate(
        self, ctx: RequestContext, user_id: UUID, expected_updated_at: datetime
    ) -> UserView:
        """USR-API-08. The user's records are unchanged (ORG-04)."""
        ...

    async def reactivate(
        self, ctx: RequestContext, user_id: UUID, expected_updated_at: datetime
    ) -> UserView: ...

    async def request_reassignment(
        self, ctx: RequestContext, user_id: UUID, data: ReassignRecords
    ) -> None:
        """USR-API-11: publishes ``UserRecordsReassignmentRequested``."""
        ...


class OrganizationService(Protocol):
    @read_only
    async def settings(self, ctx: RequestContext) -> OrganizationView | OrganizationSummary:
        """ORG-API-01: every field for an Org Admin, the summary for other roles (D3-15)."""
        ...

    @read_only
    async def closure_state(self, ctx: RequestContext) -> ClosureView: ...

    async def update_settings(
        self, ctx: RequestContext, data: OrganizationSettingsUpdate, expected_updated_at: datetime
    ) -> OrganizationView: ...

    async def set_ai_enabled(
        self, ctx: RequestContext, enabled: bool, expected_updated_at: datetime
    ) -> OrganizationView:
        """ORG-09. To change the profile in the same request, call this first and pass the
        returned ``updated_at`` on to ``update_settings``."""
        ...


class TeamService(Protocol):
    @read_only
    async def list_teams(self, ctx: RequestContext) -> list[TeamView]: ...

    @read_only
    async def get_team(self, ctx: RequestContext, team_id: UUID) -> TeamDetail: ...

    async def create(self, ctx: RequestContext, data: TeamCreate) -> TeamView: ...

    async def rename(self, ctx: RequestContext, team_id: UUID, data: TeamRename) -> TeamView: ...

    async def delete(self, ctx: RequestContext, team_id: UUID) -> None:
        """ORG-05: only when the manager is the team's only member."""
        ...


class PipelineService(Protocol):
    @read_only
    async def list_stages(self, ctx: RequestContext) -> list[StageView]:
        """In ``position`` order (OPP-01)."""
        ...

    @read_only
    async def get_stage(self, ctx: RequestContext, stage_id: UUID) -> StageView: ...

    async def add_stage(self, ctx: RequestContext, data: StageCreate) -> StageView: ...

    async def rename_stage(
        self, ctx: RequestContext, stage_id: UUID, data: StageRename
    ) -> StageView: ...

    async def reorder_stages(self, ctx: RequestContext, data: StageOrder) -> list[StageView]: ...

    async def lock_removable_stage(self, ctx: RequestContext, stage_id: UUID) -> StageView:
        """First step of STG-API-05, for the sales module: checks the caller and that the
        stage is Open, and locks the organization row before any opportunity (LLD 3.9.1)."""
        ...

    async def remove_stage(self, ctx: RequestContext, stage_id: UUID) -> None:
        """Called by ``OpportunityService.remove_stage`` after it moved the opportunities."""
        ...
