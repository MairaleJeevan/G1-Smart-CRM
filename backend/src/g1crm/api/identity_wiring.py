"""``LoginSteps`` over one ``crm_app`` session (LLD 2.5.4 steps 4 to 6, 3.5.2 step 3).

Each table is used by the module that owns it (T-ARCH-02): the organization module reads
``users`` and ``organizations``, the audit module appends ``security_events``, the identity
module calls ``auth.create_session``. The session belongs to a unit of work begun with the
authenticated user's organization and user, so RLS applies to every statement.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.audit.repository.models import SecurityEventType
from g1crm.modules.audit.repository.security import SqlSecurityEvents
from g1crm.modules.identity.repository.sql import SqlSessions
from g1crm.modules.identity.service.ports import (
    AccountStatus,
    LoginSteps,
    PrincipalState,
    SecurityEventName,
)
from g1crm.modules.organization.repository.login import SqlLoginReader


class TenantLoginSteps(LoginSteps):
    def __init__(self, session: AsyncSession) -> None:
        self._reader = SqlLoginReader(session)
        self._sessions = SqlSessions(session)
        self._events = SqlSecurityEvents(session)

    async def lock_status(self, organization_id: UUID, user_id: UUID) -> AccountStatus | None:
        status = await self._reader.lock_status(organization_id, user_id)
        if status is None:
            return None
        return AccountStatus(status.user_status, status.role, status.org_status)

    async def principal(self, organization_id: UUID, user_id: UUID) -> PrincipalState | None:
        row = await self._reader.principal(organization_id, user_id)
        if row is None:
            return None
        return PrincipalState(
            role=row.role,
            status=row.status,
            team_id=row.team_id,
            timezone=row.timezone,
            full_name=row.full_name,
            email=row.email,
            org_status=row.org_status,
            currency=row.currency,
            default_country=row.default_country,
            ai_enabled=row.ai_enabled,
            viewer_scope=row.viewer_scope,
            org_name=row.org_name,
            org_timezone=row.org_timezone,
            team_member_ids=row.team_member_ids,
        )

    async def create_session(
        self, attempt_id: UUID, refresh_hash: bytes, expires_at: datetime
    ) -> UUID:
        return await self._sessions.create_session(attempt_id, refresh_hash, expires_at)

    async def security_event(
        self, organization_id: UUID, event: SecurityEventName, user_id: UUID
    ) -> None:
        await self._events.record(organization_id, SecurityEventType(event), user_id)
