"""Event-handler wiring (LLD 1.9).

The only place where subscriptions are registered. Handlers live in the subscribing
module's ``handlers.py``; event classes in the publishing module's ``service/events.py``.
Rows are added here as the modules arrive (F6). The planned subscriptions of LLD 1.9
(event, publisher → subscribers):

- ``LeadCreated`` (leads) → ai: enqueue scoring for leads created through the form.
- ``LeadOwnerChanged``, ``CustomerOwnerChanged``, ``ContactOwnerChanged``,
  ``OpportunityOwnerChanged`` (leads, customers, sales) → work: update
  ``related_owner_id``; notifications: assignment.
- ``UserRecordsReassignmentRequested`` (organization) → leads, customers, sales, work (ORG-04),
  in this order: handlers run in the order of ``SUBSCRIPTIONS`` and lock records as they go.
- ``CustomerOwnerChanged`` with cascade (customers) → customers: contacts; sales: open
  opportunities (CUST-07).
- ``TaskAssigned``, ``TaskOverdue`` (work) → notifications.
- ``UserDeactivated``, ``UserRoleChanged`` (organization) → identity: revoke sessions on
  deactivation.
- ``ImportFinished``, ``LargeExportCreated`` (dataio) → notifications.
- ``AILimitThresholdReached`` (ai) → notifications.
- ``OrganizationClosureRequested`` (organization) → identity: end non-admin sessions;
  notifications.

``SUBSCRIPTIONS`` holds the rows whose publisher **and** handler exist (F6 Part 1). The others
wait for their module: ai and dataio jobs (F7), identity (F5), and the work rows other than
``related_owner_id`` (ORG-04 tasks, ``TaskAssigned``, ``TaskOverdue``). No handler is invented
here. The work rows follow the CRM rows of each event, so records are locked before their
tasks and activities (LLD 3.9.1).
"""

from dataclasses import dataclass
from typing import Any

from g1crm.modules.customers import handlers as customers
from g1crm.modules.customers.service import ContactOwnerChanged, CustomerOwnerChanged
from g1crm.modules.leads import handlers as leads
from g1crm.modules.leads.service import LeadOwnerChanged
from g1crm.modules.notifications import handlers as notifications
from g1crm.modules.organization.service import UserRecordsReassignmentRequested
from g1crm.modules.sales import handlers as sales
from g1crm.modules.sales.service import OpportunityOwnerChanged
from g1crm.modules.work import handlers as work
from g1crm.shared.events import DomainEvent, EventBus, EventHandler


@dataclass(frozen=True, slots=True)
class Subscription:
    event_type: type[DomainEvent]
    handler: EventHandler[Any]


SUBSCRIPTIONS: tuple[Subscription, ...] = (
    # CUST-07: the customer's contacts and open opportunities follow it, in lock order.
    Subscription(CustomerOwnerChanged, customers.move_contacts_with_customer),
    Subscription(CustomerOwnerChanged, sales.move_open_opportunities_with_customer),
    # ORG-04: each module moves its own records, one table at a time, in the lock order of
    # LLD 3.9.1: leads, customers, contacts, opportunities. Do not reorder.
    Subscription(UserRecordsReassignmentRequested, leads.reassign_user_records),
    Subscription(UserRecordsReassignmentRequested, customers.reassign_user_records),
    Subscription(UserRecordsReassignmentRequested, sales.reassign_user_records),
    # L1-2: tasks and activities store the related record's new owner (R-3 visibility),
    # under the acting user's own scope (Project Owner decision 2026-12-16, option A).
    Subscription(LeadOwnerChanged, work.lead_owner_changed),
    Subscription(CustomerOwnerChanged, work.customer_owner_changed),
    Subscription(ContactOwnerChanged, work.contact_owner_changed),
    Subscription(OpportunityOwnerChanged, work.opportunity_owner_changed),
    # NOTIF-02: "assigned to you by someone else".
    Subscription(LeadOwnerChanged, notifications.lead_assigned),
    Subscription(CustomerOwnerChanged, notifications.customer_assigned),
    Subscription(ContactOwnerChanged, notifications.contact_assigned),
    Subscription(OpportunityOwnerChanged, notifications.opportunity_assigned),
)


def build_event_bus(subscriptions: tuple[Subscription, ...] = SUBSCRIPTIONS) -> EventBus:
    bus = EventBus()
    for subscription in subscriptions:
        bus.subscribe(subscription.event_type, subscription.handler)
    return bus
