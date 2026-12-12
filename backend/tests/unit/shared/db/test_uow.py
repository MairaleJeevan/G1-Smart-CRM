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
    wrong = (
        user_context(),  # another organization
        user_context(organization_id=ctx.organization_id),  # another user
        system_context(organization_id=ctx.organization_id),  # user unset
    )
    for other in wrong:
        uow, log, _ = make_uow()
        await uow.begin(ctx.organization_id, ctx.user_id)
        with pytest.raises(UnitOfWorkStateError):
            uow.bind(other, CONTAINER)
        # A refused bind poisons the transaction: the right context can no longer be bound,
        # and commit rolls back instead of committing.
        with pytest.raises(UnitOfWorkStateError):
            uow.bind(ctx, CONTAINER)
        with pytest.raises(UnitOfWorkStateError):
            await uow.commit()
        assert "commit" not in log
        assert log[-2:] == ["rollback", "close"]


@pytest.mark.asyncio
async def test_a_system_context_binds_to_a_transaction_without_a_user() -> None:
    ctx = system_context()
    uow, log, _ = make_uow()
    await uow.begin(ctx.organization_id, None)

    uow.bind(ctx, CONTAINER)
    await uow.commit()

    assert log[-2:] == ["commit", "close"]


@pytest.mark.asyncio
async def test_bind_refuses_a_missing_container_or_a_non_context() -> None:
    ctx = user_context()
    for bad_ctx, bad_container in ((ctx, None), (object(), CONTAINER)):
        uow, log, _ = make_uow()
        await uow.begin(ctx.organization_id, ctx.user_id)
        with pytest.raises(UnitOfWorkStateError):
            uow.bind(cast(Any, bad_ctx), cast(Any, bad_container))
        with pytest.raises(UnitOfWorkStateError):
            await uow.commit()
        assert "commit" not in log


@pytest.mark.asyncio
async def test_a_bound_context_cannot_be_replaced() -> None:
    ctx = user_context()
    received: list[tuple[RequestContext, ServiceContainerProtocol]] = []
    bus = EventBus()

    async def handler(c: RequestContext, container: ServiceContainerProtocol, e: Happened) -> None:
        received.append((c, container))

    bus.subscribe(Happened, handler)
    uow, log, _ = await begun(ctx, bus)

    with pytest.raises(UnitOfWorkStateError):
        uow.bind(ctx, _Container())  # even the same context: bound once
    uow.publish(event(ctx.organization_id, 1))
    with pytest.raises(UnitOfWorkStateError):
        await uow.commit()

    assert received == []
    assert "commit" not in log


@pytest.mark.asyncio
async def test_handlers_receive_exactly_the_bound_context_and_container() -> None:
    ctx = user_context()
    received: list[tuple[RequestContext, ServiceContainerProtocol]] = []
    bus = EventBus()

    async def handler(c: RequestContext, container: ServiceContainerProtocol, e: Happened) -> None:
        received.append((c, container))
        if e.n < 3:
            uow.publish(event(c.organization_id, e.n + 1))

    bus.subscribe(Happened, handler)
    uow, _, _ = await begun(ctx, bus)
    uow.publish(event(ctx.organization_id, 1))
    await uow.commit()

    assert len(received) == 3
    assert all(c is ctx and container is CONTAINER for c, container in received)


@pytest.mark.asyncio
async def test_bind_before_begin_or_after_the_end_is_refused() -> None:
    uow, _, _ = make_uow()
    with pytest.raises(UnitOfWorkStateError):
        uow.bind(user_context(), CONTAINER)

    ctx = user_context()
    for end in ("commit", "rollback"):
        uow, _, _ = make_uow()
        await uow.begin(ctx.organization_id, ctx.user_id)
        await getattr(uow, end)()
        with pytest.raises(UnitOfWorkStateError):
            uow.bind(ctx, CONTAINER)


@pytest.mark.asyncio
async def test_a_unit_of_work_is_never_reused() -> None:
    ctx = user_context()
    for end in ("commit", "rollback"):
        uow, _, _ = await begun(ctx)
        await getattr(uow, end)()
        with pytest.raises(UnitOfWorkStateError):
            await uow.begin(ctx.organization_id, ctx.user_id)
        with pytest.raises(UnitOfWorkStateError):
            _ = uow.session


@pytest.mark.asyncio
async def test_handlers_cannot_bind_commit_or_roll_back() -> None:
    ctx = user_context()
    for action in ("bind", "commit", "rollback"):
        bus = EventBus()
        holder: list[UnitOfWork] = []

        async def handler(
            c: RequestContext,
            container: ServiceContainerProtocol,
            e: Happened,
            action: str = action,
            holder: list[UnitOfWork] = holder,
        ) -> None:
            if action == "bind":
                holder[0].bind(c, container)
            elif action == "commit":
                await holder[0].commit()
            else:
                await holder[0].rollback()

        bus.subscribe(Happened, handler)
        uow, log, _ = await begun(ctx, bus)
        holder.append(uow)
        uow.publish(event(ctx.organization_id, 1))
        with pytest.raises(UnitOfWorkStateError):
            await uow.commit()
        assert "commit" not in log, action
        assert log.count("rollback") == 1, action
        assert log[-2:] == ["rollback", "close"], action


@pytest.mark.asyncio
async def test_handlers_can_query_and_publish_during_commit() -> None:
    ctx = user_context()
    bus = EventBus()
    seen: list[UUID] = []

    async def handler(c: RequestContext, container: ServiceContainerProtocol, e: Happened) -> None:
        await uow.session.execute(SET_TENANT_CONTEXT, {})  # any statement: session is usable
        seen.append(uow.organization_id)

    bus.subscribe(Happened, handler)
    uow, log, _ = await begun(ctx, bus)
    uow.publish(event(ctx.organization_id, 1))
    await uow.commit()

    assert seen == [ctx.organization_id]
    assert log[-2:] == ["commit", "close"]


@pytest.mark.asyncio
async def test_every_failure_path_rolls_back_and_closes_once() -> None:
    ctx = user_context()

    async def failing(c: RequestContext, container: ServiceContainerProtocol, e: Happened) -> None:
        raise ValueError("handler failed")

    async def cycling(c: RequestContext, container: ServiceContainerProtocol, e: Happened) -> None:
        uow.publish(event(c.organization_id, e.n + 1))

    for case in ("flush", "commit", "handler", "rounds", "unbound", "poisoned"):
        bus = EventBus()
        if case == "handler":
            bus.subscribe(Happened, failing)
        if case == "rounds":
            bus.subscribe(Happened, cycling)
        uow, log, _ = make_uow(bus, fail_on=case if case in ("flush", "commit") else None)
        await uow.begin(ctx.organization_id, ctx.user_id)
        if case == "poisoned":
            with pytest.raises(UnitOfWorkStateError):
                uow.bind(user_context(), CONTAINER)
        elif case != "unbound":
            uow.bind(ctx, CONTAINER)
        uow.publish(event(ctx.organization_id, 1))

        with pytest.raises((RuntimeError, ValueError)):
            await uow.commit()

        assert log.count("commit") == (1 if case == "commit" else 0), case
        assert log.count("rollback") == 1, case
        assert log.count("close") == 1, case
        assert log[-2:] == ["rollback", "close"], case
        await uow.rollback()  # idempotent after the failure
        assert log.count("rollback") == 1, case


@pytest.mark.asyncio
async def test_a_failing_rollback_still_closes_the_session() -> None:
    ctx = user_context()
    uow, log, _ = await begun(ctx, fail_on="rollback")

    with pytest.raises(RuntimeError):
        await uow.rollback()

    assert log[-2:] == ["rollback", "close"]
    with pytest.raises(UnitOfWorkStateError):
        _ = uow.session


def test_unit_of_work_has_the_lld_interface() -> None:
    for name in ("begin", "publish", "commit", "rollback", "session"):
        assert hasattr(UnitOfWork, name)
