"""Event-handler wiring (LLD 1.9).

The only place where subscriptions are registered. Handlers live in the subscribing
module's ``handlers.py``; event classes in the publishing module's ``service/events.py``.
Rows are added here as the modules arrive (F6). The planned subscriptions of LLD 1.9
(event, publisher → subscribers):

- ``LeadCreated`` (leads) → ai: enqueue scoring for leads created through the form.
- ``LeadOwnerChanged``, ``CustomerOwnerChanged``, ``ContactOwnerChanged``,
  ``OpportunityOwnerChanged`` (leads, customers, sales) → work: update
  ``related_owner_id``; notifications: assignment.
- ``CustomerOwnerChanged`` with cascade (customers) → customers: contacts; sales: open
  opportunities (CUST-07).
- ``TaskAssigned``, ``TaskOverdue`` (work) → notifications.
- ``UserDeactivated``, ``UserRoleChanged`` (organization) → identity: revoke sessions on
  deactivation.
- ``ImportFinished``, ``LargeExportCreated`` (dataio) → notifications.
- ``AILimitThresholdReached`` (ai) → notifications.
- ``OrganizationClosureRequested`` (organization) → identity: end non-admin sessions;
  notifications.

None of these events or handlers exists yet, so ``SUBSCRIPTIONS`` is empty. No handler is
invented here.
"""

from dataclasses import dataclass
from typing import Any

from g1crm.shared.events import DomainEvent, EventBus, EventHandler


@dataclass(frozen=True, slots=True)
class Subscription:
    event_type: type[DomainEvent]
    handler: EventHandler[Any]


SUBSCRIPTIONS: tuple[Subscription, ...] = ()


def build_event_bus(subscriptions: tuple[Subscription, ...] = SUBSCRIPTIONS) -> EventBus:
    bus = EventBus()
    for subscription in subscriptions:
        bus.subscribe(subscription.event_type, subscription.handler)
    return bus
