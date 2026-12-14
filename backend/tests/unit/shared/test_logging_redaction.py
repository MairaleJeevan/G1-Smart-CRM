"""Logging leak prevention: fields, headers, query strings, bodies, secrets (A-R7).

LOG-T-01 to LOG-T-04, LOG-T-10, LOG-T-11 and LOG-T-14 (roadmap 4.1.7.1). In each test the
sensitive input is asserted absent from the formatted output and from every record field.
"""

import json
import logging
from uuid import uuid4

import pytest

from g1crm.shared.logging import (
    ALLOWED_FIELDS,
    INVALID,
    REDACTED,
    RedactionFilter,
    StructuredFormatter,
    configure_logging,
    redact,
)
from tests.conftest import FAKE_DB_PASSWORD, make_settings
from tests.unit.shared.log_capture import capture

EMAIL = "jane.doe@example.com"
PHONE = "+91-98765-43210"
NOTES = "Prefers calls after 6pm; budget 40 lakh"
PASSWORD = "Hunter2-Password!"
TOKEN = "eyJhbGciOiJIUzI1NiJ9.secret-token-value"
BODY = {"first_name": "Jane", "email": EMAIL, "phone": PHONE, "requirement": NOTES}


def _allowed_values() -> dict[str, object]:
    return {
        "method": "POST",
        "route": "/api/v1/leads/{lead_id}",
        "status": 201,
        "duration_ms": 12.5,
        "correlation_id": "req-123",
        "organization_id": uuid4(),
        "user_id": uuid4(),
        "reference_id": uuid4(),
    }


def test_log_t_01_only_allow_listed_fields_appear() -> None:
    allowed = _allowed_values()
    extra = {
        **allowed,
        "email": EMAIL,
        "phone": PHONE,
        "notes": NOTES,
        "body": BODY,
        "password": PASSWORD,
        "token": TOKEN,
    }
    with capture() as log:
        log.logger.info("Request finished", extra=extra)

    (line,) = log.parsed()
    assert set(line) == {"timestamp", "level", "logger", "message", *ALLOWED_FIELDS}
    assert line["message"] == "Request finished"
    assert line["status"] == 201
    assert line["organization_id"] == str(allowed["organization_id"])
    log.assert_absent(EMAIL, PHONE, NOTES, PASSWORD, TOKEN)


def test_log_t_02_sensitive_headers_never_appear() -> None:
    headers = {
        "AUTHORIZATION": f"Bearer {TOKEN}",
        "cookie": "session=cookie-secret-1",
        "Set-Cookie": "refresh=cookie-secret-2; HttpOnly",
        "x-CSRF-token": "csrf-secret-3",
        "Accept": "application/json",
    }
    with capture() as log:
        log.logger.info("Request received", extra={"headers": headers})
        log.logger.info("Request received %s", headers)
        log.logger.info("Request received", extra={"route": headers})

    log.assert_absent(TOKEN, "cookie-secret-1", "cookie-secret-2", "csrf-secret-3")
    for line in log.parsed():
        assert "headers" not in line
    assert redact(headers) == {
        "AUTHORIZATION": REDACTED,
        "cookie": REDACTED,
        "Set-Cookie": REDACTED,
        "x-CSRF-token": REDACTED,
        "Accept": "application/json",
    }


def test_log_t_03_query_string_is_stripped_from_the_route() -> None:
    with capture() as log:
        log.logger.info("Request finished", extra={"route": f"/api/v1/leads?q={EMAIL}#frag"})
        log.logger.info("Request to %s", f"/api/v1/leads?q={EMAIL}")

    first, second = log.parsed()
    assert first["route"] == "/api/v1/leads"
    assert second["message"] == "Request to %s"
    log.assert_absent(EMAIL, "q=")


def test_log_t_04_bodies_never_appear_through_any_field() -> None:
    raw = json.dumps(BODY)
    with capture() as log:
        log.logger.info("Body", extra={"body": BODY, "request_body": raw, "response": raw})
        for name in ALLOWED_FIELDS:
            log.logger.info("Body in field", extra={name: BODY})
            log.logger.info("Raw body in field", extra={name: raw})
        log.logger.info("Body %s", raw)
        log.logger.info(BODY)  # a non-string message

    log.assert_absent(EMAIL, PHONE, NOTES, "Jane")
    assert all(
        line[name] == INVALID
        for line in log.parsed()[1:-2]
        for name in ALLOWED_FIELDS
        if name in line
    )


def test_route_must_look_like_a_path_template() -> None:
    with capture() as log:
        log.logger.info("Route", extra={"route": "/api/v1/leads/{lead_id}"})
        log.logger.info("Route", extra={"route": f"/api/v1/leads/{EMAIL}"})
        log.logger.info("Route", extra={"route": "/api/v1/notes/call me after 6"})

    assert [line["route"] for line in log.parsed()] == ["/api/v1/leads/{lead_id}", INVALID, INVALID]
    log.assert_absent(EMAIL, "call me")


def test_log_t_10_settings_and_secret_str_never_reveal_the_password() -> None:
    settings = make_settings(
        db_host="db.invalid", db_name="n", db_user="u", db_password=FAKE_DB_PASSWORD
    )
    with capture() as log:
        log.logger.info("Settings %s", settings)
        log.logger.info(
            "Settings", extra={"settings": settings, "db_password": settings.db_password}
        )
        log.logger.info("Password", extra={"user_id": settings.db_password})
        log.logger.info(settings)

    log.assert_absent(FAKE_DB_PASSWORD)


@pytest.mark.parametrize(
    "key",
    [
        "db_migrate_password",
        "db_app_password",
        "db_auth_password",
        "db_platform_password",
        "db_worker_password",
        "db_scheduler_password",
    ],
)
def test_log_per_role_database_password_keys_are_masked(key: str) -> None:
    """RB-02 settings: a plain-string value under one of these keys is never logged."""
    with capture() as log:
        log.logger.info("Login", extra={"login": {key: "plain-role-secret"}})

    log.assert_absent("plain-role-secret")


def test_log_t_11_secret_keys_are_masked_at_any_depth() -> None:
    nested = {
        "level1": {
            "api_key": "secret-a",
            "list": [{"secret": "secret-b"}, {"Access-Token": "secret-c"}],
            "deeper": {"x": {"refresh_token": "secret-d", "csrf": "secret-e"}},
        },
        "X-Api-Key": "secret-f",
        "password": "secret-g",
    }
    with capture() as log:
        for name in ALLOWED_FIELDS:
            log.logger.info("Nested", extra={name: nested})

    secrets = [f"secret-{c}" for c in "abcdefg"]
    log.assert_absent(*secrets)
    masked = json.dumps(redact(nested))
    assert all(value not in masked for value in secrets)
    assert masked.count(REDACTED) == 7


def test_redaction_stops_at_a_safe_depth() -> None:
    deep: dict[str, object] = {"password": "deep-secret"}
    for _ in range(40):
        deep = {"n": deep}

    assert "deep-secret" not in json.dumps(redact(deep))


def test_log_t_14_a_record_that_cannot_format_fails_safe() -> None:
    with capture() as log:
        log.logger.info("Count %d of %d", "not-a-number-secret")  # bad template arguments
        log.logger.info("Value %(missing)s", {"other": "mapping-secret"})

    first, second = log.parsed()
    assert first["message"] == "Count %d of %d"
    assert second["message"] == "Value %(missing)s"
    log.assert_absent("not-a-number-secret", "mapping-secret")


def test_formatter_failure_falls_back_to_template_and_reference_id_only() -> None:
    class Broken(logging.LogRecord):
        @property
        def levelname(self) -> str:
            raise RuntimeError(PASSWORD)

        @levelname.setter
        def levelname(self, value: str) -> None:
            pass

    reference_id = uuid4()
    record = Broken("x", logging.INFO, __file__, 1, "Template", (PASSWORD,), None)
    record.reference_id = reference_id
    output = StructuredFormatter().format(record)

    assert PASSWORD not in output
    parsed = json.loads(output)
    assert parsed["message"] == "Template"
    assert parsed["reference_id"] == str(reference_id)
    assert parsed["format_error"] is True


def test_the_formatter_alone_is_safe_without_the_filter() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "Template %s", (EMAIL,), None)
    record.email = EMAIL
    record.route = f"/x?q={EMAIL}"

    output = StructuredFormatter().format(record)

    assert EMAIL not in output
    assert json.loads(output)["route"] == "/x"


def test_the_filter_removes_unlisted_fields_and_arguments_from_the_record() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "Template %s", (EMAIL,), None)
    record.email = EMAIL

    assert RedactionFilter().filter(record) is True
    assert record.args == ()
    assert not hasattr(record, "email")
    assert record.getMessage() == "Template %s"


def test_configure_logging_installs_one_structured_root_handler() -> None:
    root = logging.getLogger()
    before = list(root.handlers)
    level = root.level
    try:
        configure_logging("WARNING")
        configure_logging("INFO")
        installed = [h for h in root.handlers if h not in before]
        assert len(installed) == 1
        assert isinstance(installed[0].formatter, StructuredFormatter)
        assert any(isinstance(f, RedactionFilter) for f in installed[0].filters)
        assert root.level == logging.INFO
    finally:
        for handler in list(root.handlers):
            if handler not in before:
                root.removeHandler(handler)
        root.setLevel(level)
