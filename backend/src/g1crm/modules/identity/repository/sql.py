"""``auth.create_session`` (LLD 2.5.4 step 5): called as ``crm_app`` in the login
transaction, with ``app.org_id`` and ``app.user_id`` set to the user logging in. Async;
never commits. The function checks the context, the attempt and the expiry itself.
"""

from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_CREATE_SESSION: Final = text("SELECT auth.create_session(:attempt, :refresh, :expires)")


class SqlSessions:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_session(
        self, attempt_id: UUID, refresh_hash: bytes, expires_at: datetime
    ) -> UUID:
        session_id = (
            await self._session.execute(
                _CREATE_SESSION,
                {"attempt": attempt_id, "refresh": refresh_hash, "expires": expires_at},
            )
        ).scalar_one()
        return UUID(str(session_id))
