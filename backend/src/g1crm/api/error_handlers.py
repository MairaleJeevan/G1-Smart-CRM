"""Errors → the ERR-01 response (LLD 1.12.2, 3.4; R-12).

Every error response has the same body::

    {"error": {"code": ..., "message": ..., "details": [...], "reference_id": ...}}

- ``code`` is the error's fixed public code (``G1Error.code``, or a framework-level code of
  the 3.4 table: ``not_found``, ``method_not_allowed``, ``payload_too_large``,
  ``unsupported_media_type``, ``internal_error``).
- ``message`` is the **fixed text of the code** (3.4: "Messages are fixed texts for each
  code"). The message an exception was raised with is never sent, so a response cannot
  echo submitted values, SQL or internal detail (ERR-02).
- ``details`` are ``{field, code, message}`` entries. For a ``G1Error`` they come from its
  ``details`` (built by services with fixed texts and the LLD 3.4 detail codes). For request
  validation they are built here from the field path and a **stable application validation
  code** (``VALIDATION_CODES``), never from the input value, the validator's message or the
  validator's internal error identifier, which may change between library versions.
- Framework HTTP errors keep their own status: 404, 405, 413 and 415 use the LLD 3.4 codes;
  401, 403, 409, 422 and 429 use the code the 3.4 table gives that status; any other client
  error keeps its status with ``bad_request``; a framework 5xx is the generic 500.
- ``reference_id`` is the request's correlation ID, also sent as ``X-Request-ID`` and written
  in the log (ERR-01). It is set by ``g1crm.api.middleware``.

Unexpected exceptions never reach these handlers: ``RequestMiddleware`` turns them into the
generic 500 (``internal_error_response``) and logs only the exception class and frames.
"""

import logging
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from g1crm.shared.errors import ErrorDetail, G1Error
from g1crm.shared.ids import new_id

logger = logging.getLogger(__name__)

INTERNAL_ERROR: Final = "internal_error"
NOT_FOUND: Final = "not_found"
VALIDATION_FAILED: Final = "validation_failed"
METHOD_NOT_ALLOWED: Final = "method_not_allowed"
PAYLOAD_TOO_LARGE: Final = "payload_too_large"
UNSUPPORTED_MEDIA_TYPE: Final = "unsupported_media_type"

# One fixed text per code (LLD 3.4). Every G1Error code must be listed; a test checks it.
MESSAGES: Final[Mapping[str, str]] = {
    # 422
    "validation_failed": "Some fields are not valid.",
    "invalid_token": "This link or code is not valid or has expired.",
    "captcha_failed": "The security check failed. Please try again.",
    # 401
    "authentication_required": "Please sign in to continue.",
    "invalid_credentials": "The email or password is not correct.",
    "invalid_mfa": "The verification code is not valid.",
    "invalid_refresh": "Your session has ended. Please sign in again.",
    # 403
    "permission_denied": "You do not have permission to do this.",
    "email_not_verified": "Please verify your email address first.",
    "account_inactive": "This account cannot sign in.",
    "csrf_failed": "The request could not be verified.",
    "ai_disabled": "AI features are turned off for this organization.",
    # 404, 405
    "not_found": "The requested resource was not found.",
    "method_not_allowed": "This method is not allowed for this resource.",
    # 409
    "conflict": "The request conflicts with the current state of the resource.",
    "invalid_transition": "This change is not allowed from the current status.",
    "stale_record": "This record was changed by someone else. Reload it and try again.",
    "duplicate_name": "This name is already in use.",
    "record_read_only": "This record can no longer be changed.",
    "record_archived": "This record is archived.",
    "last_org_admin": "The organization must keep at least one active Org Admin.",
    "cannot_invite": "This person cannot be invited.",
    "open_opportunities": "This record still has open opportunities.",
    "protected_stage": "This pipeline stage cannot be changed or removed.",
    "team_not_empty": "This team still has members.",
    "manages_team": "This user manages a team.",
    "currency_locked": "The currency can no longer be changed.",
    "invalid_state": "This action is not possible in the current state.",
    "answer_in_progress": "An answer is already in progress.",
    "outcome_already_recorded": "The outcome has already been recorded.",
    "context_changed": "Your access changed while this action was prepared. Please try again.",
    # 413, 415
    "payload_too_large": "The request is too large.",
    "unsupported_media_type": "This content type is not supported.",
    # other framework client errors (status kept)
    "bad_request": "The request could not be understood.",
    # 429
    "rate_limited": "Too many requests. Please wait and try again.",
    "ai_limit_reached": "The monthly AI limit has been reached.",
    # 5xx
    "ai_invalid_response": "The AI service returned a response that could not be used.",
    "ai_refused": "The AI service declined this request.",
    "ai_unavailable": "The AI service is not available right now. Please try again later.",
    "external_service": "A required service is not available right now. Please try again later.",
    "internal_error": "Something went wrong. Please try again later.",
}

# Stable application validation codes for request-schema errors (details[].code), each with
# a fixed text. These are the public contract; validator error identifiers are mapped onto
# them below and are never returned.
VALIDATION_CODES: Final[Mapping[str, str]] = {
    "required": "This field is required.",
    "unknown_field": "This field is not allowed.",
    "invalid_type": "This value has the wrong type.",
    "invalid_format": "This value is not in the expected format.",
    "too_short": "This value is too short.",
    "too_long": "This value is too long.",
    "out_of_range": "This value is out of range.",
    "invalid_choice": "This value is not one of the allowed choices.",
    "invalid_json": "The request body is not valid JSON.",
    "invalid_value": "This value is not valid.",
}
DEFAULT_VALIDATION_CODE: Final = "invalid_value"

_VALIDATOR_TYPE_CODES: Final[Mapping[str, str]] = {
    "missing": "required",
    "missing_argument": "required",
    "missing_keyword_only_argument": "required",
    "missing_positional_only_argument": "required",
    "extra_forbidden": "unknown_field",
    "unexpected_keyword_argument": "unknown_field",
    "string_too_short": "too_short",
    "too_short": "too_short",
    "bytes_too_short": "too_short",
    "string_too_long": "too_long",
    "too_long": "too_long",
    "bytes_too_long": "too_long",
    "greater_than": "out_of_range",
    "greater_than_equal": "out_of_range",
    "less_than": "out_of_range",
    "less_than_equal": "out_of_range",
    "multiple_of": "out_of_range",
    "finite_number": "out_of_range",
    "decimal_max_digits": "out_of_range",
    "decimal_max_places": "out_of_range",
    "decimal_whole_digits": "out_of_range",
    "enum": "invalid_choice",
    "literal_error": "invalid_choice",
    "json_invalid": "invalid_json",
    "json_type": "invalid_json",
    "string_pattern_mismatch": "invalid_format",
}
# Families of validator identifiers, matched by prefix after the exact table.
_VALIDATOR_PREFIX_CODES: Final = (
    (("uuid_", "url_", "date_", "datetime_", "time_", "timezone_", "email"), "invalid_format"),
    (
        (
            "int_",
            "float_",
            "bool_",
            "string_",
            "bytes_",
            "decimal_",
            "dict_",
            "list_",
            "tuple_",
            "set_",
            "frozen_set_",
            "model_",
            "dataclass_",
            "is_instance_",
        ),
        "invalid_type",
    ),
)

# Framework HTTP errors (Starlette's HTTPException) by status.
_HTTP_CODES: Final[Mapping[int, str]] = {
    status.HTTP_401_UNAUTHORIZED: "authentication_required",
    status.HTTP_403_FORBIDDEN: "permission_denied",
    status.HTTP_404_NOT_FOUND: NOT_FOUND,
    status.HTTP_405_METHOD_NOT_ALLOWED: METHOD_NOT_ALLOWED,
    status.HTTP_409_CONFLICT: "conflict",
    status.HTTP_413_CONTENT_TOO_LARGE: PAYLOAD_TOO_LARGE,
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: UNSUPPORTED_MEDIA_TYPE,
    status.HTTP_422_UNPROCESSABLE_CONTENT: VALIDATION_FAILED,
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limited",
}
BAD_REQUEST: Final = "bad_request"  # any other framework client error, status kept
# Headers of a framework HTTP error that may be passed on (``Allow`` on 405).
_PASSED_HEADERS: Final = frozenset({"allow"})


def message_for(code: str) -> str:
    return MESSAGES.get(code, MESSAGES[INTERNAL_ERROR])


def reference_id_of(request: Request) -> str:
    """The request's correlation ID (set by the middleware)."""
    value = getattr(request.state, "correlation_id", None)
    return value if isinstance(value, str) else str(new_id())


def error_body(
    code: str, reference_id: str, details: Iterable[Mapping[str, str]] = ()
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message_for(code),
            "details": [dict(detail) for detail in details],
            "reference_id": reference_id,
        }
    }


def error_response(
    status_code: int,
    code: str,
    reference_id: str,
    details: Iterable[Mapping[str, str]] = (),
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        error_body(code, reference_id, details), status_code=status_code, headers=headers
    )


def internal_error_response(reference_id: str) -> JSONResponse:
    """The generic 500: ``reference_id`` only, no detail (LLD 1.12.2)."""
    return error_response(status.HTTP_500_INTERNAL_SERVER_ERROR, INTERNAL_ERROR, reference_id)


def _detail(detail: ErrorDetail) -> dict[str, str]:
    return {"field": detail.field, "code": detail.code, "message": detail.message}


async def handle_g1_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, G1Error):  # pragma: no cover - registered for G1Error only
        raise exc
    reference_id = reference_id_of(request)
    status_code = exc.http_status
    if status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        logger.warning(
            "Request failed with a service error",
            exc_info=exc,
            extra={"reference_id": reference_id},
        )
    code = exc.code if exc.code in MESSAGES else INTERNAL_ERROR
    retry_after = getattr(exc, "retry_after", None)
    headers = {"Retry-After": str(retry_after)} if isinstance(retry_after, int) else None
    return error_response(
        status_code, code, reference_id, [_detail(d) for d in exc.details], headers=headers
    )


def _field_path(location: Sequence[object]) -> str:
    return ".".join(str(part) for part in location)


def validation_code(validator_type: str) -> str:
    """The stable application code for a validator error identifier."""
    exact = _VALIDATOR_TYPE_CODES.get(validator_type)
    if exact is not None:
        return exact
    for prefixes, code in _VALIDATOR_PREFIX_CODES:
        if validator_type.startswith(prefixes):
            return code
    return DEFAULT_VALIDATION_CODE


def validation_details(errors: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """Field path and stable code only; input, validator text and identifier are dropped."""
    details: list[dict[str, str]] = []
    for error in errors:
        code = validation_code(str(error.get("type", "")))
        details.append(
            {
                "field": _field_path(tuple(error.get("loc", ()))),
                "code": code,
                "message": VALIDATION_CODES[code],
            }
        )
    return details


async def handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):  # pragma: no cover
        raise exc
    reference_id = reference_id_of(request)
    errors = exc.errors()
    # A malformed path ID looks exactly like a hidden one: 404, no details (LLD 3.2, D3-5).
    if any(tuple(error.get("loc", ()))[:1] == ("path",) for error in errors):
        return error_response(status.HTTP_404_NOT_FOUND, NOT_FOUND, reference_id)
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        VALIDATION_FAILED,
        reference_id,
        validation_details(errors),
    )


async def handle_http_error(request: Request, exc: Exception) -> JSONResponse:
    """Framework errors: unknown route, wrong method, body too large, wrong media type."""
    if not isinstance(exc, StarletteHTTPException):  # pragma: no cover
        raise exc
    reference_id = reference_id_of(request)
    code = _HTTP_CODES.get(exc.status_code)
    if code is not None:
        status_code = exc.status_code
    elif status.HTTP_400_BAD_REQUEST <= exc.status_code < status.HTTP_500_INTERNAL_SERVER_ERROR:
        status_code, code = exc.status_code, BAD_REQUEST  # keep the framework's status
    else:
        status_code, code = status.HTTP_500_INTERNAL_SERVER_ERROR, INTERNAL_ERROR
    headers = {
        name: value
        for name, value in (exc.headers or {}).items()
        if name.lower() in _PASSED_HEADERS
    }
    return error_response(status_code, code, reference_id, headers=headers or None)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(G1Error, handle_g1_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
