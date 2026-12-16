"""The MVP identity routes over HTTP (AUTH-API-04, 06, 07; ME-API-01; LLD 3.5.1 cookies,
3.5.2 per-request authentication). The ``crm_auth`` functions and the ``crm_app`` steps are
fakes; the routes, the service, the tokens and the error handling are the real ones."""

from collections.abc import AsyncIterator, Iterator
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from g1crm.api.app import create_app
from g1crm.api.deps import IdentityRuntime, get_uow
from g1crm.modules.identity.domain.secrets import Passwords, issue_access_token
from g1crm.modules.identity.repository.auth_lookup import SessionRow
from g1crm.modules.identity.service.impl import IP_FAILURE_LIMIT, IdentityService
from g1crm.shared.settings import Environment
from tests.architecture.test_endpoint_auth import AUTH_CONFIGURED
from tests.conftest import make_settings
from tests.unit.identity.test_service import (
    HASHER,
    KEYS,
    NOW,
    ORG,
    PASSWORD,
    USER,
    Clock,
    FakeFunctions,
    FakeSteps,
    credential,
)

LOGIN = "/api/v1/auth/login"


class _NotBegun:
    """Stands in for the request's unit of work: these tests never reach ``begin``."""

    async def begin(self, *args: Any) -> None:
        raise AssertionError("an unauthenticated request must not open a transaction")


async def _no_uow() -> AsyncIterator[_NotBegun]:
    yield _NotBegun()


@pytest.fixture
def functions() -> FakeFunctions:
    return FakeFunctions(credential=credential())


@pytest.fixture
def client(functions: FakeFunctions) -> Iterator[TestClient]:
    app = create_app(make_settings(environment=Environment.DEVELOPMENT, **AUTH_CONFIGURED))
    steps = FakeSteps()
    service = IdentityService(
        functions,  # type: ignore[arg-type]
        steps.transaction,
        KEYS,
        Passwords(HASHER),
        Clock(),
    )
    app.state.identity = IdentityRuntime(functions, KEYS, service, Clock())  # type: ignore[arg-type]
    app.dependency_overrides[get_uow] = _no_uow
    # No lifespan: nothing connects. HTTPS so the client keeps and sends Secure cookies.
    yield TestClient(app, base_url="https://testserver")


def cookie_headers(response: Any) -> dict[str, str]:
    return {h.split("=", 1)[0]: h for h in response.headers.get_list("set-cookie")}


def test_login_returns_the_access_token_and_sets_the_two_cookies(client: TestClient) -> None:
    response = client.post(LOGIN, json={"email": "ana@example.com", "password": PASSWORD})

    assert response.status_code == 200
    data = response.json()["data"]
    assert set(data) == {"access_token", "expires_in", "user", "organization"}
    assert data["expires_in"] == 900
    assert data["user"]["id"] == str(USER) and data["user"]["email"] == "ana@example.com"
    assert "record.create" in data["user"]["permissions"]
    assert data["organization"]["id"] == str(ORG) and data["organization"]["name"] == "Acme"
    cookies = cookie_headers(response)
    refresh = cookies["__Secure-g1_refresh"].lower()
    for attribute in ("httponly", "secure", "samesite=strict", "path=/api/v1/auth/refresh"):
        assert attribute in refresh
    assert "max-age=604800" in refresh
    csrf = cookies["__Host-g1_csrf"].lower()
    for attribute in ("secure", "samesite=strict", "path=/"):
        assert attribute in csrf
    assert "httponly" not in csrf
    assert data["access_token"] not in str(cookies)  # the access token is never a cookie
    assert response.headers["cache-control"] == "no-store"


def test_a_failed_login_is_a_generic_401_without_cookies(client: TestClient) -> None:
    response = client.post(LOGIN, json={"email": "ana@example.com", "password": "wrong 1234"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"
    assert "set-cookie" not in response.headers


def test_the_address_throttle_answers_429_with_retry_after(
    client: TestClient, functions: FakeFunctions
) -> None:
    functions.ip_count = IP_FAILURE_LIMIT
    response = client.post(LOGIN, json={"email": "ana@example.com", "password": PASSWORD})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert response.headers["retry-after"] == "900"


def test_login_accepts_json_only_and_no_unknown_field(client: TestClient) -> None:
    as_form = client.post(LOGIN, data={"email": "ana@example.com", "password": PASSWORD})
    assert as_form.status_code == 415
    extra = client.post(
        LOGIN, json={"email": "ana@example.com", "password": PASSWORD, "organization_id": "x"}
    )
    assert extra.status_code == 422


def test_refresh_needs_the_double_submitted_csrf_token(client: TestClient) -> None:
    client.post(LOGIN, json={"email": "ana@example.com", "password": PASSWORD})

    response = client.post("/api/v1/auth/refresh")  # cookies sent, no X-CSRF-Token header

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


@pytest.mark.parametrize(
    "authorization", [None, "Bearer", "Bearer not-a-token", "Basic abc", "bearer  "]
)
def test_users_me_without_a_valid_bearer_token_is_401(
    client: TestClient, authorization: str | None
) -> None:
    headers = {} if authorization is None else {"Authorization": authorization}
    response = client.get("/api/v1/users/me", headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


@pytest.mark.parametrize(
    "session",
    [
        None,
        SessionRow("user", USER, ORG, revoked=True, expires_at=NOW + timedelta(days=1)),
        SessionRow("user", USER, ORG, revoked=False, expires_at=NOW - timedelta(seconds=1)),
        SessionRow("platform_user", USER, None, revoked=False, expires_at=NOW + timedelta(days=1)),
        SessionRow("user", uuid4(), ORG, revoked=False, expires_at=NOW + timedelta(days=1)),
    ],
    ids=["unknown", "revoked", "expired", "platform", "other principal"],
)
def test_a_valid_token_for_an_unusable_session_is_401_before_any_transaction(
    client: TestClient, functions: FakeFunctions, session: SessionRow | None
) -> None:
    session_id = uuid4()
    if session is not None:
        functions.sessions[session_id] = session
    token = issue_access_token(KEYS, USER, session_id, NOW)

    response = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401  # _NotBegun fails the test if a transaction opens


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/customers"),
        ("GET", "/api/v1/leads"),
        ("GET", "/api/v1/opportunities"),
        ("GET", "/api/v1/tasks"),
        ("GET", "/api/v1/dashboard"),
        ("GET", "/api/v1/organization"),
        ("POST", "/api/v1/auth/logout"),
    ],
)
def test_crm_routes_refuse_requests_without_a_token(
    client: TestClient, method: str, path: str
) -> None:
    assert client.request(method, path).status_code == 401
