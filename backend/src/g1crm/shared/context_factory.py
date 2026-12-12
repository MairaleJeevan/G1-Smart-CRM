"""ContextFactory: the only place contexts are built (LLD 1.4, 1.5, 3.5.2; R-8).

Callers (R-8, enforced by the import-linter contract and T-ARCH-09): ``g1crm.api.deps``,
``g1crm.worker.runner`` and the test-only route in ``tests/factories``. Every input is
authoritative state loaded from the database for this request or job run; nothing here takes
request input.

Refinement X-4: ``Principal`` has no ``locale`` (``users`` has no locale column, LLD 2.3.1).
"""

from dataclasses import dataclass
from typing import Final
from uuid import UUID
from zoneinfo import ZoneInfo

from g1crm.shared.context import (
    _FACTORY_GUARD,
    Actor,
    ActorKind,
    ContextConstructionError,
    OrganizationStatus,
    OrgSettingsSnapshot,
    Permission,
    PlatformContext,
    RequestContext,
    Role,
    UserStatus,
    ViewerScope,
)
from g1crm.shared.errors import AuthenticationRequired
from g1crm.shared.permissions import permissions_for

# One fixed message for every refusal: the response never says which check failed.
_NOT_AUTHENTICATED: Final = "Authentication required."

# The LLD gives System jobs no time zone; they act in UTC. Resolved on use, like a user's
# zone: ZoneInfo needs the IANA database (the OS, or the tzdata package on Windows).
_SYSTEM_TIMEZONE_KEY: Final = "UTC"


@dataclass(frozen=True, slots=True)
class Principal:
    """Authoritative user state, loaded from the database for this request."""

    user_id: UUID
    organization_id: UUID
    role: Role
    status: UserStatus
    team_id: UUID | None
    timezone: str
    session_id: UUID | None


class ContextFactory:
    """The only place contexts are built. Callers: g1crm.api.deps, g1crm.worker.runner, tests."""

    def for_user(
        self,
        principal: Principal,
        team_member_ids: frozenset[UUID],
        viewer_scope: ViewerScope | None,
        org: OrgSettingsSnapshot,
        correlation_id: str,
    ) -> RequestContext:
        """Build a user context.

        Refuses with ``AuthenticationRequired`` (401; LLD 3.4, 3.5.2 step 3; AUTH-10, VIS-11):
        a user who is not active; a suspended or closed organization; a closing organization
        for anyone but an Org Admin.
        """
        if principal.status is not UserStatus.ACTIVE:
            raise AuthenticationRequired(_NOT_AUTHENTICATED)
        # Allow-list, not deny-list: any status other than these two is refused.
        org_allows_login = org.status is OrganizationStatus.ACTIVE or (
            org.status is OrganizationStatus.CLOSING and principal.role is Role.ORG_ADMIN
        )
        if not org_allows_login:
            raise AuthenticationRequired(_NOT_AUTHENTICATED)

        if principal.role is Role.VIEWER:
            if viewer_scope is None:
                raise ContextConstructionError("A Viewer context needs the viewer scope.")
            stored_scope: ViewerScope | None = viewer_scope
        else:
            stored_scope = None  # viewer scope applies to Viewers only

        return RequestContext(
            organization_id=principal.organization_id,
            actor=Actor(kind=ActorKind.USER, user_id=principal.user_id),
            role=principal.role,
            team_id=principal.team_id,
            team_member_ids=frozenset(team_member_ids),
            viewer_scope=stored_scope,
            permissions=permissions_for(principal.role),
            timezone=ZoneInfo(principal.timezone),
            org=org,
            session_id=principal.session_id,
            correlation_id=correlation_id,
            _guard=_FACTORY_GUARD,
        )

    def for_system_job(
        self,
        organization_id: UUID,
        org: OrgSettingsSnapshot,
        allowed: frozenset[Permission],
        correlation_id: str,
    ) -> RequestContext:
        """Build a System context holding only the permissions its job type declares (R-7)."""
        return RequestContext(
            organization_id=organization_id,
            actor=Actor(kind=ActorKind.SYSTEM, user_id=None),
            role=None,
            team_id=None,
            team_member_ids=frozenset(),
            viewer_scope=None,
            permissions=frozenset(allowed),
            timezone=ZoneInfo(_SYSTEM_TIMEZONE_KEY),
            org=org,
            session_id=None,
            correlation_id=correlation_id,
            _guard=_FACTORY_GUARD,
        )

    def for_platform(
        self,
        platform_user_id: UUID,
        session_id: UUID,
        mfa_verified: bool,
        correlation_id: str,
    ) -> PlatformContext:
        """Build a Super Admin context. Refuses (401) without verified MFA (LLD 3.5.2 step 4)."""
        if mfa_verified is not True:
            raise AuthenticationRequired(_NOT_AUTHENTICATED)
        return PlatformContext(
            platform_user_id=platform_user_id,
            mfa_verified=True,
            session_id=session_id,
            correlation_id=correlation_id,
            _guard=_FACTORY_GUARD,
        )
