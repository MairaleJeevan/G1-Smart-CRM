"""Helpers for API tests: the real application, run with its lifespan, no database."""

import io
import logging
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any

import httpx
from fastapi import FastAPI

from g1crm.api.app import create_app
from g1crm.shared.logging import build_handler
from tests.conftest import make_settings

SECURITY_HEADERS = {
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
}


def make_app(extra_routes: Callable[[FastAPI], None] | None = None, **settings: object) -> FastAPI:
    """The production application factory. Extra routes are test-only and added here only."""
    app = create_app(make_settings(**settings))
    if extra_routes is not None:
        extra_routes(app)
    return app


@asynccontextmanager
async def client_for(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


def assert_security_headers(response: httpx.Response) -> None:
    for name, value in SECURITY_HEADERS.items():
        assert response.headers.get(name) == value, name
    vary = {token.strip().lower() for token in response.headers.get("vary", "").split(",")}
    assert "authorization" in vary
    assert response.headers.get("x-request-id")
    assert not [name for name in response.headers if name.lower().startswith("access-control-")]


def assert_err01(response: httpx.Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details", "reference_id"}
    assert error["code"] == code
    assert error["reference_id"] == response.headers["x-request-id"]
    assert_security_headers(response)
    return dict(error)


@contextmanager
def captured_log() -> Iterator[io.StringIO]:
    """The structured handler of shared logging, on the root logger, writing to a buffer."""
    stream = io.StringIO()
    handler = build_handler(stream)
    root = logging.getLogger()
    previous = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        yield stream
    finally:
        root.removeHandler(handler)
        root.setLevel(previous)
