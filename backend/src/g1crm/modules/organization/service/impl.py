"""Organization services (imported only by composition roots). They never commit.

Reads use the ``OrganizationRepository``. Writes also need ``OrganizationWrites``: a
service wired without it is read-only, and its write methods raise ``ReadOnlyWiring``.

Every Org Admin write follows the same order: permission (403), lock the organization row,
lock the users concerned (LLD 3.9.1), validate the locked values, save, audit (AUD-01),
publish events. All of it belongs to the caller's unit of work.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final
from uuid import UUID

from g1crm.modules.audit.service import AuditAction, AuditEntryCreate, AuditService, diff
from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.domain.records import (
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.modules.organization.domain.rules import (
    insert_stage,
    invalid,
    renumbered,
    reordered,
    require_open_stage,
    require_other_active_admin,
    require_unique_name,
    resolve_team,
)
from g1crm.modules.organization.repository.port import OrganizationRepository
from g1crm.modules.organization.repository.write_port import OrganizationWriteStore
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
from g1crm.modules.organization.service.events import (
    TeamMembershipChanged,
    UserDeactivated,
    UserRecordsReassignmentRequested,
    UserRoleChanged,
)
from g1crm.modules.organization.service.interface import CurrencyUsagePort
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext, Role, UserStatus
from g1crm.shared.errors import (
    ContextChanged,
    CurrencyLocked,
    ErrorDetail,
    InvalidState,
    ManagesTeam,
    NotFound,
    PermissionDenied,
    TeamNotEmpty,
)
from g1crm.shared.events import EventPublisher
from g1crm.shared.ids import new_id
from g1crm.shared.readonly import read_only
from g1crm.shared.record_rules import not_found_field, require_fresh
from g1crm.shared.records import RecordKey, RecordType, UserRef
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


class ReadOnlyWiring(RuntimeError):
    """A write was asked of a service wired for reading only (a programming error)."""


@dataclass(frozen=True, slots=True)
class OrganizationWrites:
    """What the write methods need. All parts share the request's unit of work."""

    store: OrganizationWriteStore
    audit: AuditService
    events: EventPublisher
    clock: Clock

    async def lock(self, ctx: RequestContext, scope: OrgScope) -> OrganizationRecord:
        """Org Admin only; then the organization row, before any other lock."""
        ctx.require(Permission.ORG_ADMINISTER)
        record = await self.store.lock_organization(scope)
        if record is None:
            raise NotFound("Organization not found.")
        return record

    async def record(
        self,
        ctx: RequestContext,
        kind: RecordType,
        record_id: UUID,
        action: AuditAction,
        before: Mapping[str, object] | None = None,
        after: Mapping[str, object] | None = None,
    ) -> None:
        await self.audit.record(
            ctx,
            AuditEntryCreate(RecordKey(kind, record_id), action, diff(before or {}, after or {})),
        )


def _writes(writes: OrganizationWrites | None) -> OrganizationWrites:
    if writes is None:
        raise ReadOnlyWiring("This service was wired without a write store.")
    return writes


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
        self,
        repo: OrganizationRepository,
        policy: VisibilityPolicy | None = None,
        writes: OrganizationWrites | None = None,
    ) -> None:
        self._repo = repo
        self._policy = policy or VisibilityPolicy()
        self._writes = writes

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
        if not (ctx.has(Permission.RECORD_ASSIGN) or ctx.has(Permission.RECORD_CREATE)):
            raise PermissionDenied("This action is not allowed.")
        scope = _config_scope(self._policy, ctx)
        if self._writes is not None:
            await self._writes.store.lock_users(scope, frozenset({target_user_id}))
        user = await self._repo.get_user(scope, self._policy.scope_for(ctx), target_user_id)
        if user is None or user.role not in _ASSIGNABLE_ROLES:
            raise NotFound(
                "User not found.",
                details=[ErrorDetail(field, "not_found", "This user was not found.")],
            )
        if user.status is not UserStatus.ACTIVE:
            raise invalid(field, "user_not_active", "This user is not active.")

    async def assert_context_current(
        self, ctx: RequestContext, also_lock: frozenset[UUID] = frozenset()
    ) -> None:
        manages = ctx.role is Role.SALES_MANAGER
        users = await _writes(self._writes).store.lock_users(
            _config_scope(self._policy, ctx),
            also_lock | {ctx.user_id},
            team_id=ctx.team_id if manages else None,
        )
        me = next((u for u in users if u.id == ctx.user_id), None)
        current = (
            me is not None
            and me.status is UserStatus.ACTIVE
            and me.role is ctx.role
            and me.team_id == ctx.team_id
        )
        if current and manages:
            team = {u.id for u in users if u.team_id is not None and u.team_id == ctx.team_id}
            current = team | {ctx.user_id} == ctx.team_member_ids | {ctx.user_id}
        if not current:
            raise ContextChanged("Your role or team changed. Reload and try again.")

    # ------------------------------------------------------------------ writes
    async def _locked(
        self, ctx: RequestContext, scope: OrgScope, user_id: UUID, expected: datetime | None
    ) -> UserRecord:
        found = await _writes(self._writes).store.lock_users(
            scope, frozenset({user_id}), exclusive=True
        )
        if not found:
            raise NotFound("User not found.")
        if expected is not None:
            require_fresh(found[0].updated_at, expected)
        return found[0]

    async def _changed(self, ctx: RequestContext, user: UserRecord) -> UserView:
        return (await self._views(ctx, [user]))[0]

    async def _all_users(self, ctx: RequestContext, scope: OrgScope) -> list[UserRecord]:
        return await self._repo.list_users(scope, self._policy.scope_for(ctx), active_only=False)

    async def update_user(
        self, ctx: RequestContext, user_id: UUID, data: UserUpdate, expected_updated_at: datetime
    ) -> UserView:
        writes, scope = _writes(self._writes), _config_scope(self._policy, ctx)
        await writes.lock(ctx, scope)
        user = await self._locked(ctx, scope, user_id, expected_updated_at)
        sent = data.changes()
        role: Role = sent.get("role", user.role)
        if role is not user.role:
            require_other_active_admin(user, await self._all_users(ctx, scope))
        teams = {t.id: t for t in await self._repo.list_teams(scope)}
        team_id = resolve_team(
            user,
            role,
            team_sent="team_id" in sent,
            team_id=sent.get("team_id"),
            managed=next((t for t in teams.values() if t.manager_id == user.id), None),
        )
        if team_id is not None and team_id not in teams:
            raise not_found_field("body.team_id", "team")
        changed = replace(
            user,
            full_name=sent.get("full_name", user.full_name),
            timezone=sent.get("timezone", user.timezone),
            role=role,
            team_id=team_id,
        )
        if changed == user:
            return await self._changed(ctx, user)
        changed = replace(changed, updated_at=writes.clock.now())
        await writes.store.save_user(scope, changed)

        def described(u: UserRecord) -> dict[str, object]:
            return {
                "full_name": u.full_name,
                "role": u.role,
                "team": teams[u.team_id].name if u.team_id in teams else None,
                "timezone": u.timezone,
            }

        await writes.record(
            ctx,
            RecordType.USER,
            user.id,
            AuditAction.UPDATED,
            described(user),
            described(changed),
        )
        if changed.role is not user.role:
            await writes.events.publish(
                ctx,
                UserRoleChanged(
                    organization_id=ctx.organization_id,
                    occurred_at=changed.updated_at,
                    actor_user_id=ctx.user_id,
                    user_id=user.id,
                    previous_role=user.role,
                    new_role=changed.role,
                ),
            )
        if changed.team_id != user.team_id:
            await writes.events.publish(
                ctx, _membership_changed(ctx, user, changed.team_id, changed.updated_at)
            )
        return await self._changed(ctx, changed)

    async def update_profile(self, ctx: RequestContext, data: ProfileUpdate) -> UserView:
        """Every role: the row written is always the caller's own."""
        writes, scope = _writes(self._writes), _config_scope(self._policy, ctx)
        user = await self._locked(ctx, scope, ctx.user_id, None)
        changed = replace(
            user,
            full_name=data.full_name or user.full_name,
            timezone=data.timezone or user.timezone,
        )
        if changed == user:
            return await self._changed(ctx, user)
        changed = replace(changed, updated_at=writes.clock.now())
        await writes.store.save_user(scope, changed)
        await writes.record(
            ctx,
            RecordType.USER,
            user.id,
            AuditAction.UPDATED,
            {"full_name": user.full_name, "timezone": user.timezone},
            {"full_name": changed.full_name, "timezone": changed.timezone},
        )
        return await self._changed(ctx, changed)

    async def _set_active(
        self, ctx: RequestContext, user_id: UUID, expected: datetime, *, active: bool
    ) -> UserView:
        writes, scope = _writes(self._writes), _config_scope(self._policy, ctx)
        await writes.lock(ctx, scope)
        user = await self._locked(ctx, scope, user_id, expected)
        needed = UserStatus.DEACTIVATED if active else UserStatus.ACTIVE
        if user.status is not needed:
            raise InvalidState(f"Only a user who is {needed.value} can be changed this way.")
        if not active:
            require_other_active_admin(user, await self._all_users(ctx, scope))
        now = writes.clock.now()
        changed = replace(
            user,
            status=UserStatus.ACTIVE if active else UserStatus.DEACTIVATED,
            deactivated_at=None if active else now,
            updated_at=now,
        )
        await writes.store.save_user(scope, changed)
        await writes.record(
            ctx,
            RecordType.USER,
            user.id,
            AuditAction.STATUS_CHANGED,
            {"status": user.status},
            {"status": changed.status},
        )
        if not active:
            await writes.events.publish(
                ctx,
                UserDeactivated(
                    organization_id=ctx.organization_id,
                    occurred_at=now,
                    actor_user_id=ctx.user_id,
                    user_id=user.id,
                ),
            )
        return await self._changed(ctx, changed)

    async def deactivate(
        self, ctx: RequestContext, user_id: UUID, expected_updated_at: datetime
    ) -> UserView:
        return await self._set_active(ctx, user_id, expected_updated_at, active=False)

    async def reactivate(
        self, ctx: RequestContext, user_id: UUID, expected_updated_at: datetime
    ) -> UserView:
        return await self._set_active(ctx, user_id, expected_updated_at, active=True)

    async def request_reassignment(
        self, ctx: RequestContext, user_id: UUID, data: ReassignRecords
    ) -> None:
        ctx.require(Permission.ORG_ADMINISTER)
        writes = _writes(self._writes)
        await self.get_user(ctx, user_id)  # 404 for an unknown source
        if data.to_user_id == user_id:
            raise invalid("body.to_user_id", "same_user", "Choose another user.")
        await self.assert_can_assign_to(ctx, data.to_user_id, field="body.to_user_id")
        await writes.events.publish(
            ctx,
            UserRecordsReassignmentRequested(
                organization_id=ctx.organization_id,
                occurred_at=writes.clock.now(),
                actor_user_id=ctx.user_id,
                from_user_id=user_id,
                to_user_id=data.to_user_id,
                record_types=data.record_types,
            ),
        )


def _membership_changed(
    ctx: RequestContext, user: UserRecord, team_id: UUID | None, at: datetime
) -> TeamMembershipChanged:
    return TeamMembershipChanged(
        organization_id=ctx.organization_id,
        occurred_at=at,
        actor_user_id=ctx.user_id,
        user_id=user.id,
        previous_team_id=user.team_id,
        new_team_id=team_id,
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
        self,
        repo: OrganizationRepository,
        policy: VisibilityPolicy | None = None,
        writes: OrganizationWrites | None = None,
        currency_usage: Sequence[CurrencyUsagePort] = (),
    ) -> None:
        self._repo = repo
        self._policy = policy or VisibilityPolicy()
        self._writes = writes
        self._currency_usage = tuple(currency_usage)

    @read_only
    async def settings(self, ctx: RequestContext) -> OrganizationView | OrganizationSummary:
        record = await self._repo.get_organization(_config_scope(self._policy, ctx))
        if record is None:
            raise NotFound("Organization not found.")
        if ctx.role is Role.ORG_ADMIN:
            return _organization_view(record)
        return _organization_summary(record)

    @read_only
    async def closure_state(self, ctx: RequestContext) -> ClosureView:
        ctx.require(Permission.ORG_ADMINISTER)
        scope = _config_scope(self._policy, ctx)
        record = await self._repo.get_organization(scope)
        if record is None:
            raise NotFound("Organization not found.")
        requester = record.closure_requested_by
        names: Mapping[UUID, str] = {}
        if requester is not None:
            names = await self._repo.user_names(
                scope, self._policy.scope_for(ctx), frozenset({requester})
            )
        return ClosureView(
            status=record.status,
            closure_requested_at=record.closure_requested_at,
            closure_requested_by=(
                UserRef(id=requester, full_name=names.get(requester, _UNKNOWN_USER))
                if requester is not None
                else None
            ),
            closure_due_at=record.closure_due_at,
        )

    async def _save(
        self,
        ctx: RequestContext,
        writes: OrganizationWrites,
        record: OrganizationRecord,
        changes: Mapping[str, object],
    ) -> OrganizationView:
        before = {name: getattr(record, name) for name in changes}
        if before == dict(changes):
            return _organization_view(record)
        changed = replace(record, **dict(changes), updated_at=writes.clock.now())  # type: ignore[arg-type]
        await writes.store.save_organization(_config_scope(self._policy, ctx), changed)
        await writes.record(
            ctx,
            RecordType.ORGANIZATION,
            record.id,
            AuditAction.SETTINGS_CHANGED,
            before,
            changes,
        )
        return _organization_view(changed)

    async def update_settings(
        self, ctx: RequestContext, data: OrganizationSettingsUpdate, expected_updated_at: datetime
    ) -> OrganizationView:
        writes = _writes(self._writes)
        record = await writes.lock(ctx, _config_scope(self._policy, ctx))
        require_fresh(record.updated_at, expected_updated_at)
        changes = data.changes()
        if changes.get("currency", record.currency) != record.currency:
            await self._require_unused_currency(ctx)
        return await self._save(ctx, writes, record, changes)

    async def _require_unused_currency(self, ctx: RequestContext) -> None:
        """FRD §3.1: the currency changes only while no opportunity exists and no lead has a
        budget. Without the ports to ask, the answer is no."""
        if not self._currency_usage:
            raise ReadOnlyWiring("The currency usage ports are not wired.")
        for port in self._currency_usage:
            if await port.has_monetary_value(ctx):
                raise CurrencyLocked("The currency can no longer be changed.")

    async def set_ai_enabled(
        self, ctx: RequestContext, enabled: bool, expected_updated_at: datetime
    ) -> OrganizationView:
        writes = _writes(self._writes)
        record = await writes.lock(ctx, _config_scope(self._policy, ctx))
        require_fresh(record.updated_at, expected_updated_at)
        return await self._save(ctx, writes, record, {"ai_enabled": enabled})


class TeamServiceImpl:
    def __init__(
        self,
        repo: OrganizationRepository,
        policy: VisibilityPolicy | None = None,
        writes: OrganizationWrites | None = None,
    ) -> None:
        self._repo = repo
        self._policy = policy or VisibilityPolicy()
        self._writes = writes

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

    async def create(self, ctx: RequestContext, data: TeamCreate) -> TeamView:
        writes, scope = _writes(self._writes), _config_scope(self._policy, ctx)
        await writes.lock(ctx, scope)
        teams = await self._repo.list_teams(scope)
        require_unique_name(data.name, teams)
        found = await writes.store.lock_users(scope, frozenset({data.manager_id}), exclusive=True)
        if not found:
            raise not_found_field("body.manager_id", "user")
        manager = found[0]
        if manager.role is not Role.SALES_MANAGER or manager.status is not UserStatus.ACTIVE:
            raise invalid(
                "body.manager_id", "not_a_sales_manager", "Choose an active Sales Manager."
            )
        if manager.team_id is not None or any(t.manager_id == manager.id for t in teams):
            raise ManagesTeam("This user already manages a team.")
        now = writes.clock.now()
        team = TeamRecord(
            organization_id=ctx.organization_id,
            id=new_id(),
            name=data.name,
            manager_id=manager.id,
            created_at=now,
            updated_at=now,
        )
        await writes.store.add_team(scope, team, ctx.user_id)
        # FRD §3.4: the manager is a member. The database checks it at commit (LLD 2.3.1).
        await writes.store.save_user(scope, replace(manager, team_id=team.id, updated_at=now))
        await writes.record(
            ctx,
            RecordType.TEAM,
            team.id,
            AuditAction.CREATED,
            {},
            {"name": team.name, "manager": manager.full_name},
        )
        await writes.events.publish(ctx, _membership_changed(ctx, manager, team.id, now))
        return (await self._team_views(scope, [team]))[0]

    async def rename(self, ctx: RequestContext, team_id: UUID, data: TeamRename) -> TeamView:
        writes, scope = _writes(self._writes), _config_scope(self._policy, ctx)
        await writes.lock(ctx, scope)
        teams = await self._repo.list_teams(scope)
        team = next((t for t in teams if t.id == team_id), None)
        if team is None:
            raise NotFound("Team not found.")
        require_fresh(team.updated_at, data.expected_updated_at)
        require_unique_name(data.name, teams, exclude=team.id)
        if data.name != team.name:
            renamed = replace(team, name=data.name, updated_at=writes.clock.now())
            await writes.store.save_team(scope, renamed)
            await writes.record(
                ctx,
                RecordType.TEAM,
                team.id,
                AuditAction.UPDATED,
                {"name": team.name},
                {"name": renamed.name},
            )
            team = renamed
        return (await self._team_views(scope, [team]))[0]

    async def delete(self, ctx: RequestContext, team_id: UUID) -> None:
        writes, scope = _writes(self._writes), _config_scope(self._policy, ctx)
        await writes.lock(ctx, scope)
        team = await self._repo.get_team(scope, team_id)
        if team is None:
            raise NotFound("Team not found.")
        # Deactivated and invited members count too: they still belong to the team.
        members = await writes.store.lock_users(
            scope, frozenset({team.manager_id}), team_id=team.id, exclusive=True
        )
        if any(u.id != team.manager_id for u in members):
            raise TeamNotEmpty("Move the other members to another team first.")
        now = writes.clock.now()
        for manager in members:
            await writes.store.save_user(scope, replace(manager, team_id=None, updated_at=now))
            await writes.events.publish(ctx, _membership_changed(ctx, manager, None, now))
        await writes.store.delete_team(scope, team.id)
        await writes.record(
            ctx, RecordType.TEAM, team.id, AuditAction.DELETED, {"name": team.name}, {"name": None}
        )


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
        self,
        repo: OrganizationRepository,
        policy: VisibilityPolicy | None = None,
        writes: OrganizationWrites | None = None,
    ) -> None:
        self._repo = repo
        self._policy = policy or VisibilityPolicy()
        self._writes = writes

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

    # ------------------------------------------------------------------ writes
    async def _lock_stages(
        self, ctx: RequestContext
    ) -> tuple[OrganizationWrites, OrgScope, list[StageRecord]]:
        writes, scope = _writes(self._writes), _config_scope(self._policy, ctx)
        await writes.lock(ctx, scope)
        return writes, scope, await self._repo.list_stages(scope)

    async def _save_order(
        self,
        writes: OrganizationWrites,
        scope: OrgScope,
        stages: Sequence[StageRecord],
        ordered: Sequence[StageRecord],
        now: datetime,
    ) -> None:
        """Save the stages whose position changed."""
        old = {s.id: s.position for s in stages}
        moved = [
            replace(s, updated_at=now) for s in ordered if s.id in old and old[s.id] != s.position
        ]
        await writes.store.save_stages(scope, moved)

    async def add_stage(self, ctx: RequestContext, data: StageCreate) -> StageView:
        writes, scope, stages = await self._lock_stages(ctx)
        require_unique_name(data.name, stages)
        now = writes.clock.now()
        draft = StageRecord(
            organization_id=ctx.organization_id,
            id=new_id(),
            name=data.name,
            position=0,
            type=PipelineStageType.OPEN,
            updated_at=now,
        )
        ordered = renumbered(insert_stage(stages, draft, data.position))
        stage = next(s for s in ordered if s.id == draft.id)
        await self._save_order(writes, scope, stages, ordered, now)
        await writes.store.add_stage(scope, stage)
        await writes.record(
            ctx,
            RecordType.PIPELINE_STAGE,
            stage.id,
            AuditAction.CREATED,
            {},
            {"name": stage.name, "position": stage.position},
        )
        return _stage_view(stage)

    async def rename_stage(
        self, ctx: RequestContext, stage_id: UUID, data: StageRename
    ) -> StageView:
        writes, scope, stages = await self._lock_stages(ctx)
        stage = _stage_in(stages, stage_id)
        require_fresh(stage.updated_at, data.expected_updated_at)
        require_unique_name(data.name, stages, exclude=stage.id)
        if data.name == stage.name:
            return _stage_view(stage)
        renamed = replace(stage, name=data.name, updated_at=writes.clock.now())
        await writes.store.save_stages(scope, [renamed])
        await writes.record(
            ctx,
            RecordType.PIPELINE_STAGE,
            stage.id,
            AuditAction.UPDATED,
            {"name": stage.name},
            {"name": renamed.name},
        )
        return _stage_view(renamed)

    async def reorder_stages(self, ctx: RequestContext, data: StageOrder) -> list[StageView]:
        writes, scope, stages = await self._lock_stages(ctx)
        ordered = renumbered(reordered(stages, data.stage_ids))
        await self._save_order(writes, scope, stages, ordered, writes.clock.now())
        before = {s.id: i for i, s in enumerate(stages)}
        for stage in ordered:  # one entry per stage whose place changed
            if before[stage.id] != stage.position:
                await writes.record(
                    ctx,
                    RecordType.PIPELINE_STAGE,
                    stage.id,
                    AuditAction.UPDATED,
                    {"position": before[stage.id]},
                    {"position": stage.position},
                )
        return await self.list_stages(ctx)

    async def lock_removable_stage(self, ctx: RequestContext, stage_id: UUID) -> StageView:
        _, _, stages = await self._lock_stages(ctx)
        stage = _stage_in(stages, stage_id)
        require_open_stage(stage)
        return _stage_view(stage)

    async def remove_stage(self, ctx: RequestContext, stage_id: UUID) -> None:
        writes, scope, stages = await self._lock_stages(ctx)
        stage = _stage_in(stages, stage_id)
        require_open_stage(stage)
        await writes.store.delete_stage(scope, stage.id)
        await writes.record(
            ctx,
            RecordType.PIPELINE_STAGE,
            stage.id,
            AuditAction.DELETED,
            {"name": stage.name},
            {"name": None},
        )


def _stage_in(stages: Sequence[StageRecord], stage_id: UUID) -> StageRecord:
    stage = next((s for s in stages if s.id == stage_id), None)
    if stage is None:
        raise NotFound("Stage not found.")
    return stage
