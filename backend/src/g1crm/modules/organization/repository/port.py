"""The organization repository interface (LLD 1.7, 2.3.1). Async; read-only.

The organization services depend on ``OrganizationRepository``. Two implementations:

- ``memory.py``: the in-memory demo tables;
- ``sql.py``: PostgreSQL over ``organizations``, ``users``, ``teams`` and
  ``pipeline_stages`` (revision 0002).

Every method takes an ``OrgScope`` with ``OrgScopePurpose.ORGANIZATION_CONFIG``. Reads of
user data also take ``visible``, the caller's ``VisibilityScope``, with no default: a user is
returned only if ``visible`` covers them (D3-16). The exceptions are named for what they
return: ``team_members`` (TEAM-API-02; the service checks the team first) and
``manager_names`` (TEAM-API-01: every user sees each team's manager).
"""

from collections.abc import Mapping
from typing import Protocol
from uuid import UUID

from g1crm.modules.organization.domain.records import (
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, VisibilityScope


def require_organization_config(scope: OrgScope, visible: VisibilityScope | None = None) -> None:
    """Refuse a wrong purpose, and a visibility scope of another organization."""
    if not isinstance(scope, OrgScope) or scope.purpose is not OrgScopePurpose.ORGANIZATION_CONFIG:
        raise ScopeViolation("Organization data needs OrgScopePurpose.ORGANIZATION_CONFIG.")
    if visible is not None and visible.organization_id != scope.organization_id:
        raise ScopeViolation("The visibility scope belongs to another organization.")


class OrganizationRepository(Protocol):
    async def get_organization(self, scope: OrgScope) -> OrganizationRecord | None: ...

    async def list_users(
        self, scope: OrgScope, visible: VisibilityScope, *, active_only: bool
    ) -> list[UserRecord]:
        """Visible users by name, then ID."""
        ...

    async def get_user(
        self, scope: OrgScope, visible: VisibilityScope, user_id: UUID
    ) -> UserRecord | None: ...

    async def user_names(
        self, scope: OrgScope, visible: VisibilityScope, user_ids: frozenset[UUID]
    ) -> Mapping[UUID, str]:
        """Names of the requested users that are visible, whatever their status. Reads no
        other user field. IDs that are unknown or not visible are left out."""
        ...

    async def team_member_ids(
        self, scope: OrgScope, visible: VisibilityScope, team_id: UUID
    ) -> frozenset[UUID]: ...

    async def list_teams(self, scope: OrgScope) -> list[TeamRecord]:
        """By name, then ID."""
        ...

    async def get_team(self, scope: OrgScope, team_id: UUID) -> TeamRecord | None: ...

    async def team_members(
        self, scope: OrgScope, team_id: UUID, *, active_only: bool
    ) -> list[UserRecord]:
        """By name, then ID. The caller must have checked access to the team."""
        ...

    async def manager_names(self, scope: OrgScope) -> Mapping[UUID, str]:
        """Names of team managers only, by user ID."""
        ...

    async def member_counts(self, scope: OrgScope) -> Mapping[UUID, int]:
        """Members of each team by team ID; a team without members is left out."""
        ...

    async def list_stages(self, scope: OrgScope) -> list[StageRecord]:
        """In ``position`` order (OPP-01)."""
        ...

    async def get_stage(self, scope: OrgScope, stage_id: UUID) -> StageRecord | None: ...


__all__ = ["OrganizationRepository", "require_organization_config"]
