"""UnitOfWork: one database transaction with the tenant context and the event loop.

LLD 1.9, 2.5.2; refinements R-4 and R-5.

- ``begin(organization_id, user_id)`` opens the transaction and, before any other
  statement, sets ``app.org_id`` and ``app.user_id`` with ``set_config(..., true)``. That is
  transaction-local (like ``SET LOCAL``) and takes bound parameters. ``app.user_id`` is empty
  for System jobs (R-4). A session-level ``SET`` is never used, so a pooled connection never
  carries tenant state into the next transaction (T-DB-05).
- ``session`` raises before ``begin`` and after the transaction ends. No query can run
  outside the tenant context.
- ``publish`` collects domain events of this organization.
- ``commit`` (R-5): flush; dispatch the collected events in publication order; flush again;
  repeat while handlers publish new events, at most 5 rounds (a 6th raises); then COMMIT.
  Any error, a handler's included, rolls the whole transaction back.

Dispatch needs the request context and the service container. Both are built after
``begin`` (LLD 1.5: team members and settings are read under RLS first), so the composition
root attaches them with ``bind(ctx, container)``:

- once, while the transaction is open and before ``commit``; never replaced;
- the context must be a ``RequestContext`` of the transaction's organization and acting user;
- a refused ``bind`` is a wiring error: the unit of work is poisoned, and ``commit`` then rolls
  back and raises instead of committing.

While ``commit`` runs the event loop, handlers may query and publish, but cannot ``bind``,
``commit`` or ``rollback``; the attempt raises and the whole transaction rolls back. Each unit
of work is begun once and never reused, so handlers only ever receive this transaction's
context. Repositories and services never commit.
"""

from collections.abc import Callable
from enum import Enum, auto
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from g1crm.shared.context import RequestContext
from g1crm.shared.events import (
    DomainEvent,
    EventBus,
    EventOrganizationMismatch,
    ServiceContainerProtocol,
)
from g1crm.shared.jobs.api import JobQueue

MAX_EVENT_ROUNDS: Final = 5

# LLD 2.5.2, verbatim: transaction-local settings with bound values.
SET_TENANT_CONTEXT: Final = text(
    "SELECT set_config('app.org_id', :org_id, true), set_config('app.user_id', :user_id, true)"
)

type SessionFactory = Callable[[], AsyncSession]


class UnitOfWorkStateError(RuntimeError):
    """The unit of work was used in the wrong state (a programming error)."""


class EventRoundLimitExceeded(RuntimeError):
    """Handlers kept publishing events beyond the R-5 limit (an event cycle)."""


class _State(Enum):
    NEW = auto()
    ACTIVE = auto()
    COMMITTING = auto()  # the R-5 event loop is running
    COMMITTED = auto()
    ROLLED_BACK = auto()


class UnitOfWork:
    """One database transaction. Sets the tenant for row-level security before any query."""

    def __init__(
        self,
        engine: AsyncEngine,
        event_bus: EventBus,
        job_queue: JobQueue,
        *,
        session_factory: SessionFactory | None = None,
    ) -> None:
        self._event_bus = event_bus
        self._job_queue = job_queue
        self._session_factory: SessionFactory = session_factory or async_sessionmaker(
            engine, expire_on_commit=False, autoflush=False
        )
        self._state = _State.NEW
        self._session: AsyncSession | None = None
        self._organization_id: UUID | None = None
        self._user_id: UUID | None = None
        self._ctx: RequestContext | None = None
        self._container: ServiceContainerProtocol | None = None
        self._pending: list[DomainEvent] = []
        self._poisoned = False

    # ------------------------------------------------------------------ state

    def _require_open(self) -> None:
        """Open: begun and not ended. Includes the event loop inside ``commit``."""
        if self._state not in (_State.ACTIVE, _State.COMMITTING):
            raise UnitOfWorkStateError("The unit of work has no open transaction.")

    def _require_active(self) -> None:
        """Open and not committing: needed to bind, commit or roll back."""
        if self._state is _State.COMMITTING:
            raise UnitOfWorkStateError("The transaction is being committed.")
        self._require_open()

    @property
    def session(self) -> AsyncSession:
        self._require_open()
        if self._session is None:
            raise UnitOfWorkStateError("The unit of work has no open transaction.")
        return self._session

    @property
    def organization_id(self) -> UUID:
        self._require_open()
        if self._organization_id is None:
            raise UnitOfWorkStateError("The unit of work has no open transaction.")
        return self._organization_id

    @property
    def user_id(self) -> UUID | None:
        self._require_open()
        return self._user_id

    @property
    def jobs(self) -> JobQueue:
        return self._job_queue

    # ------------------------------------------------------------------ lifecycle

    async def begin(self, organization_id: UUID, user_id: UUID | None = None) -> None:
        """BEGIN, then set ``app.org_id`` and ``app.user_id`` transaction-locally."""
        if self._state is not _State.NEW:
            raise UnitOfWorkStateError("A unit of work is begun once.")
        if not isinstance(organization_id, UUID):
            raise UnitOfWorkStateError("A tenant transaction needs an organization.")
        if user_id is not None and not isinstance(user_id, UUID):
            raise UnitOfWorkStateError("The acting user must be a UUID or empty.")
        session = self._session_factory()
        self._session = session
        try:
            await session.begin()
            await session.execute(
                SET_TENANT_CONTEXT,
                {
                    "org_id": str(organization_id),
                    "user_id": "" if user_id is None else str(user_id),
                },
            )
        except BaseException:
            self._state = _State.ROLLED_BACK
            try:
                await session.rollback()
            finally:
                await session.close()
            raise
        self._organization_id = organization_id
        self._user_id = user_id
        self._state = _State.ACTIVE

    def bind(self, ctx: RequestContext, container: ServiceContainerProtocol) -> None:
        """Attach the context and container that event handlers receive. Once, never replaced.

        A refusal while the transaction is open poisons it: ``commit`` will roll back.
        """
        self._require_active()
        problem: str | None = None
        if self._ctx is not None or self._poisoned:
            problem = "A context is bound once."
        elif not isinstance(ctx, RequestContext):
            problem = "Only a RequestContext can be bound."
        elif container is None:
            problem = "A service container is required."
        elif ctx.organization_id != self._organization_id or ctx.actor.user_id != self._user_id:
            problem = "The context does not match the transaction."
        if problem is not None:
            self._poisoned = True
            raise UnitOfWorkStateError(problem)
        self._ctx = ctx
        self._container = container

    def publish(self, event: DomainEvent) -> None:
        """Collect an event; it is dispatched before commit. Handlers may publish too."""
        self._require_open()
        if not isinstance(event, DomainEvent):
            raise TypeError("Only DomainEvent instances can be published.")
        if event.organization_id != self._organization_id:
            raise EventOrganizationMismatch("An event of another organization was published.")
        self._pending.append(event)

    async def commit(self) -> None:
        """flush → dispatch → flush, at most 5 rounds → COMMIT (R-5). Errors roll back."""
        self._require_active()
        session = self.session
        self._state = _State.COMMITTING
        try:
            if self._poisoned:
                raise UnitOfWorkStateError("A refused bind left the transaction unusable.")
            await session.flush()
            rounds = 0
            while self._pending:
                rounds += 1
                if rounds > MAX_EVENT_ROUNDS:
                    raise EventRoundLimitExceeded("Event handlers exceeded 5 rounds.")
                if self._ctx is None or self._container is None:
                    raise UnitOfWorkStateError("Events need a bound context to be dispatched.")
                batch = tuple(self._pending)
                self._pending.clear()
                await self._event_bus.dispatch(self._ctx, self._container, batch)
                await session.flush()
            await session.commit()
        except BaseException:
            await self._abort()
            raise
        self._state = _State.COMMITTED
        await session.close()

    async def rollback(self) -> None:
        """Roll back an open transaction. Does nothing once the transaction has ended.

        Refused inside the event loop: a handler cannot end the transaction; its error makes
        ``commit`` roll back instead.
        """
        if self._state is _State.COMMITTING:
            raise UnitOfWorkStateError("A handler cannot end the transaction.")
        if self._state is _State.ACTIVE:
            await self._abort()
        elif self._state is _State.NEW:
            self._state = _State.ROLLED_BACK

    async def _abort(self) -> None:
        self._pending.clear()
        self._state = _State.ROLLED_BACK
        session = self._session
        if session is None:
            return
        try:
            await session.rollback()
        finally:
            await session.close()
