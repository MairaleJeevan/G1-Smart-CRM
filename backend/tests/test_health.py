from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio

from g1crm.api.app import create_app
from g1crm.shared.settings import Environment, Settings
from tests.conftest import make_settings


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    # No database configured: the liveness endpoint must not depend on PostgreSQL.
    app = create_app(make_settings())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.mark.asyncio
async def test_health_returns_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_health_rejects_other_methods(client: httpx.AsyncClient) -> None:
    response = await client.post("/health")

    assert response.status_code == 405


def test_production_settings_hide_api_docs() -> None:
    app = create_app(make_settings(environment=Environment.PRODUCTION, debug=False))

    assert app.docs_url is None
    assert app.openapi_url is None


def test_debug_is_refused_in_production() -> None:
    with pytest.raises(ValueError, match="G1CRM_DEBUG"):
        Settings(_env_file=None, environment=Environment.PRODUCTION, debug=True)  # type: ignore[call-arg]
