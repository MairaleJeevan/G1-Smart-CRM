"""Role -> permission map against FRD §4.1 (LLD 3.5.4). Acceptance criterion 6."""

import pytest

from g1crm.shared.context import Permission, Role
from g1crm.shared.permissions import (
    ROLE_PERMISSIONS,
    SYSTEM_JOB_PERMISSIONS,
    permissions_for,
)

# Copied from FRD §4.1 / LLD 3.5.4. Columns: Org Admin, Sales Manager, Sales Executive, Viewer.
FRD_MATRIX: dict[str, tuple[bool, bool, bool, bool]] = {
    "record.create": (True, True, True, False),
    "record.edit": (True, True, True, False),
    "record.assign": (True, True, True, False),
    "record.archive": (True, True, False, False),
    "lead.convert": (True, True, True, False),
    "person.erase": (True, False, False, False),
    "report.performance": (True, True, False, False),
    "data.import": (True, True, False, False),
    "data.export": (True, True, False, False),
    "ai.score": (True, True, True, False),
    "ai.followup": (True, True, True, False),
    "ai.assistant": (True, True, True, True),
    "org.administer": (True, False, False, False),
    "audit.view": (True, False, False, False),
}
ROLES = (Role.ORG_ADMIN, Role.SALES_MANAGER, Role.SALES_EXECUTIVE, Role.VIEWER)

CASES = [
    pytest.param(role, Permission(value), granted[index], id=f"{role.value}-{value}")
    for value, granted in FRD_MATRIX.items()
    for index, role in enumerate(ROLES)
]


@pytest.mark.parametrize(("role", "permission", "granted"), CASES)
def test_permission_matrix_row(role: Role, permission: Permission, granted: bool) -> None:
    assert (permission in permissions_for(role)) is granted


@pytest.mark.parametrize("role", ROLES)
def test_each_role_set_equals_the_frd_column(role: Role) -> None:
    index = ROLES.index(role)
    expected = {Permission(value) for value, row in FRD_MATRIX.items() if row[index]}

    assert permissions_for(role) == expected


def test_the_matrix_covers_every_role_permission() -> None:
    assert {Permission(value) for value in FRD_MATRIX} == ROLE_PERMISSIONS


@pytest.mark.parametrize("permission", sorted(SYSTEM_JOB_PERMISSIONS))
@pytest.mark.parametrize("role", ROLES)
def test_system_job_permissions_are_granted_to_no_role(role: Role, permission: Permission) -> None:
    assert permission not in permissions_for(role)


def test_system_job_permissions_are_the_eleven_r7_names() -> None:
    assert len(SYSTEM_JOB_PERMISSIONS) == 11
    assert not SYSTEM_JOB_PERMISSIONS & ROLE_PERMISSIONS


def test_role_sets_are_immutable() -> None:
    assert all(isinstance(permissions_for(role), frozenset) for role in ROLES)


def test_unknown_role_has_no_default() -> None:
    with pytest.raises(KeyError):
        permissions_for("platform_admin")  # type: ignore[arg-type]
