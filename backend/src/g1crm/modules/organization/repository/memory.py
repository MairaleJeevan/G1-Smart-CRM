"""In-memory organization, user directory, teams and pipeline stages. **Demo only**.

The async methods match ``port.OrganizationRepository``. Changes go through
``memory_writes.py``; the demo has no route for them, because invitations and sessions
(FRD AUTH-09, ORG-02) are blocked until F4b/F5.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from uuid import UUID

from g1crm.modules.organization.domain.records import (
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.modules.organization.repository.port import require_organization_config
from g1crm.shared.context import UserStatus
from g1crm.shared.inmemory import InMemoryTable
from g1crm.shared.visibility import OrgScope, ScopeKind, VisibilityScope


def _covers(visible: VisibilityScope, user_id: UUID) -> bool:
    if visible.kind is ScopeKind.ORGANIZATION:
        return True
    return visible.kind is ScopeKind.OWNERS and user_id in visible.owner_ids


def _by_name(users: Iterable[UserRecord]) -> list[UserRecord]:
    return sorted(users, key=lambda u: (u.full_name.lower(), u.id))


class OrganizationTables:
    def __init__(
        self,
        users: Iterable[UserRecord],
        teams: Iterable[TeamRecord],
        stages: Iterable[StageRecord],
        organizations: Iterable[OrganizationRecord] = (),
    ) -> None:
        self.users = InMemoryTable(users)
        self.teams = InMemoryTable(teams)
        self.stages = InMemoryTable(stages)
        self.organizations = {o.id: o for o in organizations}

    def snapshot(self) -> tuple[object, ...]:
        return (
            self.users.snapshot(),
            self.teams.snapshot(),
            self.stages.snapshot(),
            dict(self.organizations),
        )

    def restore(self, snapshot: tuple[object, ...]) -> None:
        users, teams, stages, organizations = snapshot
        self.users.restore(users)  # type: ignore[arg-type]
        self.teams.restore(teams)  # type: ignore[arg-type]
        self.stages.restore(stages)  # type: ignore[arg-type]
        self.organizations = dict(organizations)  # type: ignore[call-overload]

    def _visible_users(self, scope: OrgScope, visible: VisibilityScope) -> list[UserRecord]:
        require_organization_config(scope, visible)
        return [u for u in self.users.rows(scope.organization_id) if _covers(visible, u.id)]

    async def get_organization(self, scope: OrgScope) -> OrganizationRecord | None:
        require_organization_config(scope)
        return self.organizations.get(scope.organization_id)

    async def list_users(
        self, scope: OrgScope, visible: VisibilityScope, *, active_only: bool
    ) -> list[UserRecord]:
        return _by_name(
            u
            for u in self._visible_users(scope, visible)
            if not active_only or u.status is UserStatus.ACTIVE
        )

    async def get_user(
        self, scope: OrgScope, visible: VisibilityScope, user_id: UUID
    ) -> UserRecord | None:
        return next((u for u in self._visible_users(scope, visible) if u.id == user_id), None)

    async def user_names(
        self, scope: OrgScope, visible: VisibilityScope, user_ids: frozenset[UUID]
    ) -> Mapping[UUID, str]:
        return {u.id: u.full_name for u in self._visible_users(scope, visible) if u.id in user_ids}

    async def team_member_ids(
        self, scope: OrgScope, visible: VisibilityScope, team_id: UUID
    ) -> frozenset[UUID]:
        return frozenset(u.id for u in self._visible_users(scope, visible) if u.team_id == team_id)

    async def list_teams(self, scope: OrgScope) -> list[TeamRecord]:
        require_organization_config(scope)
        return sorted(self.teams.rows(scope.organization_id), key=lambda t: (t.name.lower(), t.id))

    async def get_team(self, scope: OrgScope, team_id: UUID) -> TeamRecord | None:
        require_organization_config(scope)
        return self.teams.get(scope.organization_id, team_id)

    async def team_members(
        self, scope: OrgScope, team_id: UUID, *, active_only: bool
    ) -> list[UserRecord]:
        require_organization_config(scope)
        return _by_name(
            u
            for u in self.users.rows(scope.organization_id)
            if u.team_id == team_id and (not active_only or u.status is UserStatus.ACTIVE)
        )

    async def manager_names(self, scope: OrgScope) -> Mapping[UUID, str]:
        require_organization_config(scope)
        managers = {t.manager_id for t in self.teams.rows(scope.organization_id)}
        return {
            u.id: u.full_name for u in self.users.rows(scope.organization_id) if u.id in managers
        }

    async def member_counts(self, scope: OrgScope) -> Mapping[UUID, int]:
        require_organization_config(scope)
        return Counter(
            u.team_id for u in self.users.rows(scope.organization_id) if u.team_id is not None
        )

    async def list_stages(self, scope: OrgScope) -> list[StageRecord]:
        require_organization_config(scope)
        return sorted(self.stages.rows(scope.organization_id), key=lambda s: (s.position, s.id))

    async def get_stage(self, scope: OrgScope, stage_id: UUID) -> StageRecord | None:
        require_organization_config(scope)
        return self.stages.get(scope.organization_id, stage_id)
