"""Database layer tests that need NO PostgreSQL server.

Two kinds, marked in each test's docstring:
- MOCKED: the database object or session is a test double.
- REAL DRIVER, NO SERVER: real SQLAlchemy/asyncpg code pointed at a closed local port,
  to prove that a genuine connection failure is handled.
"""

import logging
import socket
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.api.app import create_app
from g1crm.shared.db.engine import Database, build_database_url
from g1crm.shared.db.session import DbSession, session_scope
from tests.conftest import FAKE_DB_PASSWORD, FAKE_DB_SETTINGS, make_settings

# --------------------------------------------------------------------------- helpers


class FakeDatabase:
    """MOCKED stand-in for ``Database``."""

    def __init__(self, ping_error: BaseException | None = None) -> None:
        self.ping_error = ping_error
        self.ping_calls = 0
        self.dispose_calls = 0
        self.session = AsyncMock(spec=AsyncSession)
        self.session_factory = Mock(return_value=self.session)

    async def ping(self) -> None:
        self.ping_calls += 1
        if self.ping_error is not None:
            raise self.ping_error

    async def dispose(self) -> None:
        self.dispose_calls += 1


def app_with(database: Any, **settings: Any) -> FastAPI:
    return create_app(
        make_settings(**FAKE_DB_SETTINGS, **settings),
        database_factory=lambda _settings: cast(Database, database),
    )


async def call(app: FastAPI, path: str) -> httpx.Response:
    """Run the app with its lifespan and make one request."""
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)


def closed_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
    return port  # closed again on exit: nothing listens there


# --------------------------------------------------------------------------- settings


def test_database_is_optional() -> None:
    settings = make_settings()

    assert settings.database_configured is False


def test_partial_database_configuration_is_refused_without_echoing_values() -> None:
    with pytest.raises(ValidationError) as info:
        make_settings(db_host="localhost", db_password="do-not-echo-me")

    message = str(info.value)
    assert "G1CRM_DB_NAME" in message
    assert "G1CRM_DB_USER" in message
    assert "do-not-echo-me" not in message


@pytest.mark.parametrize("user", ["postgres", "Postgres", "root"])
def test_administrative_account_is_refused(user: str) -> None:
    with pytest.raises(ValidationError, match="dedicated application account"):
        make_settings(**{**FAKE_DB_SETTINGS, "db_user": user})


def test_empty_password_is_refused() -> None:
    with pytest.raises(ValidationError, match="G1CRM_DB_PASSWORD"):
        make_settings(**{**FAKE_DB_SETTINGS, "db_password": ""})


def test_password_is_hidden_in_settings_repr() -> None:
    assert FAKE_DB_PASSWORD not in repr(make_settings(**FAKE_DB_SETTINGS))


# --------------------------------------------------------------------------- engine


def test_url_uses_asyncpg_and_hides_password() -> None:
    url = build_database_url(make_settings(**FAKE_DB_SETTINGS, db_port=6543))

    assert url.drivername == "postgresql+asyncpg"
    assert (url.host, url.port, url.database, url.username) == (
        "db.invalid",
        6543,
        "g1crm_test",
        "g1crm_test",
    )
    assert url.password == FAKE_DB_PASSWORD
    assert FAKE_DB_PASSWORD not in str(url)


@pytest.mark.asyncio
async def test_engine_pool_configuration() -> None:
    """REAL DRIVER, NO SERVER: creating the engine does not connect."""
    database = Database.from_settings(
        make_settings(**FAKE_DB_SETTINGS, db_pool_size=7, db_pool_timeout_seconds=4)
    )
    try:
        pool = cast(Any, database.engine.pool)
        assert pool.size() == 7
        assert pool.timeout() == 4
        assert pool.checkedout() == 0
    finally:
        await database.dispose()


# --------------------------------------------------------------------------- /health/db


@pytest.mark.asyncio
async def test_health_db_ok() -> None:
    """MOCKED: ping succeeds."""
    database = FakeDatabase()

    response = await call(app_with(database), "/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    assert response.headers["cache-control"] == "no-store"
    assert database.ping_calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        ConnectionRefusedError(f"password={FAKE_DB_PASSWORD} host=db.invalid"),
        TimeoutError(),
        RuntimeError(f"internal detail {FAKE_DB_PASSWORD}"),
    ],
)
async def test_health_db_failure_reveals_nothing(
    error: BaseException, caplog: pytest.LogCaptureFixture
) -> None:
    """MOCKED: ping fails; response and log contain no credentials or exception text."""
    caplog.set_level(logging.WARNING)

    response = await call(app_with(FakeDatabase(ping_error=error)), "/health/db")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
    for text in (response.text, caplog.text):
        assert FAKE_DB_PASSWORD not in text
        assert "db.invalid" not in text
    assert type(error).__name__ in caplog.text


@pytest.mark.asyncio
async def test_health_db_not_configured() -> None:
    response = await call(create_app(make_settings()), "/health/db")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "not_configured"}


@pytest.mark.asyncio
async def test_health_db_real_connection_failure(caplog: pytest.LogCaptureFixture) -> None:
    """REAL DRIVER, NO SERVER: asyncpg is refused on a closed local port."""
    caplog.set_level(logging.WARNING)
    settings = {
        **FAKE_DB_SETTINGS,
        "db_host": "127.0.0.1",
        "db_port": closed_local_port(),
        "db_connect_timeout_seconds": 2,
        "db_health_timeout_seconds": 5,
    }
    app = create_app(make_settings(**settings))

    response = await call(app, "/health/db")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
    assert FAKE_DB_PASSWORD not in response.text + caplog.text


# --------------------------------------------------------------------------- lifespan


@pytest.mark.asyncio
async def test_lifespan_creates_and_disposes_database() -> None:
    """MOCKED: the database is created at startup and disposed exactly once at shutdown."""
    database = FakeDatabase()
    app = app_with(database)

    async with app.router.lifespan_context(app):
        assert app.state.db is database
        assert database.dispose_calls == 0

    assert database.dispose_calls == 1
    assert app.state.db is None


@pytest.mark.asyncio
async def test_lifespan_without_database_configuration() -> None:
    factory = Mock()
    app = create_app(make_settings(), database_factory=factory)

    async with app.router.lifespan_context(app):
        assert app.state.db is None

    factory.assert_not_called()


# --------------------------------------------------------------------------- sessions


def mock_database() -> tuple[Database, AsyncMock]:
    session = AsyncMock(spec=AsyncSession)
    database = SimpleNamespace(session_factory=Mock(return_value=session))
    return cast(Database, database), session


@pytest.mark.asyncio
async def test_session_commits_and_closes_on_success() -> None:
    """MOCKED session."""
    database, session = mock_database()

    async with session_scope(database) as s:
        assert s is session

    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()
    session.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_session_rolls_back_and_closes_on_error() -> None:
    """MOCKED session."""
    database, session = mock_database()

    with pytest.raises(ValueError, match="boom"):
        async with session_scope(database):
            raise ValueError("boom")

    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()
    session.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_session_rolls_back_and_closes_when_commit_fails() -> None:
    """MOCKED session."""
    database, session = mock_database()
    session.commit.side_effect = RuntimeError("commit failed")

    with pytest.raises(RuntimeError, match="commit failed"):
        async with session_scope(database):
            pass

    session.rollback.assert_awaited_once()
    session.close.assert_awaited_once()


def _routes(app: FastAPI) -> None:
    @app.get("/_test/ok")
    async def ok(session: DbSession) -> dict[str, bool]:
        return {"ok": True}

    @app.get("/_test/error")
    async def error(session: DbSession) -> dict[str, bool]:
        raise ValueError("route failed")


@pytest.mark.asyncio
async def test_dependency_commits_before_the_response() -> None:
    """MOCKED: a failed commit gives 500, never a 200 that was not saved."""
    database = FakeDatabase()
    database.session.commit.side_effect = RuntimeError("commit failed")
    app = app_with(database)
    _routes(app)

    response = await call(app, "/_test/ok")

    assert response.status_code == 500
    database.session.rollback.assert_awaited_once()
    database.session.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_dependency_success_and_route_error() -> None:
    """MOCKED: success commits once; a route error rolls back; both close the session."""
    database = FakeDatabase()
    app = app_with(database)
    _routes(app)

    ok = await call(app, "/_test/ok")
    assert ok.status_code == 200
    database.session.commit.assert_awaited_once()

    failed = await call(app, "/_test/error")
    assert failed.status_code == 500
    database.session.commit.assert_awaited_once()  # not again
    database.session.rollback.assert_awaited_once()
    assert database.session.close.await_count == 2


@pytest.mark.asyncio
async def test_dependency_without_database_fails_closed() -> None:
    """No database configured: a route needing a session does not run."""
    app = create_app(make_settings())
    _routes(app)

    response = await call(app, "/_test/ok")

    assert response.status_code == 500
