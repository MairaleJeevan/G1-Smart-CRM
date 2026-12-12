"""Domain events and EventBus ordering (LLD 1.9; R-5 ordering part)."""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from g1crm.shared.context import RequestContext
from g1crm.shared.events import (
    DomainEvent,
    EventBus,
    EventOrganizationMismatch,
    ServiceContainerProtocol,
)
from tests.factories import user_context


@dataclass(frozen=True, slots=True, kw_only=True)
class Alpha(DomainEvent):
    n: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Beta(DomainEvent):
    n: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AlphaChild(Alpha):
    pass


class _Container:
    pass


CONTAINER: ServiceContainerProtocol = _Container()


def _event[E: DomainEvent](cls: type[E], org: UUID, n: int) -> E:
    return cls(organization_id=org, occurred_at=datetime.now(UTC), actor_user_id=None, n=n)  # type: ignore[call-arg]


def _recorder(log: list[str], label: str):  # type: ignore[no-untyped-def]
    async def handler(
        ctx: RequestContext, container: ServiceContainerProtocol, event: DomainEvent
    ) -> None:
        assert container is CONTAINER
        log.append(f"{label}:{type(event).__name__}:{event.n}")  # type: ignore[attr-defined]

    return handler


def test_events_are_dispatched_in_publication_order_and_handlers_in_subscription_order() -> None:
    ctx = user_context()
    bus = EventBus()
    log: list[str] = []
    bus.subscribe(Alpha, _recorder(log, "a1"))
    bus.subscribe(Beta, _recorder(log, "b1"))
    bus.subscribe(Alpha, _recorder(log, "a2"))
    org = ctx.organization_id

    events = [_event(Beta, org, 1), _event(Alpha, org, 2), _event(Beta, org, 3)]
    asyncio.run(bus.dispatch(ctx, CONTAINER, events))

    assert log == ["b1:Beta:1", "a1:Alpha:2", "a2:Alpha:2", "b1:Beta:3"]


def test_handlers_receive_only_their_exact_event_class() -> None:
    ctx = user_context()
    bus = EventBus()
    log: list[str] = []
    bus.subscribe(Alpha, _recorder(log, "a"))

    asyncio.run(bus.dispatch(ctx, CONTAINER, [_event(AlphaChild, ctx.organization_id, 1)]))

    assert log == []


def test_an_event_of_another_organization_is_refused_before_any_handler() -> None:
    ctx = user_context()
    bus = EventBus()
    log: list[str] = []
    bus.subscribe(Alpha, _recorder(log, "a"))
    events = [_event(Alpha, ctx.organization_id, 1), _event(Alpha, uuid4(), 2)]

    with pytest.raises(EventOrganizationMismatch):
        asyncio.run(bus.dispatch(ctx, CONTAINER, events))
    assert log == []


def test_a_handler_error_propagates_so_the_change_rolls_back() -> None:
    ctx = user_context()
    bus = EventBus()

    async def failing(
        ctx: RequestContext, container: ServiceContainerProtocol, event: Alpha
    ) -> None:
        raise RuntimeError("handler failed")

    bus.subscribe(Alpha, failing)

    with pytest.raises(RuntimeError):
        asyncio.run(bus.dispatch(ctx, CONTAINER, [_event(Alpha, ctx.organization_id, 1)]))


def test_duplicate_subscription_is_refused() -> None:
    bus = EventBus()
    handler = _recorder([], "a")
    bus.subscribe(Alpha, handler)

    with pytest.raises(ValueError):
        bus.subscribe(Alpha, handler)


def test_only_concrete_domain_events_can_be_subscribed() -> None:
    bus = EventBus()

    with pytest.raises(TypeError):
        bus.subscribe(DomainEvent, _recorder([], "x"))
    with pytest.raises(TypeError):
        bus.subscribe(int, _recorder([], "x"))  # type: ignore[type-var]


def test_occurred_at_must_be_timezone_aware() -> None:
    with pytest.raises(ValueError):
        Alpha(organization_id=uuid4(), occurred_at=datetime(2026, 1, 1), actor_user_id=None, n=1)


def test_events_are_immutable() -> None:
    from dataclasses import FrozenInstanceError

    event = _event(Alpha, uuid4(), 1)
    with pytest.raises(FrozenInstanceError):
        event.n = 2  # type: ignore[misc]
