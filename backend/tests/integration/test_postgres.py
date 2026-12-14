"""REAL PostgreSQL integration tests. No mocks.

Skipped unless ``G1CRM_RUN_DB_TESTS=1``. They connect with the G1CRM_DB_* settings
(environment or .env). They create no table, role or other object, and change no data.

Target guard (F3a hardening H1): before any test, ``verify_test_database`` refuses the
development and system databases by name, then refuses any database whose comment is not
the exact bootstrap provenance marker. These tests therefore run only against a database
created by ``ops/db/bootstrap_roles.sql``, never the development database.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from typing import Any, cast

import httpx
import pytest
import pytest_asyncio
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from g1crm.api.app import create_app
from g1crm.shared.db.engine import Database, build_database_url
from g1crm.shared.db.session import session_scope
from g1crm.shared.settings import Settings
from tests.support.db_target import verify_test_database

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("G1CRM_RUN_DB_TESTS") != "1",
        reason="real PostgreSQL tests: set G1CRM_RUN_DB_TESTS=1 to run",
    ),
]


@pytest_asyncio.fixture
async def settings() -> Settings:
    loaded = Settings()
    if not loaded.database_configured:
        pytest.fail("G1CRM_RUN_DB_TESTS=1 but G1CRM_DB_* settings are not configured")
    await verify_test_database(loaded)  # H1: never the development or a system database
    return loaded


@pytest_asyncio.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    db = Database.from_settings(settings)
    try:
        yield db
    finally:
        await db.dispose()


@pytest.mark.asyncio
async def test_select_1(database: Database) -> None:
    await database.ping()


@pytest.mark.asyncio
async def test_runtime_account_is_not_privileged(database: Database) -> None:
    async with database.engine.connect() as connection:
        row = (
            await connection.execute(
                text(
                    "SELECT rolsuper, rolbypassrls, rolcreaterole, rolreplication "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
        ).one()

    assert tuple(row) == (False, False, False, False)


@pytest.mark.asyncio
async def test_health_db_endpoint(settings: Settings) -> None:
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


@pytest.mark.asyncio
async def test_wrong_password_reports_unavailable(settings: Settings) -> None:
    wrong = settings.model_copy(update={"db_password": SecretStr("definitely-not-the-password")})
    app = create_app(wrong)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health/db")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
    assert "definitely-not-the-password" not in response.text


@pytest.mark.asyncio
async def test_session_returns_connection_to_pool(database: Database) -> None:
    pool = cast(Any, database.engine.pool)

    async with session_scope(database) as session:
        assert (await session.execute(text("SELECT 1"))).scalar_one() == 1
        assert pool.checkedout() == 1
    assert pool.checkedout() == 0

    with pytest.raises(ValueError, match="rollback path"):
        async with session_scope(database) as session:
            await session.execute(text("SELECT 1"))
            raise ValueError("rollback path")
    assert pool.checkedout() == 0


@pytest.mark.asyncio
async def test_dispose_closes_server_connections(settings: Settings) -> None:
    database = Database.from_settings(settings)
    async with database.engine.connect() as connection:
        pid = (await connection.execute(text("SELECT pg_backend_pid()"))).scalar_one()

    probe = create_async_engine(build_database_url(settings), poolclass=NullPool)
    try:
        query = text("SELECT count(*) FROM pg_stat_activity WHERE pid = :pid")
        async with probe.connect() as connection:
            assert (await connection.execute(query, {"pid": pid})).scalar_one() == 1

        await database.dispose()

        remaining = 1
        for _ in range(20):  # the server process may take a moment to exit
            async with probe.connect() as connection:
                remaining = (await connection.execute(query, {"pid": pid})).scalar_one()
            if remaining == 0:
                break
            await asyncio.sleep(0.1)
        assert remaining == 0
    finally:
        await probe.dispose()
