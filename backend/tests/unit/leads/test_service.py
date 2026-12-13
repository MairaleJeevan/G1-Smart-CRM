"""LeadServiceImpl rules per role (FRD 4.1, §6, LEAD-01 to 14, VIS-03/04/08/10). No database:
the real demo wiring over in-memory tables, with a fixed clock."""

from decimal import Decimal
from uuid import UUID

import pytest

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import KARAN, PRIYA, RAHUL, demo_id, stage_id
from g1crm.modules.customers.service import ContactCreate, CustomerCreate
from g1crm.modules.leads.service import (
    ContactAction,
    ConversionContact,
    ConversionCustomer,
    ConversionOpportunity,
    ConversionRequest,
    CustomerAction,
    LeadCreate,
    LeadFilter,
    LeadSource,
    LeadStatus,
    LeadUpdate,
)
from g1crm.shared.errors import (
    InvalidTransition,
    NotFound,
    PermissionDenied,
    RecordReadOnly,
    StaleRecord,
    ValidationFailed,
)
from g1crm.shared.pagination import PageRequest, SortDirection, SortSpec
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    PRIYA_CTX,
    RAHUL_CTX,
    VIEWER_CTX,
    WEST_MANAGER_CTX,
    services,
)

ALL = PageRequest(page=1, page_size=100)
NEWEST = SortSpec("created_at", SortDirection.DESC)
LEAD_NEW_UNASSIGNED = demo_id("lead", 1)
LEAD_PRIYA_NEW = demo_id("lead", 2)
LEAD_RAHUL_NEW = demo_id("lead", 3)
LEAD_KARAN_NEW = demo_id("lead", 4)
LEAD_PRIYA_QUALIFIED = demo_id("lead", 10)
LEAD_CONVERTED = demo_id("lead", 16)


@pytest.fixture
def s() -> DemoServices:
    return services()


def new_lead(**extra: object) -> LeadCreate:
    data: dict[str, object] = {
        "first_name": " Test ",
        "last_name": "Lead",
        "phone": "098765 43210",
        "source": LeadSource.WEBSITE,
    }
    data.update(extra)
    return LeadCreate.model_validate(data)


async def ids(s: DemoServices, ctx: object, **filters: object) -> set[UUID]:
    page = await s.leads.list(ctx, LeadFilter(**filters), ALL, NEWEST)  # type: ignore[arg-type]
    return {lead.id for lead in page.items}


# ---------------------------------------------------------------- create


@pytest.mark.asyncio
async def test_create_defaults_owner_to_creator_and_normalizes_phone(s: DemoServices) -> None:
    view, warnings = await s.leads.create(PRIYA_CTX, new_lead())

    assert view.first_name == "Test"
    assert view.owner is not None and view.owner.id == PRIYA
    assert view.status is LeadStatus.NEW
    assert view.phone_e164 == "+919876543210"
    assert view.ai.status == "not_scored"
    assert warnings == []


@pytest.mark.asyncio
async def test_duplicate_phone_written_differently_is_a_warning(s: DemoServices) -> None:
    await s.leads.create(ADMIN_CTX, new_lead(phone="+91 98765 43210"))

    _, warnings = await s.leads.create(ADMIN_CTX, new_lead(phone="098765 43210"))

    assert warnings[0].code == "possible_duplicate"
    assert warnings[0].details is not None
    assert warnings[0].details["visible_matches"][0]["matched_on"] == ["phone"]


@pytest.mark.asyncio
async def test_duplicate_hidden_from_an_executive_is_only_counted(s: DemoServices) -> None:
    await s.leads.create(RAHUL_CTX, new_lead(email="hidden@example.com", phone=None))

    _, warnings = await s.leads.create(PRIYA_CTX, new_lead(email="HIDDEN@example.com", phone=None))

    assert warnings[0].details == {"visible_matches": [], "hidden_match_count": 1}


@pytest.mark.asyncio
async def test_owner_choice_and_unassigned_creation_are_org_admin_only(s: DemoServices) -> None:
    with pytest.raises(PermissionDenied):
        await s.leads.create(PRIYA_CTX, new_lead(owner_id=RAHUL))

    unassigned, _ = await s.leads.create(ADMIN_CTX, new_lead(owner_id=None))
    chosen, _ = await s.leads.create(ADMIN_CTX, new_lead(owner_id=KARAN))

    assert unassigned.owner is None
    assert chosen.owner is not None and chosen.owner.id == KARAN


@pytest.mark.asyncio
async def test_email_or_phone_is_required_and_viewer_cannot_create(s: DemoServices) -> None:
    with pytest.raises(ValidationFailed) as error:
        await s.leads.create(ADMIN_CTX, new_lead(phone=None))
    assert error.value.details[0].code == "email_or_phone_required"

    with pytest.raises(PermissionDenied):
        await s.leads.create(VIEWER_CTX, new_lead())


# ---------------------------------------------------------------- visibility


@pytest.mark.asyncio
async def test_executive_sees_own_and_unassigned_leads_only(s: DemoServices) -> None:
    visible = await ids(s, PRIYA_CTX)

    assert {LEAD_PRIYA_NEW, LEAD_NEW_UNASSIGNED} <= visible
    assert LEAD_RAHUL_NEW not in visible
    with pytest.raises(NotFound):
        await s.leads.get(PRIYA_CTX, LEAD_RAHUL_NEW)  # VIS-08: not found, not forbidden


@pytest.mark.asyncio
async def test_manager_sees_the_team_but_not_the_other_team(s: DemoServices) -> None:
    visible = await ids(s, MANAGER_CTX)

    assert {LEAD_PRIYA_NEW, LEAD_RAHUL_NEW, LEAD_NEW_UNASSIGNED} <= visible
    assert LEAD_KARAN_NEW not in visible
    assert LEAD_KARAN_NEW in await ids(s, WEST_MANAGER_CTX)


@pytest.mark.asyncio
async def test_filters_search_and_sort(s: DemoServices) -> None:
    unassigned = await ids(s, ADMIN_CTX, unassigned=True)
    website = await ids(s, ADMIN_CTX, sources=frozenset({LeadSource.WEBSITE}))
    found = await ids(s, ADMIN_CTX, q="bans")
    page = await s.leads.list(ADMIN_CTX, LeadFilter(), ALL, SortSpec("name"))

    assert LEAD_NEW_UNASSIGNED in unassigned and LEAD_PRIYA_NEW not in unassigned
    assert LEAD_NEW_UNASSIGNED in website
    assert found == {LEAD_NEW_UNASSIGNED}  # "Bansal Motors": start of a word
    last_names = [lead.last_name.lower() for lead in page.items]
    assert last_names == sorted(last_names)


# ---------------------------------------------------------------- edit, status, assign


@pytest.mark.asyncio
async def test_update_checks_freshness_and_audits(s: DemoServices) -> None:
    lead = await s.leads.get(PRIYA_CTX, LEAD_PRIYA_NEW)
    stale = lead.updated_at.replace(year=2000)

    with pytest.raises(StaleRecord) as error:
        await s.leads.update(
            PRIYA_CTX, lead.id, LeadUpdate(job_title="CTO", expected_updated_at=stale), stale
        )
    assert error.value.details[0].field == "body.expected_updated_at"
    data = LeadUpdate(job_title="CTO", expected_updated_at=lead.updated_at)
    updated, _ = await s.leads.update(PRIYA_CTX, lead.id, data, lead.updated_at)
    history = await s.leads.history(PRIYA_CTX, lead.id)

    assert updated.job_title == "CTO"
    assert history[0].changes[0].field == "job_title"
    assert history[0].changes[0].new == "CTO"


@pytest.mark.asyncio
async def test_executive_cannot_edit_a_lead_they_do_not_own(s: DemoServices) -> None:
    lead = await s.leads.get(MANAGER_CTX, LEAD_RAHUL_NEW)
    unassigned = await s.leads.get(PRIYA_CTX, LEAD_NEW_UNASSIGNED)

    with pytest.raises(PermissionDenied):
        await s.leads.update(
            PRIYA_CTX,
            unassigned.id,
            LeadUpdate(notes="x", expected_updated_at=unassigned.updated_at),
            unassigned.updated_at,
        )
    edited, _ = await s.leads.update(
        MANAGER_CTX,
        lead.id,
        LeadUpdate(notes="ok", expected_updated_at=lead.updated_at),
        lead.updated_at,
    )
    assert edited.notes == "ok"


@pytest.mark.asyncio
async def test_status_lifecycle(s: DemoServices) -> None:
    lead = await s.leads.get(PRIYA_CTX, LEAD_PRIYA_NEW)

    with pytest.raises(InvalidTransition):
        await s.leads.change_status(PRIYA_CTX, lead.id, LeadStatus.QUALIFIED, None, lead.updated_at)
    with pytest.raises(ValidationFailed):
        await s.leads.change_status(PRIYA_CTX, lead.id, LeadStatus.LOST, None, lead.updated_at)
    contacted = await s.leads.change_status(
        PRIYA_CTX, lead.id, LeadStatus.CONTACTED, None, lead.updated_at
    )
    assert contacted.status is LeadStatus.CONTACTED
    with pytest.raises(RecordReadOnly):
        converted = await s.leads.get(ADMIN_CTX, LEAD_CONVERTED)
        await s.leads.change_status(
            ADMIN_CTX, converted.id, LeadStatus.CONTACTED, None, converted.updated_at
        )


@pytest.mark.asyncio
async def test_assignment_rules(s: DemoServices) -> None:
    unassigned = await s.leads.get(PRIYA_CTX, LEAD_NEW_UNASSIGNED)
    claimed = await s.leads.assign(PRIYA_CTX, unassigned.id, PRIYA, unassigned.updated_at)
    assert claimed.owner is not None and claimed.owner.id == PRIYA

    with pytest.raises(PermissionDenied):  # Executives only claim unassigned leads
        await s.leads.assign(PRIYA_CTX, claimed.id, RAHUL, claimed.updated_at)
    with pytest.raises(NotFound) as outside:  # Manager: own team only (VIS-10)
        await s.leads.assign(MANAGER_CTX, claimed.id, KARAN, claimed.updated_at)
    assert outside.value.details[0].field == "body.owner_id"
    with pytest.raises(PermissionDenied):  # unassigning is Org Admin only (D3-21)
        await s.leads.assign(MANAGER_CTX, claimed.id, None, claimed.updated_at)
    moved = await s.leads.assign(MANAGER_CTX, claimed.id, RAHUL, claimed.updated_at)
    assert moved.owner is not None and moved.owner.id == RAHUL


# ---------------------------------------------------------------- conversion


def conversion(
    expected: object, customer: ConversionCustomer, *, deal: bool = True
) -> ConversionRequest:
    return ConversionRequest.model_validate(
        {
            "customer": customer,
            "contact": ConversionContact(
                action=ContactAction.CREATE,
                new=ContactCreate(
                    first_name="Tanvi", last_name="Jain", email="tanvi.new@example.com"
                ),
            ),
            "opportunity": ConversionOpportunity(
                create=deal,
                name="Fabric ERP" if deal else None,
                value=Decimal("250000") if deal else None,
                stage_id=stage_id("Proposal") if deal else None,
                expected_close_date=None if not deal else expected.date(),  # type: ignore[attr-defined]
            ),
            "expected_updated_at": expected,
        }
    )


@pytest.mark.asyncio
async def test_only_a_qualified_lead_converts(s: DemoServices) -> None:
    lead = await s.leads.get(PRIYA_CTX, LEAD_PRIYA_NEW)
    request = conversion(lead.updated_at, ConversionCustomer(action=CustomerAction.NONE))

    with pytest.raises(InvalidTransition):
        await s.leads.convert(PRIYA_CTX, lead.id, request)


@pytest.mark.asyncio
async def test_conversion_creates_records_owned_by_the_lead_owner(s: DemoServices) -> None:
    lead = await s.leads.get(ADMIN_CTX, LEAD_PRIYA_QUALIFIED)
    request = conversion(
        lead.updated_at,
        ConversionCustomer(
            action=CustomerAction.CREATE, new=CustomerCreate(name="Jain Fabrics (demo)")
        ),
    )

    result = await s.leads.convert(ADMIN_CTX, lead.id, request)

    assert result.lead.status is LeadStatus.CONVERTED
    assert result.customer is not None and result.opportunity is not None
    customer = await s.customers.get(ADMIN_CTX, result.customer.id)
    contact = await s.contacts.get(ADMIN_CTX, result.contact.id)
    deal = await s.opportunities.get(ADMIN_CTX, result.opportunity.id)
    assert customer.owner.id == contact.owner.id == deal.owner.id == PRIYA  # LEAD-13
    assert contact.customer is not None and contact.customer.id == customer.id
    assert deal.associated_lead is not None and deal.associated_lead.id == lead.id
    assert result.lead.conversion.opportunity is not None
    assert result.lead.allowed_actions == ["archive"]  # read-only (LEAD-14)


@pytest.mark.asyncio
async def test_individual_buyer_conversion_has_no_customer(s: DemoServices) -> None:
    lead = await s.leads.get(ADMIN_CTX, LEAD_PRIYA_QUALIFIED)
    request = conversion(lead.updated_at, ConversionCustomer(action=CustomerAction.NONE))

    result = await s.leads.convert(ADMIN_CTX, lead.id, request)

    assert result.customer is None
    contact = await s.contacts.get(ADMIN_CTX, result.contact.id)
    assert contact.customer is None
    assert result.opportunity is not None


# ---------------------------------------------------------------- archive, metrics


@pytest.mark.asyncio
async def test_archive_hides_the_lead_and_needs_the_permission(s: DemoServices) -> None:
    with pytest.raises(PermissionDenied):
        await s.leads.archive(PRIYA_CTX, LEAD_PRIYA_NEW)

    await s.leads.archive(MANAGER_CTX, LEAD_PRIYA_NEW)

    assert LEAD_PRIYA_NEW not in await ids(s, ADMIN_CTX)
    with pytest.raises(NotFound):
        await s.leads.get(PRIYA_CTX, LEAD_PRIYA_NEW)  # D3-20
    restored = await s.leads.restore(ADMIN_CTX, LEAD_PRIYA_NEW)
    assert not restored.archived


@pytest.mark.asyncio
async def test_status_counts_match_the_list(s: DemoServices) -> None:
    counts = await s.leads.status_counts(ADMIN_CTX)
    page = await s.leads.list(ADMIN_CTX, LeadFilter(), ALL, NEWEST)

    assert counts.total == page.total_items == 24
    assert counts.converted == sum(1 for lead in page.items if lead.status is LeadStatus.CONVERTED)
