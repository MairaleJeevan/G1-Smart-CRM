"""``util.uuid_v7()`` executed: T-DB-19 with UUID-T-06, and UUID-T-07 (roadmap 4.1.7.2)."""

import asyncio
import time
from itertools import pairwise
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from g1crm.shared.ids import new_id
from tests.db.support import rows
from tests.integration.shared.db.support import REAL_POSTGRES, as_owner
from tests.support.uuid7 import assert_uuid7, rand_a, rand_b, timestamp_ms

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

COUNT = 10_000


async def database_ms(connection: AsyncConnection) -> int:
    sql = "SELECT floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint"
    return int((await connection.execute(text(sql))).scalar_one())


async def test_t_db_19_ten_thousand_database_ids(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        before = await database_ms(connection)
        found = await rows(
            connection,
            "SELECT id, get_byte(uuid_send(id), 6) >> 4, get_byte(uuid_send(id), 8) >> 6 "
            "FROM (SELECT util.uuid_v7() AS id FROM generate_series(1, :count) "
            "OFFSET 0) generated",
            count=COUNT,
        )
        after = await database_ms(connection)
    ids: list[UUID] = [row[0] for row in found]
    assert {row[1:] for row in found} == {(7, 2)}  # version and variant, read by PostgreSQL
    for value in ids:
        assert_uuid7(value, not_before_ms=before, not_after_ms=after)
    assert len(set(ids)) == COUNT
    assert len({timestamp_ms(value) for value in ids}) > 1  # else the next check is empty
    for earlier, later in pairwise(ids):
        if timestamp_ms(later) > timestamp_ms(earlier):
            assert later.bytes > earlier.bytes
    assert len({rand_b(value) for value in ids}) >= 9_990
    assert len({rand_a(value) for value in ids}) > 1


async def test_uuid_t_07_application_and_database_ids_sort_together(
    owner_engine: AsyncEngine,
) -> None:
    """Interleaved IDs in one temporary table, which disappears with the rollback.

    Each source is checked against its own clock. The pause between batches is longer than
    the resolution of the Windows clock, so a later batch must sort after an earlier one.
    """
    batches = 10
    async with owner_engine.connect() as connection:
        await as_owner(connection)
        await connection.execute(
            text(
                "CREATE TEMPORARY TABLE uuid_t_07 (id uuid PRIMARY KEY, source text, batch int) "
                "ON COMMIT DROP"
            )
        )
        windows: dict[tuple[str, int], tuple[int, int]] = {}
        for batch in range(batches):
            app_before, db_before = time.time_ns() // 1_000_000, await database_ms(connection)
            for _ in range(20):
                await connection.execute(
                    text("INSERT INTO uuid_t_07 VALUES (:id, 'application', :batch)"),
                    {"id": new_id(), "batch": batch},
                )
                await connection.execute(
                    text("INSERT INTO uuid_t_07 VALUES (util.uuid_v7(), 'database', :batch)"),
                    {"batch": batch},
                )
            db_after, app_after = await database_ms(connection), time.time_ns() // 1_000_000
            windows["application", batch] = app_before, app_after
            windows["database", batch] = db_before, db_after
            await asyncio.sleep(0.05)
        ordered = await rows(connection, "SELECT id, source, batch FROM uuid_t_07 ORDER BY id")
        await connection.rollback()

    assert len(ordered) == batches * 40
    for value, source, batch in ordered:
        before, after = windows[source, batch]
        assert_uuid7(value, not_before_ms=before, not_after_ms=after)
    times = [timestamp_ms(value) for value, _, _ in ordered]
    assert times == sorted(times)
    order = [batch for _, _, batch in ordered]
    assert order == sorted(order)
