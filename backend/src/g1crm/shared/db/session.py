"""FastAPI dependencies for database access.

``DbSession`` gives a route one ``AsyncSession`` for the duration of the route function:

- the transaction is committed after the route returns, **before** the response is
  sent (``scope="function"``), so a failed commit can never be reported as a success;
- it is rolled back if the route, or the commit, raises;
- the session is always closed, which returns its connection to the pool.

Routes and services never commit themselves.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.shared.db.engine import Database, DatabaseNotConfiguredError


def get_optional_database(request: Request) -> Database | None:
    """The process's ``Database``, or ``None`` when no database is configured."""
    database: Database | None = getattr(request.app.state, "db", None)
    return database


def get_database(request: Request) -> Database:
    database = get_optional_database(request)
    if database is None:
        raise DatabaseNotConfiguredError("Database is not configured")
    return database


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


async def get_db_session(
    database: Annotated[Database, Depends(get_database)],
) -> AsyncIterator[AsyncSession]:
    async with session_scope(database) as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db_session, scope="function")]
