"""Application UUIDv7 generation (LLD 2.1.3; RFC 9562 §5.7). Standard library only.

The database default is ``util.uuid_v7()`` (``g1crm.shared.db.base.uuid_v7_default``); this
module does not replace it. IDs the application generates follow the same layout:

    unix_ts_ms (48 bits) | ver = 0b0111 (4) | rand_a (12) | var = 0b10 (2) | rand_b (62)

The 74 random bits come from ``secrets`` (CSPRNG).
"""

import secrets
import time
from typing import Final
from uuid import UUID

_TIMESTAMP_LIMIT: Final = 1 << 48
_VERSION: Final = 0x7
_VARIANT: Final = 0b10


def uuid7(timestamp_ms: int) -> UUID:
    """A UUIDv7 for the given Unix time in milliseconds (0 <= timestamp_ms < 2**48)."""
    if not isinstance(timestamp_ms, int) or isinstance(timestamp_ms, bool):
        raise TypeError("timestamp_ms must be an int.")
    if not 0 <= timestamp_ms < _TIMESTAMP_LIMIT:
        raise ValueError("timestamp_ms is outside the 48-bit UUIDv7 range.")
    random_bits = secrets.randbits(74)
    rand_a = random_bits >> 62  # 12 bits
    rand_b = random_bits & ((1 << 62) - 1)  # 62 bits
    value = (timestamp_ms << 80) | (_VERSION << 76) | (rand_a << 64) | (_VARIANT << 62) | rand_b
    return UUID(int=value)


def new_id() -> UUID:
    """A new UUIDv7 for the current time."""
    return uuid7(time.time_ns() // 1_000_000)
