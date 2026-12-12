"""UnitOfWork lifecycle and the R-5 event loop (LLD 1.9, 2.5.2; R-4, R-5; roadmap 4.2.7).

The session is a recording fake: these tests prove call ORDER and state handling only.
Transaction-local settings, RLS and rollback in PostgreSQL are F2b integration tests.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from g1crm.shared.context import RequestContext, Role
from g1crm.shared.db.uow import (
    MAX_EVENT_ROUNDS,
    SET_TENANT_CONTEXT,
    EventRoundLimitExceeded,
    UnitOfWork,
    UnitOfWorkStateError,
)
from g1crm.shared.events import (
    DomainEvent,
    EventBus,
    EventOrganizationMismatch,
    ServiceContainerProtocol,
)
from g1crm.shared.jobs.api import SqlJobQueue
from tests.factories import system_context, user_context

# Engine object only: creating it does not connect, and the fake session replaces its use.
ENGINE = create_async_engine("postgresql+asyncpg://nobody@db.invalid/none")


class FakeSession:
    def __init__(self, log: list[str], *, fail_on: str | None = None) -> None:
        self.log = log
        self.fail_on = fail_on
        self.executed: list[tuple[Any, Any]] = []

    def _record(self, name: str) -> None:
        self.log.append(name)
        if name == self.fail_on:
            raise RuntimeError(f"{name} failed")

    async def begin(self) -> None:
        self._record("begin")

    async def execute(self, statement: Any, params: Any = None) -> None:
        self.executed.append((statement, params))
        self._record("execute")

    async def flush(self) -> None:
        self._record("flush")

    async def commit(self) -> None:
        self._record("commit")

    async def rollback(self) -> None:
        self._record("rollback")

    async def close(self) -> None:
        self.log.append("close")


@dataclass(frozen=True, slots=True, kw_only=True)
class Happened(DomainEvent):
    n: int


class _Container:
    pass


CONTAINER: ServiceContainerProtocol = _Container()


def make_uow(
    bus: EventBus | None = None, *, fail_on: str | None = None
) -> tuple[UnitOfWork, list[str], FakeSession]:
    log: list[str] = []
    session = FakeSession(log, fail_on=fail_on)
    holder: list[UnitOfWork] = []
    uow = UnitOfWork(
        ENGINE,
        bus or EventBus(),
        SqlJobQueue(lambda: holder[0]),
        session_factory=lambda: cast(AsyncSession, session),
    )
    holder.append(uow)
    return uow, log, session


def event(org: UUID, n: int) -> Happened:
    return Happened(organization_id=org, occurred_at=datetime.now(UTC), actor_user_id=None, n=n)


async def begun(
    ctx: RequestContext, bus: EventBus | None = None, *, fail_on: str | None = None
) -> tuple[UnitOfWork, list[str], FakeSession]:
    uow, log, session = make_uow(bus, fail_on=fail_on)
    await uow.begin(ctx.organization_id, ctx.actor.user_id)
    uow.bind(ctx, CONTAINER)
    return uow, log, session


# ---------------------------------------------------------------- begin and the tenant context


@pytest.mark.asyncio
async def test_begin_sets_both_settings_transaction_locally_with_bound_values() -> None:
    ctx = user_context(Role.SALES_EXECUTIVE)
    uow, log, session = make_uow()

    await uow.begin(ctx.organization_id, ctx.user_id)

    assert log == ["begin", "execute"]
    statement, params = session.executed[0]
    assert statement is SET_TENANT_CONTEXT
    assert str(statement) == (
        "SELECT set_config('app.org_id', :org_id, true), set_config('app.user_id', :user_id, true)"
    )
    assert params == {"org_id": str(ctx.organization_id), "user_id": str(ctx.user_id)}


@pytest.mark.asyncio
async def test_system_job_sets_an_empty_user_r4() -> None:
    ctx = system_context()
    uow, _, session = make_uow()

    await uow.begin(ctx.organization_id, None)

    assert session.executed[0][1] == {"org_id": str(ctx.organization_id), "user_id": ""}


@pytest.mark.asyncio
async def test_session_is_refused_before_begin_and_after_the_end() -> None:
    uow, _, _ = make_uow()
    with pytest.raises(UnitOfWorkStateError):
        _ = uow.session
    with pytest.raises(UnitOfWorkStateError):
        _ = uow.organization_id

    await uow.begin(uuid4())
    _ = uow.session
    await uow.commit()

    with pytest.raises(UnitOfWorkStateError):
        _ = uow.session


@pytest.mark.asyncio
async def test_begin_needs_an_organization_and_runs_once() -> None:
    uow, _, _ = make_uow()
    with pytest.raises(UnitOfWorkStateError):
        await uow.begin(None)  # type: ignore[arg-type]
    with pytest.raises(UnitOfWorkStateError):
        await uow.begin("not-a-uuid")  # type: ignore[arg-type]

    other, _, _ = make_uow()
    await other.begin(uuid4())
    with pytest.raises(UnitOfWorkStateError):
        await other.begin(uuid4())


@pytest.mark.asyncio
async def test_a_failing_context_statement_rolls_back_and_closes() -> None:
    uow, log, _ = make_uow(fail_on="execute")

    with pytest.raises(RuntimeError):
        await uow.begin(uuid4())

    assert log == ["begin", "execute", "rollback", "close"]
    with pytest.raises(UnitOfWorkStateError):
        _ = uow.session


# ---------------------------------------------------------------- R-5 ordering


@pytest.mark.asyncio
async def test_commit_order_flush_dispatch_flush_then_commit() -> None:
    ctx = user_context()
    bus = EventBus()
    holder: list[UnitOfWork] = []

    async def on_happened(
        ctx: RequestContext, container: ServiceContainerProtocol, e: Happened
    ) -> None:
        log.append(f"handle:{e.n}")
        if e.n == 1:
            holder[0].publish(event(ctx.organization_id, 2))
            holder[0].publish(event(ctx.organization_id, 3))

    bus.subscribe(Happened, on_happened)
    uow, log, _ = await begun(ctx, bus)
    holder.append(uow)
    uow.publish(event(ctx.organization_id, 1))

    await uow.commit()

    assert log == [
        "begin",
        "execute",
        "flush",
        "handle:1",
        "flush",
        "handle:2",
        "handle:3",
        "flush",
        "commit",
        "close",
    ]


@pytest.mark.asyncio
async def test_five_rounds_are_allowed_and_a_sixth_raises_and_rolls_back() -> None:
    ctx = user_context()
    bus = EventBus()
    holder: list[UnitOfWork] = []
    rounds: list[int] = []

    async def keep_publishing(
        ctx: RequestContext, container: ServiceContainerProtocol, e: Happened
    ) -> None:
        rounds.append(e.n)
        if e.n < limit:
            holder[0].publish(event(ctx.organization_id, e.n + 1))

    bus.subscribe(Happened, keep_publishing)

    limit = MAX_EVENT_ROUNDS  # exactly 5 rounds: commits
    uow, log, _ = await begun(ctx, bus)
    holder.append(uow)
    uow.publish(event(ctx.organization_id, 1))
    await uow.commit()
    assert rounds == [1, 2, 3, 4, 5]
    assert log[-2:] == ["commit", "close"]

    limit = MAX_EVENT_ROUNDS + 1  # a 6th round: refused
    rounds.clear()
    holder.clear()
    uow, log, _ = await begun(ctx, bus)
    holder.append(uow)
    uow.publish(event(ctx.organization_id, 1))
    with pytest.raises(EventRoundLimitExceeded):
        await uow.commit()
    assert rounds == [1, 2, 3, 4, 5]
    assert "commit" not in log
    assert log[-2:] == ["rollback", "close"]


@pytest.mark.asyncio
async def test_a_handler_error_rolls_back_the_whole_change() -> None:
    ctx = user_context()
    bus = EventBus()

    async def failing(
        ctx: RequestContext, container: ServiceContainerProtocol, e: Happened
    ) -> None:
        raise ValueError("handler failed")

    bus.subscribe(Happened, failing)
    uow, log, _ = await begun(ctx, bus)
    uow.publish(event(ctx.organization_id, 1))

    with pytest.raises(ValueError):
        await uow.commit()

    assert "commit" not in log
    assert log[-2:] == ["rollback", "close"]


@pytest.mark.asyncio
async def test_a_failing_flush_or_commit_rolls_back() -> None:
    for step in ("flush", "commit"):
        ctx = user_context()
        uow, log, _ = await begun(ctx, fail_on=step)
        with pytest.raises(RuntimeError):
            await uow.commit()
        assert log[-2:] == ["rollback", "close"]


@pytest.mark.asyncio
async def test_publish_after_commit_or_rollback_is_refused() -> None:
    ctx = user_context()
    uow, _, _ = await begun(ctx)
    await uow.commit()
    with pytest.raises(UnitOfWorkStateError):
        uow.publish(event(ctx.organization_id, 1))
    with pytest.raises(UnitOfWorkStateError):
        await uow.commit()

    other, log, _ = await begun(ctx)
    await other.rollback()
    with pytest.raises(UnitOfWorkStateError):
        other.publish(event(ctx.organization_id, 1))
    await other.rollback()  # idempotent once ended
    assert log.count("rollback") == 1


@pytest.mark.asyncio
async def test_publish_before_begin_is_refused() -> None:
    uow, _, _ = make_uow()

    with pytest.raises(UnitOfWorkStateError):
        uow.publish(event(uuid4(), 1))


@pytest.mark.asyncio
async def test_an_event_of_another_organization_is_refused() -> None:
    uow, _, _ = await begun(user_context())

    with pytest.raises(EventOrganizationMismatch):
        uow.publish(event(uuid4(), 1))


@pytest.mark.asyncio
async def test_events_without_a_bound_context_roll_back() -> None:
    uow, log, _ = make_uow()
    org = uuid4()
    await uow.begin(org)
    uow.publish(event(org, 1))

    with pytest.raises(UnitOfWorkStateError):
        await uow.commit()
    assert log[-2:] == ["rollback", "close"]


@pytest.mark.asyncio
async def test_commit_without_events_needs_no_context() -> None:
    uow, log, _ = make_uow()
    await uow.begin(uuid4())

    await uow.commit()

    assert log == ["begin", "execute", "flush", "commit", "close"]


# ---------------------------------------------------------------- bind


@pytest.mark.asyncio
async def test_bind_refuses_a_context_of_another_organization_or_user() -> None:
    ctx = user_context()
    uow, _, _ = make_uow()
    await uow.begin(ctx.organization_id, ctx.user_id)

    with pytest.raises(UnitOfWorkStateError):
        uow.bind(user_context(), CONTAINER)  # another organization
    with pytest.raises(UnitOfWorkStateError):
        uow.bind(user_context(organization_id=ctx.organization_id), CONTAINER)  # another user
    with pytest.raises(UnitOfWorkStateError):
        uow.bind(system_context(organization_id=ctx.organization_id), CONTAINER)  # user unset

    uow.bind(ctx, CONTAINER)
    with pytest.raises(UnitOfWorkStateError):
        uow.bind(ctx, CONTAINER)


@pytest.mark.asyncio
async def test_bind_before_begin_is_refused() -> None:
    uow, _, _ = make_uow()

    with pytest.raises(UnitOfWorkStateError):
        uow.bind(user_context(), CONTAINER)


def test_unit_of_work_has_the_lld_interface() -> None:
    for name in ("begin", "publish", "commit", "rollback", "session"):
        assert hasattr(UnitOfWork, name)
