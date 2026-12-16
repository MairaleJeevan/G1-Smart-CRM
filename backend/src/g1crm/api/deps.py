"""FastAPI dependencies of the HTTP composition root (LLD 1.2, 1.5, 1.9).

``get_uow`` (F4a) and ``get_request_context`` (LLD 3.5.2; the MVP authentication subset
approved by the Project Owner on 2026-12-16). ``get_platform_context`` (R-1) waits for
Super Admin login, which is not approved yet.

``get_request_context`` follows LLD 3.5.2:

1. the ``Authorization: Bearer`` access token: signature, ``kid``, ``iss``, ``aud``, ``typ``
   and ``exp``;
2. ``auth.get_session(sid)`` as ``crm_auth``: it must exist, be unrevoked and unexpired, be a
   ``user`` session, and name the token's subject;
3. the request's unit of work begins as ``crm_app`` with ``app.org_id`` and ``app.user_id``
   from the session; the user's role, team and status and the organization's status are
   read under RLS;
4. ``ContextFactory`` builds the context; it refuses an inactive user or organization
   (AUTH-10, ORG-20). Every refusal is the same 401.

The request's ``ServiceContainer`` is bound to the unit of work (event handlers receive it)
and handed to routes through ``request_service``.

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

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, replace
from typing import Annotated, Any, Final
from uuid import UUID

from fastapi import Depends, Request

from g1crm.api.container import ServiceContainer
from g1crm.api.demo_data import (
    DEMO_ADMIN,
    DEMO_ORG_SETTINGS,
    DEMO_ORGANIZATION_ID,
    DEMO_TIMEZONE,
)
from g1crm.api.error_handlers import reference_id_of
from g1crm.api.identity_wiring import TenantLoginSteps
from g1crm.modules.identity.domain.secrets import IdentityKeys, read_access_token
from g1crm.modules.identity.repository.auth_lookup import AuthFunctions
from g1crm.modules.identity.service.impl import IdentityService
from g1crm.modules.identity.service.ports import LoginSteps
from g1crm.shared.clock import Clock
from g1crm.shared.context import (
    OrganizationStatus,
    OrgSettingsSnapshot,
    RequestContext,
    Role,
    UserStatus,
    ViewerScope,
)
from g1crm.shared.context_factory import ContextFactory, Principal
from g1crm.shared.db.engine import Database, DatabaseNotConfiguredError
from g1crm.shared.db.uow import UnitOfWork, UnitOfWorkStateError
from g1crm.shared.errors import AuthenticationRequired, NotFound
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


# ---------------------------------------------------------------------------- /api/v1
_NOT_AUTHENTICATED: Final = "Authentication required."
_BEARER: Final = "bearer "


@dataclass(frozen=True, slots=True)
class IdentityRuntime:
    """What the lifespan builds when authentication is configured (``app.state.identity``)."""

    functions: AuthFunctions
    keys: IdentityKeys
    service: IdentityService
    clock: Clock


def get_identity_runtime(request: Request) -> IdentityRuntime:
    runtime = getattr(request.app.state, "identity", None)
    if not isinstance(runtime, IdentityRuntime):
        raise DatabaseNotConfiguredError("Authentication is not configured")
    return runtime


def get_identity_service(request: Request) -> IdentityService:
    return get_identity_runtime(request).service


def login_transactions(
    database: Database, bus: EventBus
) -> Callable[[UUID, UUID], AbstractAsyncContextManager[LoginSteps]]:
    """The ``crm_app`` transactions of login and refresh (LLD 2.5.4 steps 4 to 6): one unit
    of work each, with the user's organization and user set; committed when the block ends
    normally, rolled back on an error."""

    @asynccontextmanager
    async def open_transaction(organization_id: UUID, user_id: UUID) -> AsyncIterator[LoginSteps]:
        async with uow_scope(build_uow(database, bus)) as uow:
            await uow.begin(organization_id, user_id)
            yield TenantLoginSteps(uow.session)

    return open_transaction


def _bearer_token(request: Request) -> str:
    header = request.headers.get("authorization") or ""
    if not header.lower().startswith(_BEARER) or not header[len(_BEARER) :].strip():
        raise AuthenticationRequired(_NOT_AUTHENTICATED)
    return header[len(_BEARER) :].strip()


async def get_request_context(request: Request, uow: UnitOfWorkDep) -> RequestContext:
    """LLD 3.5.2 for CRM routes. Every refusal is 401 ``authentication_required``."""
    runtime = get_identity_runtime(request)
    claims = read_access_token(runtime.keys, _bearer_token(request))
    session = await runtime.functions.get_session(claims.session_id)
    if (
        session is None
        or session.revoked
        or session.expires_at <= runtime.clock.now()
        or session.principal_kind != "user"
        or session.principal_id != claims.principal_id
        or session.organization_id is None
    ):
        raise AuthenticationRequired(_NOT_AUTHENTICATED)

    organization_id, user_id = session.organization_id, claims.principal_id
    await uow.begin(organization_id, user_id)
    row = await TenantLoginSteps(uow.session).principal(organization_id, user_id)
    if row is None:
        raise AuthenticationRequired(_NOT_AUTHENTICATED)
    ctx = ContextFactory().for_user(
        Principal(
            user_id=user_id,
            organization_id=organization_id,
            role=Role(row.role),
            status=UserStatus(row.status),
            team_id=row.team_id,
            timezone=row.timezone,
            session_id=claims.session_id,
        ),
        row.team_member_ids,
        ViewerScope(row.viewer_scope),
        OrgSettingsSnapshot(
            currency=row.currency,
            default_country=row.default_country,
            ai_enabled=row.ai_enabled,
            status=OrganizationStatus(row.org_status),
        ),
        reference_id_of(request),
    )
    services = ServiceContainer(uow, request.app.state.settings)
    uow.bind(ctx, services)
    request.state.services = services
    return ctx


RequestContextDep = Annotated[RequestContext, Depends(get_request_context)]


def request_service(name: str) -> Callable[..., Any]:
    """A route dependency giving one service of the request's container."""

    def dependency(ctx: RequestContextDep, request: Request) -> Any:
        return getattr(request.state.services, name)

    dependency.__name__ = f"get_{name}"
    return dependency


def get_tenant_reads(ctx: RequestContextDep, uow: UnitOfWorkDep) -> LoginSteps:
    """The identity reads and the security event, in the request's ``crm_app`` transaction."""
    return TenantLoginSteps(uow.session)


async def get_ai_context(ctx: RequestContextDep, uow: UnitOfWorkDep) -> RequestContext:
    """``get_request_context``, then the request's transaction ends at once: AI routes open
    their own short units of work, so none is open during a Claude call (AIP8)."""
    await uow.commit()
    return ctx


def get_api_ai(request: Request) -> Any:
    """The authenticated API's ``AIOrchestrator`` (``app.state.api_ai``)."""
    ai = getattr(request.app.state, "api_ai", None)
    if ai is None:
        raise DatabaseNotConfiguredError("AI is not wired")
    return ai
