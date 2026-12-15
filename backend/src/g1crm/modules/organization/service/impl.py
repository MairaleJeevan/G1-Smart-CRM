"""Organization services over an ``OrganizationRepository`` (imported only by composition
roots). Read-only: nothing here writes or commits."""

from collections.abc import Mapping
from dataclasses import replace
from typing import Final
from uuid import UUID

from g1crm.modules.organization.domain.records import (
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.modules.organization.repository.port import OrganizationRepository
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
from g1crm.shared.context import Permission, RequestContext, Role
from g1crm.shared.errors import ErrorDetail, NotFound, PermissionDenied
from g1crm.shared.readonly import read_only
from g1crm.shared.records import UserRef
from g1crm.shared.visibility import (
    OrgScope,
    OrgScopePurpose,
    ScopeKind,
    VisibilityPolicy,
    VisibilityScope,
)

_UNKNOWN_USER: Final = "Unknown user"
# Roles that can own records or be assigned tasks: a Viewer has no record permissions.
_ASSIGNABLE_ROLES: Final = frozenset({Role.ORG_ADMIN, Role.SALES_MANAGER, Role.SALES_EXECUTIVE})


def _config_scope(policy: VisibilityPolicy, ctx: RequestContext) -> OrgScope:
    return policy.org_scope(ctx, OrgScopePurpose.ORGANIZATION_CONFIG)


def _summary(user: UserRecord) -> UserSummary:
    return UserSummary(id=user.id, full_name=user.full_name, role=user.role, team_id=user.team_id)


def _view(user: UserRecord, names: Mapping[UUID, str]) -> UserView:
    return UserView(
        id=user.id,
        full_name=user.full_name,
        role=user.role,
        team_id=user.team_id,
        email=user.email,
        timezone=user.timezone,
        status=user.status,
        invited_by=(
            UserRef(id=user.invited_by, full_name=names.get(user.invited_by, _UNKNOWN_USER))
            if user.invited_by
            else None
        ),
        activated_at=user.activated_at,
        deactivated_at=user.deactivated_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


class UserDirectoryImpl:
    def __init__(
        self, repo: OrganizationRepository, policy: VisibilityPolicy | None = None
    ) -> None:
        self._repo = repo
        self._policy = policy or VisibilityPolicy()

    def _visible_or_self(self, ctx: RequestContext) -> VisibilityScope:
        """The caller's scope plus the caller: ``/users/me`` works for every role (ME-API-01),
        including a Viewer whose scope is ``NONE``."""
        scope = self._policy.scope_for(ctx)
        if scope.kind is ScopeKind.ORGANIZATION:
            return scope
        return replace(scope, kind=ScopeKind.OWNERS, owner_ids=scope.owner_ids | {ctx.user_id})

    async def _views(self, ctx: RequestContext, users: list[UserRecord]) -> list[UserView]:
        names = await self.names(ctx, frozenset(u.invited_by for u in users if u.invited_by))
        return [_view(u, names) for u in users]

    @read_only
    async def list_users(self, ctx: RequestContext) -> list[UserView | UserSummary]:
        visible = self._policy.scope_for(ctx)
        is_admin = ctx.role is Role.ORG_ADMIN
        users = await self._repo.list_users(
            _config_scope(self._policy, ctx), visible, active_only=not is_admin
        )
        if is_admin:
            return [*await self._views(ctx, users)]
        return [_summary(u) for u in users]

    @read_only
    async def get_user(self, ctx: RequestContext, user_id: UUID) -> UserView | UserSummary:
        user = await self._repo.get_user(
            _config_scope(self._policy, ctx), self._visible_or_self(ctx), user_id
        )
        if user is None:
            raise NotFound("User not found.")
        if ctx.role is Role.ORG_ADMIN or user.id == ctx.user_id:
            return (await self._views(ctx, [user]))[0]
        return _summary(user)

    @read_only
    async def names(self, ctx: RequestContext, user_ids: frozenset[UUID]) -> Mapping[UUID, str]:
        found = await self._repo.user_names(
            _config_scope(self._policy, ctx), self._visible_or_self(ctx), user_ids
        )
        return {user_id: found.get(user_id, _UNKNOWN_USER) for user_id in user_ids}

    @read_only
    async def team_member_ids(self, ctx: RequestContext, team_id: UUID) -> frozenset[UUID]:
        return await self._repo.team_member_ids(
            _config_scope(self._policy, ctx), self._policy.scope_for(ctx), team_id
        )

    @read_only
    async def assignable_users(
        self, ctx: RequestContext, purpose: AssignPurpose = AssignPurpose.RECORD
    ) -> list[UserSummary]:
        if not (ctx.has(Permission.RECORD_ASSIGN) or ctx.has(Permission.RECORD_CREATE)):
            raise PermissionDenied("This action is not allowed.")
        # LEAD-04's targets are the visibility scope: Org Admin everyone, Manager self and
        # team, Executive self.
        users = await self._repo.list_users(
            _config_scope(self._policy, ctx), self._policy.scope_for(ctx), active_only=True
        )
        return [_summary(u) for u in users if u.role in _ASSIGNABLE_ROLES]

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


def _organization_summary(record: OrganizationRecord) -> OrganizationSummary:
    return OrganizationSummary(
        id=record.id,
        name=record.name,
        currency=record.currency,
        default_country=record.default_country,
        default_timezone=record.default_timezone,
        status=record.status,
        ai_enabled=record.ai_enabled,
    )


def _organization_view(record: OrganizationRecord) -> OrganizationView:
    return OrganizationView(
        **_organization_summary(record).model_dump(),
        business_email=record.business_email,
        contact_number=record.contact_number,
        viewer_scope=record.viewer_scope,
        ideal_customer_profile=record.ideal_customer_profile,
        ai_monthly_token_limit=record.ai_monthly_token_limit,
        status_reason=record.status_reason,
        updated_at=record.updated_at,
    )


class OrganizationServiceImpl:
    def __init__(
        self, repo: OrganizationRepository, policy: VisibilityPolicy | None = None
    ) -> None:
        self._repo = repo
        self._policy = policy or VisibilityPolicy()

    @read_only
    async def settings(self, ctx: RequestContext) -> OrganizationView | OrganizationSummary:
        record = await self._repo.get_organization(_config_scope(self._policy, ctx))
        if record is None:
            raise NotFound("Organization not found.")
        if ctx.role is Role.ORG_ADMIN:
            return _organization_view(record)
        return _organization_summary(record)


class TeamServiceImpl:
    def __init__(
        self, repo: OrganizationRepository, policy: VisibilityPolicy | None = None
    ) -> None:
        self._repo = repo
        self._policy = policy or VisibilityPolicy()

    async def _team_views(self, scope: OrgScope, teams: list[TeamRecord]) -> list[TeamView]:
        # TEAM-API-01: every user sees each team's manager (D3-16), so these names come from
        # a managers-only read, not from the visibility-limited ``UserDirectory.names``.
        managers = await self._repo.manager_names(scope)
        counts = await self._repo.member_counts(scope)
        return [
            TeamView(
                id=t.id,
                name=t.name,
                manager=UserRef(
                    id=t.manager_id, full_name=managers.get(t.manager_id, _UNKNOWN_USER)
                ),
                member_count=counts.get(t.id, 0),
                created_at=t.created_at,
                updated_at=t.updated_at,
            )
            for t in teams
        ]

    @read_only
    async def list_teams(self, ctx: RequestContext) -> list[TeamView]:
        scope = _config_scope(self._policy, ctx)
        return await self._team_views(scope, await self._repo.list_teams(scope))

    @read_only
    async def get_team(self, ctx: RequestContext, team_id: UUID) -> TeamDetail:
        is_admin = ctx.role is Role.ORG_ADMIN
        if not (is_admin or ctx.team_id == team_id):
            raise NotFound("Team not found.")
        scope = _config_scope(self._policy, ctx)
        team = await self._repo.get_team(scope, team_id)
        if team is None:
            raise NotFound("Team not found.")
        members = await self._repo.team_members(scope, team_id, active_only=not is_admin)
        view = (await self._team_views(scope, [team]))[0]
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
    def __init__(
        self, repo: OrganizationRepository, policy: VisibilityPolicy | None = None
    ) -> None:
        self._repo = repo
        self._policy = policy or VisibilityPolicy()

    @read_only
    async def list_stages(self, ctx: RequestContext) -> list[StageView]:
        stages = await self._repo.list_stages(_config_scope(self._policy, ctx))
        return [_stage_view(s) for s in stages]

    @read_only
    async def get_stage(self, ctx: RequestContext, stage_id: UUID) -> StageView:
        stage = await self._repo.get_stage(_config_scope(self._policy, ctx), stage_id)
        if stage is None:
            raise NotFound("Stage not found.")
        return _stage_view(stage)
