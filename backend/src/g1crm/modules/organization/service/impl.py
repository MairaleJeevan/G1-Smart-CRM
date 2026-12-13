"""Organization services over the in-memory tables (imported only by composition roots)."""

from collections.abc import Mapping
from typing import Final
from uuid import UUID

from g1crm.modules.organization.domain.records import StageRecord, TeamRecord, UserRecord
from g1crm.modules.organization.repository.memory import OrganizationTables
from g1crm.modules.organization.service.dtos import (
    AssignPurpose,
    StageView,
    TeamDetail,
    TeamView,
    UserSummary,
    UserView,
)
from g1crm.shared.context import Permission, RequestContext, Role, UserStatus
from g1crm.shared.errors import ErrorDetail, NotFound, PermissionDenied
from g1crm.shared.readonly import read_only
from g1crm.shared.records import UserRef
from g1crm.shared.visibility import ScopeKind, VisibilityPolicy

_UNKNOWN_USER: Final = "Unknown user"
# Roles that can own records or be assigned tasks: a Viewer has no record permissions.
_ASSIGNABLE_ROLES: Final = frozenset({Role.ORG_ADMIN, Role.SALES_MANAGER, Role.SALES_EXECUTIVE})


def _summary(user: UserRecord) -> UserSummary:
    return UserSummary(id=user.id, full_name=user.full_name, role=user.role, team_id=user.team_id)


def _view(user: UserRecord) -> UserView:
    return UserView(
        id=user.id,
        full_name=user.full_name,
        role=user.role,
        team_id=user.team_id,
        email=user.email,
        timezone=user.timezone,
        status=user.status,
        created_at=user.created_at,
    )


class UserDirectoryImpl:
    def __init__(self, tables: OrganizationTables, policy: VisibilityPolicy | None = None) -> None:
        self._tables = tables
        self._policy = policy or VisibilityPolicy()

    def _users(self, ctx: RequestContext) -> list[UserRecord]:
        users = list(self._tables.users.rows(ctx.organization_id))
        users.sort(key=lambda u: (u.full_name.lower(), u.id))
        return users

    def _in_scope(self, ctx: RequestContext, user: UserRecord) -> bool:
        scope = self._policy.scope_for(ctx)
        if scope.kind is ScopeKind.ORGANIZATION:
            return True
        return scope.kind is ScopeKind.OWNERS and user.id in scope.owner_ids

    @read_only
    async def list_users(self, ctx: RequestContext) -> list[UserView]:
        return [_view(u) for u in self._users(ctx) if self._in_scope(ctx, u)]

    @read_only
    async def get_user(self, ctx: RequestContext, user_id: UUID) -> UserView:
        user = self._tables.users.get(ctx.organization_id, user_id)
        if user is None or not self._in_scope(ctx, user):
            raise NotFound("User not found.")
        return _view(user)

    @read_only
    async def names(self, ctx: RequestContext, user_ids: frozenset[UUID]) -> Mapping[UUID, str]:
        result: dict[UUID, str] = {}
        for user_id in user_ids:
            user = self._tables.users.get(ctx.organization_id, user_id)
            result[user_id] = user.full_name if user else _UNKNOWN_USER
        return result

    @read_only
    async def team_member_ids(self, ctx: RequestContext, team_id: UUID) -> frozenset[UUID]:
        return frozenset(u.id for u in self._users(ctx) if u.team_id == team_id)

    @read_only
    async def assignable_users(
        self, ctx: RequestContext, purpose: AssignPurpose = AssignPurpose.RECORD
    ) -> list[UserSummary]:
        if not (ctx.has(Permission.RECORD_ASSIGN) or ctx.has(Permission.RECORD_CREATE)):
            raise PermissionDenied("This action is not allowed.")
        active = [
            u
            for u in self._users(ctx)
            if u.status is UserStatus.ACTIVE and u.role in _ASSIGNABLE_ROLES
        ]
        match ctx.role:
            case Role.ORG_ADMIN:
                allowed = active
            case Role.SALES_MANAGER:
                team = ctx.team_member_ids | {ctx.user_id}
                allowed = [u for u in active if u.id in team]
            case _:
                allowed = [u for u in active if u.id == ctx.user_id]
        return [_summary(u) for u in allowed]

    async def assert_can_assign_to(
        self,
        ctx: RequestContext,
        target_user_id: UUID,
        purpose: AssignPurpose = AssignPurpose.RECORD,
        field: str = "body.owner_id",
    ) -> None:
        allowed = {u.id for u in await self.assignable_users(ctx, purpose)}
        if target_user_id not in allowed:
            raise NotFound(
                "User not found.",
                details=[ErrorDetail(field, "not_found", "This user was not found.")],
            )

    def user_refs(self, ctx: RequestContext, user_ids: frozenset[UUID]) -> dict[UUID, UserRef]:
        """Helper for the team views below."""
        refs: dict[UUID, UserRef] = {}
        for user_id in user_ids:
            user = self._tables.users.get(ctx.organization_id, user_id)
            refs[user_id] = UserRef(id=user_id, full_name=user.full_name if user else _UNKNOWN_USER)
        return refs


class TeamServiceImpl:
    def __init__(self, tables: OrganizationTables, users: UserDirectoryImpl) -> None:
        self._tables = tables
        self._users = users

    def _team_view(self, ctx: RequestContext, team: TeamRecord) -> TeamView:
        members = [u for u in self._tables.users.rows(ctx.organization_id) if u.team_id == team.id]
        manager = self._users.user_refs(ctx, frozenset({team.manager_id}))[team.manager_id]
        return TeamView(
            id=team.id,
            name=team.name,
            manager=manager,
            member_count=len(members),
            created_at=team.created_at,
        )

    @read_only
    async def list_teams(self, ctx: RequestContext) -> list[TeamView]:
        teams = sorted(self._tables.teams.rows(ctx.organization_id), key=lambda t: t.name.lower())
        return [self._team_view(ctx, t) for t in teams]

    @read_only
    async def get_team(self, ctx: RequestContext, team_id: UUID) -> TeamDetail:
        team = self._tables.teams.get(ctx.organization_id, team_id)
        own_team = ctx.team_id == team_id
        if team is None or not (ctx.role is Role.ORG_ADMIN or own_team):
            raise NotFound("Team not found.")
        members = sorted(
            (u for u in self._tables.users.rows(ctx.organization_id) if u.team_id == team.id),
            key=lambda u: u.full_name.lower(),
        )
        view = self._team_view(ctx, team)
        return TeamDetail(**view.model_dump(), members=[_summary(u) for u in members])


def _stage_view(stage: StageRecord) -> StageView:
    return StageView(
        id=stage.id,
        name=stage.name,
        position=stage.position,
        type=stage.type,
        updated_at=stage.updated_at,
    )


class PipelineServiceImpl:
    def __init__(self, tables: OrganizationTables) -> None:
        self._tables = tables

    @read_only
    async def list_stages(self, ctx: RequestContext) -> list[StageView]:
        stages = sorted(self._tables.stages.rows(ctx.organization_id), key=lambda s: s.position)
        return [_stage_view(s) for s in stages]

    @read_only
    async def get_stage(self, ctx: RequestContext, stage_id: UUID) -> StageView:
        stage = self._tables.stages.get(ctx.organization_id, stage_id)
        if stage is None:
            raise NotFound("Stage not found.")
        return _stage_view(stage)
