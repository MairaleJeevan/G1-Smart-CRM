"""FastAPI application factory: the HTTP composition root (LLD 1.2; roadmap 4.4).

There is no module-level ``app`` object: the server builds one through the factory
(``uvicorn --factory g1crm.api.app:create_app``) and tests call ``create_app`` directly
with their own settings.

``create_app`` registers:

- ``RequestMiddleware``: correlation ID, the 3.10.2 headers, the 3.3.1 size limits, the
  generic 500 and the request log (``g1crm.api.middleware``);
- the ERR-01 error handlers (``g1crm.api.error_handlers``);
- the event bus with the subscriptions of ``g1crm.api.events_wiring``;
- the routers. Only the routes of ``g1crm.api.public_routes`` exist until F5, plus the
  demo-mode routes (``g1crm.api.demo``) when ``G1CRM_DEMO_MODE`` is on outside production.

The lifespan installs the structured logging (LLD 3.10.4), turns off the server's own access
log (it records the query string; the request log replaces it), creates the process's
``crm_app`` ``Database`` at startup (without connecting) and disposes it at shutdown. The
``crm_auth`` and ``crm_platform`` engines are added when their credential settings exist
(RB-02).
"""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from g1crm.api.demo import install_demo
from g1crm.api.error_handlers import install_error_handlers
from g1crm.api.events_wiring import build_event_bus
from g1crm.api.middleware import RequestMiddleware
from g1crm.api.routes import health
from g1crm.modules.ai.gateway.client import ClientFactory, build_client
from g1crm.shared.db.engine import Database
from g1crm.shared.logging import configure_logging
from g1crm.shared.settings import Settings, get_settings

API_VERSION = "0.1.0"

# Uvicorn's access log writes the full request line, query string included (LLD 3.10.4).
SERVER_ACCESS_LOGGER = "uvicorn.access"

DatabaseFactory = Callable[[Settings], Database]


def configure_process_logging(settings: Settings) -> None:
    configure_logging(settings.log_level)
    logging.getLogger(SERVER_ACCESS_LOGGER).disabled = True


def create_app(
    settings: Settings | None = None,
    *,
    database_factory: DatabaseFactory = Database.from_settings,
    ai_client_factory: ClientFactory = build_client,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_process_logging(settings)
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
        redirect_slashes=False,  # LLD 3.2: no trailing slash, no automatic redirects
    )
    app.state.settings = settings
    app.state.db = None
    app.state.event_bus = build_event_bus()

    install_error_handlers(app)
    app.add_middleware(RequestMiddleware)
    app.include_router(health.router)
    install_demo(
        app, settings, ai_client_factory
    )  # only when G1CRM_DEMO_MODE=true, never in production
    return app
