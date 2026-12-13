"""Domain events and the event bus interface (LLD 1.9; R-5).

``EventBus`` holds subscriptions and dispatches a batch of events in publication order. The
transactional loop around it (flush, dispatch, repeat at most 5 rounds, commit; R-5) belongs
to the unit of work (F2). Handlers run in the same transaction and with the same context as
the change; a handler error propagates, so the caller rolls the whole change back.

``ServiceContainerProtocol`` is the type of the container handed to handlers. The concrete
``ServiceContainer`` lives in the composition root (``g1crm.api.container``), which
``g1crm.shared`` may not import (contract C4).
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.shared.context import RequestContext


class ServiceContainerProtocol(Protocol):
    """The service container handed to event handlers (implemented in the composition root)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class DomainEvent:
    organization_id: UUID
    occurred_at: datetime
    actor_user_id: UUID | None

    def __post_init__(self) -> None:
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("DomainEvent.occurred_at must be timezone-aware.")


type EventHandler[E: DomainEvent] = Callable[
    [RequestContext, ServiceContainerProtocol, E], Awaitable[None]
]


class EventPublisher(Protocol):
    """How a service publishes a domain event (LLD 1.9).

    The composition root provides it. Handlers run in the same transaction as the change
    (with the database, the unit of work; in demo mode, the request's in-memory snapshot),
    so a handler error rolls the whole change back.
    """

    async def publish(self, ctx: RequestContext, event: DomainEvent) -> None: ...


class EventOrganizationMismatch(RuntimeError):
    """An event of another organization reached a dispatch. A programming error."""


class EventBus:
    """Subscription registry and ordered dispatch.

    - Events are dispatched in publication order.
    - Each event goes to the handlers subscribed to its exact class, in subscription order.
    - An event whose organization is not the context's organization is refused before any
      handler of the batch runs.
    """

    def __init__(self) -> None:
        self._handlers: dict[type[DomainEvent], list[EventHandler[DomainEvent]]] = {}

    def subscribe[E: DomainEvent](self, event_type: type[E], handler: EventHandler[E]) -> None:
        if not (isinstance(event_type, type) and issubclass(event_type, DomainEvent)):
            raise TypeError("Only DomainEvent subclasses can be subscribed to.")
        if event_type is DomainEvent:
            raise TypeError("Subscribe to a concrete event class, not DomainEvent itself.")
        handlers = self._handlers.setdefault(event_type, [])
        # Stored under its exact event class and only ever called with that class.
        stored: EventHandler[DomainEvent] = handler  # type: ignore[assignment]
        if stored in handlers:
            raise ValueError("This handler is already subscribed to this event.")
        handlers.append(stored)

    def handlers_for(self, event_type: type[DomainEvent]) -> tuple[EventHandler[DomainEvent], ...]:
        return tuple(self._handlers.get(event_type, ()))

    async def dispatch(
        self,
        ctx: RequestContext,
        container: ServiceContainerProtocol,
        events: Sequence[DomainEvent],
    ) -> None:
        batch = tuple(events)
        for event in batch:
            if not isinstance(event, DomainEvent):
                raise TypeError("Only DomainEvent instances can be dispatched.")
            if event.organization_id != ctx.organization_id:
                raise EventOrganizationMismatch("An event of another organization was dispatched.")
        for event in batch:
            for handler in self.handlers_for(type(event)):
                await handler(ctx, container, event)
