"""Identity secrets and tokens (LLD 3.5.1, Section 4.3 and 4.4 as approved for login, refresh,
logout and ``GET /users/me``). Pure code; the only I/O is the Argon2id thread pool.

Keys: Section 4.4 names three separate secrets (the access-token key, the CSRF HMAC key and
the IP-hash key). Until Section 8 decides secret storage (RB-09), the Project Owner approved
one local master secret, ``G1CRM_JWT_SIGNING_KEY``. The three keys are derived from it with
HMAC-SHA-256 under fixed, distinct labels, so they are independent of one another.

- Passwords: Argon2id (``argon2-cffi`` defaults, RFC 9106), verified in a thread pool of 4
  with a 2-second queue (4.10.1); a dummy verification when no usable hash exists, so the
  response time does not reveal whether the account exists (2.5.4, 3.8.1).
- Access token: JWT HS256 with ``kid``; claims ``iss``, ``aud = g1crm-api``, ``sub``,
  ``sid``, ``iat``, ``exp`` (15 minutes), ``typ = access``. No role, team or organization
  (VIS-11).
- Refresh token: 256 random bits, URL-safe; only its SHA-256 is stored.
- CSRF token: ``base64url(session_id) "." base64url(HMAC(csrf_key, "csrf" || session_id))``.
- IP hash: ``HMAC-SHA-256(ip_key, canonical IP)``; IPv6 is reduced to its /64 (4.10.2).
"""

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from g1crm.shared.errors import AuthenticationRequired, RateLimited

ISSUER: Final = "g1crm"
ACCESS_AUDIENCE: Final = "g1crm-api"
ACCESS_TYPE: Final = "access"
ACCESS_LIFETIME: Final = timedelta(minutes=15)
SESSION_LIFETIME: Final = timedelta(days=7)  # from the last refresh (AUTH-06)
KEY_ID: Final = "v1"
_ALGORITHM: Final = "HS256"

PASSWORD_MAX_LENGTH: Final = 256  # AUTH-API-04: the limit prevents hashing abuse
_VERIFY_POOL: Final = 4
_VERIFY_QUEUE_SECONDS: Final = 2.0

_NOT_AUTHENTICATED: Final = "Authentication is required."


@dataclass(frozen=True, slots=True)
class IdentityKeys:
    """The three independent keys of Section 4.4. ``repr`` never shows them."""

    access: bytes
    csrf: bytes
    ip: bytes

    def __repr__(self) -> str:
        return "IdentityKeys(<hidden>)"

    @classmethod
    def derive(cls, master: str) -> "IdentityKeys":
        if len(master) < 32:
            raise ValueError("the master secret must be at least 32 characters")
        root = master.encode()

        def key(label: str) -> bytes:
            return hmac.new(root, f"g1crm/{label}/v1".encode(), hashlib.sha256).digest()

        return cls(access=key("access-token"), csrf=key("csrf"), ip=key("ip-hash"))


# ---------------------------------------------------------------------------- passwords


class Passwords:
    """Argon2id hashing and verification, at most 4 at a time per process (4.10.1)."""

    def __init__(self, hasher: PasswordHasher | None = None) -> None:
        self._hasher = hasher or PasswordHasher()
        self._dummy = self._hasher.hash(secrets.token_urlsafe(32))
        self._slots = asyncio.Semaphore(_VERIFY_POOL)

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def _verify(self, stored: str | None, password: str) -> bool:
        try:
            return self._hasher.verify(stored or self._dummy, password) and stored is not None
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    async def verify(self, stored: str | None, password: str) -> bool:
        """True only for a stored hash that matches. Without a hash, the dummy is verified."""
        try:
            await asyncio.wait_for(self._slots.acquire(), _VERIFY_QUEUE_SECONDS)
        except TimeoutError:
            raise RateLimited("Too many sign-in attempts at once.", retry_after=1) from None
        try:
            return await asyncio.to_thread(self._verify, stored, password)
        finally:
            self._slots.release()


# ---------------------------------------------------------------------------- tokens


def normalize_email(email: str) -> str:
    return email.strip().lower()


def issue_access_token(
    keys: IdentityKeys, principal_id: UUID, session_id: UUID, now: datetime
) -> str:
    claims = {
        "iss": ISSUER,
        "aud": ACCESS_AUDIENCE,
        "sub": str(principal_id),
        "sid": str(session_id),
        "iat": int(now.timestamp()),
        "exp": int((now + ACCESS_LIFETIME).timestamp()),
        "typ": ACCESS_TYPE,
    }
    return jwt.encode(claims, keys.access, algorithm=_ALGORITHM, headers={"kid": KEY_ID})


@dataclass(frozen=True, slots=True)
class AccessClaims:
    principal_id: UUID
    session_id: UUID


def read_access_token(keys: IdentityKeys, token: str) -> AccessClaims:
    """Signature, ``kid``, ``iss``, ``aud``, ``typ`` and ``exp``; anything else is 401."""
    try:
        if jwt.get_unverified_header(token).get("kid") != KEY_ID:
            raise AuthenticationRequired(_NOT_AUTHENTICATED)
        claims = jwt.decode(
            token,
            keys.access,
            algorithms=[_ALGORITHM],
            audience=ACCESS_AUDIENCE,
            issuer=ISSUER,
            options={"require": ["iss", "aud", "sub", "sid", "iat", "exp", "typ"]},
        )
        if claims["typ"] != ACCESS_TYPE:
            raise AuthenticationRequired(_NOT_AUTHENTICATED)
        return AccessClaims(UUID(claims["sub"]), UUID(claims["sid"]))
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise AuthenticationRequired(_NOT_AUTHENTICATED) from None


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)  # 256 random bits


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def csrf_token(keys: IdentityKeys, session_id: UUID) -> str:
    mac = hmac.new(keys.csrf, b"csrf" + session_id.bytes, hashlib.sha256).digest()
    return f"{_b64(session_id.bytes)}.{_b64(mac)}"


def csrf_session(keys: IdentityKeys, header: str | None, cookie: str | None) -> UUID | None:
    """The session a valid double-submitted CSRF token names, or ``None`` (403 csrf_failed).

    The header must equal the cookie and carry a valid HMAC (4.4.5); the caller then checks
    that the session is the one being refreshed or logged out.
    """
    if not header or not cookie or not hmac.compare_digest(header, cookie):
        return None
    try:
        encoded_id, _ = header.split(".", 1)
        session_id = UUID(bytes=_unb64(encoded_id))
    except (ValueError, TypeError):
        return None
    if not hmac.compare_digest(csrf_token(keys, session_id), header):
        return None
    return session_id


def ip_hash(keys: IdentityKeys, address: str | None) -> bytes:
    """HMAC of the canonical client IP; IPv6 reduced to /64. Unknown peers share one bucket."""
    try:
        ip = ipaddress.ip_address((address or "").strip())
    except ValueError:
        canonical = "unknown"
    else:
        if isinstance(ip, ipaddress.IPv6Address):
            mapped = ip.ipv4_mapped
            canonical = (
                str(mapped)
                if mapped is not None
                else str(ipaddress.IPv6Network(f"{ip}/64", strict=False).network_address)
            )
        else:
            canonical = str(ip)
    return hmac.new(keys.ip, canonical.encode(), hashlib.sha256).digest()
