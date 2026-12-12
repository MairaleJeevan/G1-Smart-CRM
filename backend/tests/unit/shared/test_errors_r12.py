"""R-12 error subclasses: parents, codes and statuses against LLD 3.4."""

import pytest

from g1crm.shared import errors
from g1crm.shared.errors import (
    AuthenticationRequired,
    Conflict,
    G1Error,
    PermissionDenied,
    ValidationFailed,
)

# (class name, parent, code, HTTP status) copied from LLD 3.4, codes marked "(new)".
R12: list[tuple[str, type[G1Error], str, int]] = [
    ("InvalidToken", ValidationFailed, "invalid_token", 422),
    ("CaptchaFailed", ValidationFailed, "captcha_failed", 422),
    ("InvalidCredentials", AuthenticationRequired, "invalid_credentials", 401),
    ("InvalidMFA", AuthenticationRequired, "invalid_mfa", 401),
    ("InvalidRefresh", AuthenticationRequired, "invalid_refresh", 401),
    ("EmailNotVerified", PermissionDenied, "email_not_verified", 403),
    ("AccountInactive", PermissionDenied, "account_inactive", 403),
    ("CSRFFailed", PermissionDenied, "csrf_failed", 403),
    ("RecordReadOnly", Conflict, "record_read_only", 409),
    ("RecordArchived", Conflict, "record_archived", 409),
    ("LastOrgAdmin", Conflict, "last_org_admin", 409),
    ("CannotInvite", Conflict, "cannot_invite", 409),
    ("OpenOpportunities", Conflict, "open_opportunities", 409),
    ("ProtectedStage", Conflict, "protected_stage", 409),
    ("TeamNotEmpty", Conflict, "team_not_empty", 409),
    ("ManagesTeam", Conflict, "manages_team", 409),
    ("CurrencyLocked", Conflict, "currency_locked", 409),
    ("InvalidState", Conflict, "invalid_state", 409),
    ("AnswerInProgress", Conflict, "answer_in_progress", 409),
    ("OutcomeAlreadyRecorded", Conflict, "outcome_already_recorded", 409),
    ("ContextChanged", Conflict, "context_changed", 409),
]


@pytest.mark.parametrize(("name", "parent", "code", "status"), R12, ids=[r[0] for r in R12])
def test_r12_subclass(name: str, parent: type[G1Error], code: str, status: int) -> None:
    cls = getattr(errors, name)

    assert cls.__bases__ == (parent,)
    assert cls.code == code
    assert cls.http_status == status
    assert cls.retryable is False
    error = cls("Fixed message.")
    assert isinstance(error, parent)
    assert error.details == []


def test_every_g1error_code_is_unique() -> None:
    def walk(cls: type[G1Error]) -> list[type[G1Error]]:
        found = [cls]
        for sub in cls.__subclasses__():
            found.extend(walk(sub))
        return found

    production = [c for c in walk(G1Error) if c.__module__ == errors.__name__]
    codes = [c.code for c in production]

    assert len(codes) == len(set(codes))


def test_existing_codes_are_unchanged() -> None:
    assert errors.ValidationFailed.code == "validation_failed"
    assert errors.AuthenticationRequired.code == "authentication_required"
    assert errors.PermissionDenied.code == "permission_denied"
    assert errors.NotFound.code == "not_found"
    assert errors.Conflict.code == "conflict"
    assert errors.StaleRecord.code == "stale_record"
    assert errors.InvalidTransition.code == "invalid_transition"
    assert errors.DuplicateName.code == "duplicate_name"
