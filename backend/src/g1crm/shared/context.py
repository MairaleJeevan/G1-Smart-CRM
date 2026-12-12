"""Request-context vocabulary and the immutable contexts (LLD Section 1.4).

``Role``, ``ViewerScope``, ``OrganizationStatus`` and ``UserStatus`` are the value sets stored
in the organization module's tables. They live here, not in the organization module, because
LLD Section 1.4 places them in this file and ``g1crm.shared`` may not import a module
(contract C4). Each value equals the database value of its CHECK constraint (LLD 2.1.7,
2.3.1).

``RequestContext`` and ``PlatformContext`` are built only by
``g1crm.shared.context_factory.ContextFactory`` (LLD 1.4, 1.5; refinement R-8):

- The architecture controls are the import-linter contract that lets only ``g1crm.api.deps``
  and ``g1crm.worker.runner`` import the factory, and the AST test T-ARCH-09
  (``tests/architecture/test_context_construction.py``).
- The private guard token checked in ``__post_init__`` only catches accidental construction.
  Any code in the process could import it, so it is **not a security boundary** (R-8).

Refinement X-4: ``RequestContext`` has no ``locale`` (``users`` has no locale column).
Refinement R-16 (``ActorKind.AUTHENTICATION``) is a Section 4 draft and is not implemented.
"""

from dataclasses import InitVar, dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID
from zoneinfo import ZoneInfo

from g1crm.shared.errors import PermissionDenied


class Role(StrEnum):
    """``users.role`` (LLD 2.3.1; ORG-08: no platform role)."""

    ORG_ADMIN = "org_admin"
    SALES_MANAGER = "sales_manager"
    SALES_EXECUTIVE = "sales_executive"
    VIEWER = "viewer"


class ViewerScope(StrEnum):
    """``organizations.viewer_scope`` (LLD 2.3.1)."""

    ORGANIZATION = "organization"
    TEAM = "team"


class OrganizationStatus(StrEnum):
    """``organizations.status`` (LLD 2.3.1; ``closed``: Section 2.7.3, D2-10)."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    CLOSING = "closing"
    CLOSED = "closed"


class UserStatus(StrEnum):
    """``users.status`` (LLD 2.3.1)."""

    INVITED = "invited"
    ACTIVE = "active"
    DEACTIVATED = "deactivated"


class ActorKind(StrEnum):
    """Who acts (LLD 1.4). ``AUTHENTICATION`` (R-16) is a Section 4 draft: not here."""

    USER = "user"  # an organization user making a request, or a job acting for them
    SYSTEM = "system"  # scheduled jobs with no acting user


class Permission(StrEnum):
    """Permissions checked with ``RequestContext.require`` (LLD 1.4, 3.5.4; FRD Â§4.1).

    The first group is granted to roles (``g1crm.shared.permissions``). The second group is
    granted only to System job contexts, per job type (refinement R-7); no role holds it.
    """

    # Role permissions (LLD 1.4, 3.5.4).
    RECORD_CREATE = "record.create"
    RECORD_EDIT = "record.edit"
    RECORD_ASSIGN = "record.assign"
    RECORD_ARCHIVE = "record.archive"
    LEAD_CONVERT = "lead.convert"
    PERSON_ERASE = "person.erase"
    REPORT_PERFORMANCE = "report.performance"
    DATA_IMPORT = "data.import"
    DATA_EXPORT = "data.export"
    AI_SCORE = "ai.score"
    AI_FOLLOWUP = "ai.followup"
    AI_ASSISTANT = "ai.assistant"
    ORG_ADMINISTER = "org.administer"
    AUDIT_VIEW = "audit.view"

    # System job permissions (R-7). ``ai.score`` above is also declared for ``leads.score``.
    LEADS_READ_SCORING_INPUT = "leads.read_scoring_input"
    LEADS_RECORD_SCORE = "leads.record_score"
    LEADS_EXPIRE_SCORING = "leads.expire_scoring"
    TASKS_SCAN_OVERDUE = "tasks.scan_overdue"
    NOTIFICATIONS_CREATE = "notifications.create"
    NOTIFICATIONS_PURGE = "notifications.purge"
    AI_APPLY_RETENTION = "ai.apply_retention"
    DATAIO_PURGE_FILES = "dataio.purge_files"
    AI_RELEASE_RESERVATIONS = "ai.release_reservations"
    IDENTITY_ISSUE_TOKEN = "identity.issue_token"  # noqa: S105 - a permission name
    ORGANIZATION_READ_RECIPIENT = "organization.read_recipient"


# Private token of ContextFactory (R-8): an accident safeguard, not a security boundary.
# Only this module and g1crm.shared.context_factory may reference it (T-ARCH-09).
_FACTORY_GUARD: Final = object()

_PERMISSION_DENIED_MESSAGE: Final = "This action is not allowed."


class ContextConstructionError(RuntimeError):
    """A context was built outside ``ContextFactory`` or with inconsistent fields.

    A programming error, never a client error: it is not a ``G1Error``.
    """


def _require_guard(guard: object) -> None:
    if guard is not _FACTORY_GUARD:
        raise ContextConstructionError("Contexts are built only by the context factory.")


def _check_correlation_id(correlation_id: str) -> None:
    if not isinstance(correlation_id, str) or not correlation_id:
        raise ContextConstructionError("A context needs a correlation ID.")


@dataclass(frozen=True, slots=True)
class Actor:
    kind: ActorKind
    user_id: UUID | None  # None only for SYSTEM


@dataclass(frozen=True, slots=True)
class OrgSettingsSnapshot:
    currency: str
    default_country: str
    ai_enabled: bool
    status: OrganizationStatus  # Active / Suspended / Closing / Closed


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestContext:
    """Who is acting, for which organization, with what rights. Immutable.

    Built only by ContextFactory from data loaded from the database on every request or
    job run. Never built from request input.
    """

    organization_id: UUID
    actor: Actor
    role: Role | None  # None for SYSTEM actors
    team_id: UUID | None
    team_member_ids: frozenset[UUID]  # for Sales Managers: their team incl. themselves
    viewer_scope: ViewerScope | None  # for Viewers
    permissions: frozenset[Permission]
    timezone: ZoneInfo
    org: OrgSettingsSnapshot
    session_id: UUID | None
    correlation_id: str
    _guard: InitVar[object]  # must be ContextFactory's private token

    def __post_init__(self, _guard: object) -> None:
        _require_guard(_guard)
        _check_correlation_id(self.correlation_id)
        if not isinstance(self.permissions, frozenset) or not all(
            isinstance(permission, Permission) for permission in self.permissions
        ):
            raise ContextConstructionError("Context permissions must be a frozenset.")
        if not isinstance(self.team_member_ids, frozenset):
            raise ContextConstructionError("Context team members must be a frozenset.")
        if self.actor.kind is ActorKind.USER:
            if self.actor.user_id is None or self.role is None:
                raise ContextConstructionError("A user context needs a user and a role.")
            if (self.role is Role.VIEWER) != (self.viewer_scope is not None):
                raise ContextConstructionError("Only a Viewer context has a viewer scope.")
        else:
            if (
                self.actor.user_id is not None
                or self.role is not None
                or self.team_id is not None
                or self.team_member_ids
                or self.viewer_scope is not None
                or self.session_id is not None
            ):
                raise ContextConstructionError("A system context has no user attributes.")

    def has(self, permission: Permission) -> bool:
        return permission in self.permissions

    def require(self, permission: Permission) -> None:
        """Raise ``PermissionDenied`` (403) unless the context holds ``permission``."""
        if permission not in self.permissions:
            raise PermissionDenied(_PERMISSION_DENIED_MESSAGE)

    @property
    def user_id(self) -> UUID:
        """The acting user. Raises for SYSTEM actors, which have none."""
        if self.actor.user_id is None:
            raise ContextConstructionError("A system context has no acting user.")
        return self.actor.user_id


@dataclass(frozen=True, slots=True, kw_only=True)
class PlatformContext:
    """Context for Super Admin requests. Cannot be passed to CRM services."""

    platform_user_id: UUID
    mfa_verified: bool
    session_id: UUID
    correlation_id: str
    _guard: InitVar[object]

    def __post_init__(self, _guard: object) -> None:
        _require_guard(_guard)
        _check_correlation_id(self.correlation_id)
