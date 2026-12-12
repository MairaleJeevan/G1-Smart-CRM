"""Test-only route to ContextFactory (LLD 1.16; R-8).

Tests build contexts here, through ``ContextFactory`` exactly as ``api.deps`` and
``worker.runner`` will, never by calling ``RequestContext(...)`` directly. This package is
outside ``src/g1crm`` and outside the T-ARCH-09 scan.
"""

from uuid import UUID, uuid4

from g1crm.shared.context import (
    OrganizationStatus,
    OrgSettingsSnapshot,
    Permission,
    PlatformContext,
    RequestContext,
    Role,
    UserStatus,
    ViewerScope,
)
from g1crm.shared.context_factory import ContextFactory, Principal
from tests.support.tzdata import ensure_test_time_zones

ensure_test_time_zones()  # only acts where the system has no IANA time-zone data

FACTORY = ContextFactory()
CORRELATION_ID = "test-correlation-id"


def org_snapshot(
    status: OrganizationStatus = OrganizationStatus.ACTIVE, *, ai_enabled: bool = True
) -> OrgSettingsSnapshot:
    return OrgSettingsSnapshot(
        currency="INR", default_country="IN", ai_enabled=ai_enabled, status=status
    )


def principal(
    role: Role = Role.SALES_EXECUTIVE,
    *,
    user_id: UUID | None = None,
    organization_id: UUID | None = None,
    status: UserStatus = UserStatus.ACTIVE,
    team_id: UUID | None = None,
    timezone: str = "UTC",
    session_id: UUID | None = None,
) -> Principal:
    return Principal(
        user_id=user_id or uuid4(),
        organization_id=organization_id or uuid4(),
        role=role,
        status=status,
        team_id=team_id,
        timezone=timezone,
        session_id=session_id or uuid4(),
    )


def user_context(
    role: Role = Role.SALES_EXECUTIVE,
    *,
    user_id: UUID | None = None,
    organization_id: UUID | None = None,
    team_id: UUID | None = None,
    team_member_ids: frozenset[UUID] = frozenset(),
    viewer_scope: ViewerScope | None = None,
    org: OrgSettingsSnapshot | None = None,
) -> RequestContext:
    if role is Role.VIEWER and viewer_scope is None:
        viewer_scope = ViewerScope.ORGANIZATION
    return FACTORY.for_user(
        principal(role, user_id=user_id, organization_id=organization_id, team_id=team_id),
        team_member_ids,
        viewer_scope,
        org or org_snapshot(),
        CORRELATION_ID,
    )


def system_context(
    allowed: frozenset[Permission] = frozenset(),
    *,
    organization_id: UUID | None = None,
    org: OrgSettingsSnapshot | None = None,
) -> RequestContext:
    return FACTORY.for_system_job(
        organization_id or uuid4(), org or org_snapshot(), allowed, CORRELATION_ID
    )


def platform_context(*, platform_user_id: UUID | None = None) -> PlatformContext:
    return FACTORY.for_platform(platform_user_id or uuid4(), uuid4(), True, CORRELATION_ID)
