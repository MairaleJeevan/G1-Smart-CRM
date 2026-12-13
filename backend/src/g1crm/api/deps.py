"""FastAPI dependencies of the HTTP composition root (LLD 1.2, 1.5, 1.9).

F4a provides ``get_uow``. ``get_request_context`` and ``get_platform_context`` (R-1) are
added in F4b with the Section 4 mechanisms; until then no authenticated route exists.

``get_uow`` gives a route one ``UnitOfWork`` on the application (``crm_app``) engine. It is
not begun here: ``begin`` needs the organization, which comes from the request context (F4b).
After the route returns, before the response is sent (``scope="function"``), an open unit of
work is committed; if the route or the commit raises, it is rolled back. It is always ended,
so its session is closed. There is no other way for a route to obtain a session.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, Request

from g1crm.shared.db.engine import Database, DatabaseNotConfiguredError
from g1crm.shared.db.uow import UnitOfWork, UnitOfWorkStateError
from g1crm.shared.events import EventBus
from g1crm.shared.jobs.api import SqlJobQueue


def get_optional_database(request: Request) -> Database | None:
    """The process's ``Database`` (``crm_app``), or ``None`` when none is configured."""
    database: Database | None = getattr(request.app.state, "db", None)
    return database


def get_event_bus(request: Request) -> EventBus:
    bus = getattr(request.app.state, "event_bus", None)
    if not isinstance(bus, EventBus):
        raise RuntimeError("The event bus is not wired.")
    return bus


def _is_open(uow: UnitOfWork) -> bool:
    try:
        uow.session  # noqa: B018 - raises unless the transaction is open
    except UnitOfWorkStateError:
        return False
    return True


@asynccontextmanager
async def uow_scope(uow: UnitOfWork) -> AsyncIterator[UnitOfWork]:
    """Commit an open unit of work on success, roll back on error, always end it."""
    try:
        yield uow
    except BaseException:
        await uow.rollback()
        raise
    else:
        if _is_open(uow):
            await uow.commit()
    finally:
        await uow.rollback()  # no-op once ended; ends a unit of work that was never begun


def build_uow(database: Database, bus: EventBus) -> UnitOfWork:
    holder: list[UnitOfWork] = []
    uow = UnitOfWork(database.engine, bus, SqlJobQueue(lambda: holder[0]))
    holder.append(uow)
    return uow


async def get_uow(request: Request) -> AsyncIterator[UnitOfWork]:
    database = get_optional_database(request)
    if database is None:
        raise DatabaseNotConfiguredError("Database is not configured")
    async with uow_scope(build_uow(database, get_event_bus(request))) as uow:
        yield uow


UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_uow, scope="function")]
