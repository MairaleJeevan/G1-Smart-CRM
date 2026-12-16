"""Clock (LLD 1.2). Services read the time through a ``Clock`` so tests can fix it."""

import threading
from datetime import UTC, datetime, timedelta
from typing import ClassVar, Protocol

_TICK = timedelta(microseconds=1)  # the precision of datetime and of PostgreSQL timestamptz


class Clock(Protocol):
    def now(self) -> datetime:
        """The current time, timezone-aware, in UTC."""
        ...


class SystemClock:
    """The real time, strictly increasing within the process.

    Some platforms read the wall clock coarsely (CPython 3.12 on Windows: about 15.6 ms), so
    two readings in quick succession can be equal. Records are ordered by these times (audit
    history is newest first; entries of the same instant would fall back to their random
    UUIDv7 bits, LLD 2.1.3), so a reading that has not advanced is moved 1 µs past the one
    before it. It never runs ahead of the real time by more than 1 µs per reading made
    within one clock step.
    """

    _lock: ClassVar[threading.Lock] = threading.Lock()
    _last: ClassVar[datetime | None] = None

    def now(self) -> datetime:
        current = datetime.now(UTC)
        with SystemClock._lock:
            last = SystemClock._last
            if last is not None and current <= last:
                current = last + _TICK
            SystemClock._last = current
        return current
