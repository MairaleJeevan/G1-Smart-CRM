"""What a caller learns about a linked record they cannot see (VIS-09, VIS-10, AUD-11).

The names come from ``LINKED_RECORD_LABEL``, the yes-or-no checks from
``LINKED_RECORD_INTEGRITY``. Neither widens what a role can list, open or link.
"""

import dataclasses
from collections.abc import Awaitable, Callable
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import KARAN, ORG, PRIYA, RAHUL, demo_id, stage_id
from g1crm.modules.customers.service import ContactCreate, ContactUpdate
from g1crm.modules.leads.service import LeadCreate, LeadSource
from g1crm.modules.sales.service import OpportunityCreate, OpportunityUpdate
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.errors import NotFound, OpenOpportunities, PermissionDenied, ValidationFailed
from g1crm.shared.records import RecordLink
from tests.factories import user_context
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    PRIYA_CTX,
    VIEWER_CTX,
    WEST_MANAGER_CTX,
    services,
)

pytestmark = pytest.mark.asyncio
FOREIGN_ADMIN_CTX = user_context(Role.ORG_ADMIN)
CUSTOMER, CONTACT = demo_id("customer", "sunrise"), demo_id("contact", "meera")
DEAL, LEAD = demo_id("deal", "sunrise-uniforms"), demo_id("lead", 2)
TABLES = {"customers": CUSTOMER, "contacts": CONTACT, "opportunities": DEAL, "leads": LEAD}


def give(s: DemoServices, table: str, record_id: UUID, owner: UUID, **changes: Any) -> Any:
    rows = getattr(s.tables, table).table
    return rows.replace(dataclasses.replace(rows.get(ORG, record_id), owner_id=owner, **changes))


# ---------------------------------------------------------------- display


@pytest.mark.parametrize("table", sorted(TABLES))
async def test_vis_09_a_hidden_record_is_named_and_nothing_more(table: str) -> None:
    s, record_id = services(), TABLES[table]
    record = give(
        s, table, record_id, KARAN, **({"notes": "secret"} if table != "opportunities" else {})
    )
    service = getattr(s, table)

    link = await service.link(PRIYA_CTX, record_id)

    name = record.name if table in ("customers", "opportunities") else record.full_name
    assert link == RecordLink(
        type=link.type, id=record_id, label=name, visible=False, archived=False
    )
    assert set(link.model_dump()) == {"type", "id", "label", "visible", "archived"}
    assert (await service.link(WEST_MANAGER_CTX, record_id)).visible is True
    for read in (service.get, service.get_ref, service.history, service.owner_of):
        with pytest.raises(NotFound):
            await read(PRIYA_CTX, record_id)


@pytest.mark.parametrize("table", sorted(TABLES))
async def test_vis_01_another_organization_s_record_has_no_name(table: str) -> None:
    s, record_id = services(), TABLES[table]
    service = getattr(s, table)
    messages = set()
    for context, asked in ((FOREIGN_ADMIN_CTX, record_id), (ADMIN_CTX, uuid4())):
        with pytest.raises(NotFound) as error:
            await service.link(context, asked)
        messages.add((str(error.value), tuple(error.value.details)))
    assert len(messages) == 1


async def test_vis_09_a_deal_names_a_customer_that_opens_only_for_its_team() -> None:
    s = services()
    give(s, "customers", CUSTOMER, KARAN)

    deal = await s.opportunities.get(PRIYA_CTX, DEAL)

    assert deal.customer is not None
    assert (deal.customer.label, deal.customer.visible) == ("Sunrise Textiles (demo)", False)
    with pytest.raises(NotFound):
        await s.customers.get(PRIYA_CTX, CUSTOMER)


# ---------------------------------------------------------------- no enumeration


def _deal(**links: UUID) -> OpportunityCreate:
    return OpportunityCreate(
        name="Probe",
        value=Decimal("1.00"),
        stage_id=stage_id("Proposal"),
        expected_close_date=date(2026, 12, 31),
        **links,
    )


def _references(s: DemoServices, c: RequestContext) -> dict[str, Callable[[UUID], Awaitable[Any]]]:
    """Every place where a request body names a record to link: kind.use."""
    person: dict[str, Any] = {"first_name": "A", "last_name": "B", "email": "probe@example.com"}
    lead = LeadCreate(**person, source=LeadSource.WEBSITE)
    return {
        "customers.contact": lambda i: s.contacts.create(c, ContactCreate(**person, customer_id=i)),
        "customers.lead": lambda i: s.leads.create(c, lead.model_copy(update={"customer_id": i})),
        "customers.deal": lambda i: s.opportunities.create(c, _deal(customer_id=i)),
        "contacts.deal": lambda i: s.opportunities.create(c, _deal(primary_contact_id=i)),
        "leads.deal": lambda i: s.opportunities.create(
            c, _deal(customer_id=demo_id("customer", "mine"), associated_lead_id=i)
        ),
    }


@pytest.mark.parametrize("reference", sorted(_references(services(), PRIYA_CTX)))
async def test_vis_10_a_hidden_id_answers_like_an_id_that_does_not_exist(reference: str) -> None:
    """Nobody can find out which records exist by naming IDs: no label, no different error."""
    s = services()
    table = reference.split(".")[0]
    give(s, table, TABLES[table], KARAN)
    mine = s.tables.customers.table.get(ORG, CUSTOMER)
    assert mine is not None
    s.tables.customers.table.insert(
        dataclasses.replace(mine, id=demo_id("customer", "mine"), owner_id=PRIYA)
    )
    before, answers = s.tables.snapshot(), set()

    for asked in (TABLES[table], uuid4()):
        with pytest.raises(NotFound) as error:
            await _references(s, PRIYA_CTX)[reference](asked)
        answers.add((str(error.value), tuple(error.value.details)))

    assert len(answers) == 1
    assert s.tables.snapshot() == before


# ---------------------------------------------------------------- integrity


async def test_aud_11_a_hidden_open_deal_still_blocks_the_archive() -> None:
    """The refusal says that an open deal exists, not which one or whose."""
    s = services()
    deals = [
        d
        for d in s.tables.opportunities.all_rows(ORG)
        if d.customer_id == CUSTOMER and d.is_open and d.id != DEAL
    ]
    for deal in deals:
        s.tables.opportunities.table.remove(ORG, deal.id)
    hidden = give(s, "opportunities", DEAL, KARAN)

    with pytest.raises(OpenOpportunities) as error:
        await s.customers.archive(ADMIN_CTX, CUSTOMER)

    assert not error.value.details
    assert hidden.name not in str(error.value) and str(hidden.id) not in str(error.value)
    assert await s.opportunities.has_open_for_customer(PRIYA_CTX, CUSTOMER) is True
    assert await s.opportunities.has_open_for_customer(FOREIGN_ADMIN_CTX, CUSTOMER) is False


async def test_oq_3_a_contact_of_a_hidden_deal_cannot_change_customer() -> None:
    s = services()
    deal = give(s, "opportunities", DEAL, KARAN)
    contact = s.tables.contacts.table.get(ORG, deal.primary_contact_id or CONTACT)
    assert contact is not None and contact.owner_id == PRIYA
    give(s, "opportunities", DEAL, KARAN, primary_contact_id=contact.id)

    update = ContactUpdate(customer_id=None, expected_updated_at=contact.updated_at)
    with pytest.raises(ValidationFailed) as error:
        await s.contacts.update(PRIYA_CTX, contact.id, update, contact.updated_at)

    (detail,) = error.value.details
    assert detail.code == "contact_in_use_by_opportunity"
    assert deal.name not in f"{error.value} {detail.message}"


async def test_frd_3_8_an_unchanged_hidden_contact_is_still_checked_against_the_customer() -> None:
    s = services()
    deal = s.tables.opportunities.table.get(ORG, DEAL)
    assert deal is not None
    give(s, "opportunities", DEAL, PRIYA, primary_contact_id=CONTACT, customer_id=CUSTOMER)
    give(s, "contacts", CONTACT, KARAN, customer_id=CUSTOMER)
    mine = s.tables.customers.table.get(ORG, CUSTOMER)
    assert mine is not None
    other = dataclasses.replace(mine, id=uuid4(), owner_id=PRIYA)
    s.tables.customers.table.insert(other)

    same = OpportunityUpdate(name="Renamed", expected_updated_at=deal.updated_at)
    changed = await s.opportunities.update(PRIYA_CTX, DEAL, same, deal.updated_at)
    assert changed.primary_contact is not None and not changed.primary_contact.visible

    moved = OpportunityUpdate(customer_id=other.id, expected_updated_at=changed.updated_at)
    with pytest.raises(ValidationFailed) as error:
        await s.opportunities.update(PRIYA_CTX, DEAL, moved, changed.updated_at)
    assert [d.code for d in error.value.details] == ["contact_not_of_customer"]
    assert await s.contacts.belongs_to_customer(FOREIGN_ADMIN_CTX, CONTACT, CUSTOMER) is False


# ---------------------------------------------------------------- CUST-07


async def test_cust_07_steps_check_the_caller_and_stay_in_their_scope() -> None:
    s = services()
    before = s.tables.snapshot()
    steps = (s.contacts.reassign_for_customer, s.opportunities.reassign_open_for_customer)
    for step in steps:
        for context in (PRIYA_CTX, VIEWER_CTX):
            with pytest.raises(PermissionDenied):
                await step(context, CUSTOMER, PRIYA, RAHUL)
        for outside in (WEST_MANAGER_CTX, FOREIGN_ADMIN_CTX):
            assert await step(outside, CUSTOMER, PRIYA, RAHUL) == 0
    assert s.tables.snapshot() == before
    assert [await step(MANAGER_CTX, CUSTOMER, PRIYA, RAHUL) > 0 for step in steps] == [True, True]
