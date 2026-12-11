"""G1Error hierarchy (LLD Section 1.12.1).

Each error carries a stable ``code``, the HTTP status the API maps it to, and whether a
background job may retry it. Mapping to the ERR-01 response body is done by the API
composition root in a later step; nothing here depends on FastAPI.
"""

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True, slots=True)
class ErrorDetail:
    """One problem with one input field (ERR-01 ``details[]``)."""

    field: str
    code: str
    message: str


class G1Error(Exception):
    code: ClassVar[str] = "internal_error"
    http_status: ClassVar[int] = 500
    retryable: ClassVar[bool] = False

    def __init__(self, message: str, *, details: list[ErrorDetail] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details: list[ErrorDetail] = list(details) if details else []


class ValidationFailed(G1Error):
    code = "validation_failed"
    http_status = 422


class AuthenticationRequired(G1Error):
    code = "authentication_required"
    http_status = 401


class PermissionDenied(G1Error):
    code = "permission_denied"
    http_status = 403


class NotFound(G1Error):
    """Also used for records that exist but are not visible to the caller (VIS-08)."""

    code = "not_found"
    http_status = 404


class Conflict(G1Error):
    code = "conflict"
    http_status = 409


class InvalidTransition(Conflict):
    code = "invalid_transition"


class StaleRecord(Conflict):
    """The record changed since the client read it (UI-06)."""

    code = "stale_record"


class DuplicateName(Conflict):
    code = "duplicate_name"


class RateLimited(G1Error):
    code = "rate_limited"
    http_status = 429
    retryable = True


class AILimitReached(G1Error):
    code = "ai_limit_reached"
    http_status = 429


class AIDisabled(G1Error):
    code = "ai_disabled"
    http_status = 403


class AIUnavailable(G1Error):
    code = "ai_unavailable"
    http_status = 503
    retryable = True


class AIInvalidResponse(G1Error):
    code = "ai_invalid_response"
    http_status = 502


class AIRefused(G1Error):
    code = "ai_refused"
    http_status = 502


class ExternalServiceError(G1Error):
    code = "external_service"
    http_status = 503
    retryable = True
