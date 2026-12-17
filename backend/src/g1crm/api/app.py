"""FastAPI application factory: the HTTP composition root (LLD 1.2; roadmap 4.4).

There is no module-level ``app`` object: the server builds one through the factory
(``uvicorn --factory g1crm.api.app:create_app``) and tests call ``create_app`` directly
with their own settings.

``create_app`` registers:

- ``RequestMiddleware``: correlation ID, the 3.10.2 headers, the 3.3.1 size limits, the
  generic 500 and the request log (``g1crm.api.middleware``);
- the ERR-01 error handlers (``g1crm.api.error_handlers``);
- the event bus with the subscriptions of ``g1crm.api.events_wiring``;
- the routers: health; the authenticated CRM API under ``/api/v1`` (``g1crm.api.v1``) when
  the database, the ``crm_auth`` login and ``G1CRM_JWT_SIGNING_KEY`` are configured; the
  demo-mode routes (``g1crm.api.demo``) when ``G1CRM_DEMO_MODE`` is on outside production.

The lifespan installs the structured logging (LLD 3.10.4), turns off the server's own access
log (it records the query string; the request log replaces it), creates the process's
``crm_app`` ``Database`` at startup (without connecting) and disposes it at shutdown. With
``/api/v1`` installed it also creates the ``crm_auth`` engine and the identity runtime
(keys, Argon2id pool, ``IdentityService``). The ``crm_platform`` engine waits for Super
Admin login (not approved yet).
"""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from g1crm.api.ai_wiring import build_api_ai
from g1crm.api.demo import install_demo
from g1crm.api.deps import IdentityRuntime, login_transactions
from g1crm.api.error_handlers import install_error_handlers
from g1crm.api.events_wiring import build_event_bus
from g1crm.api.middleware import RequestMiddleware
from g1crm.api.routes import health
from g1crm.api.v1 import api_configured, install_api
from g1crm.modules.ai.gateway.client import ClientFactory, build_client
from g1crm.modules.ai.gateway.ollama import OllamaClientFactory, build_ollama_client
from g1crm.modules.identity.domain.secrets import IdentityKeys, Passwords
from g1crm.modules.identity.repository.auth_lookup import AuthFunctions, build_auth_engine
from g1crm.modules.identity.service.impl import IdentityService
from g1crm.shared.clock import SystemClock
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
    ollama_client_factory: OllamaClientFactory = build_ollama_client,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_process_logging(settings)
        database = database_factory(settings) if settings.database_configured else None
        app.state.db = database
        auth_engine = (
            build_auth_engine(settings)
            if database is not None and api_configured(settings)
            else None
        )
        if database is not None and auth_engine is not None and settings.jwt_signing_key:
            functions = AuthFunctions(auth_engine.begin)
            keys = IdentityKeys.derive(settings.jwt_signing_key.get_secret_value())
            clock = SystemClock()
            app.state.identity = IdentityRuntime(
                functions=functions,
                keys=keys,
                service=IdentityService(
                    functions,
                    login_transactions(database, app.state.event_bus),
                    keys,
                    Passwords(),
                    clock,
                ),
                clock=clock,
            )
            app.state.api_ai = build_api_ai(
                settings,
                database,
                app.state.event_bus,
                ai_client_factory,
                ollama_client_factory,
                clock,
            )
        try:
            yield
        finally:
            app.state.api_ai = None
            app.state.identity = None
            app.state.db = None
            if auth_engine is not None:
                await auth_engine.dispose()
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
    app.state.identity = None
    app.state.api_ai = None
    app.state.event_bus = build_event_bus()

    install_error_handlers(app)
    app.add_middleware(RequestMiddleware)
    app.include_router(health.router)
    install_api(app, settings)  # /api/v1, only when authentication is configured
    install_demo(
        app, settings, ai_client_factory, ollama_client_factory
    )  # only when G1CRM_DEMO_MODE=true, never in production
    return app
