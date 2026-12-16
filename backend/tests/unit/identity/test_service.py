"""IdentityService (LLD 2.5.4, 3.8.1, Section 4.9 and 4.10 as approved for the MVP), with
fakes for the ``crm_auth`` functions and the ``crm_app`` login steps."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from argon2 import PasswordHasher

from g1crm.modules.identity.domain.secrets import (
    IdentityKeys,
    Passwords,
    csrf_session,
    csrf_token,
    read_access_token,
    token_hash,
)
from g1crm.modules.identity.repository.auth_lookup import CredentialRow, Rotation, SessionRow
from g1crm.modules.identity.service.impl import IP_FAILURE_LIMIT, IdentityService
from g1crm.modules.identity.service.ports import AccountStatus, PrincipalState
from g1crm.shared.errors import (
    AccountInactive,
    AuthenticationRequired,
    CSRFFailed,
    EmailNotVerified,
    InvalidCredentials,
    InvalidRefresh,
    RateLimited,
)

NOW = datetime.now(UTC)  # PyJWT checks "exp" against the real time
KEYS = IdentityKeys.derive("unit-test-master-secret-of-32-chars-at-least")
HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
PASSWORD = "correct horse 1"
ORG, USER = uuid4(), uuid4()


class Clock:
    def now(self) -> datetime:
        return NOW


@dataclass
class FakeFunctions:
    credential: CredentialRow | None = None
    ip_count: int = 0
    lock_after: datetime | None = None  # what record_login_attempt returns
    rotation: Rotation | None = None
    attempts: list[tuple[UUID | None, bool]] = field(default_factory=list)
    revoked: list[tuple[UUID, str]] = field(default_factory=list)
    lookups: list[str] = field(default_factory=list)
    sessions: dict[UUID, SessionRow] = field(default_factory=dict)

    async def ip_failures(self, ip_hash: bytes, since: datetime) -> int:
        assert since == NOW - timedelta(minutes=15)
        return self.ip_count

    async def find_login_credential(self, email: str) -> CredentialRow | None:
        self.lookups.append(email)
        return self.credential

    async def record_login_attempt(
        self, credential_id: UUID | None, ip: bytes, succeeded: bool
    ) -> tuple[UUID, datetime | None]:
        self.attempts.append((credential_id, succeeded))
        return uuid4(), self.lock_after

    async def rotate_refresh_token(self, old: bytes, new: bytes, expires: datetime) -> Rotation:
        assert expires == NOW + timedelta(days=7)
        assert self.rotation is not None
        return self.rotation

    async def revoke_session(self, session_id: UUID, reason: str) -> None:
        self.revoked.append((session_id, reason))

    async def get_session(self, session_id: UUID) -> SessionRow | None:
        return self.sessions.get(session_id)


@dataclass
class FakeSteps:
    status: AccountStatus | None = field(
        default_factory=lambda: AccountStatus("active", "sales_executive", "active")
    )
    session_id: UUID = field(default_factory=uuid4)
    events: list[str] = field(default_factory=list)
    sessions: list[tuple[UUID, bytes, datetime]] = field(default_factory=list)
    committed: int = 0
    rolled_back: int = 0
    opened_for: list[tuple[UUID, UUID]] = field(default_factory=list)

    async def lock_status(self, organization_id: UUID, user_id: UUID) -> AccountStatus | None:
        return self.status

    async def principal(self, organization_id: UUID, user_id: UUID) -> PrincipalState | None:
        return PrincipalState(
            role="sales_executive",
            status="active",
            team_id=None,
            timezone="Asia/Kolkata",
            full_name="Ana",
            email="ana@example.com",
            org_status="active",
            currency="INR",
            default_country="IN",
            ai_enabled=False,
            viewer_scope="organization",
            org_name="Acme",
            org_timezone="Asia/Kolkata",
            team_member_ids=frozenset(),
        )

    async def create_session(self, attempt: UUID, refresh: bytes, expires: datetime) -> UUID:
        self.sessions.append((attempt, refresh, expires))
        return self.session_id

    async def security_event(self, organization_id: UUID, event: str, user_id: UUID) -> None:
        self.events.append(event)

    @asynccontextmanager
    async def transaction(self, org: UUID, user: UUID) -> AsyncIterator["FakeSteps"]:
        self.opened_for.append((org, user))
        pending = list(self.events), list(self.sessions)
        try:
            yield self
        except BaseException:
            self.events, self.sessions = pending  # the rollback undoes the writes
            self.rolled_back += 1
            raise
        self.committed += 1


def credential(**overrides: Any) -> CredentialRow:
    values: dict[str, Any] = {
        "credential_id": uuid4(),
        "principal_kind": "user",
        "principal_id": USER,
        "organization_id": ORG,
        "password_hash": HASHER.hash(PASSWORD),
        "email_verified": True,
        "locked_until": None,
    }
    return CredentialRow(**{**values, **overrides})


def service(functions: FakeFunctions, steps: FakeSteps) -> IdentityService:
    return IdentityService(
        functions,  # type: ignore[arg-type]
        steps.transaction,
        KEYS,
        Passwords(HASHER),
        Clock(),
    )


def login(
    functions: FakeFunctions,
    steps: FakeSteps,
    email: str = "Ana@Example.com",
    password: str = PASSWORD,
) -> Any:
    return asyncio.run(service(functions, steps).login(email, password, "192.0.2.10"))


# ---------------------------------------------------------------------------- login


def test_a_correct_login_creates_one_session_and_issues_its_tokens() -> None:
    functions, steps = FakeFunctions(credential=credential()), FakeSteps()

    issued = login(functions, steps)

    assert functions.lookups == ["ana@example.com"]
    assert [ok for _, ok in functions.attempts] == [True]
    assert steps.opened_for == [(ORG, USER)] and steps.committed == 1
    assert steps.events == ["login"]
    [(_, refresh_hash, expires)] = steps.sessions
    assert refresh_hash == token_hash(issued.refresh_token)
    assert expires == NOW + timedelta(days=7)
    assert issued.session_id == steps.session_id
    claims = read_access_token(KEYS, issued.access_token)
    assert (claims.principal_id, claims.session_id) == (USER, steps.session_id)
    assert csrf_session(KEYS, issued.csrf_token, issued.csrf_token) == steps.session_id
    assert issued.expires_in == 900
    assert issued.profile is not None and issued.profile.email == "ana@example.com"


def test_a_wrong_password_is_recorded_and_answered_generically() -> None:
    functions, steps = FakeFunctions(credential=credential()), FakeSteps()

    with pytest.raises(InvalidCredentials):
        login(functions, steps, password="wrong horse 1")

    assert [ok for _, ok in functions.attempts] == [False]
    assert steps.events == ["login_failed"] and steps.sessions == []


def test_an_unknown_email_records_an_attempt_without_credential_or_event() -> None:
    functions, steps = FakeFunctions(credential=None), FakeSteps()

    with pytest.raises(InvalidCredentials) as refused:
        login(functions, steps)

    assert functions.attempts == [(None, False)]
    assert steps.opened_for == [] and steps.events == []
    assert str(refused.value) == "The email or password is incorrect."


def test_the_attempt_that_locks_the_account_also_records_the_lockout() -> None:
    functions = FakeFunctions(credential=credential(), lock_after=NOW + timedelta(minutes=15))
    steps = FakeSteps()

    with pytest.raises(InvalidCredentials):
        login(functions, steps, password="wrong horse 1")

    assert steps.events == ["login_failed", "lockout"]


def test_a_locked_account_refuses_even_the_right_password_generically() -> None:
    functions = FakeFunctions(
        credential=credential(locked_until=NOW + timedelta(minutes=5)),
        lock_after=NOW + timedelta(minutes=5),
    )
    steps = FakeSteps()

    with pytest.raises(InvalidCredentials):
        login(functions, steps)

    assert [ok for _, ok in functions.attempts] == [False]
    assert steps.events == ["login_failed"] and steps.sessions == []


def test_an_unverified_email_is_named_only_after_the_right_password() -> None:
    functions = FakeFunctions(credential=credential(email_verified=False))

    with pytest.raises(EmailNotVerified):
        login(functions, FakeSteps())
    with pytest.raises(InvalidCredentials):
        login(functions, FakeSteps(), password="wrong horse 1")


def test_a_platform_credential_cannot_log_in_here() -> None:
    functions = FakeFunctions(
        credential=credential(principal_kind="platform_user", organization_id=None)
    )
    steps = FakeSteps()

    with pytest.raises(InvalidCredentials):
        login(functions, steps)

    assert [ok for _, ok in functions.attempts] == [False]
    assert steps.opened_for == []


@pytest.mark.parametrize(
    "status",
    [
        AccountStatus("deactivated", "sales_executive", "active"),
        AccountStatus("active", "sales_executive", "suspended"),
        AccountStatus("active", "sales_manager", "closing"),
        AccountStatus("active", "org_admin", "closed"),
        None,
    ],
)
def test_an_inactive_user_or_organization_gets_no_session(status: AccountStatus | None) -> None:
    functions, steps = FakeFunctions(credential=credential()), FakeSteps(status=status)

    with pytest.raises(AccountInactive):
        login(functions, steps)

    assert steps.sessions == [] and steps.events == [] and steps.rolled_back == 1


def test_an_org_admin_may_log_in_while_the_organization_is_closing() -> None:
    steps = FakeSteps(status=AccountStatus("active", "org_admin", "closing"))
    login(FakeFunctions(credential=credential()), steps)
    assert steps.events == ["login"]


def test_too_many_failures_from_one_address_refuse_before_any_lookup() -> None:
    functions = FakeFunctions(credential=credential(), ip_count=IP_FAILURE_LIMIT)

    with pytest.raises(RateLimited) as refused:
        login(functions, FakeSteps())

    assert refused.value.retry_after == 900
    assert functions.lookups == [] and functions.attempts == []


def test_an_over_long_email_is_not_looked_up() -> None:
    functions = FakeFunctions(credential=credential())
    with pytest.raises(InvalidCredentials):
        login(functions, FakeSteps(), email="a" * 250 + "@example.com")
    assert functions.lookups == [] and functions.attempts == [(None, False)]


# ---------------------------------------------------------------------------- refresh


def refresh(
    functions: FakeFunctions, steps: FakeSteps, header: str | None, cookie: str | None
) -> Any:
    return asyncio.run(service(functions, steps).refresh("old-refresh", header, cookie))


def test_a_refresh_rotates_the_token_and_keeps_the_session() -> None:
    session = uuid4()
    functions = FakeFunctions(rotation=Rotation("ok", session, "user", USER, ORG))
    steps = FakeSteps()
    token = csrf_token(KEYS, session)

    issued = refresh(functions, steps, token, token)

    assert issued.session_id == session and issued.refresh_token != "old-refresh"
    assert read_access_token(KEYS, issued.access_token).session_id == session
    assert functions.revoked == []


@pytest.mark.parametrize("header", [None, "garbage"])
def test_a_refresh_without_a_valid_csrf_token_is_refused_before_rotation(
    header: str | None,
) -> None:
    functions = FakeFunctions(rotation=None)  # rotation would fail the test
    with pytest.raises(CSRFFailed):
        refresh(functions, FakeSteps(), header, csrf_token(KEYS, uuid4()))


@pytest.mark.parametrize("outcome", ["reused", "invalid"])
def test_a_reused_or_unknown_refresh_token_ends_the_session(outcome: str) -> None:
    session = uuid4()
    functions = FakeFunctions(rotation=Rotation(outcome, None, None, None, None))
    token = csrf_token(KEYS, session)
    with pytest.raises(InvalidRefresh):
        refresh(functions, FakeSteps(), token, token)


def test_a_csrf_token_of_another_session_is_refused() -> None:
    functions = FakeFunctions(rotation=Rotation("ok", uuid4(), "user", USER, ORG))
    token = csrf_token(KEYS, uuid4())
    with pytest.raises(CSRFFailed):
        refresh(functions, FakeSteps(), token, token)


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (AccountStatus("deactivated", "sales_executive", "active"), "user_deactivated"),
        (AccountStatus("active", "sales_executive", "suspended"), "admin_revoke"),
        (AccountStatus("active", "sales_executive", "closing"), "org_closed"),
        (None, "user_deactivated"),
    ],
)
def test_a_refresh_for_an_inactive_account_revokes_the_session(
    status: AccountStatus | None, reason: str
) -> None:
    session = uuid4()
    functions = FakeFunctions(rotation=Rotation("ok", session, "user", USER, ORG))
    token = csrf_token(KEYS, session)

    with pytest.raises(AuthenticationRequired):
        refresh(functions, FakeSteps(status=status), token, token)

    assert functions.revoked == [(session, reason)]


# ---------------------------------------------------------------------------- logout


def test_logout_revokes_the_callers_own_session_and_records_it() -> None:
    session, functions, steps = uuid4(), FakeFunctions(), FakeSteps()
    token = csrf_token(KEYS, session)

    asyncio.run(service(functions, steps).logout(session, token, token, steps, ORG, USER))

    assert functions.revoked == [(session, "logout")]
    assert steps.events == ["logout"]


@pytest.mark.parametrize("bound_to_other", [True, False])
def test_logout_needs_the_csrf_token_of_the_callers_session(bound_to_other: bool) -> None:
    session, functions, steps = uuid4(), FakeFunctions(), FakeSteps()
    token = csrf_token(KEYS, uuid4() if bound_to_other else session)

    with pytest.raises(CSRFFailed):
        asyncio.run(
            service(functions, steps).logout(
                session, token, None if not bound_to_other else token, steps, ORG, USER
            )
        )

    assert functions.revoked == [] and steps.events == []
