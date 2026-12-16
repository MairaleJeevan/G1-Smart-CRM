"""IdentityService and SessionService: login, refresh and logout (LLD 2.5.4, 3.5, 3.8.1;
Section 4 as approved for these flows on 2026-12-16).

Login (AUTH-API-04), in the 2.5.4 order:

1. per-IP throttle: 30 failed attempts in 15 minutes refuse before any password check
   (429, ``Retry-After: 900``);
2. ``auth.find_login_credential`` (``crm_auth``), exact email;
3. Argon2id verification, a dummy one when there is no usable hash;
4. ``auth.record_login_attempt`` (``crm_auth``): the lockout counting;
5. one ``crm_app`` transaction with the user's organization and user set: user and
   organization status ``FOR SHARE``, ``auth.create_session``, the ``login`` security event.

Failures answer ``invalid_credentials`` for an unknown email, a wrong password and a locked
account alike. ``email_not_verified`` and ``account_inactive`` (AUTH-API-04) are given only
after the right password. Super Admin login (MFA) is not approved yet: a platform credential
is refused like a wrong password.

Refresh (AUTH-API-06): CSRF double submit, ``auth.rotate_refresh_token``, then the status
read; an inactive user or organization revokes the session (401). Logout (AUTH-API-07):
CSRF bound to the caller's session, ``auth.revoke_session``, the ``logout`` event.
"""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from g1crm.modules.identity.domain.secrets import (
    ACCESS_LIFETIME,
    PASSWORD_MAX_LENGTH,
    SESSION_LIFETIME,
    IdentityKeys,
    Passwords,
    csrf_session,
    csrf_token,
    ip_hash,
    issue_access_token,
    new_refresh_token,
    normalize_email,
    token_hash,
)
from g1crm.modules.identity.repository.auth_lookup import AuthFunctions
from g1crm.modules.identity.service.ports import AccountStatus, LoginSteps, PrincipalState
from g1crm.shared.clock import Clock
from g1crm.shared.errors import (
    AccountInactive,
    AuthenticationRequired,
    CSRFFailed,
    EmailNotVerified,
    InvalidCredentials,
    InvalidRefresh,
    RateLimited,
)

IP_WINDOW: Final = timedelta(minutes=15)
IP_FAILURE_LIMIT: Final = 30  # D4-14
EMAIL_MAX_LENGTH: Final = 254

_INVALID: Final = "The email or password is incorrect."

# (organization, user) -> a crm_app transaction with app.org_id and app.user_id set; it
# commits when the block ends normally and rolls back on an error.
LoginTransactions = Callable[[UUID, UUID], AbstractAsyncContextManager[LoginSteps]]


@dataclass(frozen=True, slots=True)
class IssuedSession:
    """What the router sends: the tokens and the cookies' values. Never logged."""

    principal_id: UUID
    organization_id: UUID
    session_id: UUID
    access_token: str
    expires_in: int
    refresh_token: str
    csrf_token: str
    profile: PrincipalState | None = None  # login only: the MeView and OrganizationSummary


def _refuses(status: AccountStatus | None) -> str | None:
    """The revoke reason when the user may not hold a session (AUTH-10, ORG-20)."""
    if status is None or status.user_status != "active":
        return "user_deactivated"
    if status.org_status == "active" or (
        status.org_status == "closing" and status.role == "org_admin"
    ):
        return None
    return "org_closed" if status.org_status in ("closing", "closed") else "admin_revoke"


class IdentityService:
    def __init__(
        self,
        functions: AuthFunctions,
        transactions: LoginTransactions,
        keys: IdentityKeys,
        passwords: Passwords,
        clock: Clock,
    ) -> None:
        self._functions = functions
        self._transactions = transactions
        self._keys = keys
        self._passwords = passwords
        self._clock = clock

    def _issue(
        self,
        principal_id: UUID,
        organization_id: UUID,
        session_id: UUID,
        refresh: str,
        now: datetime,
        profile: PrincipalState | None = None,
    ) -> IssuedSession:
        return IssuedSession(
            principal_id=principal_id,
            organization_id=organization_id,
            session_id=session_id,
            access_token=issue_access_token(self._keys, principal_id, session_id, now),
            expires_in=int(ACCESS_LIFETIME.total_seconds()),
            refresh_token=refresh,
            csrf_token=csrf_token(self._keys, session_id),
            profile=profile,
        )

    # ------------------------------------------------------------------ AUTH-API-04
    async def login(self, email: str, password: str, client_ip: str | None) -> IssuedSession:
        now = self._clock.now()
        address = ip_hash(self._keys, client_ip)
        if await self._functions.ip_failures(address, now - IP_WINDOW) >= IP_FAILURE_LIMIT:
            raise RateLimited("Too many failed sign-in attempts.", retry_after=900)

        normalized = normalize_email(email)
        row = None
        if 0 < len(normalized) <= EMAIL_MAX_LENGTH and len(password) <= PASSWORD_MAX_LENGTH:
            row = await self._functions.find_login_credential(normalized)
        user = (
            row
            if row is not None and row.principal_kind == "user" and row.organization_id is not None
            else None
        )
        password_ok = await self._passwords.verify(
            user.password_hash if user is not None else None, password[:PASSWORD_MAX_LENGTH]
        )
        was_locked = row is not None and row.locked_until is not None and row.locked_until > now
        succeeded = user is not None and password_ok and user.email_verified and not was_locked
        attempt_id, locked_until = await self._functions.record_login_attempt(
            row.credential_id if row is not None else None, address, succeeded
        )

        if user is None or user.organization_id is None or not succeeded:
            if user is not None and user.organization_id is not None:
                async with self._transactions(user.organization_id, user.principal_id) as tx:
                    await tx.security_event(user.organization_id, "login_failed", user.principal_id)
                    if not was_locked and locked_until is not None and locked_until > now:
                        await tx.security_event(user.organization_id, "lockout", user.principal_id)
            if user is not None and password_ok and not was_locked and not user.email_verified:
                raise EmailNotVerified("The email address is not verified.")
            raise InvalidCredentials(_INVALID)
        if locked_until is not None and locked_until > now:  # locked by a concurrent attempt
            raise InvalidCredentials(_INVALID)

        organization_id, user_id = user.organization_id, user.principal_id
        refresh = new_refresh_token()
        async with self._transactions(organization_id, user_id) as tx:
            status = await tx.lock_status(organization_id, user_id)
            if _refuses(status) is not None:
                raise AccountInactive("This account cannot sign in.")
            session_id = await tx.create_session(
                attempt_id, token_hash(refresh), now + SESSION_LIFETIME
            )
            await tx.security_event(organization_id, "login", user_id)
            profile = await tx.principal(organization_id, user_id)
        return self._issue(user_id, organization_id, session_id, refresh, now, profile)

    # ------------------------------------------------------------------ AUTH-API-06
    async def refresh(
        self, refresh_cookie: str | None, csrf_header: str | None, csrf_cookie: str | None
    ) -> IssuedSession:
        bound = csrf_session(self._keys, csrf_header, csrf_cookie)
        if bound is None:
            raise CSRFFailed("The CSRF token is missing or wrong.")
        if not refresh_cookie:
            raise InvalidRefresh("The session has ended.")
        now = self._clock.now()
        fresh = new_refresh_token()
        rotation = await self._functions.rotate_refresh_token(
            token_hash(refresh_cookie), token_hash(fresh), now + SESSION_LIFETIME
        )
        if rotation.outcome != "ok" or rotation.session_id is None:
            raise InvalidRefresh("The session has ended.")
        if rotation.session_id != bound:
            # The new token is never sent, so the session cannot be refreshed again.
            raise CSRFFailed("The CSRF token belongs to another session.")
        if (
            rotation.principal_kind != "user"
            or rotation.principal_id is None
            or rotation.organization_id is None
        ):
            raise InvalidRefresh("The session has ended.")
        organization_id, user_id = rotation.organization_id, rotation.principal_id
        async with self._transactions(organization_id, user_id) as tx:
            status = await tx.lock_status(organization_id, user_id)
        reason = _refuses(status)
        if reason is not None:
            await self._functions.revoke_session(rotation.session_id, reason)
            raise AuthenticationRequired("Authentication is required.")
        return self._issue(user_id, organization_id, rotation.session_id, fresh, now)

    # ------------------------------------------------------------------ AUTH-API-07
    async def logout(
        self,
        session_id: UUID | None,
        csrf_header: str | None,
        csrf_cookie: str | None,
        tx: LoginSteps,
        organization_id: UUID,
        user_id: UUID,
    ) -> None:
        """Revokes the caller's own session; ``tx`` is the request's transaction."""
        bound = csrf_session(self._keys, csrf_header, csrf_cookie)
        if bound is None or session_id is None or bound != session_id:
            raise CSRFFailed("The CSRF token is missing or wrong.")
        await self._functions.revoke_session(session_id, "logout")
        await tx.security_event(organization_id, "logout", user_id)
