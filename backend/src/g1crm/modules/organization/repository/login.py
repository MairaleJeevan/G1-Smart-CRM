"""The user and organization state read by authentication (LLD 2.5.4 steps 4 and 5, 3.5.2
step 3), before any request context exists. Async; never commits.

It runs in a ``crm_app`` unit of work whose ``app.org_id`` and ``app.user_id`` are the user
being authenticated, so row-level security limits it to that user's organization. It returns
only that one user's own state, never a CRM record. Callers: the HTTP composition root
(``g1crm.api``) for login, refresh and every authenticated request.
"""

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_USER_STATUS: Final = text(
    "SELECT status, role FROM public.users WHERE organization_id = :org AND id = :user FOR SHARE"
)
_ORG_STATUS: Final = text("SELECT status FROM public.organizations WHERE id = :org FOR SHARE")
_PRINCIPAL: Final = text(
    "SELECT u.role, u.status, u.team_id, u.timezone, u.full_name, u.email, "
    "o.status, o.currency, o.default_country, o.ai_enabled, o.viewer_scope, o.name, "
    "o.default_timezone "
    "FROM public.users u JOIN public.organizations o ON o.id = u.organization_id "
    "WHERE u.organization_id = :org AND u.id = :user"
)
_TEAM_MEMBERS: Final = text(
    "SELECT id FROM public.users WHERE organization_id = :org AND team_id = :team"
)


@dataclass(frozen=True, slots=True)
class LoginStatus:
    user_status: str
    role: str
    org_status: str


@dataclass(frozen=True, slots=True)
class LoginPrincipal:
    """The user's and organization's current state (3.5.2 step 3)."""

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


class SqlLoginReader:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_status(self, organization_id: UUID, user_id: UUID) -> LoginStatus | None:
        """User status and role, organization status, locked ``FOR SHARE`` until commit."""
        user = (
            await self._session.execute(_USER_STATUS, {"org": organization_id, "user": user_id})
        ).first()
        organization = (await self._session.execute(_ORG_STATUS, {"org": organization_id})).first()
        if user is None or organization is None:
            return None
        return LoginStatus(str(user[0]), str(user[1]), str(organization[0]))

    async def principal(self, organization_id: UUID, user_id: UUID) -> LoginPrincipal | None:
        """A Sales Manager's team members include the manager (LLD 1.4 ``team_member_ids``);
        for any other role the set is empty."""
        row = (
            await self._session.execute(_PRINCIPAL, {"org": organization_id, "user": user_id})
        ).first()
        if row is None:
            return None
        members: frozenset[UUID] = frozenset()
        if row[0] == "sales_manager" and row[2] is not None:
            result = await self._session.execute(
                _TEAM_MEMBERS, {"org": organization_id, "team": row[2]}
            )
            members = frozenset(result.scalars().all())
        return LoginPrincipal(
            role=str(row[0]),
            status=str(row[1]),
            team_id=row[2],
            timezone=str(row[3]),
            full_name=str(row[4]),
            email=str(row[5]),
            org_status=str(row[6]),
            currency=str(row[7]),
            default_country=str(row[8]),
            ai_enabled=bool(row[9]),
            viewer_scope=str(row[10]),
            org_name=str(row[11]),
            org_timezone=str(row[12]),
            team_member_ids=members,
        )
