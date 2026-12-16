"""``public.security_events`` writes (LLD 2.3.9, 4.11.1; AUD-04). Async; never commits.

Append-only: ``crm_tenant`` holds only SELECT and INSERT. No IP address is stored (OQ-5,
approved with the safer default). Called in the ``crm_app`` transaction of the change it
records, with ``app.org_id`` set to the user's organization.
"""

from uuid import UUID

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.audit.repository.models import SecurityEvent, SecurityEventType


class SqlSecurityEvents:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self, organization_id: UUID, event_type: SecurityEventType, user_id: UUID
    ) -> None:
        """The user acts on their own account (login, logout, failed login, lockout)."""
        await self._session.execute(
            insert(SecurityEvent).values(
                organization_id=organization_id,
                event_type=event_type.value,
                user_id=user_id,
                actor_user_id=user_id,
            )
        )
