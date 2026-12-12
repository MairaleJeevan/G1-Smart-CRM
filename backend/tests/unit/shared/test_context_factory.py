"""ContextFactory refusals and construction (LLD 1.4, 3.5.2; AUTH-10, VIS-11; R-7)."""

from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from g1crm.shared.context import (
    ActorKind,
    ContextConstructionError,
    OrganizationStatus,
    Permission,
    Role,
    UserStatus,
    ViewerScope,
)
from g1crm.shared.context_factory import ContextFactory
from g1crm.shared.errors import AuthenticationRequired
from g1crm.shared.permissions import permissions_for
from tests.factories import CORRELATION_ID, org_snapshot, principal

FACTORY = ContextFactory()


def _for_user(
    role: Role = Role.SALES_EXECUTIVE,
    *,
    status: UserStatus = UserStatus.ACTIVE,
    org_status: OrganizationStatus = OrganizationStatus.ACTIVE,
    viewer_scope: ViewerScope | None = None,
) -> object:
    return FACTORY.for_user(
        principal(role, status=status),
        frozenset(),
        viewer_scope,
        org_snapshot(org_status),
        CORRELATION_ID,
    )


@pytest.mark.parametrize("status", [UserStatus.INVITED, UserStatus.DEACTIVATED])
@pytest.mark.parametrize("role", list(Role))
def test_a_user_who_is_not_active_is_refused(role: Role, status: UserStatus) -> None:
    with pytest.raises(AuthenticationRequired) as raised:
        _for_user(role, status=status, viewer_scope=ViewerScope.ORGANIZATION)
    assert raised.value.http_status == 401


@pytest.mark.parametrize("org_status", [OrganizationStatus.SUSPENDED, OrganizationStatus.CLOSED])
@pytest.mark.parametrize("role", list(Role))
def test_a_suspended_or_closed_organization_is_refused(
    role: Role, org_status: OrganizationStatus
) -> None:
    with pytest.raises(AuthenticationRequired):
        _for_user(role, org_status=org_status, viewer_scope=ViewerScope.ORGANIZATION)


@pytest.mark.parametrize("role", [Role.SALES_MANAGER, Role.SALES_EXECUTIVE, Role.VIEWER])
def test_a_closing_organization_is_refused_for_non_admins(role: Role) -> None:
    with pytest.raises(AuthenticationRequired):
        _for_user(
            role, org_status=OrganizationStatus.CLOSING, viewer_scope=ViewerScope.ORGANIZATION
        )


def test_a_closing_organization_admits_an_org_admin() -> None:
    ctx = FACTORY.for_user(
        principal(Role.ORG_ADMIN),
        frozenset(),
        None,
        org_snapshot(OrganizationStatus.CLOSING),
        CORRELATION_ID,
    )

    assert ctx.role is Role.ORG_ADMIN


def test_every_refusal_has_the_same_message() -> None:
    messages = set()
    for kwargs in (
        {"status": UserStatus.DEACTIVATED},
        {"org_status": OrganizationStatus.SUSPENDED},
        {"org_status": OrganizationStatus.CLOSING},
    ):
        with pytest.raises(AuthenticationRequired) as raised:
            _for_user(**kwargs)
        messages.add(raised.value.message)

    assert len(messages) == 1


@pytest.mark.parametrize("role", list(Role))
def test_user_context_takes_its_permissions_from_the_map(role: Role) -> None:
    team_id = uuid4()
    members = frozenset({uuid4(), uuid4()})
    source = principal(role, team_id=team_id, timezone="Etc/GMT-5")
    scope = ViewerScope.TEAM if role is Role.VIEWER else None

    ctx = FACTORY.for_user(source, members, scope, org_snapshot(), CORRELATION_ID)

    assert ctx.permissions == permissions_for(role)
    assert ctx.actor.kind is ActorKind.USER
    assert ctx.user_id == source.user_id
    assert ctx.organization_id == source.organization_id
    assert ctx.team_id == team_id
    assert ctx.team_member_ids == members
    assert ctx.timezone == ZoneInfo("Etc/GMT-5")
    assert ctx.session_id == source.session_id
    assert ctx.correlation_id == CORRELATION_ID


def test_viewer_scope_is_kept_only_for_viewers() -> None:
    ctx = FACTORY.for_user(
        principal(Role.SALES_MANAGER),
        frozenset(),
        ViewerScope.ORGANIZATION,
        org_snapshot(),
        CORRELATION_ID,
    )

    assert ctx.viewer_scope is None


def test_a_viewer_without_viewer_scope_is_a_programming_error() -> None:
    with pytest.raises(ContextConstructionError):
        _for_user(Role.VIEWER, viewer_scope=None)


def test_system_context_holds_exactly_the_declared_permissions() -> None:
    allowed = frozenset({Permission.TASKS_SCAN_OVERDUE, Permission.NOTIFICATIONS_CREATE})
    organization_id = uuid4()

    ctx = FACTORY.for_system_job(organization_id, org_snapshot(), allowed, CORRELATION_ID)

    assert ctx.permissions == allowed
    assert ctx.actor.kind is ActorKind.SYSTEM
    assert ctx.actor.user_id is None
    assert ctx.role is None
    assert ctx.organization_id == organization_id
    assert ctx.timezone == ZoneInfo("UTC")
    assert not ctx.has(Permission.RECORD_CREATE)


def test_platform_context_requires_verified_mfa() -> None:
    with pytest.raises(AuthenticationRequired):
        FACTORY.for_platform(uuid4(), uuid4(), False, CORRELATION_ID)

    ctx = FACTORY.for_platform(uuid4(), uuid4(), True, CORRELATION_ID)
    assert ctx.mfa_verified is True


def test_an_empty_correlation_id_is_refused() -> None:
    with pytest.raises(ContextConstructionError):
        FACTORY.for_system_job(uuid4(), org_snapshot(), frozenset(), "")
