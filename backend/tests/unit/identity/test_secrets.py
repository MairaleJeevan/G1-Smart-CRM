"""Identity secrets and tokens (LLD 3.5.1, Section 4.3 and 4.4 as approved for the MVP)."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from argon2 import PasswordHasher

from g1crm.modules.identity.domain.secrets import (
    ACCESS_AUDIENCE,
    ISSUER,
    IdentityKeys,
    Passwords,
    csrf_session,
    csrf_token,
    ip_hash,
    issue_access_token,
    new_refresh_token,
    normalize_email,
    read_access_token,
    token_hash,
)
from g1crm.shared.errors import AuthenticationRequired, RateLimited

KEYS = IdentityKeys.derive("unit-test-master-secret-of-32-chars-at-least")
OTHER = IdentityKeys.derive("another-unit-test-master-secret-of-32-chars")
NOW = datetime.now(UTC)


def fast_passwords() -> Passwords:
    return Passwords(PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))


# ---------------------------------------------------------------------------- keys


def test_the_three_keys_are_distinct_and_hidden() -> None:
    assert len({KEYS.access, KEYS.csrf, KEYS.ip}) == 3
    assert KEYS.access != OTHER.access
    assert "hidden" in repr(KEYS) and KEYS.access.hex() not in repr(KEYS)


def test_a_short_master_secret_is_refused() -> None:
    with pytest.raises(ValueError, match="32"):
        IdentityKeys.derive("too-short")


# ---------------------------------------------------------------------------- access token


def test_an_access_token_names_only_the_principal_and_the_session() -> None:
    user, session = uuid4(), uuid4()
    token = issue_access_token(KEYS, user, session, NOW)

    claims = read_access_token(KEYS, token)
    assert (claims.principal_id, claims.session_id) == (user, session)
    payload = jwt.decode(token, options={"verify_signature": False})
    assert set(payload) == {"iss", "aud", "sub", "sid", "iat", "exp", "typ"}  # no role, no org
    assert payload["exp"] - payload["iat"] == 15 * 60
    assert jwt.get_unverified_header(token)["kid"] == "v1"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(issue_access_token(OTHER, uuid4(), uuid4(), NOW), id="other key"),
        pytest.param(
            issue_access_token(KEYS, uuid4(), uuid4(), NOW - timedelta(minutes=16)), id="expired"
        ),
        pytest.param("not-a-token", id="garbage"),
        pytest.param(
            jwt.encode(
                {
                    "iss": ISSUER,
                    "aud": ACCESS_AUDIENCE,
                    "sub": str(uuid4()),
                    "sid": str(uuid4()),
                    "iat": int(NOW.timestamp()),
                    "exp": int(NOW.timestamp()) + 60,
                    "typ": "refresh",
                },
                KEYS.access,
                algorithm="HS256",
                headers={"kid": "v1"},
            ),
            id="wrong type",
        ),
        pytest.param(
            jwt.encode(
                {
                    "iss": ISSUER,
                    "aud": ACCESS_AUDIENCE,
                    "sub": str(uuid4()),
                    "sid": str(uuid4()),
                    "iat": int(NOW.timestamp()),
                    "exp": int(NOW.timestamp()) + 60,
                    "typ": "access",
                },
                KEYS.access,
                algorithm="HS256",
                headers={"kid": "v0"},
            ),
            id="unknown kid",
        ),
        pytest.param(
            jwt.encode(
                {
                    "iss": ISSUER,
                    "aud": "other-api",
                    "sub": str(uuid4()),
                    "sid": str(uuid4()),
                    "iat": int(NOW.timestamp()),
                    "exp": int(NOW.timestamp()) + 60,
                    "typ": "access",
                },
                KEYS.access,
                algorithm="HS256",
                headers={"kid": "v1"},
            ),
            id="wrong audience",
        ),
        pytest.param(
            jwt.encode(
                {
                    "iss": ISSUER,
                    "aud": ACCESS_AUDIENCE,
                    "sub": str(uuid4()),
                    "iat": int(NOW.timestamp()),
                    "exp": int(NOW.timestamp()) + 60,
                    "typ": "access",
                },
                KEYS.access,
                algorithm="HS256",
                headers={"kid": "v1"},
            ),
            id="no session",
        ),
        pytest.param(
            jwt.encode(
                {
                    "iss": ISSUER,
                    "aud": ACCESS_AUDIENCE,
                    "sub": str(uuid4()),
                    "sid": str(uuid4()),
                    "iat": int(NOW.timestamp()),
                    "exp": int(NOW.timestamp()) + 60,
                    "typ": "access",
                },
                "",
                algorithm="none",
                headers={"kid": "v1"},
            ),
            id="unsigned",
        ),
    ],
)
def test_any_other_token_is_refused(token: str) -> None:
    with pytest.raises(AuthenticationRequired):
        read_access_token(KEYS, token)


# ---------------------------------------------------------------------------- refresh, CSRF


def test_refresh_tokens_are_random_and_only_their_hash_is_kept() -> None:
    first, second = new_refresh_token(), new_refresh_token()
    assert first != second and len(first) >= 43  # 256 bits
    assert token_hash(first) == token_hash(first) and len(token_hash(first)) == 32


def test_a_csrf_token_names_its_session_when_header_and_cookie_match() -> None:
    session = uuid4()
    token = csrf_token(KEYS, session)
    assert csrf_session(KEYS, token, token) == session


@pytest.mark.parametrize(
    ("header", "cookie"),
    [
        (None, "x"),
        ("x", None),
        ("", ""),
        ("a.b", "a.c"),
    ],
)
def test_a_missing_or_mismatched_csrf_token_names_no_session(
    header: str | None, cookie: str | None
) -> None:
    assert csrf_session(KEYS, header, cookie) is None


def test_a_forged_csrf_token_names_no_session() -> None:
    forged = csrf_token(OTHER, uuid4())  # well formed, wrong key
    assert csrf_session(KEYS, forged, forged) is None
    session_part = csrf_token(KEYS, uuid4()).split(".")[0]
    swapped = f"{session_part}.{csrf_token(KEYS, uuid4()).split('.')[1]}"
    assert csrf_session(KEYS, swapped, swapped) is None


# ---------------------------------------------------------------------------- IP hash, email


def test_ipv6_addresses_share_their_64_bit_prefix_and_ipv4_is_exact() -> None:
    assert ip_hash(KEYS, "2001:db8::1") == ip_hash(KEYS, "2001:db8::ffff:1")
    assert ip_hash(KEYS, "2001:db8::1") != ip_hash(KEYS, "2001:db8:0:1::1")
    assert ip_hash(KEYS, "192.0.2.1") != ip_hash(KEYS, "192.0.2.2")
    assert ip_hash(KEYS, "::ffff:192.0.2.1") == ip_hash(KEYS, "192.0.2.1")
    assert ip_hash(KEYS, None) == ip_hash(KEYS, "garbage")  # unknown peers share one bucket
    assert ip_hash(KEYS, "192.0.2.1") != ip_hash(OTHER, "192.0.2.1")


def test_emails_are_compared_trimmed_and_lowercased() -> None:
    assert normalize_email("  Ana@Example.COM ") == "ana@example.com"


# ---------------------------------------------------------------------------- passwords


def test_only_a_matching_stored_hash_verifies() -> None:
    passwords = fast_passwords()
    stored = passwords.hash("correct horse 1")

    assert asyncio.run(passwords.verify(stored, "correct horse 1")) is True
    assert asyncio.run(passwords.verify(stored, "wrong horse 1")) is False
    assert asyncio.run(passwords.verify(None, "correct horse 1")) is False  # dummy verify
    assert asyncio.run(passwords.verify("not-a-hash", "x")) is False
    assert stored.startswith("$argon2id$")


def test_a_full_verification_pool_refuses_after_its_queue_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import g1crm.modules.identity.domain.secrets as secrets_module

    monkeypatch.setattr(secrets_module, "_VERIFY_QUEUE_SECONDS", 0.01)
    passwords = fast_passwords()

    async def scenario() -> None:
        for _ in range(4):
            await passwords._slots.acquire()  # every slot busy
        with pytest.raises(RateLimited) as refused:
            await passwords.verify(None, "x")
        assert refused.value.retry_after == 1

    asyncio.run(scenario())
