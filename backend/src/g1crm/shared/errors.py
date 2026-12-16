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


# R-12 (LLD 2.15 / 3.15): the codes marked "(new)" in LLD 3.4, each under its parent.
# Class names follow the existing convention (code in CamelCase).


class InvalidToken(ValidationFailed):
    """Verification, reset, invitation or email-change token unknown, used or expired."""

    code = "invalid_token"


class CaptchaFailed(ValidationFailed):
    """CAPTCHA check failed (AUTH-01b)."""

    code = "captcha_failed"


class InvalidCredentials(AuthenticationRequired):
    """Login failed: one code for unknown email, wrong password, locked account (D3-9)."""

    code = "invalid_credentials"


class InvalidMFA(AuthenticationRequired):
    """Wrong or reused TOTP code, or expired MFA challenge."""

    code = "invalid_mfa"


class InvalidRefresh(AuthenticationRequired):
    """Refresh token unknown, expired, or reused (AUTH-06)."""

    code = "invalid_refresh"


class EmailNotVerified(PermissionDenied):
    """Correct password but email not verified (AUTH-02)."""

    code = "email_not_verified"


class AccountInactive(PermissionDenied):
    """Correct password, but the user or organization may not log in (AUTH-10, ORG-20)."""

    code = "account_inactive"


class CSRFFailed(PermissionDenied):
    """Missing or wrong CSRF token on refresh or logout (HLD 10.1)."""

    code = "csrf_failed"


class RecordReadOnly(Conflict):
    """Converted lead (LEAD-14)."""

    code = "record_read_only"


class RecordArchived(Conflict):
    code = "record_archived"


class LastOrgAdmin(Conflict):
    """ORG-03."""

    code = "last_org_admin"


class CannotInvite(Conflict):
    """AUTH-09."""

    code = "cannot_invite"


class OpenOpportunities(Conflict):
    """AUD-11."""

    code = "open_opportunities"


class ProtectedStage(Conflict):
    """OPP-02."""

    code = "protected_stage"


class TeamNotEmpty(Conflict):
    """ORG-05."""

    code = "team_not_empty"


class ManagesTeam(Conflict):
    code = "manages_team"


class CurrencyLocked(Conflict):
    code = "currency_locked"


class InvalidState(Conflict):
    """Import, export or closure in the wrong status."""

    code = "invalid_state"


class AnswerInProgress(Conflict):
    code = "answer_in_progress"


class OutcomeAlreadyRecorded(Conflict):
    code = "outcome_already_recorded"


class ContextChanged(Conflict):
    """The caller's role, status or team changed while a bulk action was prepared (D3-43)."""

    code = "context_changed"


class RateLimited(G1Error):
    code = "rate_limited"
    http_status = 429
    retryable = True

    def __init__(
        self,
        message: str,
        *,
        retry_after: int | None = None,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.retry_after = retry_after  # seconds, sent as Retry-After (LLD 4.10.1)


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
