"""Application UUIDv7 (LLD 2.1.3; roadmap 4.1.7.2: UUID-T-01 to UUID-T-04)."""

import time
from itertools import pairwise
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Uuid
from sqlalchemy.dialects import postgresql

from g1crm.shared.ids import new_id, uuid7
from tests.support.uuid7 import (
    assert_uuid7,
    rand_a,
    rand_b,
    timestamp_ms,
    uuid7_problems,
)

COUNT = 10_000


def _generate() -> tuple[int, list[UUID], int]:
    before = time.time_ns() // 1_000_000
    ids = [new_id() for _ in range(COUNT)]
    after = time.time_ns() // 1_000_000
    return before, ids, after


def test_uuid_t_01_layout_version_variant_and_timestamp_window() -> None:
    before, ids, after = _generate()

    for value in ids:
        assert_uuid7(value, not_before_ms=before, not_after_ms=after)
        assert value.version == 7
        assert (value.int >> 62) & 0b11 == 0b10


def test_uuid_t_02_unique_time_ordered_and_random() -> None:
    _, ids, _ = _generate()

    assert len(set(ids)) == COUNT
    for earlier, later in pairwise(ids):
        if timestamp_ms(later) > timestamp_ms(earlier):
            assert later > earlier
            assert later.bytes > earlier.bytes  # PostgreSQL uuid order
    assert len({rand_b(value) for value in ids}) >= 9_990
    assert len({rand_a(value) for value in ids}) > 1


def test_uuid_t_02_order_across_milliseconds_is_by_timestamp() -> None:
    values = [uuid7(ms) for ms in (1_000, 1_001, 2_000, 2**47)]

    assert values == sorted(values)
    assert [v.bytes for v in values] == sorted(v.bytes for v in values)


def test_uuid7_places_the_timestamp_in_the_first_48_bits() -> None:
    value = uuid7(0x0123_4567_89AB)

    assert value.bytes[:6] == bytes.fromhex("0123456789ab")
    assert timestamp_ms(value) == 0x0123_4567_89AB


@pytest.mark.parametrize("bad", [-1, 2**48])
def test_uuid7_refuses_timestamps_outside_48_bits(bad: int) -> None:
    with pytest.raises(ValueError):
        uuid7(bad)


@pytest.mark.parametrize("bad", [1.5, True, "1"])
def test_uuid7_refuses_non_integer_timestamps(bad: object) -> None:
    with pytest.raises(TypeError):
        uuid7(bad)  # type: ignore[arg-type]


def test_uuid_t_03_validator_rejects_non_v7_values() -> None:
    now = time.time_ns() // 1_000_000
    window = {"not_before_ms": now - 1_000, "not_after_ms": now + 1_000}
    good = uuid7(now)
    wrong_variant = UUID(int=good.int & ~(0b11 << 62))  # variant 00
    outside = uuid7(now - 10_000)

    assert uuid7_problems(good, **window) == []
    assert "version is not 7" in uuid7_problems(uuid4(), **window)
    assert uuid7_problems(UUID(int=0), **window) != []
    assert "variant bits are not 10" in uuid7_problems(wrong_variant, **window)
    assert "timestamp outside the window" in uuid7_problems(outside, **window)


def test_uuid_t_04_round_trip_through_sqlalchemy_uuid_for_postgresql() -> None:
    dialect = postgresql.dialect()  # type: ignore[no-untyped-call]
    column_type = Uuid()
    bind = column_type.bind_processor(dialect)
    result = column_type.result_processor(dialect, None)  # type: ignore[no-untyped-call]
    literal = column_type.literal_processor(dialect)  # type: ignore[no-untyped-call]

    for value in (new_id() for _ in range(100)):
        stored = bind(value) if bind else value
        loaded = result(stored) if result else stored
        assert loaded == value
        assert isinstance(loaded, UUID)
        assert literal is not None
        assert literal(value) == f"'{value}'"
