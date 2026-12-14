"""Structured logging with leak prevention (LLD 3.10.4, HLD 10.4; roadmap A-R7). Stdlib only.

What a log line may hold:

- ``timestamp``, ``level``, ``logger`` and ``message``. The message is the call's constant
  template (``record.msg``). Arguments are **never** interpolated, so values passed as
  ``%`` arguments never reach the output.
- The allow-listed structured fields of LLD 3.10.4: ``method``, ``route`` (template, query
  string stripped), ``status``, ``duration_ms``, ``correlation_id``, ``organization_id``,
  ``user_id``, plus ``reference_id``. Each must have its expected type; anything else is
  rendered as ``[invalid]``. Every other field is dropped.
- For an exception: its class name, the class names of its ``__cause__`` / ``__context__``
  chain, the frames (file, line, function) and, for a ``G1Error``, its fixed public ``code``.
  Exception messages, ``args``, ``details``, frame locals, source lines, ``exc_text`` and
  ``stack_info`` are never rendered.

``RedactionFilter`` is the second line of defence. It rewrites the record itself before any
handler formats it: it drops the arguments, non-allow-listed fields and ``stack_info``,
replaces the exception with its safe rendering, and masks sensitive keys at any depth.

Calls in ``src/g1crm`` must use constant message templates (LOG-T-12, enforced by
``tests/architecture/test_logging_calls.py``).
"""

import json
import logging
import math
import re
import sys
import types
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, TextIO
from uuid import UUID

from g1crm.shared.errors import G1Error

REDACTED: Final = "[REDACTED]"
INVALID: Final = "[invalid]"
TRUNCATED: Final = "[truncated]"

# LLD 3.10.4 fields plus reference_id. The only extra fields a log line can carry.
ALLOWED_FIELDS: Final = (
    "method",
    "route",
    "status",
    "duration_ms",
    "correlation_id",
    "organization_id",
    "user_id",
    "reference_id",
)

# Keys whose values are always masked, wherever they appear (compared case-insensitively,
# with "-" and "_" treated alike).
SENSITIVE_KEYS: Final = frozenset(
    {
        "password",
        "password_hash",
        "passwd",
        "token",
        "secret",
        "authorization",
        "cookie",
        "set_cookie",
        "x_csrf_token",
        "csrf",
        "csrf_token",
        "api_key",
        "apikey",
        "x_api_key",
        "access_token",
        "refresh_token",
        "db_password",
        # Per-role database passwords (RB-02).
        "db_migrate_password",
        "db_app_password",
        "db_auth_password",
        "db_platform_password",
        "db_worker_password",
        "db_scheduler_password",
    }
)

_MAX_DEPTH: Final = 16
_MAX_CHAIN: Final = 10
_MAX_FRAMES: Final = 50
_EXCEPTION_ATTRIBUTE: Final = "g1crm_exception"
_HANDLER_MARKER: Final = "g1crm_structured_handler"

_METHOD_PATTERN: Final = re.compile(r"[A-Z]{1,16}")
_CORRELATION_PATTERN: Final = re.compile(r"[A-Za-z0-9._\-]{1,128}")
# A route template such as /api/v1/leads/{lead_id}: no spaces, quotes, @, = or JSON.
_ROUTE_PATTERN: Final = re.compile(r"/[A-Za-z0-9_\-./{}]{0,255}")

# Attributes every LogRecord has; anything else on a record came from ``extra``.
_STANDARD_ATTRIBUTES: Final = frozenset(
    logging.LogRecord("", logging.INFO, "", 0, "", (), None).__dict__
) | {"message", "asctime", "taskName"}

type ExcInfo = tuple[type[BaseException], BaseException, types.TracebackType | None]


@dataclass(frozen=True, slots=True)
class Frame:
    file: str
    line: int
    function: str


@dataclass(frozen=True, slots=True)
class RenderedException:
    """The only form in which an exception reaches a log line."""

    type: str
    code: str | None
    chain: tuple[str, ...]  # "cause:Name" / "context:Name", nearest first
    frames: tuple[Frame, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "type": self.type,
            "code": self.code,
            "chain": list(self.chain),
            "frames": [
                {"file": frame.file, "line": frame.line, "function": frame.function}
                for frame in self.frames
            ],
        }


def _normalise_key(key: object) -> str:
    return str(key).strip().lower().replace("-", "_") if isinstance(key, str) else ""


def is_sensitive_key(key: object) -> bool:
    return _normalise_key(key) in SENSITIVE_KEYS


def redact(value: object, _depth: int = 0) -> object:
    """Mask the values of sensitive keys at any nesting depth. Returns a new structure."""
    if _depth >= _MAX_DEPTH:
        return TRUNCATED
    if isinstance(value, Mapping):
        return {
            str(key): REDACTED if is_sensitive_key(key) else redact(item, _depth + 1)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [redact(item, _depth + 1) for item in value]
    return value


def _exc_info_tuple(exc_info: object) -> ExcInfo | None:
    if exc_info is None or exc_info is False:
        return None
    if exc_info is True:
        current = sys.exc_info()
        return None if current[1] is None else current
    if isinstance(exc_info, BaseException):
        return (type(exc_info), exc_info, exc_info.__traceback__)
    if (
        isinstance(exc_info, tuple)
        and len(exc_info) == 3
        and isinstance(exc_info[1], BaseException)
    ):
        return (type(exc_info[1]), exc_info[1], exc_info[1].__traceback__)
    return None


def render_exception(exc_info: object) -> RenderedException | None:
    """Render an exception safely: names, frames and the public ``G1Error`` code only."""
    info = _exc_info_tuple(exc_info)
    if info is None:
        return None
    _, exc, traceback_ = info

    chain: list[str] = []
    seen = {id(exc)}
    link: BaseException = exc
    while len(chain) < _MAX_CHAIN:
        if link.__cause__ is not None:
            relation, nxt = "cause", link.__cause__
        elif link.__context__ is not None:
            relation, nxt = "context", link.__context__
        else:
            break
        if id(nxt) in seen:
            break
        seen.add(id(nxt))
        chain.append(f"{relation}:{type(nxt).__name__}")
        link = nxt

    frames: list[Frame] = []
    tb = traceback_
    while tb is not None and len(frames) < _MAX_FRAMES:
        code = tb.tb_frame.f_code
        frames.append(Frame(file=code.co_filename, line=tb.tb_lineno, function=code.co_name))
        tb = tb.tb_next

    code_value = exc.code if isinstance(exc, G1Error) else None
    return RenderedException(
        type=type(exc).__name__,
        code=code_value if isinstance(code_value, str) else None,
        chain=tuple(chain),
        frames=tuple(frames),
    )


def _safe_message(msg: object) -> str:
    """The constant template, never interpolated; a non-string message becomes its type."""
    return msg if isinstance(msg, str) else f"<{type(msg).__name__}>"


def _uuid_text(value: object) -> str:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, str):
        try:
            return str(UUID(value))
        except ValueError:
            return INVALID
    return INVALID


def _route_text(value: object) -> str:
    if not isinstance(value, str):
        return INVALID
    path = re.split(r"[?#]", value, maxsplit=1)[0]
    return path if _ROUTE_PATTERN.fullmatch(path) else INVALID


def _field_value(name: str, value: object) -> object:
    """An allow-listed field in its expected type, or ``[invalid]``."""
    match name:
        case "method":
            return value if isinstance(value, str) and _METHOD_PATTERN.fullmatch(value) else INVALID
        case "route":
            return _route_text(value)
        case "status":
            valid = isinstance(value, int) and not isinstance(value, bool) and 100 <= value <= 599
            return value if valid else INVALID
        case "duration_ms":
            if isinstance(value, bool) or not isinstance(value, int | float):
                return INVALID
            return value if math.isfinite(value) and value >= 0 else INVALID
        case "correlation_id":
            valid_id = isinstance(value, str) and _CORRELATION_PATTERN.fullmatch(value) is not None
            return value if valid_id else INVALID
        case "organization_id" | "user_id" | "reference_id":
            return _uuid_text(value)
        case _:
            return INVALID


class RedactionFilter(logging.Filter):
    """Second line of defence: sanitises the record itself before it is formatted."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _safe_message(record.msg)
        record.args = ()
        record.stack_info = None
        record.exc_text = None
        rendered = render_exception(record.exc_info)
        record.exc_info = None
        for key in list(record.__dict__):
            if key in _STANDARD_ATTRIBUTES:
                continue
            if key == _EXCEPTION_ATTRIBUTE and isinstance(record.__dict__[key], RenderedException):
                continue
            if key in ALLOWED_FIELDS:
                value = record.__dict__[key]
                record.__dict__[key] = _field_value(key, redact(value))
            else:
                del record.__dict__[key]
        if rendered is not None:
            setattr(record, _EXCEPTION_ATTRIBUTE, rendered)
        if "message" in record.__dict__:
            record.message = record.msg
        return True


def _safe_attribute(record: logging.LogRecord, name: str) -> object:
    try:
        return record.__dict__.get(name)
    except Exception:
        return None


class StructuredFormatter(logging.Formatter):
    """One JSON object per line, built only from allow-listed data. Safe on its own."""

    def format(self, record: logging.LogRecord) -> str:
        try:
            return self._format(record)
        except Exception:  # fail safe (LOG-T-14): never fall back to the record's content
            level = _safe_attribute(record, "levelno")
            return json.dumps(
                {
                    "level": logging.getLevelName(level) if isinstance(level, int) else INVALID,
                    "message": _safe_message(_safe_attribute(record, "msg")),
                    "reference_id": _uuid_text(_safe_attribute(record, "reference_id")),
                    "format_error": True,
                },
                ensure_ascii=True,
            )

    def _format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": _safe_message(record.msg),
        }
        for name in ALLOWED_FIELDS:
            if name in record.__dict__:
                payload[name] = _field_value(name, record.__dict__[name])
        rendered = render_exception(record.exc_info)
        if rendered is None:
            stored = record.__dict__.get(_EXCEPTION_ATTRIBUTE)
            rendered = stored if isinstance(stored, RenderedException) else None
        if rendered is not None:
            payload["exception"] = rendered.as_dict()
        return json.dumps(payload, ensure_ascii=True, allow_nan=False)


def build_handler(stream: TextIO | None = None) -> logging.Handler:
    """A stream handler with the redaction filter and the structured formatter."""
    handler: logging.Handler = logging.StreamHandler(stream)
    handler.addFilter(RedactionFilter())
    handler.setFormatter(StructuredFormatter())
    setattr(handler, _HANDLER_MARKER, True)
    return handler


def configure_logging(level: str = "INFO") -> None:
    """Install the structured handler on the root logger (replacing an earlier one)."""
    root = logging.getLogger()
    for existing in list(root.handlers):
        if getattr(existing, _HANDLER_MARKER, False):
            root.removeHandler(existing)
    root.addHandler(build_handler())
    root.setLevel(level)
