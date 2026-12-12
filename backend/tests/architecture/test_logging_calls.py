"""LOG-T-12 (roadmap 4.1.7.1, A-R7): log calls in ``src/g1crm`` use constant message templates.

Every call on a logger (``logger``, ``log``, ``_logger``, any name ending in ``logger``, a
``getLogger(...)`` result, or the ``logging`` module itself) must:

- pass its message as a plain string literal: no f-string, ``%`` formatting, concatenation,
  ``.format`` or variable;
- not pass ``stack_info`` (other than the literal ``False``).

Positional arguments after the template are allowed by the syntax, but the structured
formatter never interpolates them (``g1crm.shared.logging``).
"""

import ast
from collections.abc import Iterator
from pathlib import Path

import g1crm

PRODUCTION_ROOT = Path(g1crm.__file__).resolve().parent

LOG_METHODS = frozenset(
    {"debug", "info", "warning", "warn", "error", "exception", "critical", "fatal", "log"}
)


def _is_logger(receiver: ast.expr) -> bool:
    match receiver:
        case ast.Name(id=name):
            lowered = name.lower()
            return lowered in {"logging", "log", "_log"} or lowered.endswith("logger")
        case ast.Attribute(attr=attr):
            return attr.lower().endswith("logger")
        case ast.Call(func=ast.Attribute(attr="getLogger") | ast.Name(id="getLogger")):
            return True
        case _:
            return False


def _message(call: ast.Call, method: str) -> ast.expr | None:
    for keyword in call.keywords:
        if keyword.arg == "msg":
            return keyword.value
    index = 1 if method == "log" else 0
    return call.args[index] if len(call.args) > index else None


def log_call_violations(source: str, filename: str = "<source>") -> list[int]:
    """Line numbers of log calls that break LOG-T-12."""
    lines: set[int] = set()
    for node in ast.walk(ast.parse(source, filename=filename)):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in LOG_METHODS
            and _is_logger(node.func.value)
        ):
            continue
        message = _message(node, node.func.attr)
        constant = isinstance(message, ast.Constant) and isinstance(message.value, str)
        stack_info = any(
            keyword.arg == "stack_info"
            and not (isinstance(keyword.value, ast.Constant) and keyword.value.value is False)
            for keyword in node.keywords
        )
        if not constant or stack_info:
            lines.add(node.lineno)
    return sorted(lines)


def production_files() -> Iterator[Path]:
    yield from sorted(PRODUCTION_ROOT.rglob("*.py"))


# ---------------------------------------------------------------- the scanner itself


def test_scanner_flags_every_non_constant_message_and_stack_info() -> None:
    source = (
        "import logging\n"
        "logger = logging.getLogger(__name__)\n"
        "logger.info(f'user {email}')\n"
        "logger.warning('a %s' % value)\n"
        "logger.error('a ' + value)\n"
        "logger.debug('{}'.format(value))\n"
        "logger.critical(message)\n"
        "logging.getLogger('x').info(str(value))\n"
        "logger.log(20, f'{value}')\n"
        "self.logger.exception(value)\n"
        "logger.info('constant', stack_info=True)\n"
        "logger.info(msg=f'{value}')\n"
        "logger.info()\n"
    )

    assert log_call_violations(source) == [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]


def test_scanner_accepts_constant_templates_and_structured_fields() -> None:
    source = (
        "import logging\n"
        "logger = logging.getLogger(__name__)\n"
        "logger.info('Request finished', extra={'status': 200})\n"
        "logger.warning('Database health check failed (%s)', type(exc).__name__)\n"
        "logger.exception('Unexpected error', extra={'reference_id': rid})\n"
        "logger.log(20, 'constant')\n"
        "logger.info('constant', stack_info=False)\n"
        "logging.info('constant')\n"
        "items.info(f'{x}')\n"
    )

    assert log_call_violations(source) == []


# ---------------------------------------------------------------- the production source


def test_production_log_calls_use_constant_templates() -> None:
    offenders: list[str] = []
    for path in production_files():
        relative = path.relative_to(PRODUCTION_ROOT)
        lines = log_call_violations(path.read_text(encoding="utf-8"), filename=str(path))
        offenders.extend(f"{relative.as_posix()}:{line}" for line in lines)

    assert offenders == [], f"log calls without a constant template: {offenders}"


def test_scan_covers_an_existing_log_call() -> None:
    """Positive control: the production source has log calls for the scan to check."""
    health = PRODUCTION_ROOT / "api" / "routes" / "health.py"

    assert "logger.warning(" in health.read_text(encoding="utf-8")
