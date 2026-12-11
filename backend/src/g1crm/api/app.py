"""FastAPI application factory.

There is no module-level ``app`` object: the server builds one through the factory
(``uvicorn --factory g1crm.api.app:create_app``) and tests call ``create_app`` directly
with their own settings.

The lifespan creates the process's ``Database`` at startup (without connecting) and
disposes it at shutdown, which closes every pooled connection.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from g1crm.api.routes import health
from g1crm.shared.db.engine import Database
from g1crm.shared.settings import Settings, get_settings

API_VERSION = "0.1.0"

DatabaseFactory = Callable[[Settings], Database]


def create_app(
    settings: Settings | None = None,
    *,
    database_factory: DatabaseFactory = Database.from_settings,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = database_factory(settings) if settings.database_configured else None
        app.state.db = database
        try:
            yield
        finally:
            app.state.db = None
            if database is not None:
                await database.dispose()

    # Interactive API docs are not exposed in production.
    docs_enabled = not settings.is_production

    app = FastAPI(
        title=settings.app_name,
        version=API_VERSION,
        debug=settings.debug,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = None

    app.include_router(health.router)
    return app
