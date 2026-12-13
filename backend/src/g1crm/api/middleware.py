"""HTTP middleware of the composition root (LLD 3.3.1, 3.4, 3.10.2, 3.10.4; roadmap 4.4).

``RequestMiddleware`` is one pure ASGI middleware, so its steps always run in this order:

1. **Correlation ID.** An incoming ``X-Request-ID`` is kept only if it is a canonical UUID
   (bounded and log-safe); otherwise a new UUIDv7 is generated. It is stored on the request
   state, returned as ``X-Request-ID`` and used as ``reference_id`` in errors and logs
   (LLD 3.4: the reference ID is the correlation ID).
2. **Size limits (3.3.1).** 1 MB for request bodies; 11 MB for ``POST /api/v1/imports``.
   MB is binary, as in the LLD (2.3.7: 10 MB = 10,485,760 bytes). A declared
   ``Content-Length`` over the limit is refused before the application runs; a streamed body
   is counted as it is read. Both give 413 ``payload_too_large`` (ERR-01).
   **Media types (3.3.1).** A request that carries a body must be ``application/json``
   (charset absent or UTF-8), or ``multipart/form-data`` for ``POST /api/v1/imports`` only.
   Any other content type, or none, gives 415 ``unsupported_media_type`` before the
   application runs. Requests without a body are not checked.
3. **Security headers (3.10.2)** on every response, errors included: ``Cache-Control:
   no-store``, ``Vary: Authorization``, ``X-Content-Type-Options: nosniff``,
   ``Referrer-Policy: no-referrer`` and frame protection (``X-Frame-Options: DENY``).
   **No CORS headers** are sent: the SPA is served from the same origin.
4. **Unexpected exceptions** become the generic 500 with ``reference_id`` only. The log
   records the exception class and frames, never its message (shared logging).
5. **Request log (3.10.4):** method, route template, status, duration and correlation ID.
   Never the body, the query string or any header.
"""

import logging
import time
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any, Final
from uuid import UUID

from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.status import HTTP_413_CONTENT_TOO_LARGE, HTTP_415_UNSUPPORTED_MEDIA_TYPE

from g1crm.api.error_handlers import (
    PAYLOAD_TOO_LARGE,
    UNSUPPORTED_MEDIA_TYPE,
    error_response,
    internal_error_response,
)
from g1crm.shared.ids import new_id

type Scope = MutableMapping[str, Any]
type Message = MutableMapping[str, Any]
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]
type ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

logger = logging.getLogger("g1crm.api.request")

CORRELATION_HEADER: Final = "x-request-id"

MEGABYTE: Final = 1024 * 1024
JSON_BODY_LIMIT: Final = 1 * MEGABYTE  # 3.3.1: request bodies
IMPORT_REQUEST_LIMIT: Final = 11 * MEGABYTE  # 3.3.1: POST /imports (10 MB file, 11 MB request)
IMPORT_ROUTE: Final = ("POST", "/api/v1/imports")
JSON_MEDIA_TYPE: Final = "application/json"
MULTIPART_MEDIA_TYPE: Final = "multipart/form-data"
JSON_CHARSET: Final = "utf-8"

SECURITY_HEADERS: Final = (
    ("cache-control", "no-store"),
    ("x-content-type-options", "nosniff"),
    ("referrer-policy", "no-referrer"),
    ("x-frame-options", "DENY"),
)
VARY_ON_HEADER: Final = "Authorization"


class BodyTooLarge(StarletteHTTPException):
    """Raised while a body is read past its limit. FastAPI passes HTTPExceptions on as-is."""

    def __init__(self) -> None:
        super().__init__(HTTP_413_CONTENT_TOO_LARGE)


def correlation_id_from(raw: str | None) -> str:
    """The incoming ID if it is a canonical UUID, otherwise a new UUIDv7."""
    if raw is not None and len(raw) == 36:
        try:
            parsed = UUID(raw)
        except ValueError:
            parsed = None
        if parsed is not None and str(parsed) == raw.lower():
            return str(parsed)
    return str(new_id())


def body_limit_for(method: str, path: str) -> int:
    return IMPORT_REQUEST_LIMIT if (method, path) == IMPORT_ROUTE else JSON_BODY_LIMIT


def media_type_allowed(method: str, path: str, content_type: str | None) -> bool:
    """LLD 3.3.1: JSON in UTF-8 everywhere; multipart only for ``POST /api/v1/imports``."""
    if content_type is None:
        return False
    main, *parameters = (part.strip() for part in content_type.split(";"))
    main = main.lower()
    if (method, path) == IMPORT_ROUTE:
        return main == MULTIPART_MEDIA_TYPE
    if main != JSON_MEDIA_TYPE:
        return False
    for parameter in parameters:
        name, _, value = parameter.partition("=")
        if name.strip().lower() == "charset" and value.strip().strip('"').lower() != JSON_CHARSET:
            return False
    return True


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", ()):
        if key.lower() == name:
            try:
                return str(value.decode("latin-1"))
            except UnicodeDecodeError:  # pragma: no cover - latin-1 decodes every byte
                return None
    return None


def _has_body(scope: Scope) -> bool:
    raw = _header(scope, b"content-length")
    if raw is not None:
        return not (raw.isdigit() and int(raw) == 0)
    return _header(scope, b"transfer-encoding") is not None


def _declared_length(scope: Scope) -> int | None:
    raw = _header(scope, b"content-length")
    if raw is None or not raw.isdigit():
        return None  # the server validates the header; a streamed body is still counted
    return int(raw)


def apply_response_headers(message: Message, correlation_id: str) -> None:
    """Add the 3.10.2 headers and ``X-Request-ID`` to an ``http.response.start`` message."""
    message["headers"] = list(message.get("headers", ()))
    headers = MutableHeaders(scope=message)
    for name, value in SECURITY_HEADERS:
        headers[name] = value
    vary = [token.strip() for token in headers.get("vary", "").split(",") if token.strip()]
    if VARY_ON_HEADER.lower() not in {token.lower() for token in vary}:
        vary.append(VARY_ON_HEADER)
    headers["vary"] = ", ".join(vary)
    headers[CORRELATION_HEADER] = correlation_id


def _limited(receive: Receive, limit: int) -> Receive:
    received = 0

    async def wrapped() -> Message:
        nonlocal received
        message = await receive()
        if message.get("type") == "http.request":
            received += len(message.get("body", b""))
            if received > limit:
                raise BodyTooLarge()
        return message

    return wrapped


def _route_template(scope: Scope) -> str | None:
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else None


class RequestMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        started_at = time.perf_counter()
        correlation_id = correlation_id_from(_header(scope, CORRELATION_HEADER.encode()))
        state = scope.setdefault("state", {})
        state["correlation_id"] = correlation_id
        method = str(scope.get("method", ""))
        limit = body_limit_for(method, str(scope.get("path", "")))
        response: dict[str, Any] = {"started": False, "status": None}

        async def send_with_headers(message: Message) -> None:
            if message.get("type") == "http.response.start":
                apply_response_headers(message, correlation_id)
                response["started"] = True
                response["status"] = message.get("status")
            await send(message)

        async def send_error(asgi_response: Any) -> None:
            await asgi_response(scope, receive, send_with_headers)

        try:
            declared = _declared_length(scope)
            if declared is not None and declared > limit:
                await send_error(
                    error_response(HTTP_413_CONTENT_TOO_LARGE, PAYLOAD_TOO_LARGE, correlation_id)
                )
            elif _has_body(scope) and not media_type_allowed(
                method, str(scope.get("path", "")), _header(scope, b"content-type")
            ):
                await send_error(
                    error_response(
                        HTTP_415_UNSUPPORTED_MEDIA_TYPE, UNSUPPORTED_MEDIA_TYPE, correlation_id
                    )
                )
            else:
                await self.app(scope, _limited(receive, limit), send_with_headers)
        except BodyTooLarge:
            if not response["started"]:
                await send_error(
                    error_response(HTTP_413_CONTENT_TOO_LARGE, PAYLOAD_TOO_LARGE, correlation_id)
                )
        except Exception as exc:
            logger.error(
                "Unhandled error while handling a request",
                exc_info=exc,
                extra={"reference_id": correlation_id, "correlation_id": correlation_id},
            )
            if not response["started"]:
                await send_error(internal_error_response(correlation_id))
            # Once the response has started, nothing more can be sent; the error is logged
            # here and not re-raised, so no other component logs its message.
        finally:
            extra: dict[str, object] = {
                "method": method,
                "status": response["status"],
                "duration_ms": round((time.perf_counter() - started_at) * 1000, 3),
                "correlation_id": correlation_id,
            }
            route = _route_template(scope)
            if route is not None:
                extra["route"] = route
            logger.info("HTTP request", extra=extra)
