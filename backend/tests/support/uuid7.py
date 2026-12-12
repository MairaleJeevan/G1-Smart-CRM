"""The one UUIDv7 validator (roadmap 4.1.7.2), used for application IDs now and for
``util.uuid_v7()`` values in F3 (UUID-T-06, UUID-T-07).

RFC 9562 §5.7 layout (LLD 2.1.3):
``unix_ts_ms (48) | ver 0b0111 (4) | rand_a (12) | var 0b10 (2) | rand_b (62)``.
"""

from uuid import UUID


def timestamp_ms(value: UUID) -> int:
    return value.int >> 80


def rand_a(value: UUID) -> int:
    return (value.int >> 64) & 0xFFF


def rand_b(value: UUID) -> int:
    return value.int & ((1 << 62) - 1)


def uuid7_problems(value: UUID, *, not_before_ms: int, not_after_ms: int) -> list[str]:
    """Why ``value`` is not a UUIDv7 generated in the window; empty when it is."""
    problems: list[str] = []
    if not isinstance(value, UUID):
        return ["not a UUID"]
    if value.version != 7 or (value.int >> 76) & 0xF != 7:
        problems.append("version is not 7")
    if (value.int >> 62) & 0b11 != 0b10:
        problems.append("variant bits are not 10")
    if not not_before_ms <= timestamp_ms(value) <= not_after_ms:
        problems.append("timestamp outside the window")
    if value.bytes[:6] != timestamp_ms(value).to_bytes(6, "big"):
        problems.append("timestamp is not the first 48 bits, big-endian")
    return problems


def assert_uuid7(value: UUID, *, not_before_ms: int, not_after_ms: int) -> None:
    problems = uuid7_problems(value, not_before_ms=not_before_ms, not_after_ms=not_after_ms)
    assert problems == [], f"{value}: {problems}"
