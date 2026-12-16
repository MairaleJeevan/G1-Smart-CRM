"""The real clock never gives the same instant twice (LLD 1.2).

CPython 3.12 on Windows reads the wall clock about every 15.6 ms, so two audit entries of
quick, separate requests could share a time and be ordered by the random bits of their IDs
(LLD 2.1.3). These tests freeze the operating system's clock to prove the readings still
increase, and that the clock follows the real time again once it advances.
"""

import threading
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any

import pytest

from g1crm.shared import clock as clock_module
from g1crm.shared.clock import SystemClock

FROZEN = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)
MICROSECOND = timedelta(microseconds=1)


class _OsClock:
    """Stands in for ``datetime`` inside ``g1crm.shared.clock``: ``now`` returns ``at``."""

    at = FROZEN

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        assert tz is UTC
        return cls.at


@pytest.fixture
def os_clock(monkeypatch: pytest.MonkeyPatch) -> type[_OsClock]:
    monkeypatch.setattr(clock_module, "datetime", _OsClock)
    monkeypatch.setattr(SystemClock, "_last", None)
    _OsClock.at = FROZEN
    return _OsClock


def test_readings_increase_while_the_os_clock_stands_still(os_clock: type[_OsClock]) -> None:
    readings = [SystemClock().now() for _ in range(100)]  # new instances, as per request

    assert readings[0] == FROZEN
    assert all(later - earlier == MICROSECOND for earlier, later in pairwise(readings))
    assert all(r.tzinfo is UTC for r in readings)


def test_the_clock_follows_the_real_time_once_it_advances(os_clock: type[_OsClock]) -> None:
    clock = SystemClock()
    clock.now()
    clock.now()
    os_clock.at = FROZEN + timedelta(milliseconds=16)

    assert clock.now() == FROZEN + timedelta(milliseconds=16)


def test_a_clock_set_back_does_not_go_back(os_clock: type[_OsClock]) -> None:
    clock = SystemClock()
    first = clock.now()
    os_clock.at = FROZEN - timedelta(seconds=1)

    assert clock.now() == first + MICROSECOND


def test_readings_from_several_threads_are_all_distinct(os_clock: type[_OsClock]) -> None:
    readings: list[datetime] = []
    lock = threading.Lock()

    def read() -> None:
        values = [SystemClock().now() for _ in range(200)]
        with lock:
            readings.extend(values)

    threads = [threading.Thread(target=read) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(set(readings)) == len(readings) == 800
