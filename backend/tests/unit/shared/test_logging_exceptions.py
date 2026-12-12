"""Safe exception rendering (A-R7): LOG-T-05 to LOG-T-09 and LOG-T-13 (roadmap 4.1.7.1).

Exception messages, ``args``, ``details``, frame locals and source lines are never rendered;
only class names, chained class names, frames (file, line, function) and a ``G1Error`` code.
"""

import logging
import sys
from uuid import uuid4

import pytest

from g1crm.shared.errors import ErrorDetail, RecordReadOnly
from g1crm.shared.logging import RedactionFilter, StructuredFormatter, render_exception
from tests.unit.shared.log_capture import capture

EMAIL = "jane.doe@example.com"
PHONE = "+91-98765-43210"
TOKEN = "tok_live_9f8e7d6c5b4a"
PASSWORD = "Hunter2-Password!"
SENSITIVE = (EMAIL, PHONE, TOKEN, PASSWORD)


class LeakyError(Exception):
    pass


def _raise_leaky() -> None:
    raise LeakyError(f"user {EMAIL} phone {PHONE} token {TOKEN} password {PASSWORD}")


def test_log_t_05_exception_message_is_not_rendered() -> None:
    reference_id = uuid4()
    with capture() as log:
        try:
            _raise_leaky()
        except LeakyError:
            log.logger.exception("Unexpected error", extra={"reference_id": reference_id})

    (line,) = log.parsed()
    exception = line["exception"]
    assert isinstance(exception, dict)
    assert exception["type"] == "LeakyError"
    assert line["reference_id"] == str(reference_id)
    log.assert_absent(*SENSITIVE)


@pytest.mark.parametrize("explicit", [True, False])
def test_log_t_06_chained_exception_messages_are_not_rendered(explicit: bool) -> None:
    with capture() as log:
        try:
            try:
                _raise_leaky()
            except LeakyError as inner:
                if explicit:
                    raise ValueError(f"wrapped {EMAIL}") from inner
                raise KeyError(TOKEN)  # noqa: B904 - implicit __context__ on purpose
        except (ValueError, KeyError):
            log.logger.exception("Chained failure")

    (line,) = log.parsed()
    exception = line["exception"]
    assert isinstance(exception, dict)
    relation = "cause" if explicit else "context"
    assert exception["chain"] == [f"{relation}:LeakyError"]
    log.assert_absent(*SENSITIVE)


def _fail_with_locals() -> None:
    db_password = PASSWORD  # noqa: F841 - a local the traceback must not reveal
    customer = {"email": EMAIL, "phone": PHONE}  # noqa: F841
    raise RuntimeError("boom")


def test_log_t_07_frame_locals_and_source_lines_are_not_rendered() -> None:
    with capture() as log:
        try:
            _fail_with_locals()
        except RuntimeError:
            log.logger.exception("Failure")

    (line,) = log.parsed()
    exception = line["exception"]
    assert isinstance(exception, dict)
    frames = exception["frames"]
    assert isinstance(frames, list)
    assert {"file", "line", "function"} == set(frames[-1])
    assert frames[-1]["function"] == "_fail_with_locals"
    log.assert_absent(*SENSITIVE, "db_password", "customer", "boom")


def test_log_t_08_exception_args_holding_crm_fields_are_not_rendered() -> None:
    params = {"email": EMAIL, "phone": PHONE, "first_name": "Jane"}
    with capture() as log:
        try:
            raise LookupError("duplicate key value violates unique constraint", params)
        except LookupError:
            log.logger.exception("Database error")

    log.assert_absent(EMAIL, PHONE, "Jane", "duplicate key")


def test_log_t_09_g1error_logs_code_and_reference_id_only() -> None:
    reference_id = uuid4()
    error = RecordReadOnly(
        f"Lead of {EMAIL} is read-only",
        details=[ErrorDetail(field="email", code="x", message=f"{EMAIL} / {PHONE}")],
    )
    with capture() as log:
        try:
            raise error
        except RecordReadOnly:
            log.logger.exception("Request failed", extra={"reference_id": reference_id})

    (line,) = log.parsed()
    exception = line["exception"]
    assert isinstance(exception, dict)
    assert exception["code"] == "record_read_only"
    assert exception["type"] == "RecordReadOnly"
    assert line["reference_id"] == str(reference_id)
    log.assert_absent(EMAIL, PHONE, "read-only")


def test_log_t_13_exc_info_and_stack_info_in_every_form() -> None:
    with capture() as log:
        try:
            _raise_leaky()
        except LeakyError as exc:
            log.logger.error("As True", exc_info=True)
            log.logger.error("As tuple", exc_info=sys.exc_info())
            log.logger.error("As instance", exc_info=exc)
            log.logger.error("With stack", exc_info=True, stack_info=True)
            log.logger.warning("Stack only", stack_info=True)

    lines = log.parsed()
    assert [line["message"] for line in lines] == [
        "As True",
        "As tuple",
        "As instance",
        "With stack",
        "Stack only",
    ]
    for line in lines[:4]:
        exception = line["exception"]
        assert isinstance(exception, dict)
        assert exception["type"] == "LeakyError"
    assert "exception" not in lines[4]
    assert all("stack" not in key for line in lines for key in line)
    assert all(record.stack_info is None for record in log.keeper.records)
    log.assert_absent(*SENSITIVE, "Stack (most recent call last)")


def test_the_formatter_alone_renders_exceptions_safely() -> None:
    try:
        _raise_leaky()
    except LeakyError:
        info = sys.exc_info()
    record = logging.LogRecord("x", logging.ERROR, __file__, 1, "Failure", (), info)
    record.exc_text = f"cached text {EMAIL}"
    record.stack_info = f"stack {TOKEN}"

    output = StructuredFormatter().format(record)

    assert all(value not in output for value in SENSITIVE)
    assert "LeakyError" in output


def test_the_filter_replaces_the_exception_on_the_record() -> None:
    try:
        _raise_leaky()
    except LeakyError:
        info = sys.exc_info()
    record = logging.LogRecord("x", logging.ERROR, __file__, 1, "Failure", (), info)

    RedactionFilter().filter(record)

    assert record.exc_info is None
    assert record.exc_text is None
    assert all(value not in repr(vars(record)) for value in SENSITIVE)


def test_render_exception_handles_cycles_and_absent_exceptions() -> None:
    first = ValueError("a")
    second = KeyError("b")
    first.__context__ = second
    second.__context__ = first

    rendered = render_exception(first)

    assert rendered is not None
    assert rendered.chain == ("context:KeyError",)
    assert render_exception(None) is None
    assert render_exception(False) is None
    assert render_exception((None, None, None)) is None
