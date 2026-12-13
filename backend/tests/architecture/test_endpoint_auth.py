"""T-ARCH-11: every route depends on ``get_request_context`` or ``get_platform_context``,
except the routes in ``g1crm/api/public_routes.py`` (LLD 1.17, 3.5.3; roadmap 4.4).

The route table of the real application is inspected in production and development
settings. Until F5 the route table contains only allowlisted routes (roadmap 4.4.8).
"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from starlette.routing import BaseRoute, Route

from g1crm.api.app import create_app
from g1crm.api.public_routes import DEVELOPMENT_DOCUMENTATION_PATHS, PUBLIC_ROUTES
from g1crm.shared.settings import Environment
from tests.conftest import make_settings

CONTEXT_DEPENDENCIES = frozenset({"get_request_context", "get_platform_context"})
DEPS_MODULE = "g1crm.api.deps"


def _calls(dependant: Dependant) -> Iterable[Callable[..., Any]]:
    for dependency in dependant.dependencies:
        if dependency.call is not None:
            yield dependency.call
        yield from _calls(dependency)


def _is_context_call(call: object) -> bool:
    return (
        getattr(call, "__name__", None) in CONTEXT_DEPENDENCIES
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


def has_context_dependency(entry: EffectiveRoute) -> bool:
    if any(_is_context_call(call) for call in entry.inherited_calls):
        return True
    route = entry.route
    return isinstance(route, APIRoute) and any(_is_context_call(c) for c in _calls(route.dependant))


def violations(app: FastAPI, *, production: bool) -> list[str]:
    found: list[str] = []
    for entry in effective_routes(app.routes):
        route = entry.route
        if isinstance(route, APIRoute):
            for method in sorted(route.methods or ()):
                if (method, entry.path) in PUBLIC_ROUTES:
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


def test_until_f5_the_route_table_holds_only_allowlisted_routes() -> None:
    app = create_app(make_settings(environment=Environment.PRODUCTION, debug=False))
    assert api_routes(app) == set(PUBLIC_ROUTES)  # every allowlisted route exists, nothing else
    assert all(isinstance(e.route, APIRoute) for e in effective_routes(app.routes))  # no docs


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
