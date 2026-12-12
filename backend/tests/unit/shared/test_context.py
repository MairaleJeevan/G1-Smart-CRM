"""Context types (LLD 1.4; X-4, R-7, R-8)."""

import dataclasses
from uuid import uuid4

import pytest

from g1crm.shared.context import (
    _FACTORY_GUARD,
    Actor,
    ActorKind,
    ContextConstructionError,
    OrganizationStatus,
    Permission,
    PlatformContext,
    RequestContext,
    Role,
    UserStatus,
    ViewerScope,
)
from g1crm.shared.context_factory import Principal
from g1crm.shared.errors import PermissionDenied
from tests.factories import org_snapshot, platform_context, system_context, user_context

FRD_PERMISSIONS = {
    "record.create",
    "record.edit",
    "record.assign",
    "record.archive",
    "lead.convert",
    "person.erase",
    "report.performance",
    "data.import",
    "data.export",
    "ai.score",
    "ai.followup",
    "ai.assistant",
    "org.administer",
    "audit.view",
}
R7_PERMISSIONS = {
    "leads.read_scoring_input",
    "leads.record_score",
    "leads.expire_scoring",
    "tasks.scan_overdue",
    "notifications.create",
    "notifications.purge",
    "ai.apply_retention",
    "dataio.purge_files",
    "ai.release_reservations",
    "identity.issue_token",
    "organization.read_recipient",
}


def _fields(cls: type) -> set[str]:
    return {field.name for field in dataclasses.fields(cls)}


def test_permission_values_are_the_frd_list_plus_the_r7_system_permissions() -> None:
    assert {permission.value for permission in Permission} == FRD_PERMISSIONS | R7_PERMISSIONS


def test_actor_kind_has_only_user_and_system() -> None:
    """R-16 (``AUTHENTICATION``) is a Section 4 draft and is not implemented."""
    assert {kind.value for kind in ActorKind} == {"user", "system"}


def test_existing_enums_are_unchanged() -> None:
    assert [r.value for r in Role] == ["org_admin", "sales_manager", "sales_executive", "viewer"]
    assert [s.value for s in ViewerScope] == ["organization", "team"]
    assert [s.value for s in OrganizationStatus] == ["active", "suspended", "closing", "closed"]
    assert [s.value for s in UserStatus] == ["invited", "active", "deactivated"]


@pytest.mark.parametrize("cls", [RequestContext, Principal])
def test_no_locale_field_x4(cls: type) -> None:
    assert "locale" not in _fields(cls)
    assert not hasattr(cls, "locale")


def test_request_context_has_the_lld_fields() -> None:
    assert _fields(RequestContext) == {
        "organization_id",
        "actor",
        "role",
        "team_id",
        "team_member_ids",
        "viewer_scope",
        "permissions",
        "timezone",
        "org",
        "session_id",
        "correlation_id",
    }


@pytest.mark.parametrize("cls", [RequestContext, PlatformContext, Actor, Principal])
def test_contexts_are_frozen_and_use_slots(cls: type) -> None:
    params = cls.__dataclass_params__  # type: ignore[attr-defined]
    assert params.frozen
    assert "__slots__" in cls.__dict__


def test_a_context_cannot_be_changed() -> None:
    ctx = user_context(Role.ORG_ADMIN)

    with pytest.raises(dataclasses.FrozenInstanceError):
        ctx.role = Role.VIEWER  # type: ignore[misc]


def _context_kwargs() -> dict[str, object]:
    return {
        "organization_id": uuid4(),
        "actor": Actor(kind=ActorKind.USER, user_id=uuid4()),
        "role": Role.ORG_ADMIN,
        "team_id": None,
        "team_member_ids": frozenset(),
        "viewer_scope": None,
        "permissions": frozenset(),
        "timezone": user_context().timezone,
        "org": org_snapshot(),
        "session_id": uuid4(),
        "correlation_id": "c",
    }


@pytest.mark.parametrize("guard", [None, object(), "guard"])
def test_guard_refuses_construction_outside_the_factory(guard: object) -> None:
    """Safeguard test only: the guard catches accidents and is not a security boundary."""
    with pytest.raises(ContextConstructionError):
        RequestContext(**_context_kwargs(), _guard=guard)  # type: ignore[arg-type]
    with pytest.raises(ContextConstructionError):
        PlatformContext(
            platform_user_id=uuid4(),
            mfa_verified=True,
            session_id=uuid4(),
            correlation_id="c",
            _guard=guard,
        )


def test_guard_must_be_given() -> None:
    with pytest.raises(TypeError):
        RequestContext(**_context_kwargs())  # type: ignore[arg-type]


def test_replace_cannot_copy_a_context_without_the_guard() -> None:
    with pytest.raises(ValueError, match="InitVar"):
        dataclasses.replace(user_context(Role.VIEWER), role=Role.ORG_ADMIN)  # type: ignore[call-arg]


def test_a_system_context_with_user_attributes_is_refused() -> None:
    kwargs = _context_kwargs()
    kwargs["actor"] = Actor(kind=ActorKind.SYSTEM, user_id=None)
    with pytest.raises(ContextConstructionError):
        RequestContext(**kwargs, _guard=_FACTORY_GUARD)  # type: ignore[arg-type]


def test_a_user_context_needs_a_role() -> None:
    kwargs = _context_kwargs()
    kwargs["role"] = None
    with pytest.raises(ContextConstructionError):
        RequestContext(**kwargs, _guard=_FACTORY_GUARD)  # type: ignore[arg-type]


def test_permissions_must_be_a_frozenset_of_permissions() -> None:
    kwargs = _context_kwargs()
    kwargs["permissions"] = {"record.create"}
    with pytest.raises(ContextConstructionError):
        RequestContext(**kwargs, _guard=_FACTORY_GUARD)  # type: ignore[arg-type]


def test_user_id_raises_for_a_system_actor() -> None:
    ctx = system_context()

    with pytest.raises(ContextConstructionError):
        _ = ctx.user_id


def test_user_id_is_the_actor_for_a_user() -> None:
    user_id = uuid4()

    assert user_context(user_id=user_id).user_id == user_id


@pytest.mark.parametrize("permission", list(Permission))
def test_permissions_deny_by_default(permission: Permission) -> None:
    ctx = system_context(frozenset())

    assert not ctx.has(permission)
    with pytest.raises(PermissionDenied) as raised:
        ctx.require(permission)
    assert raised.value.code == "permission_denied"


def test_require_passes_for_a_held_permission() -> None:
    ctx = system_context(frozenset({Permission.TASKS_SCAN_OVERDUE}))

    assert ctx.has(Permission.TASKS_SCAN_OVERDUE)
    ctx.require(Permission.TASKS_SCAN_OVERDUE)


def test_platform_context_is_not_a_request_context() -> None:
    ctx = platform_context()

    assert not isinstance(ctx, RequestContext)
    assert not hasattr(ctx, "require")
    assert not hasattr(ctx, "organization_id")
