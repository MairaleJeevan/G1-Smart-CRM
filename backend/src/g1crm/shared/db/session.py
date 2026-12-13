"""``session_scope``: one session and one transaction outside the request path.

The route-level path that used to live here (``DbSession``, ``get_db_session``,
``get_database``) is retired (roadmap F2 task 7, F4a): routes obtain database work only
through ``g1crm.api.deps.get_uow`` and the ``UnitOfWork``, and ``/health/db`` uses
``Database.ping``. ``session_scope`` is not used by any route or service; it remains only
for the gated PostgreSQL pool test (``tests/integration/test_postgres.py``) and is retired
with that test's F2b rewrite.

- the transaction is committed when the block ends without error;
- it is rolled back if the block, or the commit, raises;
- the session is always closed, which returns its connection to the pool.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.shared.db.engine import Database


@asynccontextmanager
async def session_scope(database: Database) -> AsyncIterator[AsyncSession]:
    """One session and one transaction: commit on success, roll back on error, always close."""
    session = database.session_factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
