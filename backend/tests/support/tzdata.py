"""Time-zone data for tests on machines without an IANA database (for example Windows
without the ``tzdata`` package, which the project does not declare).

``ensure_test_time_zones()`` does nothing when the system already provides zones. Otherwise
it writes TZif files for two real IANA zones that are fixed offsets, so the generated data is
exact: ``UTC`` (+00:00) and ``Etc/GMT-5`` (+05:00; POSIX sign inverted). It then points
``zoneinfo`` at them. Tests use only these two keys.
"""

import struct
import tempfile
import zoneinfo
from pathlib import Path

TEST_ZONES: dict[str, tuple[int, str, str]] = {
    # key: (UTC offset in seconds, abbreviation, POSIX TZ footer)
    "UTC": (0, "UTC", "UTC0"),
    "Etc/GMT-5": (5 * 3600, "+05", "<+05>-5"),
}

_installed: Path | None = None


def _tzif(offset: int, abbreviation: str, footer: str) -> bytes:
    """A TZif version 2 file with no transitions and one local time type."""
    chars = abbreviation.encode("ascii") + b"\0"
    counts = struct.pack(">6l", 0, 0, 0, 0, 1, len(chars))  # isut, isstd, leap, time, type, char
    header = b"TZif2" + b"\0" * 15 + counts
    block = struct.pack(">lBB", offset, 0, 0) + chars
    return header + block + header + block + b"\n" + footer.encode("ascii") + b"\n"


def ensure_test_time_zones() -> None:
    global _installed
    if _installed is not None or zoneinfo.available_timezones():
        return
    root = Path(tempfile.mkdtemp(prefix="g1crm-tz-"))
    for key, (offset, abbreviation, footer) in TEST_ZONES.items():
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_tzif(offset, abbreviation, footer))
    zoneinfo.reset_tzpath([str(root)])
    _installed = root
