"""MVP authentication on real PostgreSQL (revision 0004; LLD 2.5.4, 3.5.2; Section 4 as
approved on 2026-12-16 for login, refresh, logout and ``GET /users/me``).

Every engine logs in with its own role: ``crm_auth`` for the pre-authentication functions,
``crm_app`` for the tenant transactions. ``crm_migrate`` (as ``crm_owner``) only seeds and
cleans up. Run only against the bootstrapped throwaway database (``verify_test_database``).
"""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from g1crm.api.app import create_app
from g1crm.api.identity_wiring import TenantLoginSteps
from g1crm.modules.identity.domain.secrets import (
    IdentityKeys,
    Passwords,
    csrf_token,
    ip_hash,
    token_hash,
)
from g1crm.modules.identity.repository.auth_lookup import AuthFunctions
from g1crm.modules.identity.service.impl import IdentityService
from g1crm.modules.identity.service.ports import LoginSteps
from g1crm.shared.clock import SystemClock
from g1crm.shared.errors import (
    AccountInactive,
    CSRFFailed,
    InvalidCredentials,
    InvalidRefresh,
)
from g1crm.shared.settings import Settings
from tests.integration.shared.db.conftest import EngineFor
from tests.integration.shared.db.support import (
    PERMISSION_DENIED,
    REAL_POSTGRES,
    Tenant,
    as_owner,
    make_uow,
    set_tenant,
    sqlstate,
)

pytestmark = REAL_POSTGRES

type Tenants = tuple[Tenant, Tenant]

PASSWORD = "correct horse 42"
HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
KEYS = IdentityKeys.derive(secrets.token_urlsafe(32))
SIGNING_KEY = secrets.token_urlsafe(32)


def email_of(user_id: UUID) -> str:
    return f"{user_id}@example.com"  # the seeded users' email (support._user)


async def add_credential(
    app_engine: AsyncEngine,
    owner_engine: AsyncEngine,
    tenant: Tenant,
    user_id: UUID,
    *,
    verified: bool = True,
) -> UUID:
    """The real crm_app functions create the credential and set the password; the email is
    marked verified as crm_owner (verification is not part of the MVP)."""
    async with app_engine.begin() as connection:
        await set_tenant(connection, tenant.id, tenant.admin)
        credential = (
            await connection.execute(
                text("SELECT auth.create_user_credential(:user, :email)"),
                {"user": user_id, "email": email_of(user_id)},
            )
        ).scalar_one()
        await connection.execute(
            text("SELECT auth.set_password(:user, :hash, NULL)"),
            {"user": user_id, "hash": HASHER.hash(PASSWORD)},
        )
    if verified:
        async with owner_engine.begin() as connection:
            await as_owner(connection)
            await connection.execute(
                text("UPDATE auth.credentials SET email_verified_at = now() WHERE id = :id"),
                {"id": credential},
            )
    return UUID(str(credential))


async def remove_auth_rows(owner_engine: AsyncEngine, *tenants: Tenant) -> None:
    """Before the tenants are removed: their security events and auth rows (crm_owner)."""
    async with owner_engine.begin() as connection:
        await as_owner(connection)
        for tenant in tenants:
            await connection.execute(
                text(
                    "DELETE FROM auth.login_attempts WHERE credential_id IN "
                    "(SELECT id FROM auth.credentials WHERE organization_id = :org)"
                ),
                {"org": tenant.id},
            )
            await connection.execute(
                text("DELETE FROM auth.credentials WHERE organization_id = :org"),
                {"org": tenant.id},
            )
            await connection.execute(
                text("DELETE FROM public.security_events WHERE organization_id = :org"),
                {"org": tenant.id},
            )


@pytest_asyncio.fixture
async def accounts(
    tenants: Tenants, app_engine: AsyncEngine, owner_engine: AsyncEngine
) -> AsyncIterator[Tenants]:
    """Credentials for Acme's admin, executive and deactivated user, and Rival's admin."""
    acme, rival = tenants
    try:
        for tenant, user in (
            (acme, acme.admin),
            (acme, acme.executive),
            (acme, acme.former),
            (rival, rival.admin),
        ):
            await add_credential(app_engine, owner_engine, tenant, user)
        yield tenants
    finally:
        await remove_auth_rows(owner_engine, acme, rival)


def build_service(engine_for: EngineFor) -> IdentityService:
    app_engine = engine_for("crm_app")

    @asynccontextmanager
    async def transaction(org: UUID, user: UUID) -> AsyncIterator[LoginSteps]:
        uow = make_uow(app_engine)
        await uow.begin(org, user)
        try:
            yield TenantLoginSteps(uow.session)
        except BaseException:
            await uow.rollback()
            raise
        await uow.commit()

    return IdentityService(
        AuthFunctions(engine_for("crm_auth").begin),
        transaction,
        KEYS,
        Passwords(HASHER),
        SystemClock(),
    )


def fresh_address() -> str:
    return f"198.51.100.{secrets.randbelow(250) + 1}"  # TEST-NET-2, a fresh bucket per run


# ---------------------------------------------------------------------------- privileges


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["crm_auth", "crm_app"])
@pytest.mark.parametrize("table", ["credentials", "sessions", "refresh_tokens", "login_attempts"])
async def test_no_login_role_reads_an_auth_table(
    engine_for: EngineFor, role: str, table: str
) -> None:
    async with engine_for(role).connect() as connection:
        with pytest.raises(DBAPIError) as refused:
            await connection.execute(text(f"SELECT 1 FROM auth.{table} LIMIT 1"))  # noqa: S608 - fixed names
    assert sqlstate(refused.value) == PERMISSION_DENIED


@pytest.mark.asyncio
async def test_crm_app_cannot_run_the_pre_authentication_functions(engine_for: EngineFor) -> None:
    async with engine_for("crm_app").connect() as connection:
        with pytest.raises(DBAPIError) as refused:
            await connection.execute(text("SELECT * FROM auth.find_login_credential('x')"))
    assert sqlstate(refused.value) == PERMISSION_DENIED


@pytest.mark.asyncio
async def test_a_credential_can_only_be_made_for_a_user_of_the_current_organization(
    tenants: Tenants, app_engine: AsyncEngine, owner_engine: AsyncEngine
) -> None:
    acme, rival = tenants
    try:
        async with app_engine.begin() as connection:
            await set_tenant(connection, acme.id, acme.admin)
            with pytest.raises(DBAPIError):
                await connection.execute(
                    text("SELECT auth.create_user_credential(:user, :email)"),
                    {"user": rival.admin, "email": email_of(rival.admin)},
                )
    finally:
        await remove_auth_rows(owner_engine, acme, rival)


# ---------------------------------------------------------------------------- service flows


@pytest.mark.asyncio
async def test_login_refresh_reuse_and_logout_round_trip(
    accounts: Tenants, engine_for: EngineFor
) -> None:
    acme, _ = accounts
    service = build_service(engine_for)
    functions = AuthFunctions(engine_for("crm_auth").begin)

    issued = await service.login(email_of(acme.executive).upper(), PASSWORD, fresh_address())
    assert issued.organization_id == acme.id and issued.principal_id == acme.executive
    assert issued.profile is not None and issued.profile.role == "sales_executive"
    session = await functions.get_session(issued.session_id)
    assert session is not None and not session.revoked and session.organization_id == acme.id

    rotated = await service.refresh(issued.refresh_token, issued.csrf_token, issued.csrf_token)
    assert rotated.session_id == issued.session_id
    assert rotated.refresh_token != issued.refresh_token

    # The old refresh token again: reuse revokes the whole session (AUTH-06).
    with pytest.raises(InvalidRefresh):
        await service.refresh(issued.refresh_token, issued.csrf_token, issued.csrf_token)
    session = await functions.get_session(issued.session_id)
    assert session is not None and session.revoked
    with pytest.raises(InvalidRefresh):
        await service.refresh(rotated.refresh_token, rotated.csrf_token, rotated.csrf_token)


@pytest.mark.asyncio
async def test_failed_logins_lock_the_account_and_are_recorded(
    accounts: Tenants, engine_for: EngineFor, app_engine: AsyncEngine
) -> None:
    acme, _ = accounts
    service = build_service(engine_for)
    address = fresh_address()

    for _ in range(5):
        with pytest.raises(InvalidCredentials):
            await service.login(email_of(acme.admin), "wrong password 1", address)
    with pytest.raises(InvalidCredentials):  # locked: even the right password is refused
        await service.login(email_of(acme.admin), PASSWORD, address)

    async with app_engine.begin() as connection:
        await set_tenant(connection, acme.id, acme.admin)
        events = (
            await connection.execute(
                text(
                    "SELECT event_type, count(*) FROM public.security_events "
                    "WHERE user_id = :user GROUP BY event_type"
                ),
                {"user": acme.admin},
            )
        ).all()
    assert {str(kind): int(count) for kind, count in events} == {"login_failed": 6, "lockout": 1}


@pytest.mark.asyncio
async def test_a_deactivated_user_with_the_right_password_gets_no_session(
    accounts: Tenants, engine_for: EngineFor
) -> None:
    acme, _ = accounts
    with pytest.raises(AccountInactive):
        await build_service(engine_for).login(email_of(acme.former), PASSWORD, fresh_address())


@pytest.mark.asyncio
async def test_create_session_refuses_an_attempt_of_another_user(
    accounts: Tenants, engine_for: EngineFor
) -> None:
    acme, _ = accounts
    functions = AuthFunctions(engine_for("crm_auth").begin)
    row = await functions.find_login_credential(email_of(acme.executive))
    assert row is not None
    attempt, _ = await functions.record_login_attempt(
        row.credential_id, ip_hash(KEYS, fresh_address()), True
    )
    async with engine_for("crm_app").begin() as connection:
        await set_tenant(connection, acme.id, acme.admin)  # not the attempt's user
        with pytest.raises(DBAPIError) as refused:
            await connection.execute(
                text("SELECT auth.create_session(:a, :h, :e)"),
                {"a": attempt, "h": token_hash("x"), "e": datetime.now(UTC) + timedelta(days=1)},
            )
    assert sqlstate(refused.value) == PERMISSION_DENIED


@pytest.mark.asyncio
async def test_refresh_with_the_csrf_token_of_another_session_is_refused(
    accounts: Tenants, engine_for: EngineFor
) -> None:
    acme, _ = accounts
    service = build_service(engine_for)
    issued = await service.login(email_of(acme.executive), PASSWORD, fresh_address())
    other = csrf_token(KEYS, uuid4())
    with pytest.raises(CSRFFailed):
        await service.refresh(issued.refresh_token, other, other)


# ---------------------------------------------------------------------------- HTTP, end to end


@pytest_asyncio.fixture
async def client(settings: Settings, accounts: Tenants) -> AsyncIterator[httpx.AsyncClient]:
    """The real application, lifespan included, in the test's event loop."""
    configured = settings.model_copy(update={"jwt_signing_key": SecretStr(SIGNING_KEY)})
    if configured.db_login("crm_auth") is None:
        pytest.fail("G1CRM_RUN_DB_TESTS=1 but the crm_auth login is not configured (RB-02)")
    app = create_app(configured)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://testserver") as test:
            yield test


async def sign_in(client: httpx.AsyncClient, user_id: UUID) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login", json={"email": email_of(user_id), "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['data']['access_token']}"}


@pytest.mark.asyncio
async def test_http_sign_in_reads_only_the_users_own_organization(
    client: httpx.AsyncClient, accounts: Tenants
) -> None:
    acme, rival = accounts
    bearer = await sign_in(client, acme.admin)

    me = await client.get("/api/v1/users/me", headers=bearer)
    assert me.status_code == 200 and me.json()["data"]["id"] == str(acme.admin)
    organization = await client.get("/api/v1/organization", headers=bearer)
    assert organization.json()["data"]["id"] == str(acme.id)

    customers = await client.get("/api/v1/customers", headers=bearer)
    assert customers.status_code == 200, customers.text
    ids = {row["id"] for row in customers.json()["data"]}
    assert str(acme.customer) in ids and str(rival.customer) not in ids
    other = await client.get(f"/api/v1/customers/{rival.customer}", headers=bearer)
    assert other.status_code == 404

    # AI (AIP8 wiring): status reads ai_usage in its own short unit of work.
    status = await client.get("/api/v1/ai/status", headers=bearer)
    assert status.status_code == 200, status.text
    assert status.json()["data"]["usage"]["tokens_used"] == 0
    conversations = await client.get("/api/v1/ai/conversations", headers=bearer)
    assert conversations.status_code == 200, conversations.text
    own = acme.row("ai_conversations")["id"]  # each tenant's admin has one seeded conversation
    assert [row["id"] for row in conversations.json()["data"]] == [str(own)]

    # Another organization's conversation is not found.
    foreign = rival.row("ai_conversations")["id"]
    hidden = await client.get(f"/api/v1/ai/conversations/{foreign}", headers=bearer)
    assert hidden.status_code == 404

    # Nor does another user of the same organization see the admin's conversation.
    colleague = await sign_in(client, acme.executive)
    theirs = await client.get("/api/v1/ai/conversations", headers=colleague)
    assert theirs.status_code == 200 and theirs.json()["data"] == []
    private = await client.get(f"/api/v1/ai/conversations/{own}", headers=colleague)
    assert private.status_code == 404


@pytest.mark.asyncio
async def test_http_logout_ends_the_session_on_the_next_request(
    client: httpx.AsyncClient, accounts: Tenants
) -> None:
    acme, _ = accounts
    bearer = await sign_in(client, acme.executive)
    csrf = client.cookies.get("__Host-g1_csrf")
    assert csrf

    refused = await client.post("/api/v1/auth/logout", headers=bearer)  # no CSRF header
    assert refused.status_code == 403
    logout = await client.post("/api/v1/auth/logout", headers=bearer | {"X-CSRF-Token": csrf})
    assert logout.status_code == 204

    assert (await client.get("/api/v1/users/me", headers=bearer)).status_code == 401


AI_SETTINGS = "/api/v1/organization/ai-settings"


@pytest.mark.asyncio
async def test_http_ai_settings_change_only_the_callers_organization(
    client: httpx.AsyncClient, accounts: Tenants
) -> None:
    """ORG-API-03, 04 over RLS: Org Admin only, version-checked, and only the caller's own
    organization changes."""
    acme, rival = accounts
    admin = await sign_in(client, acme.admin)
    current = await client.get(AI_SETTINGS, headers=admin)
    assert current.status_code == 200, current.text
    before = current.json()["data"]
    assert set(before) == {"ai_enabled", "ideal_customer_profile", "updated_at"}
    assert before["ai_enabled"] is False

    stale = await client.patch(
        AI_SETTINGS,
        headers=admin,
        json={"ai_enabled": True, "expected_updated_at": "2020-01-01T00:00:00Z"},
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "stale_record"

    changed = await client.patch(
        AI_SETTINGS,
        headers=admin,
        json={"ai_enabled": True, "expected_updated_at": before["updated_at"]},
    )
    assert changed.status_code == 200, changed.text
    after = changed.json()["data"]
    assert after["ai_enabled"] is True and after["updated_at"] != before["updated_at"]
    status = await client.get("/api/v1/ai/status", headers=admin)
    assert status.json()["data"]["organization_enabled"] is True

    executive = await sign_in(client, acme.executive)
    assert (await client.get(AI_SETTINGS, headers=executive)).status_code == 403
    refused = await client.patch(
        AI_SETTINGS,
        headers=executive,
        json={"ai_enabled": False, "expected_updated_at": after["updated_at"]},
    )
    assert refused.status_code == 403

    other = await sign_in(client, rival.admin)
    theirs = await client.get(AI_SETTINGS, headers=other)
    assert theirs.status_code == 200 and theirs.json()["data"]["ai_enabled"] is False
