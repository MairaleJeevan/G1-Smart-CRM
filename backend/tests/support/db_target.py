"""Target guard for the real-PostgreSQL integration tests (F3a hardening H1).

Before any integration test runs, ``verify_test_database``:

1. refuses a development or system database name, **before connecting**;
2. opens one short connection, reads the current database and its comment with the fixed
   ``DATABASE_PROVENANCE_SQL``, and refuses the database unless the comment is the exact
   bootstrap provenance marker.

So the integration tests run only against a database created by
``ops/db/bootstrap_roles.sql``. The engine factory is a parameter so that the guard itself
is tested offline with a fake engine.
"""

from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from g1crm.shared.db.engine import build_database_url
from g1crm.shared.db.target_guard import (
    DATABASE_PROVENANCE_SQL,
    check_database_provenance,
    refuse_protected_database,
)
from g1crm.shared.settings import Settings

EngineFactory = Callable[..., Any]


async def verify_test_database(
    settings: Settings, engine_factory: EngineFactory = create_async_engine
) -> None:
    """Raise ``UnsafeDatabaseTargetError`` unless the configured database is safe to use."""
    refuse_protected_database(settings.db_name)  # before any connection
    engine = engine_factory(build_database_url(settings), poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            row = (await connection.execute(text(DATABASE_PROVENANCE_SQL))).one_or_none()
    finally:
        await engine.dispose()
    current_database, comment = row if row is not None else (None, None)
    check_database_provenance(current_database, comment)
