"""Visibility scopes (LLD 1.6) with the task and activity paths of refinement R-3.

Pure: no I/O. ``VisibilityPolicy`` turns a ``RequestContext`` into a scope; the predicates
``related_visible``, ``task_visible`` and ``activity_visible`` state R-3 in Python. The
scoped repositories of F2 apply the same rules in SQL and are tested against these.

Decisions carried here:

- R-3 replaces the single 1.6 task formula: three separate paths. FC-1 is not adopted, so a
  Sales Manager does not see a standalone task assigned to a team member.
- R-7 replaces ``SYSTEM -> ORGANIZATION``: a System context has no user visibility scope.
  ``scope_for`` refuses it; each job type declares its own scope (worker registry, F7).
- RB-03 / PD-7 is undecided: for a Viewer whose scope is ``NONE``, a task assigned to them
  is neither granted nor denied. ``task_visible`` raises ``UndecidedVisibilityRule``
  (fail-closed: the caller gets no answer at all). Replace it once the Project Owner decides.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from g1crm.shared.context import ActorKind, RequestContext, Role, ViewerScope
from g1crm.shared.errors import PermissionDenied

LEAD_RELATED_TYPE: Final = "lead"

_NO_USER_SCOPE_MESSAGE: Final = "This action is not allowed."


class ScopeKind(StrEnum):
    ORGANIZATION = "organization"  # Org Admin; Viewer with organization scope
    OWNERS = "owners"  # Manager (team), Executive (self), Viewer with team scope
    NONE = "none"  # Viewer with team scope but no team


@dataclass(frozen=True, slots=True)
class VisibilityScope:
    """Which records a context may see. Required by every repository read of CRM records."""

    organization_id: UUID
    kind: ScopeKind
    owner_ids: frozenset[UUID]  # used when kind == OWNERS
    include_unassigned_leads: bool  # Managers and Executives (VIS-03, VIS-04)
    assignee_id: UUID | None  # tasks assigned to the user are always visible (VIS-02)
    read_only: bool  # Viewers


class OrgScopePurpose(StrEnum):
    """The only reasons to query a whole organization without record visibility."""

    ORGANIZATION_CONFIG = "organization_config"  # settings, stages, teams, user directory
    DUPLICATE_CHECK = "duplicate_check"  # FRD LEAD-07 / Decision D9
    SYSTEM_JOB = "system_job"  # retention, overdue scan, closure
    AUDIT_READ = "audit_read"  # Org Admin audit trail
    USAGE_METERING = "usage_metering"  # AI usage counters
    # Project Owner decision (F6 Part 2). Neither ever returns a record (``LINKED_PURPOSES``).
    LINKED_RECORD_LABEL = "linked_record_label"  # VIS-09: name one linked record
    LINKED_RECORD_INTEGRITY = "linked_record_integrity"  # AUD-11, CUST-06: yes or no


# ``OrgRepository`` refuses a record query for these: only a label or a yes/no answer.
LINKED_PURPOSES: Final = frozenset(
    {OrgScopePurpose.LINKED_RECORD_LABEL, OrgScopePurpose.LINKED_RECORD_INTEGRITY}
)


@dataclass(frozen=True, slots=True)
class OrgScope:
    organization_id: UUID
    purpose: OrgScopePurpose


@dataclass(frozen=True, slots=True)
class ScopeRule:
    """How a table maps to visibility. Declared once per scoped repository."""

    owner_column: str | None  # e.g. "owner_id"
    unassigned_is_lead: bool  # leads: owner NULL means unassigned lead
    related_owner_column: str | None  # tasks/activities: denormalized owner of related record
    related_type_column: str | None  # tasks/activities: related record type
    assignee_column: str | None  # tasks: assignee_id


class UndecidedVisibilityRule(RuntimeError):
    """A visibility case whose rule the Project Owner has not decided yet.

    Not a ``G1Error``: it never maps to a client response. It marks a pending decision and
    fails closed, granting nothing and denying nothing.
    """

    def __init__(self, decision: str) -> None:
        super().__init__(decision)
        self.decision = decision


# RB-03 / PD-7: Viewer with scope NONE, task assigned to them (LLD 2.15 R-3; 2.11.3 PD-7).
RB03_PD7: Final = "RB-03/PD-7"


class VisibilityPolicy:
    def scope_for(self, ctx: RequestContext) -> VisibilityScope:
        """The record visibility of a user context (LLD 1.6, R-3, FRD VIS-02 to VIS-05).

        Raises ``PermissionDenied`` for a System context (R-7: no organization-wide default).
        """
        if ctx.actor.kind is not ActorKind.USER or ctx.role is None:
            raise PermissionDenied(_NO_USER_SCOPE_MESSAGE)
        user_id = ctx.user_id

        def scope(
            kind: ScopeKind,
            owner_ids: frozenset[UUID] = frozenset(),
            *,
            unassigned_leads: bool = False,
            read_only: bool = False,
        ) -> VisibilityScope:
            return VisibilityScope(
                organization_id=ctx.organization_id,
                kind=kind,
                owner_ids=owner_ids,
                include_unassigned_leads=unassigned_leads,
                assignee_id=user_id,
                read_only=read_only,
            )

        match ctx.role:
            case Role.ORG_ADMIN:
                return scope(ScopeKind.ORGANIZATION)
            case Role.SALES_MANAGER:
                return scope(
                    ScopeKind.OWNERS, ctx.team_member_ids | {user_id}, unassigned_leads=True
                )
            case Role.SALES_EXECUTIVE:
                return scope(ScopeKind.OWNERS, frozenset({user_id}), unassigned_leads=True)
            case Role.VIEWER:
                if ctx.viewer_scope is ViewerScope.ORGANIZATION:
                    return scope(ScopeKind.ORGANIZATION, read_only=True)
                if ctx.viewer_scope is ViewerScope.TEAM and ctx.team_id is not None:
                    return scope(ScopeKind.OWNERS, ctx.team_member_ids, read_only=True)
                return scope(ScopeKind.NONE, read_only=True)  # VIS-05: team scope, no team

    def org_scope(self, ctx: RequestContext, purpose: OrgScopePurpose) -> OrgScope:
        """An organization-wide scope for one declared purpose (use restricted by T-ARCH-08)."""
        return OrgScope(organization_id=ctx.organization_id, purpose=OrgScopePurpose(purpose))


def related_visible(
    scope: VisibilityScope, related_type: str | None, related_owner_id: UUID | None
) -> bool:
    """Visibility of a related record (R-3; VIS-03 to VIS-05)."""
    if scope.kind is ScopeKind.ORGANIZATION:
        return True
    if scope.kind is ScopeKind.NONE:
        return False
    if related_owner_id is not None and related_owner_id in scope.owner_ids:
        return True
    return (
        scope.include_unassigned_leads
        and related_type == LEAD_RELATED_TYPE
        and related_owner_id is None
    )


def task_visible(
    scope: VisibilityScope,
    *,
    related_type: str | None,
    related_owner_id: UUID | None,
    assignee_id: UUID | None,
) -> bool:
    """R-3 task visibility: organization scope, path 1 (related record), path 2 (assignee).

    Raises ``UndecidedVisibilityRule`` for the RB-03 / PD-7 case.
    """
    if scope.kind is ScopeKind.ORGANIZATION:
        return True
    assigned_to_me = assignee_id is not None and assignee_id == scope.assignee_id
    if scope.kind is ScopeKind.NONE:
        if assigned_to_me:
            raise UndecidedVisibilityRule(RB03_PD7)
        return False
    if related_type is not None and related_visible(scope, related_type, related_owner_id):
        return True  # path 1
    return assigned_to_me  # path 2 (VIS-02, VIS-06; AUD-13)


def activity_visible(
    scope: VisibilityScope, *, related_type: str | None, related_owner_id: UUID | None
) -> bool:
    """R-3 path 3: activities are visible only through their related record (VIS-06)."""
    return related_visible(scope, related_type, related_owner_id)
