"""Role -> permission map (LLD 1.2, 3.5.4; FRD §4.1).

Deny by default: a permission not listed for a role is refused. The R-7 System job
permissions are granted to no role; a System context receives only the permissions its job
type declares (``ContextFactory.for_system_job``).

Viewer scope does not change a Viewer's permissions; it changes only what the Viewer can see
(``g1crm.shared.visibility``).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from g1crm.shared.context import Permission, Role

# FRD §4.1 columns (LLD 3.5.4): the 14 role permissions.
ROLE_PERMISSIONS: Final[frozenset[Permission]] = frozenset(
    {
        Permission.RECORD_CREATE,
        Permission.RECORD_EDIT,
        Permission.RECORD_ASSIGN,
        Permission.RECORD_ARCHIVE,
        Permission.LEAD_CONVERT,
        Permission.PERSON_ERASE,
        Permission.REPORT_PERFORMANCE,
        Permission.DATA_IMPORT,
        Permission.DATA_EXPORT,
        Permission.AI_SCORE,
        Permission.AI_FOLLOWUP,
        Permission.AI_ASSISTANT,
        Permission.ORG_ADMINISTER,
        Permission.AUDIT_VIEW,
    }
)

# R-7 permissions, declared per System job type (registry in F7). Never granted to a role.
SYSTEM_JOB_PERMISSIONS: Final[frozenset[Permission]] = frozenset(Permission) - ROLE_PERMISSIONS

_SALES_EXECUTIVE: Final = frozenset(
    {
        Permission.RECORD_CREATE,
        Permission.RECORD_EDIT,
        Permission.RECORD_ASSIGN,
        Permission.LEAD_CONVERT,
        Permission.AI_SCORE,
        Permission.AI_FOLLOWUP,
        Permission.AI_ASSISTANT,
    }
)

_SALES_MANAGER: Final = _SALES_EXECUTIVE | {
    Permission.RECORD_ARCHIVE,
    Permission.REPORT_PERFORMANCE,
    Permission.DATA_IMPORT,
    Permission.DATA_EXPORT,
}

_PERMISSIONS_BY_ROLE: Final[Mapping[Role, frozenset[Permission]]] = MappingProxyType(
    {
        Role.ORG_ADMIN: ROLE_PERMISSIONS,
        Role.SALES_MANAGER: frozenset(_SALES_MANAGER),
        Role.SALES_EXECUTIVE: _SALES_EXECUTIVE,
        Role.VIEWER: frozenset({Permission.AI_ASSISTANT}),
    }
)


def permissions_for(role: Role) -> frozenset[Permission]:
    """The permissions a role holds. Raises ``KeyError`` for an unknown role (no default)."""
    return _PERMISSIONS_BY_ROLE[role]
