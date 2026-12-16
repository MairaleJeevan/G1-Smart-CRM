"""T-ARCH-11: every route depends on ``get_request_context`` or ``get_platform_context``,
except the routes in ``g1crm/api/public_routes.py`` (LLD 1.17, 3.5.3; roadmap 4.4).

The route table of the real application is inspected in production and development
settings. Until F5 the route table contains only allowlisted routes (roadmap 4.4.8).
"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any, Final

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from starlette.routing import BaseRoute, Route

from g1crm.api.app import create_app
from g1crm.api.public_routes import (
    DEMO_ROUTES,
    DEVELOPMENT_DOCUMENTATION_PATHS,
    PUBLIC_ROUTES,
)
from g1crm.shared.settings import Environment
from tests.conftest import make_settings

CONTEXT_DEPENDENCIES = frozenset({"get_request_context", "get_platform_context"})
DEMO_CONTEXT_DEPENDENCY = "get_demo_context"  # demo mode only (PO decision)
DEPS_MODULE = "g1crm.api.deps"


def _calls(dependant: Dependant) -> Iterable[Callable[..., Any]]:
    for dependency in dependant.dependencies:
        if dependency.call is not None:
            yield dependency.call
        yield from _calls(dependency)


def _is_context_call(call: object, names: frozenset[str] = CONTEXT_DEPENDENCIES) -> bool:
    return (
        getattr(call, "__name__", None) in names
        and getattr(call, "__module__", None) == DEPS_MODULE
    )


@dataclass(frozen=True)
class EffectiveRoute:
    path: str
    route: BaseRoute
    inherited_calls: tuple[object, ...]


def effective_routes(
    routes: Iterable[BaseRoute], prefix: str = "", inherited: tuple[object, ...] = ()
) -> Iterator[EffectiveRoute]:
    """Flatten included routers. FastAPI >= 0.16x keeps them as lazy ``_IncludedRouter``
    entries (``original_router`` + ``include_context``); their prefix and router-level
    dependencies apply to every route inside. Anything unrecognised is yielded as is and
    reported, so an internal FastAPI change fails this test instead of hiding routes."""
    for route in routes:
        original = getattr(route, "original_router", None)
        context = getattr(route, "include_context", None)
        if original is not None and context is not None:
            extra = tuple(d.dependency for d in getattr(context, "dependencies", ()) or ())
            yield from effective_routes(
                original.routes, prefix + str(getattr(context, "prefix", "")), inherited + extra
            )
            continue
        path = getattr(route, "path", None)
        yield EffectiveRoute(
            prefix + path if isinstance(path, str) else repr(route), route, inherited
        )


def has_context_dependency(
    entry: EffectiveRoute, names: frozenset[str] = CONTEXT_DEPENDENCIES
) -> bool:
    if any(_is_context_call(call, names) for call in entry.inherited_calls):
        return True
    route = entry.route
    return isinstance(route, APIRoute) and any(
        _is_context_call(c, names) for c in _calls(route.dependant)
    )


def violations(app: FastAPI, *, production: bool, demo_mode: bool = False) -> list[str]:
    found: list[str] = []
    for entry in effective_routes(app.routes):
        route = entry.route
        if isinstance(route, APIRoute):
            for method in sorted(route.methods or ()):
                if (method, entry.path) in PUBLIC_ROUTES:
                    continue
                if (method, entry.path) in DEMO_ROUTES:
                    if production or not demo_mode:
                        found.append(f"{method} {entry.path}: demo route outside demo mode")
                    elif not has_context_dependency(entry, frozenset({DEMO_CONTEXT_DEPENDENCY})):
                        found.append(f"{method} {entry.path}: demo route without demo context")
                    continue
                if not has_context_dependency(entry):
                    found.append(f"{method} {entry.path}: no context dependency")
        elif isinstance(route, Route) and entry.path in DEVELOPMENT_DOCUMENTATION_PATHS:
            if production:
                found.append(f"{entry.path}: documentation route in production")
        else:
            found.append(f"{entry.path}: unexpected route type")
    return found


def api_routes(app: FastAPI) -> set[tuple[str, str]]:
    return {
        (method, entry.path)
        for entry in effective_routes(app.routes)
        if isinstance(entry.route, APIRoute)
        for method in entry.route.methods or ()
    }


@pytest.mark.parametrize("environment", [Environment.PRODUCTION, Environment.DEVELOPMENT])
def test_every_route_is_public_or_needs_a_context(environment: Environment) -> None:
    production = environment is Environment.PRODUCTION
    app = create_app(make_settings(environment=environment, debug=False))

    assert violations(app, production=production) == []


# Placeholders: create_app opens no connection (the lifespan does not run here).
AUTH_CONFIGURED: Final = {
    "db_host": "db.invalid",
    "db_name": "g1crm_test",
    "db_user": "crm_app",
    "db_password": "placeholder-app",
    "db_auth_user": "crm_auth",
    "db_auth_password": "placeholder-auth",
    "jwt_signing_key": "placeholder-signing-key-of-at-least-32-chars",
}
AUTH_ROUTES: Final = frozenset(r for r in PUBLIC_ROUTES if r[1].startswith("/api/v1/auth/"))


def test_without_authentication_configured_only_the_health_routes_exist() -> None:
    app = create_app(make_settings(environment=Environment.PRODUCTION, debug=False))
    assert api_routes(app) == set(PUBLIC_ROUTES - AUTH_ROUTES)  # no /api/v1 route at all
    assert all(isinstance(e.route, APIRoute) for e in effective_routes(app.routes))  # no docs


@pytest.mark.parametrize("environment", [Environment.PRODUCTION, Environment.DEVELOPMENT])
def test_with_authentication_every_crm_route_needs_the_request_context(
    environment: Environment,
) -> None:
    app = create_app(make_settings(environment=environment, debug=False, **AUTH_CONFIGURED))
    routes = api_routes(app)

    assert violations(app, production=environment is Environment.PRODUCTION) == []
    assert set(PUBLIC_ROUTES) <= routes  # every allowlisted route exists
    # Only login and refresh are public under /api/v1; the rest need get_request_context.
    assert {r for r in routes if r[1].startswith("/api/v1/")} - AUTH_ROUTES
    assert ("POST", "/api/v1/auth/logout") in routes
    assert ("GET", "/api/v1/users/me") in routes
    assert not routes & set(DEMO_ROUTES)


@pytest.mark.parametrize("missing", ["jwt_signing_key", "db_auth_user"])
def test_api_is_not_installed_without_every_authentication_setting(missing: str) -> None:
    values = {k: v for k, v in AUTH_CONFIGURED.items() if k != missing}
    if missing == "db_auth_user":
        values.pop("db_auth_password")
    app = create_app(make_settings(environment=Environment.PRODUCTION, debug=False, **values))
    assert not {r for r in api_routes(app) if r[1].startswith("/api/v1/")}


def test_a_planted_unauthenticated_route_is_reported() -> None:
    app = create_app(make_settings(environment=Environment.PRODUCTION, debug=False))

    @app.get("/api/v1/leads")
    async def planted() -> None:
        return None

    assert violations(app, production=True) == ["GET /api/v1/leads: no context dependency"]


def test_a_dependency_with_the_right_name_elsewhere_does_not_count() -> None:
    def get_request_context() -> None:  # defined in the test module, not in g1crm.api.deps
        return None

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/v1/leads")
    async def planted(ctx: None = Depends(get_request_context)) -> None:
        return None

    assert violations(app, production=True) == ["GET /api/v1/leads: no context dependency"]


def test_included_router_prefixes_and_router_dependencies_are_followed() -> None:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    inner = APIRouter()

    @inner.get("/customers")
    async def planted() -> None:
        return None

    outer = APIRouter()
    outer.include_router(inner, prefix="/v1")
    app.include_router(outer, prefix="/api")

    assert api_routes(app) == {("GET", "/api/v1/customers")}
    assert violations(app, production=True) == ["GET /api/v1/customers: no context dependency"]


def test_demo_mode_adds_exactly_the_demo_routes_each_with_the_demo_context() -> None:
    app = create_app(make_settings(environment=Environment.DEVELOPMENT, demo_mode=True))

    assert violations(app, production=False, demo_mode=True) == []
    assert api_routes(app) == set(PUBLIC_ROUTES - AUTH_ROUTES) | set(DEMO_ROUTES)


def test_demo_routes_are_absent_without_demo_mode() -> None:
    for environment in (Environment.PRODUCTION, Environment.DEVELOPMENT):
        app = create_app(make_settings(environment=environment, debug=False))
        assert not api_routes(app) & set(DEMO_ROUTES)


def test_demo_mode_is_refused_in_production() -> None:
    with pytest.raises(ValueError, match="G1CRM_DEMO_MODE"):
        make_settings(environment=Environment.PRODUCTION, debug=False, demo_mode=True)


def test_a_demo_path_without_the_demo_context_is_reported() -> None:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/demo/api/v1/leads")
    async def planted() -> None:
        return None

    assert violations(app, production=False, demo_mode=True) == [
        "GET /demo/api/v1/leads: demo route without demo context"
    ]
    assert violations(app, production=True) == [
        "GET /demo/api/v1/leads: demo route outside demo mode"
    ]
