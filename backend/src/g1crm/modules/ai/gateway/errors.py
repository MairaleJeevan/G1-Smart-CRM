"""Gateway errors (LLD 6.3.5; R-27). No ``anthropic`` exception leaves the gateway.

Each error keeps the ``G1Error`` code and HTTP status of its parent and carries the
``error_code`` of the AI log vocabulary (6.17), the attempts and the token usage, so the
caller can settle usage even when the call failed. Messages are fixed text: they never
contain SDK messages, prompt text or the API key.
"""

from typing import Final

from g1crm.modules.ai.gateway.requests import AttemptRecord, TokenUsage, total_usage
from g1crm.shared.errors import (
    AIInvalidResponse,
    AIRefused,
    AIUnavailable,
    ErrorDetail,
    RateLimited,
)

UNAVAILABLE_MESSAGE: Final = "The AI service is not available. Please try again later."
REFUSED_MESSAGE: Final = "The AI could not process this request."
INVALID_MESSAGE: Final = "The AI returned an answer that could not be used."
RATE_LIMITED_MESSAGE: Final = "The AI service is busy. Please try again shortly."
NOT_CONFIGURED_MESSAGE: Final = "AI is switched on but no API key is configured."


class GatewayFailure(Exception):
    """Mixin with the R-27 attributes."""

    error_code: str
    attempts: tuple[AttemptRecord, ...]
    usage: TokenUsage
    detail: str | None

    def _init_failure(
        self, error_code: str, attempts: tuple[AttemptRecord, ...], detail: str | None
    ) -> None:
        self.error_code = error_code
        self.attempts = attempts
        self.usage = total_usage(attempts)
        self.detail = detail


class GatewayUnavailable(AIUnavailable, GatewayFailure):
    def __init__(
        self,
        error_code: str,
        attempts: tuple[AttemptRecord, ...] = (),
        *,
        message: str = UNAVAILABLE_MESSAGE,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self._init_failure(error_code, attempts, None)


class GatewayRateLimited(RateLimited, GatewayFailure):
    def __init__(self, attempts: tuple[AttemptRecord, ...], retry_after: int) -> None:
        super().__init__(RATE_LIMITED_MESSAGE)
        self._init_failure("http_429", attempts, None)
        self.retry_after = retry_after


class GatewayRefused(AIRefused, GatewayFailure):
    def __init__(self, attempts: tuple[AttemptRecord, ...], category: str | None) -> None:
        super().__init__(REFUSED_MESSAGE)
        self._init_failure("refusal", attempts, f"category={category}" if category else None)


class GatewayInvalidResponse(AIInvalidResponse, GatewayFailure):
    def __init__(self, error_code: str, attempts: tuple[AttemptRecord, ...] = ()) -> None:
        super().__init__(INVALID_MESSAGE)
        self._init_failure(error_code, attempts, None)


def failure_code(error: BaseException) -> str:
    return error.error_code if isinstance(error, GatewayFailure) else "internal"
