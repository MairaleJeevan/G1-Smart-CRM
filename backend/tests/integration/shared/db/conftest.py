"""Fixtures for the F2b tests. Every engine logs in with its own RB-02 role."""

from collections.abc import AsyncIterator, Callable

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from g1crm.shared.db.engine import (
    DatabaseCredentials,
    DbIdentity,
    build_identity_url,
    create_identity_engine,
)
from g1crm.shared.settings import Settings
from tests.integration.shared.db.support import Tenant, build_tenant, remove, seed
from tests.support.db_target import verify_test_database

type EngineFor = Callable[[str], AsyncEngine]


def credentials(settings: Settings, role: str) -> DatabaseCredentials:
    login = settings.db_login(role)
    if login is None:
        pytest.fail(f"G1CRM_RUN_DB_TESTS=1 but the {role} login is not configured (RB-02)")
    return DatabaseCredentials(*login)


@pytest_asyncio.fixture
async def settings() -> Settings:
    loaded = Settings()
    if not loaded.database_configured:
        pytest.fail("G1CRM_RUN_DB_TESTS=1 but G1CRM_DB_* settings are not configured")
    await verify_test_database(loaded)  # H1: only a database made by the bootstrap script
    return loaded


@pytest_asyncio.fixture
async def engine_for(settings: Settings) -> AsyncIterator[EngineFor]:
    """Engines built by the production factory, with a pool of exactly one connection: each
    transaction of a test reuses the connection of the one before it."""
    single = settings.model_copy(update={"db_pool_size": 1, "db_max_overflow": 0})
    engines: dict[str, AsyncEngine] = {}

    def build(role: str) -> AsyncEngine:
        if role not in engines:
            url = build_identity_url(single, credentials(single, role))
            # crm_worker has no API identity; only its application_name differs.
            known = role in {identity.value for identity in DbIdentity}
            identity = DbIdentity(role) if known else DbIdentity.APP
            engines[role] = create_identity_engine(url, identity, single)
        return engines[role]

    yield build
    for engine in engines.values():
        await engine.dispose()


@pytest.fixture
def app_engine(engine_for: EngineFor) -> AsyncEngine:
    return engine_for("crm_app")


@pytest_asyncio.fixture
async def owner_engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    """``crm_migrate``, for seeding and clean-up only (see ``support``)."""
    url = build_identity_url(settings, credentials(settings, "crm_migrate"))
    engine = create_async_engine(url, poolclass=NullPool, hide_parameters=True)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def tenants(owner_engine: AsyncEngine) -> AsyncIterator[tuple[Tenant, Tenant]]:
    pair = build_tenant("Acme"), build_tenant("Rival")
    await seed(owner_engine, *pair)
    yield pair
    await remove(owner_engine, *pair)
