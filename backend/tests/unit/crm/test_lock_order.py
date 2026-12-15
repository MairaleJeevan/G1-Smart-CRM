"""The lock order of LLD 3.9.1, offline: users, leads, customers, contacts, opportunities.

Every service write runs over the demo wiring with stores that record which rows they lock
and how. Real locks, waits and deadlocks are in
``tests/integration/shared/db/test_link_locks_postgres.py``.
"""

import dataclasses
from collections.abc import Awaitable, Callable
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import KARAN, ORG, PRIYA, demo_id, stage_id
from g1crm.modules.customers.service import (
    ContactAssign,
    ContactCreate,
    ContactUpdate,
    CustomerAssign,
)
from g1crm.modules.leads.service import (
    BulkLeadAction,
    BulkLeadChange,
    ContactAction,
    ConversionContact,
    ConversionCustomer,
    ConversionOpportunity,
    ConversionRequest,
    CustomerAction,
    LeadCreate,
    LeadSource,
    LeadStatus,
    LeadUpdate,
)
from g1crm.modules.organization.service import ReassignableType, ReassignRecords
from g1crm.modules.sales.service import OpportunityAssign, OpportunityCreate, OpportunityUpdate
from g1crm.shared.readonly import is_read_only
from tests.unit.crm.support import ADMIN_CTX, services

pytestmark = pytest.mark.asyncio

ORDER = ("users", "leads", "customers", "contacts", "opportunities")
CUSTOMER, CONTACT = demo_id("customer", "sunrise"), demo_id("contact", "meera")
DEAL, LEAD = demo_id("deal", "sunrise-uniforms"), demo_id("lead", 2)
OTHER = uuid4()  # a second customer, with the contact OTHER_PERSON
OTHER_PERSON = uuid4()

type Lock = tuple[str, UUID | None, str]


class Recorder:
    """Records the locks that the in-memory stores are asked for, in order."""

    def __init__(self, s: DemoServices, patch: pytest.MonkeyPatch) -> None:
        self.locks: list[Lock] = []
        for table in ORDER[1:]:
            store = getattr(s.tables, table)
            patch.setattr(store, "get", self._get(table, store.get))
            patch.setattr(store, "lock_many", self._many(table, store.lock_many))
        moves = (("contacts", "reassign_owner"), ("opportunities", "reassign_open_for_customer"))
        for table, name in moves:
            store = getattr(s.tables, table)
            patch.setattr(store, name, self._always(table, getattr(store, name), "update"))
        contacts = s.tables.contacts
        patch.setattr(
            contacts,
            "belongs_to_customer",
            self._always("contacts", contacts.belongs_to_customer, "share", use_id=True),
        )
        patch.setattr(
            s.directory,
            "assert_can_assign_to",
            self._always("users", s.directory.assert_can_assign_to, "share"),
        )

    def _get(self, table: str, real: Callable[..., Awaitable[Any]]) -> Any:
        async def get(scope: Any, record_id: UUID, **kwargs: bool) -> Any:
            if kwargs.get("for_update"):
                self.locks.append((table, record_id, "update"))
            elif kwargs.get("for_share"):
                self.locks.append((table, record_id, "share"))
            return await real(scope, record_id, **kwargs)

        return get

    def _many(self, table: str, real: Callable[..., Awaitable[Any]]) -> Any:
        async def lock_many(scope: Any, ids: Any) -> Any:
            self.locks += [(table, i, "update") for i in sorted(set(ids))]
            return await real(scope, ids)

        return lock_many

    def _always(
        self, table: str, real: Callable[..., Awaitable[Any]], mode: str, *, use_id: bool = False
    ) -> Any:
        async def call(first: Any, *args: Any, **kwargs: Any) -> Any:
            self.locks.append((table, args[0] if use_id else None, mode))
            return await real(first, *args, **kwargs)

        return call

    def check(self) -> None:
        """A row is locked after the rows of earlier tables, or is held already. A row held
        ``FOR SHARE`` is never upgraded: two transactions doing that would deadlock."""
        held: dict[tuple[str, UUID], str] = {}
        last = 0
        for table, record_id, mode in self.locks:
            before = held.get((table, record_id)) if record_id is not None else None
            assert (before, mode) != ("share", "update"), self.locks
            if before is None:
                rank = ORDER.index(table)
                assert rank >= last, self.locks
                last = rank
            if record_id is not None:
                held[table, record_id] = before or mode


def prepared() -> DemoServices:
    s = services()
    customer = s.tables.customers.table.get(ORG, CUSTOMER)
    contact = s.tables.contacts.table.get(ORG, CONTACT)
    assert customer is not None and contact is not None
    s.tables.customers.table.insert(dataclasses.replace(customer, id=OTHER))
    s.tables.contacts.table.insert(
        dataclasses.replace(contact, id=OTHER_PERSON, customer_id=OTHER, email="o@example.com")
    )
    return s


def stamp(s: DemoServices, table: str, record_id: UUID) -> Any:
    return getattr(s.tables, table).table.get(ORG, record_id).updated_at


def deal(**links: Any) -> OpportunityCreate:
    return OpportunityCreate(
        name="Probe",
        value=Decimal("1.00"),
        stage_id=stage_id("Proposal"),
        expected_close_date=date(2026, 12, 31),
        **links,
    )


PERSON: dict[str, Any] = {"first_name": "A", "last_name": "B", "email": "probe@example.com"}


async def create_deal(s: DemoServices) -> None:
    new = deal(customer_id=OTHER, primary_contact_id=OTHER_PERSON, associated_lead_id=LEAD)
    await s.opportunities.create(ADMIN_CTX, new.model_copy(update={"owner_id": KARAN}))


async def update_deal(s: DemoServices) -> None:
    at = stamp(s, "opportunities", DEAL)
    links = OpportunityUpdate(
        customer_id=OTHER,
        primary_contact_id=OTHER_PERSON,
        associated_lead_id=LEAD,
        expected_updated_at=at,
    )
    await s.opportunities.update(ADMIN_CTX, DEAL, links, at)


async def create_contact(s: DemoServices) -> None:
    new = ContactCreate(**PERSON, customer_id=CUSTOMER, owner_id=KARAN)
    await s.contacts.create(ADMIN_CTX, new)


async def update_contact(s: DemoServices) -> None:
    contact, _ = await s.contacts.create(ADMIN_CTX, ContactCreate(**PERSON))
    link = ContactUpdate(customer_id=CUSTOMER, expected_updated_at=contact.updated_at)
    await s.contacts.update(ADMIN_CTX, contact.id, link, contact.updated_at)


async def create_lead(s: DemoServices) -> None:
    new = LeadCreate(**PERSON, source=LeadSource.WEBSITE, customer_id=CUSTOMER, owner_id=KARAN)
    await s.leads.create(ADMIN_CTX, new)


async def update_lead(s: DemoServices) -> None:
    at = stamp(s, "leads", LEAD)
    await s.leads.update(ADMIN_CTX, LEAD, LeadUpdate(customer_id=OTHER, expected_updated_at=at), at)


async def convert_lead(s: DemoServices) -> None:
    lead = s.tables.leads.table.get(ORG, LEAD)
    assert lead is not None
    s.tables.leads.table.replace(dataclasses.replace(lead, status=LeadStatus.QUALIFIED))
    request = ConversionRequest(
        customer=ConversionCustomer(action=CustomerAction.LINK, customer_id=OTHER),
        contact=ConversionContact(action=ContactAction.LINK, contact_id=OTHER_PERSON),
        opportunity=ConversionOpportunity(
            create=True,
            name="Probe",
            value=Decimal("1.00"),
            stage_id=stage_id("Proposal"),
            expected_close_date=date(2026, 12, 31),
        ),
        expected_updated_at=lead.updated_at,
    )
    await s.leads.convert(ADMIN_CTX, LEAD, request)


async def assign_customer(s: DemoServices) -> None:
    data = CustomerAssign(
        owner_id=KARAN,
        reassign_linked=True,
        expected_updated_at=stamp(s, "customers", CUSTOMER),
    )
    await s.customers.assign(ADMIN_CTX, CUSTOMER, data)


async def assign_contact(s: DemoServices) -> None:
    at = stamp(s, "contacts", CONTACT)
    data = ContactAssign(owner_id=KARAN, expected_updated_at=at)
    await s.contacts.assign(ADMIN_CTX, CONTACT, data)


async def assign_deal(s: DemoServices) -> None:
    at = stamp(s, "opportunities", DEAL)
    data = OpportunityAssign(owner_id=KARAN, expected_updated_at=at)
    await s.opportunities.assign(ADMIN_CTX, DEAL, data)


async def assign_leads(s: DemoServices) -> None:
    change = BulkLeadChange(action=BulkLeadAction.ASSIGN, owner_id=KARAN)
    result = await s.leads.bulk_update(ADMIN_CTX, [LEAD, demo_id("lead", 1)], change)
    assert len(result.results) == 2


async def reassign_everything(s: DemoServices) -> None:
    data = ReassignRecords(to_user_id=KARAN, record_types=frozenset(ReassignableType))
    await s.directory.request_reassignment(ADMIN_CTX, PRIYA, data)


async def archive_customer(s: DemoServices) -> None:
    await s.customers.archive(ADMIN_CTX, OTHER)  # it has no open opportunity


async def archive_contact(s: DemoServices) -> None:
    await s.contacts.archive(ADMIN_CTX, CONTACT)


WRITES: dict[str, tuple[Callable[[DemoServices], Awaitable[None]], tuple[str, ...]]] = {
    "opportunities.create": (create_deal, ORDER[:-1]),
    "opportunities.update": (update_deal, ORDER[1:]),
    "opportunities.assign": (assign_deal, ("users", "opportunities")),
    "contacts.create": (create_contact, ("users", "customers")),
    "contacts.update": (update_contact, ("customers", "contacts")),
    "contacts.assign": (assign_contact, ("users", "contacts")),
    "contacts.archive": (archive_contact, ("contacts",)),
    "leads.create": (create_lead, ("users", "customers")),
    "leads.update": (update_lead, ("leads", "customers")),
    "leads.bulk_update": (assign_leads, ("users", "leads")),
    "leads.convert": (convert_lead, ("leads", "customers", "contacts")),
    "customers.assign": (assign_customer, ("users", "customers", "contacts", "opportunities")),
    "customers.archive": (archive_customer, ("customers",)),
    "users.reassign": (reassign_everything, ORDER),
}


@pytest.mark.parametrize("write", sorted(WRITES))
async def test_lld_3_9_1_every_write_locks_in_one_order(
    write: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    run, expected = WRITES[write]
    s = prepared()
    recorder = Recorder(s, monkeypatch)

    await run(s)

    recorder.check()
    assert list(dict.fromkeys(t for t, _, _ in recorder.locks)) == list(expected)


async def test_linked_records_are_shared_and_changed_records_are_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = prepared()
    recorder = Recorder(s, monkeypatch)

    await update_deal(s)

    assert list(dict.fromkeys(recorder.locks)) == [
        ("leads", LEAD, "share"),
        ("customers", OTHER, "share"),
        ("contacts", OTHER_PERSON, "share"),
        ("opportunities", DEAL, "update"),
    ]


async def test_a_change_without_links_locks_one_record(monkeypatch: pytest.MonkeyPatch) -> None:
    s = prepared()
    recorder = Recorder(s, monkeypatch)
    at = stamp(s, "opportunities", DEAL)
    current = s.tables.opportunities.table.get(ORG, DEAL)
    assert current is not None
    for change in ({"name": "Renamed"}, {"customer_id": current.customer_id}):
        recorder.locks.clear()
        update = OpportunityUpdate(**change, expected_updated_at=at)  # type: ignore[arg-type]
        await s.opportunities.update(ADMIN_CTX, DEAL, update, at)
        assert recorder.locks == [("opportunities", DEAL, "update")]
        at = stamp(s, "opportunities", DEAL)

    recorder.locks.clear()
    at = stamp(s, "contacts", CONTACT)
    edit = ContactUpdate(designation="Head", expected_updated_at=at)
    await s.contacts.update(ADMIN_CTX, CONTACT, edit, at)
    assert recorder.locks == [("contacts", CONTACT, "update")]


async def test_a_method_that_locks_is_not_read_only() -> None:
    """``@read_only`` is what AI tools may call; a lock for a write is not part of that."""
    s = services()
    for method in (
        s.customers.require_linkable,
        s.contacts.require_linkable,
        s.contacts.belongs_to_customer,
        s.opportunities.require_linkable,
        s.leads.require_linkable_lead,
    ):
        assert not is_read_only(method)
