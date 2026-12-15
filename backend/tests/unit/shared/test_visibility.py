"""Visibility per role and the three R-3 paths (LLD 1.6, 2.15 R-3/R-7; FRD VIS-02 to VIS-06).

Includes the unit forms of T-ISO-05, T-ISO-06 and T-ISO-07, and the RB-03 / PD-7 isolation
(roadmap 4.1.10): no test here asserts either interpretation of RB-03.
"""

from uuid import UUID, uuid4

import pytest

from g1crm.shared.context import Permission, RequestContext, Role, ViewerScope
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.visibility import (
    RB03_PD7,
    OrgScope,
    OrgScopePurpose,
    ScopeKind,
    ScopeRule,
    UndecidedVisibilityRule,
    VisibilityPolicy,
    VisibilityScope,
    activity_visible,
    related_visible,
    task_visible,
)
from tests.factories import system_context, user_context

POLICY = VisibilityPolicy()
ME = uuid4()
TEAMMATE = uuid4()
OUTSIDER = uuid4()
TEAM = uuid4()
RELATED_TYPES = ("lead", "customer", "contact", "opportunity")


def scope(
    role: Role, viewer_scope: ViewerScope | None = None, *, team: bool = True
) -> VisibilityScope:
    return POLICY.scope_for(ctx(role, viewer_scope, team=team))


def ctx(
    role: Role, viewer_scope: ViewerScope | None = None, *, team: bool = True
) -> RequestContext:
    return user_context(
        role,
        user_id=ME,
        team_id=TEAM if team else None,
        team_member_ids=frozenset({TEAMMATE}) if team else frozenset(),
        viewer_scope=viewer_scope,
    )


# ---------------------------------------------------------------- scope_for per role


def test_org_admin_sees_the_organization() -> None:
    result = scope(Role.ORG_ADMIN)

    assert result.kind is ScopeKind.ORGANIZATION
    assert result.read_only is False
    assert result.assignee_id == ME


def test_sales_manager_sees_team_and_self_and_unassigned_leads() -> None:
    result = scope(Role.SALES_MANAGER)

    assert result.kind is ScopeKind.OWNERS
    assert result.owner_ids == {ME, TEAMMATE}
    assert result.include_unassigned_leads is True
    assert result.read_only is False


def test_sales_executive_sees_own_and_unassigned_leads() -> None:
    result = scope(Role.SALES_EXECUTIVE)

    assert result.kind is ScopeKind.OWNERS
    assert result.owner_ids == {ME}
    assert result.include_unassigned_leads is True


def test_viewer_with_organization_scope_sees_everything_read_only() -> None:
    result = scope(Role.VIEWER, ViewerScope.ORGANIZATION)

    assert result.kind is ScopeKind.ORGANIZATION
    assert result.read_only is True


def test_viewer_with_team_scope_sees_the_team_read_only() -> None:
    result = scope(Role.VIEWER, ViewerScope.TEAM)

    assert result.kind is ScopeKind.OWNERS
    assert result.owner_ids == {TEAMMATE}
    assert result.include_unassigned_leads is False
    assert result.read_only is True


def test_viewer_with_team_scope_and_no_team_sees_nothing_vis05() -> None:
    result = scope(Role.VIEWER, ViewerScope.TEAM, team=False)

    assert result.kind is ScopeKind.NONE
    assert result.owner_ids == frozenset()
    assert result.read_only is True
    for related_type in RELATED_TYPES:
        for owner in (ME, TEAMMATE, OUTSIDER, None):
            assert not related_visible(result, related_type, owner)


def test_scope_carries_the_context_organization() -> None:
    context = ctx(Role.SALES_EXECUTIVE)

    assert POLICY.scope_for(context).organization_id == context.organization_id


def test_a_system_context_has_no_user_visibility_scope_r7() -> None:
    with pytest.raises(PermissionDenied):
        POLICY.scope_for(system_context(frozenset({Permission.TASKS_SCAN_OVERDUE})))


@pytest.mark.parametrize("purpose", list(OrgScopePurpose))
def test_org_scope_names_its_purpose(purpose: OrgScopePurpose) -> None:
    context = ctx(Role.ORG_ADMIN)

    assert POLICY.org_scope(context, purpose) == OrgScope(context.organization_id, purpose)


def test_org_scope_purposes_are_the_lld_list_and_the_two_approved_in_f6() -> None:
    assert {p.value for p in OrgScopePurpose} == {
        "organization_config",
        "duplicate_check",
        "system_job",
        "audit_read",
        "usage_metering",
        "linked_record_label",  # Project Owner decision, F6 Part 2
        "linked_record_integrity",
    }


def test_scope_rule_has_the_lld_fields() -> None:
    rule = ScopeRule(
        owner_column="owner_id",
        unassigned_is_lead=True,
        related_owner_column=None,
        related_type_column=None,
        assignee_column=None,
    )

    assert rule.owner_column == "owner_id"


# ---------------------------------------------------------------- related records (VIS-03..05)


@pytest.mark.parametrize("related_type", RELATED_TYPES)
def test_owned_records_follow_owner_ids(related_type: str) -> None:
    manager = scope(Role.SALES_MANAGER)
    executive = scope(Role.SALES_EXECUTIVE)

    assert related_visible(manager, related_type, TEAMMATE)
    assert related_visible(manager, related_type, ME)
    assert not related_visible(manager, related_type, OUTSIDER)
    assert related_visible(executive, related_type, ME)
    assert not related_visible(executive, related_type, TEAMMATE)


def test_unassigned_records_are_visible_only_when_they_are_leads() -> None:
    executive = scope(Role.SALES_EXECUTIVE)

    assert related_visible(executive, "lead", None)
    for related_type in ("customer", "contact", "opportunity"):
        assert not related_visible(executive, related_type, None)
    assert not related_visible(scope(Role.VIEWER, ViewerScope.TEAM), "lead", None)


# ---------------------------------------------------------------- tasks: R-3 paths 1 and 2


def _task(
    scope_: VisibilityScope, *, related: tuple[str, UUID | None] | None, assignee: UUID | None
) -> bool:
    related_type, related_owner = related if related else (None, None)
    return task_visible(
        scope_, related_type=related_type, related_owner_id=related_owner, assignee_id=assignee
    )


def test_task_path_1_follows_the_related_record() -> None:
    manager = scope(Role.SALES_MANAGER)

    assert _task(manager, related=("customer", TEAMMATE), assignee=OUTSIDER)
    assert not _task(manager, related=("customer", OUTSIDER), assignee=OUTSIDER)


def test_task_path_2_assigned_to_me_vis02_aud13() -> None:
    executive = scope(Role.SALES_EXECUTIVE)

    assert _task(executive, related=("customer", OUTSIDER), assignee=ME)
    assert _task(executive, related=None, assignee=ME)


def test_standalone_task_t_iso_05_unit_form() -> None:
    """Visible to Org Admin, organization-scope Viewer and assignee; not to the Manager (FC-1)."""
    assignee = TEAMMATE
    standalone: dict[str, object] = {"related": None, "assignee": assignee}

    assert _task(scope(Role.ORG_ADMIN), **standalone)  # type: ignore[arg-type]
    assert _task(scope(Role.VIEWER, ViewerScope.ORGANIZATION), **standalone)  # type: ignore[arg-type]
    assignee_scope = POLICY.scope_for(user_context(Role.SALES_EXECUTIVE, user_id=assignee))
    assert _task(assignee_scope, **standalone)  # type: ignore[arg-type]
    assert not _task(scope(Role.SALES_MANAGER), **standalone)  # type: ignore[arg-type]
    assert not _task(scope(Role.VIEWER, ViewerScope.TEAM), **standalone)  # type: ignore[arg-type]


def test_tasks_on_unassigned_leads_t_iso_07_unit_form() -> None:
    for role in (Role.SALES_MANAGER, Role.SALES_EXECUTIVE):
        assert _task(scope(role), related=("lead", None), assignee=OUTSIDER)
        assert not _task(scope(role), related=("customer", None), assignee=OUTSIDER)


def test_a_standalone_task_assigned_to_nobody_is_hidden_from_owner_scopes() -> None:
    assert not _task(scope(Role.SALES_EXECUTIVE), related=None, assignee=None)


# ---------------------------------------------------------------- activities: R-3 path 3


def test_activities_are_never_visible_through_assignment_t_iso_06_unit_form() -> None:
    executive = scope(Role.SALES_EXECUTIVE)

    assert executive.assignee_id == ME
    assert not activity_visible(executive, related_type="customer", related_owner_id=OUTSIDER)
    assert activity_visible(executive, related_type="customer", related_owner_id=ME)
    assert activity_visible(executive, related_type="lead", related_owner_id=None)


def test_activities_for_an_empty_viewer_scope_are_not_visible() -> None:
    empty = scope(Role.VIEWER, ViewerScope.TEAM, team=False)

    assert not activity_visible(empty, related_type="customer", related_owner_id=ME)


# ---------------------------------------------------------------- RB-03 / PD-7 isolation


def test_rb03_pd7_viewer_scope_none_task_assigned_to_them_is_refused() -> None:
    """RB-03/PD-7 undecided: the case fails closed with neither a grant nor a denial."""
    empty = scope(Role.VIEWER, ViewerScope.TEAM, team=False)

    for related in (None, ("customer", OUTSIDER), ("lead", None)):
        with pytest.raises(UndecidedVisibilityRule) as raised:
            _task(empty, related=related, assignee=ME)
        assert raised.value.decision == RB03_PD7 == "RB-03/PD-7"


def test_rb03_pd7_refusal_is_not_a_client_error() -> None:
    from g1crm.shared.errors import G1Error

    assert not issubclass(UndecidedVisibilityRule, G1Error)


def test_rb03_pd7_condition_matches_no_other_combination() -> None:
    empty = scope(Role.VIEWER, ViewerScope.TEAM, team=False)
    # Same Viewer, task not assigned to them: ordinary VIS-05 "sees nothing".
    assert not _task(empty, related=None, assignee=OUTSIDER)
    assert not _task(empty, related=("customer", ME), assignee=None)
    # Every other role and Viewer scope with a task assigned to the user: no refusal.
    others = [
        scope(Role.ORG_ADMIN),
        scope(Role.SALES_MANAGER),
        scope(Role.SALES_EXECUTIVE),
        scope(Role.VIEWER, ViewerScope.ORGANIZATION),
        scope(Role.VIEWER, ViewerScope.TEAM),
    ]
    for other in others:
        _task(other, related=None, assignee=ME)  # must not raise
    # Activities never take the assignment path, so they never reach the refusal.
    assert not activity_visible(empty, related_type="customer", related_owner_id=None)
