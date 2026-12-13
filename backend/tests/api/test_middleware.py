"""Middleware: correlation ID, 3.10.2 headers, 3.3.1 size limits, request log (LLD 3.10.4)."""

import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI, Request

from g1crm.api.app import SERVER_ACCESS_LOGGER
from g1crm.api.middleware import (
    IMPORT_REQUEST_LIMIT,
    JSON_BODY_LIMIT,
    body_limit_for,
    correlation_id_from,
    media_type_allowed,
)
from tests.api.support import (
    assert_err01,
    assert_security_headers,
    captured_log,
    client_for,
    make_app,
)

PERSONAL = "jane.doe@example.com"
PHONE = "+919876543210"
TOKEN = "eyJhbGciOiJIUzI1NiJ9.secret-token-value"
COOKIE = "__Secure-g1_refresh=refresh-secret-value"
CSRF = "csrf-secret-value"


def body_routes(app: FastAPI) -> None:
    @app.post("/_test/echo-size")
    async def size(request: Request) -> dict[str, int]:
        return {"size": len(await request.body())}

    @app.post("/_test/crash")
    async def crash(request: Request) -> None:
        await request.body()
        raise RuntimeError(f"failed for {PERSONAL} {PHONE} {TOKEN}")


# ---------------------------------------------------------------- headers


@pytest.mark.asyncio
async def test_security_headers_on_success_and_no_cors_headers() -> None:
    async with client_for(make_app()) as client:
        response = await client.get("/health", headers={"Origin": "https://evil.example"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert_security_headers(response)


@pytest.mark.asyncio
async def test_security_headers_on_every_error_kind() -> None:
    async with client_for(make_app(body_routes)) as client:
        responses = [
            await client.get("/nowhere"),
            await client.post("/health"),
            await client.post(
                "/_test/crash", content=b"{}", headers={"content-type": "application/json"}
            ),
            await client.post("/_test/echo-size", content=b"x" * (JSON_BODY_LIMIT + 1)),
            await client.post(
                "/_test/echo-size", content=b"x", headers={"content-type": "text/plain"}
            ),
            await client.get("/health/db"),  # 503: no database configured
        ]

    assert [r.status_code for r in responses] == [404, 405, 500, 413, 415, 503]
    for response in responses:
        assert_security_headers(response)


# ---------------------------------------------------------------- correlation ID


def test_correlation_id_accepts_only_canonical_uuids() -> None:
    incoming = str(uuid4())
    assert correlation_id_from(incoming) == incoming
    assert correlation_id_from(incoming.upper()) == incoming
    for bad in (
        None,
        "",
        "abc",
        "x" * 5000,
        incoming + " ",
        "{" + incoming + "}",
        incoming.replace("-", ""),
        f"{PERSONAL}",
        "1' OR '1'='1",
    ):
        generated = correlation_id_from(bad)
        assert generated != bad
        assert UUID(generated).version == 7


@pytest.mark.asyncio
async def test_correlation_id_is_kept_when_valid_and_replaced_when_not() -> None:
    incoming = str(uuid4())
    async with client_for(make_app()) as client:
        kept = await client.get("/health", headers={"X-Request-ID": incoming})
        replaced = await client.get("/health", headers={"X-Request-ID": PERSONAL})
        first = await client.get("/health")
        second = await client.get("/health")

    assert kept.headers["x-request-id"] == incoming
    assert replaced.headers["x-request-id"] != PERSONAL
    assert PERSONAL not in replaced.text
    assert UUID(replaced.headers["x-request-id"]).version == 7
    assert first.headers["x-request-id"] != second.headers["x-request-id"]


@pytest.mark.asyncio
async def test_reference_id_equals_the_correlation_id() -> None:
    incoming = str(uuid4())
    async with client_for(make_app()) as client:
        response = await client.get("/nowhere", headers={"X-Request-ID": incoming})

    assert response.json()["error"]["reference_id"] == incoming


# ---------------------------------------------------------------- size limits


def test_media_types_follow_3_3_1() -> None:
    assert media_type_allowed("POST", "/api/v1/leads", "application/json")
    assert media_type_allowed("POST", "/api/v1/leads", "Application/JSON; charset=UTF-8")
    assert media_type_allowed("POST", "/api/v1/leads", 'application/json; charset="utf-8"')
    assert media_type_allowed("POST", "/api/v1/imports", "multipart/form-data; boundary=x")
    for refused in (
        None,
        "",
        "text/plain",
        "application/x-www-form-urlencoded",
        "multipart/form-data; boundary=x",
        "application/json; charset=latin-1",
        "application/jsonp",
        "text/json",
    ):
        assert not media_type_allowed("POST", "/api/v1/leads", refused), refused
    assert not media_type_allowed("POST", "/api/v1/imports", "application/json")


@pytest.mark.asyncio
async def test_a_body_with_another_content_type_is_415_before_the_route_runs() -> None:
    calls: list[str] = []

    def routes(app: FastAPI) -> None:
        @app.post("/_test/action")
        async def action(request: Request) -> dict[str, bool]:
            calls.append("ran")
            return {"ok": True}

    async with client_for(make_app(routes)) as client:
        refused = [
            await client.post(
                "/_test/action",
                content=b"a=1",
                headers={"content-type": "application/x-www-form-urlencoded"},
            ),
            await client.post(
                "/_test/action", content=b"{}", headers={"content-type": "text/plain"}
            ),
            await client.post("/_test/action", content=b"{}"),  # no content type
            await client.post("/_test/action", files={"f": ("a.csv", b"x")}),
        ]
        accepted = [
            await client.post("/_test/action", json={"a": 1}),
            await client.post("/_test/action"),  # no body: nothing to check
        ]

    for response in refused:
        assert_err01(response, 415, "unsupported_media_type")
    assert [r.status_code for r in accepted] == [200, 200]
    assert calls == ["ran", "ran"]


def test_body_limits_follow_3_3_1() -> None:
    assert JSON_BODY_LIMIT == 1024 * 1024
    assert IMPORT_REQUEST_LIMIT == 11 * 1024 * 1024
    assert body_limit_for("POST", "/api/v1/imports") == IMPORT_REQUEST_LIMIT
    assert body_limit_for("GET", "/api/v1/imports") == JSON_BODY_LIMIT
    assert body_limit_for("POST", "/api/v1/leads") == JSON_BODY_LIMIT


@pytest.mark.asyncio
async def test_a_declared_oversize_body_is_413_before_the_route_runs() -> None:
    async with client_for(make_app(body_routes)) as client:
        too_large = await client.post("/_test/echo-size", content=b"x" * (JSON_BODY_LIMIT + 1))
        at_limit = await client.post(
            "/_test/echo-size",
            content=b"x" * JSON_BODY_LIMIT,
            headers={"content-type": "application/json"},
        )

    assert_err01(too_large, 413, "payload_too_large")
    assert at_limit.status_code == 200
    assert at_limit.json() == {"size": JSON_BODY_LIMIT}


@pytest.mark.asyncio
async def test_a_streamed_oversize_body_is_413() -> None:
    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(3):
            yield b"x" * (JSON_BODY_LIMIT // 2)

    async with client_for(make_app(body_routes)) as client:
        response = await client.post(
            "/_test/echo-size", content=chunks(), headers={"content-type": "application/json"}
        )

    assert "content-length" not in response.request.headers
    assert_err01(response, 413, "payload_too_large")


@pytest.mark.asyncio
async def test_an_oversize_body_to_an_unknown_route_is_still_413() -> None:
    async with client_for(make_app()) as client:
        response = await client.post("/nowhere", content=b"x" * (JSON_BODY_LIMIT + 1))

    assert_err01(response, 413, "payload_too_large")


# ---------------------------------------------------------------- logging (3.10.4)


def _lines(stream_text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in stream_text.splitlines() if line.strip()]


@pytest.mark.asyncio
async def test_request_log_has_only_the_allowed_fields_and_no_personal_data() -> None:
    def routes(app: FastAPI) -> None:
        @app.post("/_test/records/{record_id}")
        async def update(record_id: str, request: Request) -> dict[str, bool]:
            await request.body()
            return {"ok": True}

    sensitive = (PERSONAL, PHONE, TOKEN, "refresh-secret-value", CSRF, "Notes about Jane")
    async with client_for(make_app(routes)) as client:
        with captured_log() as stream:
            response = await client.post(
                f"/_test/records/abc?q={PERSONAL}&phone={PHONE}",
                json={"email": PERSONAL, "phone": PHONE, "notes": "Notes about Jane"},
                headers={
                    "Authorization": f"Bearer {TOKEN}",
                    "Cookie": COOKIE,
                    "X-CSRF-Token": CSRF,
                },
            )

    assert response.status_code == 200
    output = stream.getvalue()
    for value in sensitive:
        assert value not in output
    assert "?q=" not in output
    request_lines = [line for line in _lines(output) if line["logger"] == "g1crm.api.request"]
    assert len(request_lines) == 1
    line = request_lines[0]
    assert line["route"] == "/_test/records/{record_id}"
    assert line["method"] == "POST"
    assert line["status"] == 200
    assert line["correlation_id"] == response.headers["x-request-id"]
    assert set(line) <= {
        "timestamp",
        "level",
        "logger",
        "message",
        "method",
        "route",
        "status",
        "duration_ms",
        "correlation_id",
    }


@pytest.mark.asyncio
async def test_unexpected_error_log_has_class_and_reference_but_no_message() -> None:
    async with client_for(make_app(body_routes)) as client:
        with captured_log() as stream:
            response = await client.post(
                f"/_test/crash?q={PERSONAL}",
                json={"password": "hunter2-secret", "email": PERSONAL},
                headers={"Authorization": f"Bearer {TOKEN}"},
            )

    assert response.status_code == 500
    output = stream.getvalue()
    for value in (PERSONAL, PHONE, TOKEN, "hunter2-secret", "failed for"):
        assert value not in output
    error_lines = [line for line in _lines(output) if line.get("exception")]
    assert len(error_lines) == 1
    assert error_lines[0]["exception"]["type"] == "RuntimeError"
    assert error_lines[0]["reference_id"] == response.headers["x-request-id"]


@pytest.mark.asyncio
async def test_unmatched_routes_log_no_path() -> None:
    async with client_for(make_app()) as client:
        with captured_log() as stream:
            await client.get(f"/{PERSONAL}/profile")

    output = stream.getvalue()
    assert PERSONAL not in output
    request_lines = [line for line in _lines(output) if line["logger"] == "g1crm.api.request"]
    assert "route" not in request_lines[0]
    assert request_lines[0]["status"] == 404


@pytest.mark.asyncio
async def test_lifespan_turns_off_the_server_access_log() -> None:
    access = logging.getLogger(SERVER_ACCESS_LOGGER)
    access.disabled = False
    try:
        async with client_for(make_app()):
            assert access.disabled is True
    finally:
        access.disabled = False


def test_middleware_order_and_error_handler_registration() -> None:
    """``RequestMiddleware`` is the only user middleware, so it sits directly inside
    Starlette's ServerErrorMiddleware and outside the ExceptionMiddleware that runs the ERR-01
    handlers: every handled error passes through it (headers), and an unexpected exception
    reaches it before ServerErrorMiddleware (generic 500, never a debug traceback)."""
    from fastapi.exceptions import RequestValidationError
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from g1crm.api.middleware import RequestMiddleware
    from g1crm.shared.errors import G1Error

    app = make_app()

    classes: list[object] = [m.cls for m in app.user_middleware]
    assert classes == [RequestMiddleware]
    assert set(app.exception_handlers) >= {G1Error, RequestValidationError, StarletteHTTPException}
    assert Exception not in app.exception_handlers and 500 not in app.exception_handlers
