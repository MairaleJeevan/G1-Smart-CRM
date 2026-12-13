"""Opportunity, customer and contact rules (FRD §3.6 to 3.8, CUST-04 to 07, OPP-10 to 14,
AUD-11). The real demo wiring over in-memory tables, with a fixed clock."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import KARAN, PRIYA, RAHUL, demo_id, stage_id
from g1crm.modules.customers.service import (
    ContactCreate,
    ContactFilter,
    ContactUpdate,
    CustomerAssign,
    CustomerCreate,
)
from g1crm.modules.sales.service import (
    OpportunityAssign,
    OpportunityCreate,
    OpportunityFilter,
    StageMove,
)
from g1crm.shared.errors import (
    NotFound,
    OpenOpportunities,
    PermissionDenied,
    RecordArchived,
    ValidationFailed,
)
from g1crm.shared.pagination import PageRequest, SortSpec
from tests.unit.crm.support import ADMIN_CTX, MANAGER_CTX, NOW, PRIYA_CTX, services

ALL = PageRequest(page=1, page_size=100)
SUNRISE = demo_id("customer", "sunrise")
BLUOCEAN = demo_id("customer", "bluocean")
METRO = demo_id("customer", "metro")
MEERA = demo_id("contact", "meera")  # Sunrise
KAVYA = demo_id("contact", "kavya")  # BlueOcean
UNIFORMS = demo_id("deal", "sunrise-uniforms")  # Priya, Proposal
POS = demo_id("deal", "bluocean-pos")  # Rahul, close date in the past


@pytest.fixture
def s() -> DemoServices:
    return services()


def deal(**extra: object) -> OpportunityCreate:
    data: dict[str, object] = {
        "name": "New deal",
        "customer_id": SUNRISE,
        "primary_contact_id": MEERA,
        "value": "1000.5",
        "stage_id": stage_id("Prospecting"),
        "expected_close_date": date(2027, 1, 31),
    }
    data.update(extra)
    return OpportunityCreate.model_validate(data)


# ---------------------------------------------------------------- opportunities


@pytest.mark.asyncio
async def test_create_rules(s: DemoServices) -> None:
    view = await s.opportunities.create(PRIYA_CTX, deal())
    assert view.value == Decimal("1000.50") and view.owner.id == PRIYA
    assert view.stage.name == "Prospecting" and view.closed_at is None

    with pytest.raises(ValidationFailed) as no_buyer:
        await s.opportunities.create(ADMIN_CTX, deal(customer_id=None, primary_contact_id=None))
    assert no_buyer.value.details[0].code == "buyer_required"
    with pytest.raises(ValidationFailed) as wrong:
        await s.opportunities.create(ADMIN_CTX, deal(primary_contact_id=KAVYA))
    assert wrong.value.details[0].code == "contact_not_of_customer"
    with pytest.raises(ValidationFailed) as lost:
        await s.opportunities.create(ADMIN_CTX, deal(stage_id=stage_id("Lost")))
    assert lost.value.details[0].code == "lost_reason_required"
    with pytest.raises(NotFound):  # BlueOcean belongs to Rahul: not visible to Priya
        await s.opportunities.create(PRIYA_CTX, deal(customer_id=BLUOCEAN, primary_contact_id=None))


@pytest.mark.asyncio
async def test_stage_moves_set_and_clear_the_close_fields(s: DemoServices) -> None:
    view = await s.opportunities.get(PRIYA_CTX, UNIFORMS)

    won = await s.opportunities.move_stage(
        PRIYA_CTX,
        UNIFORMS,
        StageMove(stage_id=stage_id("Won"), expected_updated_at=view.updated_at),
    )
    assert won.closed_at is not None
    assert won.owner_at_close is not None and won.owner_at_close.id == PRIYA

    reassigned = await s.opportunities.assign(
        ADMIN_CTX, UNIFORMS, OpportunityAssign(owner_id=RAHUL, expected_updated_at=won.updated_at)
    )
    assert reassigned.owner.id == RAHUL
    assert reassigned.owner_at_close is not None and reassigned.owner_at_close.id == PRIYA  # D2

    with pytest.raises(ValidationFailed):
        await s.opportunities.move_stage(
            ADMIN_CTX,
            UNIFORMS,
            StageMove(stage_id=stage_id("Lost"), expected_updated_at=reassigned.updated_at),
        )
    reopened = await s.opportunities.move_stage(
        ADMIN_CTX,
        UNIFORMS,
        StageMove(stage_id=stage_id("Proposal"), expected_updated_at=reassigned.updated_at),
    )
    assert reopened.closed_at is None and reopened.owner_at_close is None
    history = await s.opportunities.history(ADMIN_CTX, UNIFORMS)
    assert [c.new for c in history[0].changes] == ["Proposal"]


@pytest.mark.asyncio
async def test_pipeline_totals_equal_the_visible_open_deals(s: DemoServices) -> None:
    for ctx in (ADMIN_CTX, MANAGER_CTX, PRIYA_CTX):
        summary = await s.opportunities.pipeline_summary(ctx)
        page = await s.opportunities.list(ctx, OpportunityFilter(), ALL, SortSpec("name"))
        open_deals = [d for d in page.items if d.stage.type == "open"]
        assert sum(c.count for c in summary.columns) == len(open_deals)
        assert sum(c.total_value for c in summary.columns) == sum(d.value for d in open_deals)
        assert [c.stage.name for c in summary.columns][-1] == "Negotiation"  # Open only


@pytest.mark.asyncio
async def test_overdue_close_date_flag_and_filters(s: DemoServices) -> None:
    pos = await s.opportunities.get(ADMIN_CTX, POS)
    assert pos.is_close_date_overdue  # OPP-13

    individual = await s.opportunities.list(
        ADMIN_CTX, OpportunityFilter(individual_only=True), ALL, SortSpec("name")
    )
    big = await s.opportunities.list(
        ADMIN_CTX,
        OpportunityFilter(value_min=Decimal("1000000")),
        ALL,
        SortSpec("-value".lstrip("-")),
    )
    assert individual.items and all(d.customer is None for d in individual.items)
    assert big.items and all(d.value >= Decimal("1000000") for d in big.items)


@pytest.mark.asyncio
async def test_executive_cannot_reassign_or_edit_others(s: DemoServices) -> None:
    view = await s.opportunities.get(PRIYA_CTX, UNIFORMS)
    with pytest.raises(PermissionDenied):
        await s.opportunities.assign(
            PRIYA_CTX,
            UNIFORMS,
            OpportunityAssign(owner_id=RAHUL, expected_updated_at=view.updated_at),
        )
    with pytest.raises(NotFound):
        await s.opportunities.get(PRIYA_CTX, POS)


# ---------------------------------------------------------------- customers and contacts


@pytest.mark.asyncio
async def test_customer_duplicates_by_name_or_domain(s: DemoServices) -> None:
    _, by_name = await s.customers.create(
        ADMIN_CTX, CustomerCreate(name="  sunrise textiles (DEMO) ")
    )
    _, by_site = await s.customers.create(
        ADMIN_CTX, CustomerCreate(name="Other", website="https://www.sunrise.example.com/about")
    )
    assert by_name[0].code == "possible_duplicate"
    assert by_site[0].details is not None
    assert by_site[0].details["visible_matches"][0]["matched_on"] == ["website"]


@pytest.mark.asyncio
async def test_customer_with_open_deals_cannot_be_archived(s: DemoServices) -> None:
    with pytest.raises(OpenOpportunities):
        await s.customers.archive(ADMIN_CTX, SUNRISE)  # AUD-11


@pytest.mark.asyncio
async def test_archived_customer_is_not_linkable_and_refuses_edits(s: DemoServices) -> None:
    customer, _ = await s.customers.create(ADMIN_CTX, CustomerCreate(name="Archive Me (demo)"))
    archived = await s.customers.archive(ADMIN_CTX, customer.id)

    with pytest.raises(ValidationFailed) as linked:
        await s.contacts.create(
            ADMIN_CTX,
            ContactCreate(
                first_name="A", last_name="B", email="ab@example.com", customer_id=customer.id
            ),
        )
    assert linked.value.details[0].code == "linked_record_archived"
    with pytest.raises(RecordArchived):
        await s.customers.assign(
            ADMIN_CTX,
            customer.id,
            CustomerAssign(owner_id=KARAN, expected_updated_at=archived.updated_at),
        )


@pytest.mark.asyncio
async def test_customer_reassignment_cascades_to_linked_records(s: DemoServices) -> None:
    """CUST-07: contacts and Open deals that had the previous owner move with the customer."""
    customer = await s.customers.get(ADMIN_CTX, SUNRISE)

    await s.customers.assign(
        ADMIN_CTX, SUNRISE, CustomerAssign(owner_id=KARAN, expected_updated_at=customer.updated_at)
    )

    contacts = await s.contacts.list(
        ADMIN_CTX, ContactFilter(customer_id=SUNRISE), ALL, SortSpec("name")
    )
    deals = await s.opportunities.list(
        ADMIN_CTX, OpportunityFilter(customer_id=SUNRISE), ALL, SortSpec("name")
    )
    assert {c.owner.id for c in contacts.items} == {KARAN}
    assert {d.owner.id for d in deals.items} == {KARAN}


@pytest.mark.asyncio
async def test_customer_reassignment_without_cascade_moves_only_the_customer(
    s: DemoServices,
) -> None:
    customer = await s.customers.get(ADMIN_CTX, SUNRISE)

    await s.customers.assign(
        ADMIN_CTX,
        SUNRISE,
        CustomerAssign(
            owner_id=KARAN, reassign_linked=False, expected_updated_at=customer.updated_at
        ),
    )

    contacts = await s.contacts.list(
        ADMIN_CTX, ContactFilter(customer_id=SUNRISE), ALL, SortSpec("name")
    )
    assert {c.owner.id for c in contacts.items} == {PRIYA}


@pytest.mark.asyncio
async def test_contact_rules(s: DemoServices) -> None:
    with pytest.raises(ValidationFailed) as missing:
        await s.contacts.create(ADMIN_CTX, ContactCreate(first_name="A", last_name="B"))
    assert missing.value.details[0].code == "email_or_phone_required"

    meera = await s.contacts.get(ADMIN_CTX, MEERA)
    with pytest.raises(ValidationFailed) as in_use:  # primary contact of a Sunrise deal
        await s.contacts.update(
            ADMIN_CTX,
            MEERA,
            ContactUpdate(customer_id=METRO, expected_updated_at=meera.updated_at),
            meera.updated_at,
        )
    assert in_use.value.details[0].code == "contact_in_use_by_opportunity"

    _, warnings = await s.contacts.create(
        ADMIN_CTX,
        ContactCreate(first_name="Dup", last_name="Lead", email="ROHIT.bansal@example.com"),
    )
    assert warnings[0].details is not None
    assert warnings[0].details["visible_matches"][0]["type"] == "lead"  # LEAD-07 across types


@pytest.mark.asyncio
async def test_dates_are_relative_to_the_demo_clock(s: DemoServices) -> None:
    deal_view = await s.opportunities.get(ADMIN_CTX, UNIFORMS)
    assert deal_view.expected_close_date == (NOW + timedelta(days=12)).date()
