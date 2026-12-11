"""Request-context vocabulary (LLD Section 1.4).

Only the value sets that are stored in the organization module's tables exist so far.
They live here, not in the organization module, because LLD Section 1.4 places ``Role``
and ``ViewerScope`` in this file and its context classes use ``OrganizationStatus`` and
``UserStatus``; ``g1crm.shared`` may not import a module (contract C4).

Each value equals the database value of its CHECK constraint (LLD Section 2.1.7,
Section 2.3.1). Display labels belong to the frontend.

Not yet here (later steps): ``ActorKind``, ``Permission``, ``Actor``, ``RequestContext``,
``PlatformContext`` and ``OrgSettingsSnapshot``.
"""

from enum import StrEnum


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
