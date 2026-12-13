"""FastAPI dependencies of the HTTP composition root (LLD 1.2, 1.5, 1.9).

F4a provides ``get_uow``. ``get_request_context`` and ``get_platform_context`` (R-1) are
added in F4b with the Section 4 mechanisms; until then no authenticated route exists.

``get_uow`` gives a route one ``UnitOfWork`` on the application (``crm_app``) engine. It is
not begun here: ``begin`` needs the organization, which comes from the request context (F4b).
After the route returns, before the response is sent (``scope="function"``), an open unit of
work is committed; if the route or the commit raises, it is rolled back. It is always ended,
so its session is closed. There is no other way for a route to obtain a session.

``get_demo_context`` (demo mode only, Project Owner decision) gives every demo route the
same fixed demo Org Admin context, built by ``ContextFactory`` (R-8: only this module calls
it). It is **not authentication** and is refused unless ``G1CRM_DEMO_MODE`` is on outside
production. Real routes will use ``get_request_context`` (F4b).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Annotated

from fastapi import Depends, Request

from g1crm.api.demo_data import (
    DEMO_ADMIN,
    DEMO_ORG_SETTINGS,
    DEMO_ORGANIZATION_ID,
    DEMO_TIMEZONE,
)
from g1crm.api.error_handlers import reference_id_of
from g1crm.shared.context import RequestContext, UserStatus
from g1crm.shared.context_factory import ContextFactory, Principal
from g1crm.shared.db.engine import Database, DatabaseNotConfiguredError
from g1crm.shared.db.uow import UnitOfWork, UnitOfWorkStateError
from g1crm.shared.errors import NotFound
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


_DEMO_PRINCIPAL = Principal(
    user_id=DEMO_ADMIN.id,
    organization_id=DEMO_ORGANIZATION_ID,
    role=DEMO_ADMIN.role,
    status=UserStatus.ACTIVE,
    team_id=None,
    timezone=DEMO_TIMEZONE,
    session_id=None,
)


def get_demo_context(request: Request) -> RequestContext:
    """DEMO ONLY: the fixed demo Org Admin context. Not authentication."""
    settings = getattr(request.app.state, "settings", None)
    if settings is None or not settings.demo_mode or settings.is_production:
        raise NotFound("Not found.")  # fail closed: behaves like a route that does not exist
    return ContextFactory().for_user(
        _DEMO_PRINCIPAL,
        frozenset(),
        None,
        # The demo organization's AI switch (ORG-09) follows G1CRM_AI_ENABLED (off by default).
        replace(DEMO_ORG_SETTINGS, ai_enabled=settings.ai_enabled),
        reference_id_of(request),
    )
