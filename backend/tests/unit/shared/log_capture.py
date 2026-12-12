"""Capture what the structured handler writes, and every record field after filtering."""

import io
import itertools
import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from g1crm.shared.logging import build_handler

_names = itertools.count()


class _RecordKeeper(logging.Handler):
    """Added after the structured handler: sees the record as the filter left it."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@dataclass
class Captured:
    stream: io.StringIO
    keeper: _RecordKeeper
    logger: logging.Logger
    lines: list[dict[str, object]] = field(default_factory=list)

    @property
    def text(self) -> str:
        return self.stream.getvalue()

    def parsed(self) -> list[dict[str, object]]:
        return [json.loads(line) for line in self.text.splitlines() if line]

    def record_text(self) -> str:
        """Every field of every record, rendered with repr."""
        return " ".join(
            f"{key}={value!r}"
            for record in self.keeper.records
            for key, value in vars(record).items()
        )

    def assert_absent(self, *values: str) -> None:
        output, fields = self.text, self.record_text()
        for value in values:
            assert value not in output, f"{value!r} in the log output"
            assert value not in fields, f"{value!r} in a record field"


@contextmanager
def capture() -> Iterator[Captured]:
    logger = logging.getLogger(f"g1crm.test.logging.{next(_names)}")
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    stream = io.StringIO()
    handler = build_handler(stream)
    keeper = _RecordKeeper()
    logger.addHandler(handler)
    logger.addHandler(keeper)
    try:
        yield Captured(stream=stream, keeper=keeper, logger=logger)
    finally:
        logger.removeHandler(handler)
        logger.removeHandler(keeper)
