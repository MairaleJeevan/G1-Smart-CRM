"""What the identity services need from the tenant side (LLD 2.5.4 steps 4 to 6, 3.5.2).

``LoginSteps`` runs in one ``crm_app`` unit of work with ``app.org_id`` and ``app.user_id``
set to the user being authenticated. The composition root implements it from the owning
modules: the organization module reads the user and organization rows, the audit module
records security events (AUD-04), and the identity repository calls ``auth.create_session``.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

SecurityEventName = Literal["login", "logout", "login_failed", "lockout"]


@dataclass(frozen=True, slots=True)
class AccountStatus:
    user_status: str
    role: str
    org_status: str


@dataclass(frozen=True, slots=True)
class PrincipalState:
    """The user's and organization's current state (3.5.2 step 3; MeView, OrganizationSummary)."""

    role: str
    status: str
    team_id: UUID | None
    timezone: str
    full_name: str
    email: str
    org_status: str
    currency: str
    default_country: str
    ai_enabled: bool
    viewer_scope: str
    org_name: str
    org_timezone: str
    team_member_ids: frozenset[UUID]


class LoginSteps(Protocol):
    async def lock_status(self, organization_id: UUID, user_id: UUID) -> AccountStatus | None:
        """User status and role, organization status, locked ``FOR SHARE`` until commit."""
        ...

    async def principal(self, organization_id: UUID, user_id: UUID) -> PrincipalState | None: ...

    async def create_session(
        self, attempt_id: UUID, refresh_hash: bytes, expires_at: datetime
    ) -> UUID: ...

    async def security_event(
        self, organization_id: UUID, event: SecurityEventName, user_id: UUID
    ) -> None: ...
