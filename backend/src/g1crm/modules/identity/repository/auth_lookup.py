"""The ``auth.*`` functions that run as ``crm_auth`` (LLD 2.5.4; C8, T-AUTH-50).

``crm_auth`` has no table rights: it only executes the pre-authentication functions. Each
call is one short transaction, opened by ``transaction`` (the ``crm_auth`` engine's
``begin``, supplied by the composition root: modules never begin or end transactions).

Every statement is a fixed text with bound parameters.
"""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from g1crm.shared.db.auth_engine import create_auth_engine
from g1crm.shared.db.engine import DatabaseCredentials
from g1crm.shared.settings import Settings

_FIND: Final = text(
    "SELECT credential_id, principal_kind, principal_id, organization_id, password_hash, "
    "email_verified, locked_until FROM auth.find_login_credential(:email)"
)
_RECORD: Final = text(
    "SELECT attempt_id, locked_until FROM auth.record_login_attempt(:credential, :ip, :ok)"
)
_IP_FAILURES: Final = text("SELECT auth.ip_attempt_count(:ip, :since)")
_ROTATE: Final = text(
    "SELECT outcome, session_id, principal_kind, principal_id, organization_id "
    "FROM auth.rotate_refresh_token(:old, :new, :expires)"
)
_GET_SESSION: Final = text(
    "SELECT principal_kind, principal_id, organization_id, revoked, expires_at "
    "FROM auth.get_session(:session)"
)
_REVOKE: Final = text("SELECT auth.revoke_session(:session, :reason)")

Transaction = Callable[[], AbstractAsyncContextManager[AsyncConnection]]


@dataclass(frozen=True, slots=True)
class CredentialRow:
    credential_id: UUID
    principal_kind: str
    principal_id: UUID
    organization_id: UUID | None
    password_hash: str | None
    email_verified: bool
    locked_until: datetime | None


@dataclass(frozen=True, slots=True)
class Rotation:
    outcome: str  # ok, reused or invalid (AUTH-06)
    session_id: UUID | None
    principal_kind: str | None
    principal_id: UUID | None
    organization_id: UUID | None


@dataclass(frozen=True, slots=True)
class SessionRow:
    principal_kind: str
    principal_id: UUID
    organization_id: UUID | None
    revoked: bool
    expires_at: datetime


def build_auth_engine(settings: Settings) -> AsyncEngine | None:
    """The ``crm_auth`` engine, or ``None`` when its login is not configured (RB-02)."""
    login = settings.db_login("crm_auth")
    if login is None or settings.db_host is None or settings.db_name is None:
        return None
    return create_auth_engine(settings, DatabaseCredentials(*login))


class AuthFunctions:
    """``crm_auth``: the lookup, attempt, rotation and session functions."""

    def __init__(self, transaction: Transaction) -> None:
        self._transaction = transaction

    async def find_login_credential(self, email_normalized: str) -> CredentialRow | None:
        async with self._transaction() as connection:
            row = (await connection.execute(_FIND, {"email": email_normalized})).first()
        return CredentialRow(*row) if row is not None else None

    async def record_login_attempt(
        self, credential_id: UUID | None, ip_hash: bytes, succeeded: bool
    ) -> tuple[UUID, datetime | None]:
        async with self._transaction() as connection:
            row = (
                await connection.execute(
                    _RECORD, {"credential": credential_id, "ip": ip_hash, "ok": succeeded}
                )
            ).one()
        return row[0], row[1]

    async def ip_failures(self, ip_hash: bytes, since: datetime) -> int:
        async with self._transaction() as connection:
            result = await connection.execute(_IP_FAILURES, {"ip": ip_hash, "since": since})
            count = result.scalar_one()
        return int(count)

    async def rotate_refresh_token(
        self, old_hash: bytes, new_hash: bytes, expires_at: datetime
    ) -> Rotation:
        """Committed whatever the outcome: a reused token revokes its session (AUTH-06)."""
        async with self._transaction() as connection:
            row = (
                await connection.execute(
                    _ROTATE, {"old": old_hash, "new": new_hash, "expires": expires_at}
                )
            ).one()
        return Rotation(*row)

    async def get_session(self, session_id: UUID) -> SessionRow | None:
        async with self._transaction() as connection:
            row = (await connection.execute(_GET_SESSION, {"session": session_id})).first()
        return SessionRow(*row) if row is not None else None

    async def revoke_session(self, session_id: UUID, reason: str) -> None:
        async with self._transaction() as connection:
            await connection.execute(_REVOKE, {"session": session_id, "reason": reason})
