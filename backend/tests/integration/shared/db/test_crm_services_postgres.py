"""The CRM services over the PostgreSQL repositories, as ``crm_app`` (F6 Part 2).

Each test runs whole workflows through ``ServiceContainer`` with the real event wiring, one
``UnitOfWork`` per step, and reads the result back in a new transaction. The second
connection of the concurrency tests logs in as ``crm_worker`` (the same ``crm_tenant`` grants).
"""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from g1crm.api.container import ServiceContainer
from g1crm.api.events_wiring import build_event_bus
from g1crm.modules.audit.service import AuditAction, AuditFilter
from g1crm.modules.customers.repository.models import Contact
from g1crm.modules.customers.repository.sql import SqlContactRepository, SqlCustomerRepository
from g1crm.modules.customers.service import (
    ContactAssign,
    ContactCreate,
    ContactFilter,
    ContactUpdate,
    CustomerAssign,
    CustomerCreate,
    CustomerFilter,
    CustomerUpdate,
    CustomerView,
)
from g1crm.modules.leads.repository.sql import SqlLeadRepository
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
    LeadFilter,
    LeadSource,
    LeadStatus,
    LeadUpdate,
)
from g1crm.modules.notifications.service import NotificationView
from g1crm.modules.organization.service import ReassignRecords, StageCreate
from g1crm.modules.reporting.service import RangeName
from g1crm.modules.sales.repository.models import Opportunity
from g1crm.modules.sales.repository.sql import SqlOpportunityRepository
from g1crm.modules.sales.service import (
    OpportunityAssign,
    OpportunityCreate,
    OpportunityFilter,
    OpportunityUpdate,
    OpportunityView,
    StageMove,
)
from g1crm.modules.work.repository.models import Activity, Task
from g1crm.modules.work.service import (
    ActivityCreate,
    ActivityUpdate,
    MyTaskGroup,
    TaskCreate,
    TaskFilter,
    TaskStatus,
    TaskUpdate,
)
from g1crm.modules.work.service.impl import RelatedOwnerOutOfSync
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.db.uow import UnitOfWork
from g1crm.shared.errors import (
    NotFound,
    OpenOpportunities,
    PermissionDenied,
    StaleRecord,
    ValidationFailed,
)
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.visibility import OrgScope, OrgScopePurpose
from tests.conftest import make_settings
from tests.factories import user_context
from tests.integration.shared.db.conftest import EngineFor
from tests.integration.shared.db.support import (
    PERMISSION_DENIED,
    REAL_POSTGRES,
    Tenant,
    make_uow,
    sqlstate,
)
from tests.integration.shared.db.test_organization_repository_postgres import (
    admin,
    executive,
    manager,
    viewer_without_scope,
)

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

type Tenants = tuple[Tenant, Tenant]
LOCK_NOT_AVAILABLE = "55P03"
BY = SortSpec("created_at")
CLOSE = date(2027, 1, 31)


def west_manager(tenant: Tenant) -> RequestContext:
    return user_context(
        Role.SALES_MANAGER,
        user_id=tenant.west_manager,
        organization_id=tenant.id,
        team_id=tenant.west,
        team_member_ids=frozenset({tenant.west_manager}),
    )


_OPENED: list[UnitOfWork] = []


async def begin(engine: AsyncEngine, ctx: RequestContext) -> tuple[UnitOfWork, ServiceContainer]:
    """What the composition root does for a request, with the production subscriptions."""
    uow = make_uow(engine, build_event_bus())
    _OPENED.append(uow)
    await uow.begin(ctx.organization_id, ctx.user_id)
    container = ServiceContainer(uow, make_settings())
    uow.bind(ctx, container)
    return uow, container


async def _end(uow: UnitOfWork) -> None:
    """Roll back ``uow`` if it is still open; a no-op once it has ended. While a background
    task still runs a statement or a commit on it, wait for that task (up to 5 seconds)."""
    deadline = asyncio.get_running_loop().time() + 5
    while True:
        try:
            await uow.rollback()
            return
        except Exception:
            if asyncio.get_running_loop().time() > deadline:
                raise
            await asyncio.sleep(0.05)


@pytest_asyncio.fixture(autouse=True)
async def end_open_units(tenants: Tenants) -> AsyncIterator[None]:
    """Ends every unit of work a test leaves open, also when an assertion fails before the
    test's own ``commit`` or ``rollback``. It depends on ``tenants``, so it runs before the
    tenants' rows are deleted: no lock is left held, and every connection goes back to its
    pool before the engines are disposed. Oldest first, which releases the lock holder."""
    _OPENED.clear()
    yield
    units, failures = list(_OPENED), []
    _OPENED.clear()
    for uow in units:
        try:
            await _end(uow)
        except Exception as error:  # still end the others
            failures.append(error)
    if failures:
        raise failures[0]


def seeded(tenant: Tenant, table: str) -> UUID:
    record_id: UUID = tenant.row(table)["id"]
    return record_id


def person(customer_id: UUID | None = None) -> ContactCreate:
    return ContactCreate(
        first_name="Uma", last_name="Das", email="uma@example.com", customer_id=customer_id
    )


async def customer_for(
    engine: AsyncEngine, ctx: RequestContext, name: str, **changes: Any
) -> CustomerView:
    uow, services = await begin(engine, ctx)
    view, _ = await services.customers.create(ctx, CustomerCreate(name=name, **changes))
    await uow.commit()
    return view


def new_deal(tenant: Tenant, customer: UUID, **changes: Any) -> OpportunityCreate:
    values: dict[str, Any] = {
        "name": "Deal two",
        "customer_id": customer,
        "value": Decimal("25.00"),
        "stage_id": tenant.open_stage,
        "expected_close_date": CLOSE,
    }
    return OpportunityCreate(**values | changes)


async def deal_for(
    engine: AsyncEngine, ctx: RequestContext, tenant: Tenant, customer: UUID, **changes: Any
) -> OpportunityView:
    uow, services = await begin(engine, ctx)
    view = await services.opportunities.create(ctx, new_deal(tenant, customer, **changes))
    await uow.commit()
    return view


async def inbox(engine: AsyncEngine, ctx: RequestContext) -> list[NotificationView]:
    uow, services = await begin(engine, ctx)
    page = await services.notifications.list(ctx, False, PageRequest(page_size=100))
    await uow.rollback()
    return list(page.items)


# ---------------------------------------------------------------- create, update, archive


async def test_a_customer_lives_through_every_workflow(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine = tenants[0]
    ctx, boss = executive(mine), admin(mine)
    created = await customer_for(app_engine, ctx, "Globex", website="https://globex.example")
    assert created.owner.id == mine.executive

    uow, services = await begin(app_engine, ctx)
    update = CustomerUpdate(name="Globex Two", expected_updated_at=created.updated_at)
    changed, warnings = await services.customers.update(ctx, created.id, update, created.updated_at)
    assert warnings == []
    with pytest.raises(PermissionDenied):
        await services.customers.archive(ctx, created.id)  # executives do not archive
    await uow.commit()

    uow, services = await begin(app_engine, boss)
    assert (await services.customers.archive(boss, created.id)).archived
    await uow.commit()
    uow, services = await begin(app_engine, boss)
    stored = await services.customers.get(boss, created.id)
    assert (stored.name, stored.archived) == (changed.name, True)
    assert not (await services.customers.restore(boss, created.id)).archived
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    entries = await services.customers.history(ctx, created.id)
    assert [e.action for e in entries] == [
        AuditAction.RESTORED,
        AuditAction.ARCHIVED,
        AuditAction.UPDATED,
        AuditAction.CREATED,
    ]
    await uow.rollback()


async def test_a_contact_sees_its_new_customer_in_the_same_transaction(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The foreign key, the name and the duplicate check need the customer's row flushed."""
    ctx = executive(tenants[0])
    uow, services = await begin(app_engine, ctx)
    customer, _ = await services.customers.create(ctx, CustomerCreate(name="Globex"))
    again, warnings = await services.customers.create(ctx, CustomerCreate(name=" globex "))
    assert [w.code for w in warnings] == ["possible_duplicate"]
    contact, _ = await services.contacts.create(ctx, person(customer.id))
    assert contact.customer is not None
    assert (contact.customer.label, contact.customer.visible) == ("Globex", True)
    assert (await services.customers.get(ctx, customer.id)).contact_count == 1
    move = ContactUpdate(customer_id=again.id, expected_updated_at=contact.updated_at)
    moved, _ = await services.contacts.update(ctx, contact.id, move, contact.updated_at)
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    stored = await services.contacts.get(ctx, contact.id)
    assert stored == moved and stored.customer is not None and stored.customer.id == again.id
    await uow.rollback()


async def test_an_opportunity_is_created_updated_and_won(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], executive(tenants[0])
    deal = await deal_for(app_engine, ctx, mine, mine.customer)

    uow, services = await begin(app_engine, ctx)
    update = OpportunityUpdate(value=Decimal("99.50"), expected_updated_at=deal.updated_at)
    deal = await services.opportunities.update(ctx, deal.id, update, deal.updated_at)
    to_won = StageMove(stage_id=mine.won_stage, expected_updated_at=deal.updated_at)
    won = await services.opportunities.move_stage(ctx, deal.id, to_won)
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    stored = await services.opportunities.get(ctx, deal.id)
    assert stored == won
    assert stored.value == Decimal("99.50") and stored.closed_at is not None
    assert stored.owner_at_close is not None and stored.owner_at_close.id == mine.executive
    await uow.rollback()


async def test_a_stage_is_deleted_after_its_deals_move(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """OPP-03: the moves are flushed before the DELETE, so its foreign key holds."""
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    target = await services.pipeline.add_stage(boss, StageCreate(name="Trial"))
    await services.opportunities.remove_stage(boss, mine.open_stage, target.id)
    await uow.commit()

    uow, services = await begin(app_engine, boss)
    deal = await services.opportunities.get(boss, seeded(mine, "opportunities"))
    assert deal.stage.id == target.id
    assert mine.open_stage not in {s.id for s in await services.pipeline.list_stages(boss)}
    await uow.rollback()


async def test_a_lead_is_created_claimed_qualified_and_archived(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx, boss = tenants[0], executive(tenants[0]), admin(tenants[0])
    uow, services = await begin(app_engine, ctx)
    new = LeadCreate(
        first_name="Ila", last_name="Sen", email="lena@example.com", source=LeadSource.EVENT
    )
    created, warnings = await services.leads.create(ctx, new)
    assert [w.code for w in warnings] == ["possible_duplicate"]  # the seeded lead's email
    claimed = await services.leads.get(ctx, mine.lead)
    claimed = await services.leads.assign(ctx, mine.lead, ctx.user_id, claimed.updated_at)
    assert claimed.owner is not None and claimed.owner.id == ctx.user_id
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    edit = LeadUpdate(notes="Met at the fair", expected_updated_at=created.updated_at)
    lead, _ = await services.leads.update(ctx, created.id, edit, created.updated_at)
    for status in (LeadStatus.CONTACTED, LeadStatus.QUALIFIED):
        lead = await services.leads.change_status(ctx, lead.id, status, None, lead.updated_at)
    await uow.commit()

    uow, services = await begin(app_engine, boss)
    assert (await services.leads.archive(boss, lead.id)).archived
    await uow.commit()
    uow, services = await begin(app_engine, boss)
    page = await services.leads.list(boss, LeadFilter(), PageRequest(), BY)
    assert [x.id for x in page.items] == [mine.lead]
    assert (await services.leads.restore(boss, lead.id)).status is LeadStatus.QUALIFIED
    await uow.commit()


# ---------------------------------------------------------------- conversion


def conversion(mine: Tenant, updated_at: Any, stage: UUID | None = None) -> ConversionRequest:
    return ConversionRequest(
        customer=ConversionCustomer(
            action=CustomerAction.CREATE, new=CustomerCreate(name="Initech")
        ),
        contact=ConversionContact(action=ContactAction.CREATE, new=person()),
        opportunity=ConversionOpportunity(
            create=True,
            name="Initech rollout",
            value=Decimal("500.00"),
            stage_id=stage or mine.open_stage,
            expected_close_date=CLOSE,
        ),
        expected_updated_at=updated_at,
    )


async def qualified_lead(engine: AsyncEngine, ctx: RequestContext) -> Any:
    uow, services = await begin(engine, ctx)
    new = LeadCreate(
        first_name="Ila", last_name="Sen", email="ila@example.com", source=LeadSource.EVENT
    )
    lead, _ = await services.leads.create(ctx, new)
    for status in (LeadStatus.CONTACTED, LeadStatus.QUALIFIED):
        lead = await services.leads.change_status(ctx, lead.id, status, None, lead.updated_at)
    await uow.commit()
    return lead


async def test_lead_12_a_conversion_writes_four_linked_records_at_once(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], executive(tenants[0])
    lead = await qualified_lead(app_engine, ctx)

    uow, services = await begin(app_engine, ctx)
    result = await services.leads.convert(ctx, lead.id, conversion(mine, lead.updated_at))
    await uow.commit()

    assert result.customer is not None and result.opportunity is not None
    uow, services = await begin(app_engine, ctx)
    stored = await services.leads.get(ctx, lead.id)
    assert stored.status is LeadStatus.CONVERTED
    deal = await services.opportunities.get(ctx, result.opportunity.id)
    assert deal.customer is not None and deal.customer.label == "Initech"
    assert deal.primary_contact is not None and deal.primary_contact.id == result.contact.id
    assert deal.associated_lead is not None and deal.associated_lead.label == "Ila Sen"
    await uow.rollback()


async def test_lead_12_a_conversion_that_fails_late_leaves_nothing(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The stage is refused after the customer and the contact are already flushed."""
    mine, ctx = tenants[0], executive(tenants[0])
    lead = await qualified_lead(app_engine, ctx)

    uow, services = await begin(app_engine, ctx)
    with pytest.raises(NotFound):
        await services.leads.convert(ctx, lead.id, conversion(mine, lead.updated_at, uuid4()))
    page = await services.customers.list(ctx, CustomerFilter(q="Initech"), PageRequest(), BY)
    assert page.total_items == 1  # flushed, but only in this transaction
    await uow.rollback()

    uow, services = await begin(app_engine, ctx)
    found: list[Any] = [
        await services.customers.list(ctx, CustomerFilter(q="Initech"), PageRequest(), BY),
        await services.contacts.list(ctx, ContactFilter(q="Uma"), PageRequest(), BY),
        await services.opportunities.list(ctx, OpportunityFilter(q="Initech"), PageRequest(), BY),
    ]
    assert [page.total_items for page in found] == [0, 0, 0]
    assert (await services.leads.get(ctx, lead.id)).status is LeadStatus.QUALIFIED
    await uow.rollback()


# ---------------------------------------------------------------- assignment, events


async def test_cust_07_the_cascade_moves_the_previous_owners_records_and_notifies(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, ctx = tenants[0], admin(tenants[0]), executive(tenants[0])
    others = await deal_for(
        app_engine, boss, mine, mine.customer, name="Not mine", owner_id=mine.manager
    )
    uow, services = await begin(app_engine, ctx)
    contact, _ = await services.contacts.create(ctx, person(mine.customer))
    customer = await services.customers.get(ctx, mine.customer)
    await uow.commit()

    uow, services = await begin(app_engine, boss)
    data = CustomerAssign(owner_id=mine.west_manager, expected_updated_at=customer.updated_at)
    await services.customers.assign(boss, mine.customer, data)
    await uow.commit()

    uow, services = await begin(app_engine, boss)
    assert (await services.contacts.get(boss, contact.id)).owner.id == mine.west_manager
    deal = await services.opportunities.get(boss, seeded(mine, "opportunities"))
    assert deal.owner.id == mine.west_manager
    assert (await services.opportunities.get(boss, others.id)).owner.id == mine.manager
    history = await services.contacts.history(boss, contact.id)
    assert history[0].action is AuditAction.ASSIGNED
    await uow.rollback()

    notices = await inbox(app_engine, west_manager(mine))
    assert {n.target.id for n in notices if n.target} == {mine.customer, contact.id, deal.id}
    assert len(notices) == 3 and all(n.target and n.target.visible for n in notices)


async def test_cust_07_a_manager_s_own_scope_reaches_every_record_that_must_move(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], manager(tenants[0])
    uow, services = await begin(app_engine, ctx)
    customer = await services.customers.get(ctx, mine.customer)
    data = CustomerAssign(owner_id=mine.manager, expected_updated_at=customer.updated_at)
    await services.customers.assign(ctx, mine.customer, data)
    await uow.commit()

    uow, _ = await begin(app_engine, ctx)
    owners = await uow.session.execute(
        select(Opportunity.owner_id).where(Opportunity.customer_id == mine.customer)
    )
    assert set(owners.scalars()) == {mine.manager}
    await uow.rollback()


async def test_org_04_every_open_record_of_a_user_moves_in_one_transaction(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, west = tenants[0], admin(tenants[0]), west_manager(tenants[0])
    uow, services = await begin(app_engine, boss)
    types = ["lead", "customer", "contact", "opportunity"]
    request = ReassignRecords.model_validate(
        {"to_user_id": mine.west_manager, "record_types": types}
    )
    await services.users.request_reassignment(boss, mine.executive, request)
    await uow.commit()

    uow, services = await begin(app_engine, west)
    owners = {
        (await services.customers.get_ref(west, mine.customer)).owner_id,
        (await services.contacts.get_ref(west, seeded(mine, "contacts"))).owner_id,
        (await services.opportunities.get_ref(west, seeded(mine, "opportunities"))).owner_id,
    }
    assert owners == {mine.west_manager}
    await uow.rollback()
    assert len(await inbox(app_engine, west)) == 3


async def test_leads_are_assigned_in_bulk_and_notified(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    change = BulkLeadChange(action=BulkLeadAction.ASSIGN, owner_id=mine.executive)
    result = await services.leads.bulk_update(boss, [mine.lead, tenants[1].lead], change)
    await uow.commit()

    assert (result.updated, result.failed) == (1, 1)  # the other tenant's lead is not found
    (notice,) = await inbox(app_engine, executive(mine))
    assert notice.target is not None and notice.target.id == mine.lead


async def test_r_5_a_failing_handler_rolls_the_assignment_back(
    app_engine: AsyncEngine, tenants: Tenants, monkeypatch: pytest.MonkeyPatch
) -> None:
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)

    async def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("broken")

    monkeypatch.setattr(type(services.notifications), "notify_assigned", broken)
    customer = await services.customers.get(boss, mine.customer)
    data = CustomerAssign(owner_id=mine.west_manager, expected_updated_at=customer.updated_at)
    await services.customers.assign(boss, mine.customer, data)
    with pytest.raises(RuntimeError, match="broken"):
        await uow.commit()
    monkeypatch.undo()

    uow, services = await begin(app_engine, boss)
    assert await services.customers.get(boss, mine.customer) == customer
    deal = await services.opportunities.get(boss, seeded(mine, "opportunities"))
    assert deal.owner.id == mine.executive
    filters = AuditFilter(record_types=frozenset({RecordType.CUSTOMER}))
    assert (await services.audit.search(boss, filters, PageRequest())).total_items == 0
    await uow.rollback()
    assert await inbox(app_engine, west_manager(mine)) == []


# ---------------------------------------------------------------- concurrent changes


async def test_two_changes_of_one_record_do_not_both_succeed(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The second waits for the first one's lock, re-reads the row and finds it changed."""
    mine, ctx, boss = tenants[0], executive(tenants[0]), admin(tenants[0])
    first, first_services = await begin(app_engine, ctx)
    second, second_services = await begin(engine_for("crm_worker"), boss)
    seen = (await second_services.leads.get(boss, mine.lead)).updated_at

    await first_services.leads.assign(ctx, mine.lead, mine.executive, seen)
    waiting = asyncio.create_task(
        second_services.leads.assign(boss, mine.lead, mine.west_manager, seen)
    )
    await asyncio.sleep(0.3)
    assert not waiting.done()
    await first.commit()

    with pytest.raises(StaleRecord):
        await waiting
    await second.rollback()
    uow, services = await begin(app_engine, ctx)
    lead = await services.leads.get(ctx, mine.lead)
    assert lead.owner is not None and lead.owner.id == mine.executive
    await uow.rollback()


async def test_the_scope_is_checked_again_after_the_lock(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The record leaves the manager's team while the manager waits: it is not found."""
    mine, ctx, boss = tenants[0], manager(tenants[0]), admin(tenants[0])
    deal_id = seeded(mine, "opportunities")
    first, first_services = await begin(app_engine, boss)
    second, second_services = await begin(engine_for("crm_worker"), ctx)
    seen = (await second_services.opportunities.get(ctx, deal_id)).updated_at

    away = OpportunityAssign(owner_id=mine.west_manager, expected_updated_at=seen)
    await first_services.opportunities.assign(boss, deal_id, away)
    to_me = OpportunityAssign(owner_id=mine.manager, expected_updated_at=seen)
    waiting = asyncio.create_task(second_services.opportunities.assign(ctx, deal_id, to_me))
    await asyncio.sleep(0.3)
    assert not waiting.done()
    await first.commit()

    with pytest.raises(NotFound):
        await waiting
    await second.rollback()


async def test_the_cust_07_cascade_holds_its_rows_until_the_end(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    moved = await services.opportunities.reassign_open_for_customer(
        boss, mine.customer, mine.executive, mine.west_manager
    )
    assert moved == 1

    second, second_services = await begin(engine_for("crm_worker"), boss)
    await second.session.execute(text("SET LOCAL lock_timeout = '300ms'"))
    with pytest.raises(DBAPIError) as error:
        await second_services.opportunities.archive(boss, seeded(mine, "opportunities"))
    assert sqlstate(error.value) == LOCK_NOT_AVAILABLE
    await second.rollback()
    await uow.rollback()


async def test_aud_11_the_archive_waits_for_a_deal_being_created(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The new deal's foreign key holds the customer, so the check cannot miss the deal."""
    mine, boss = tenants[0], admin(tenants[0])
    customer = await customer_for(app_engine, boss, "Globex")
    uow, services = await begin(app_engine, boss)
    await services.opportunities.create(boss, new_deal(mine, customer.id))

    second, second_services = await begin(engine_for("crm_worker"), boss)
    waiting = asyncio.create_task(second_services.customers.archive(boss, customer.id))
    await asyncio.sleep(0.3)
    assert not waiting.done()
    await uow.commit()

    with pytest.raises(OpenOpportunities):
        await waiting
    await second.rollback()


class StoppedClock:
    at = datetime.now(UTC)

    def now(self) -> datetime:
        return self.at


async def test_two_changes_in_one_clock_tick_keep_the_time_given_to_the_client(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """``onupdate=now()`` must not replace an ``updated_at`` that happens to be the same."""
    mine, boss = tenants[0], admin(tenants[0])
    uow = make_uow(app_engine, build_event_bus())
    await uow.begin(boss.organization_id, boss.user_id)
    services = ServiceContainer(uow, make_settings(), clock=StoppedClock())
    uow.bind(boss, services)
    ids = {t: seeded(mine, t) for t in ("leads", "customers", "contacts", "opportunities")}
    for table, record_id in ids.items():
        service: Any = getattr(services, table)
        if table == "customers":  # it has an open opportunity
            view = await service.get(boss, record_id)
            for name in ("One", "Two"):
                edit = CustomerUpdate(name=name, expected_updated_at=view.updated_at)
                view, _warnings = await service.update(boss, record_id, edit, view.updated_at)
        else:
            await service.archive(boss, record_id)
            await service.restore(boss, record_id)
    await uow.commit()

    uow, services = await begin(app_engine, boss)
    for table, record_id in ids.items():
        stored = await getattr(services, table).get(boss, record_id)
        assert stored.updated_at == StoppedClock.at, table
    await uow.rollback()


# ---------------------------------------------------------------- linked records


async def test_vis_09_a_hidden_customer_is_named_but_cannot_be_opened_or_linked(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, west = tenants[0], west_manager(tenants[0])
    deal = await deal_for(app_engine, admin(mine), mine, mine.customer, owner_id=mine.west_manager)

    uow, services = await begin(app_engine, west)
    seen = await services.opportunities.get(west, deal.id)
    assert seen.customer is not None
    assert (seen.customer.label, seen.customer.visible) == ("Acme Ltd", False)
    reads: tuple[Any, ...] = (
        services.customers.get,
        services.customers.history,
        services.customers.owner_of,
    )
    for read in reads:
        with pytest.raises(NotFound):
            await read(west, mine.customer)
    page = await services.customers.list(west, CustomerFilter(), PageRequest(), BY)
    assert page.total_items == 0

    answers = set()
    for asked in (mine.customer, tenants[1].customer, uuid4()):
        with pytest.raises(NotFound) as error:
            await services.contacts.create(west, person(asked))
        answers.add((str(error.value), tuple(error.value.details)))
    assert len(answers) == 1  # hidden, of another organization, not existing: the same answer
    await uow.rollback()


async def test_hidden_records_are_checked_but_not_described(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """AUD-11 over a deal of another team, asked by a manager who cannot see it."""
    mine, boss, ctx = tenants[0], admin(tenants[0]), manager(tenants[0])
    customer = await customer_for(app_engine, ctx, "Globex")
    hidden = await deal_for(
        app_engine, boss, mine, customer.id, name="Secret", owner_id=mine.west_manager
    )

    uow, services = await begin(app_engine, ctx)
    with pytest.raises(NotFound):
        await services.opportunities.get(ctx, hidden.id)
    assert await services.opportunities.has_open_for_customer(ctx, customer.id) is True
    contact_id = seeded(mine, "contacts")
    assert not await services.contacts.belongs_to_customer(ctx, contact_id, customer.id)
    await uow.rollback()
    uow, services = await begin(app_engine, boss)
    with pytest.raises(OpenOpportunities) as error:
        await services.customers.archive(boss, customer.id)
    assert "Secret" not in str(error.value) and not error.value.details
    await uow.rollback()


async def test_rls_stops_a_linked_purpose_at_the_organization(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Even a scope forged for the other tenant finds nothing: the database filters again."""
    mine, other = tenants
    uow, services = await begin(app_engine, admin(mine))
    session = uow.session
    cases: tuple[tuple[Any, Any, str], ...] = (
        (SqlCustomerRepository(session), services.customers, "customers"),
        (SqlContactRepository(session), services.contacts, "contacts"),
        (SqlLeadRepository(session), services.leads, "leads"),
        (SqlOpportunityRepository(session), services.opportunities, "opportunities"),
    )
    own = OrgScope(mine.id, OrgScopePurpose.LINKED_RECORD_LABEL)
    forged = OrgScope(other.id, OrgScopePurpose.LINKED_RECORD_LABEL)
    for repository, service, table in cases:
        assert await repository.label_of(own, seeded(mine, table)) is not None
        assert await repository.label_of(own, seeded(other, table)) is None
        assert await repository.label_of(forged, seeded(other, table)) is None
        with pytest.raises(NotFound):
            await service.link(admin(mine), seeded(other, table))

    deals = SqlOpportunityRepository(session)
    for organization, expected in ((mine, True), (other, False)):
        scope = OrgScope(organization.id, OrgScopePurpose.LINKED_RECORD_INTEGRITY)
        assert await deals.has_open_for_customer(scope, organization.customer) is expected
    await uow.rollback()


async def test_the_database_refuses_a_link_to_another_organization(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Below the services: a contact row that names the other tenant's customer."""
    mine, other = tenants
    uow, _ = await begin(app_engine, admin(mine))
    uow.session.add(
        Contact(
            organization_id=mine.id,
            id=uuid4(),
            first_name="A",
            last_name="B",
            email="a@example.com",
            customer_id=other.customer,
            owner_id=mine.admin,
            created_by=mine.admin,
        )
    )
    with pytest.raises(IntegrityError):
        await uow.session.flush()
    await uow.rollback()


async def test_oq_3_a_contact_of_a_deal_cannot_change_customer(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], executive(tenants[0])
    uow, services = await begin(app_engine, ctx)
    contact, _ = await services.contacts.create(ctx, person(mine.customer))
    await uow.commit()
    await deal_for(app_engine, ctx, mine, mine.customer, primary_contact_id=contact.id)

    uow, services = await begin(app_engine, ctx)
    leave = ContactUpdate(customer_id=None, expected_updated_at=contact.updated_at)
    with pytest.raises(ValidationFailed) as error:
        await services.contacts.update(ctx, contact.id, leave, contact.updated_at)
    assert [d.code for d in error.value.details] == ["contact_in_use_by_opportunity"]
    await uow.rollback()


# ---------------------------------------------------------------- visibility, notifications


async def test_t_iso_04_each_role_lists_exactly_its_records(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine = tenants[0]
    owned = {seeded(mine, t) for t in ("customers", "contacts", "opportunities")}
    viewer = user_context(Role.VIEWER, user_id=mine.former, organization_id=mine.id)
    for ctx, expected in (
        (admin(mine), owned | {mine.lead}),
        (manager(mine), owned | {mine.lead}),
        (executive(mine), owned | {mine.lead}),
        (viewer, owned | {mine.lead}),
        (west_manager(mine), {mine.lead}),  # unassigned leads only
    ):
        uow, services = await begin(app_engine, ctx)
        pages: list[Any] = [
            await services.customers.list(ctx, CustomerFilter(), PageRequest(), BY),
            await services.contacts.list(ctx, ContactFilter(), PageRequest(), BY),
            await services.opportunities.list(ctx, OpportunityFilter(), PageRequest(), BY),
            await services.leads.list(ctx, LeadFilter(), PageRequest(), BY),
        ]
        assert {item.id for page in pages for item in page.items} == expected
        await uow.rollback()


async def test_notifications_reach_one_recipient_and_lose_hidden_names(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, west = tenants[0], admin(tenants[0]), west_manager(tenants[0])
    contact_id = seeded(mine, "contacts")
    for owner in (mine.west_manager, mine.manager):
        uow, services = await begin(app_engine, boss)
        contact = await services.contacts.get(boss, contact_id)
        data = ContactAssign(owner_id=owner, expected_updated_at=contact.updated_at)
        await services.contacts.assign(boss, contact_id, data)
        await uow.commit()

    (hidden,) = await inbox(app_engine, west)  # the contact moved on to the manager
    assert hidden.target is not None
    assert (hidden.target.visible, hidden.target.label) == (False, None)
    (shown,) = await inbox(app_engine, manager(mine))
    assert shown.target is not None and shown.target.label == "Cara Acme"
    assert await inbox(app_engine, executive(mine)) == []

    for ctx in (boss, manager(mine), admin(tenants[1])):
        uow, services = await begin(app_engine, ctx)
        with pytest.raises(NotFound):
            await services.notifications.mark_read(ctx, hidden.id)
        await services.notifications.mark_all_read(ctx)
        await uow.commit()
    uow, services = await begin(app_engine, west)
    assert await services.notifications.unread_count(west) == 1
    await services.notifications.mark_read(west, hidden.id)
    assert await services.notifications.unread_count(west) == 0
    await uow.commit()


# ---------------------------------------------------------------- reporting


async def test_lead_pipeline_and_task_reports_run(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """RB-03 option (a): the work module is in service, so the dashboard counts tasks."""
    mine, ctx = tenants[0], executive(tenants[0])
    uow, services = await begin(app_engine, ctx)
    deal = await services.opportunities.get(ctx, seeded(mine, "opportunities"))
    to_won = StageMove(stage_id=mine.won_stage, expected_updated_at=deal.updated_at)
    await services.opportunities.move_stage(ctx, deal.id, to_won)

    leads = await services.reporting.lead_report(ctx, RangeName.THIS_MONTH)
    assert leads.total == 1
    pipeline = await services.reporting.pipeline_report(ctx, RangeName.THIS_MONTH)
    assert [(o.user.id, o.won_count) for o in pipeline.by_owner] == [(mine.executive, 1)]
    before = (await services.reporting.dashboard(ctx, RangeName.THIS_MONTH)).metrics
    await services.tasks.create(ctx, todo())
    after = (await services.reporting.dashboard(ctx, RangeName.THIS_MONTH)).metrics
    assert after.pending_tasks == before.pending_tasks + 1
    assert after.overdue_follow_ups == before.overdue_follow_ups
    await uow.rollback()


# ---------------------------------------------------------------- work (RB-03 option (a))

DUE = datetime(2027, 1, 15, 9, 0, tzinfo=UTC)


def todo(related: tuple[str, UUID] | None = None, **extra: object) -> TaskCreate:
    data: dict[str, object] = {"title": "Follow up", "due_at": DUE}
    if related is not None:
        data["related"] = {"type": related[0], "id": str(related[1])}
    data.update(extra)
    return TaskCreate.model_validate(data)


def note(kind: str, record_id: UUID) -> ActivityCreate:
    return ActivityCreate.model_validate(
        {
            "type": "note",
            "subject": "Spoke to them",
            "related": {"type": kind, "id": str(record_id)},
        }
    )


async def stored_owner(
    engine: AsyncEngine, tenant: Tenant, model: type[Task] | type[Activity], record_id: UUID
) -> UUID | None:
    """``related_owner_id`` as PostgreSQL holds it, read as ``crm_app`` under RLS."""
    uow, _ = await begin(engine, admin(tenant))
    statement = select(model.related_owner_id).where(model.id == record_id)
    value: UUID | None = (await uow.session.execute(statement)).scalar_one()
    await uow.rollback()
    return value


async def task_ids(engine: AsyncEngine, ctx: RequestContext) -> set[UUID]:
    uow, services = await begin(engine, ctx)
    page = await services.tasks.list(
        ctx, TaskFilter(), PageRequest(page_size=100), SortSpec("due_at")
    )
    await uow.rollback()
    return {t.id for t in page.items}


async def test_work_a_task_is_created_listed_completed_and_reassigned(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, rep = tenants[0], manager(tenants[0]), executive(tenants[0])
    uow, services = await begin(app_engine, boss)
    created = await services.tasks.create(
        boss, todo(("customer", mine.customer), assignee_id=mine.executive)
    )
    await uow.commit()
    assert await stored_owner(app_engine, mine, Task, created.id) == mine.executive
    assert created.id in await task_ids(app_engine, rep)

    uow, services = await begin(app_engine, rep)
    done = await services.tasks.update(
        rep,
        created.id,
        TaskUpdate(status=TaskStatus.COMPLETED, expected_updated_at=created.updated_at),
        created.updated_at,
    )
    await uow.commit()
    assert done.status is TaskStatus.COMPLETED and done.completed_at is not None

    uow, services = await begin(app_engine, boss)
    moved = await services.tasks.update(
        boss,
        created.id,
        TaskUpdate(assignee_id=mine.manager, expected_updated_at=done.updated_at),
        done.updated_at,
    )
    await uow.commit()
    assert moved.assignee.id == mine.manager
    assert await stored_owner(app_engine, mine, Task, created.id) == mine.executive
    filters = AuditFilter(record_types=frozenset({RecordType.TASK}))
    uow, services = await begin(app_engine, admin(mine))
    assert (await services.audit.search(admin(mine), filters, PageRequest())).total_items == 1
    await uow.rollback()


async def test_work_activities_store_the_owner_of_leads_customers_and_opportunities(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss = tenants[0], admin(tenants[0])
    deal = seeded(mine, "opportunities")
    uow, services = await begin(app_engine, boss)
    on_lead = (await services.activities.log(boss, note("lead", mine.lead))).activity
    on_customer = (await services.activities.log(boss, note("customer", mine.customer))).activity
    on_deal = (await services.activities.log(boss, note("opportunity", deal))).activity
    await uow.commit()

    assert await stored_owner(app_engine, mine, Activity, on_lead.id) is None  # unassigned lead
    assert await stored_owner(app_engine, mine, Activity, on_customer.id) == mine.executive
    assert await stored_owner(app_engine, mine, Activity, on_deal.id) == mine.executive
    uow, services = await begin(app_engine, executive(mine))
    timeline = await services.activities.recent(executive(mine), 50)
    assert {on_lead.id, on_customer.id, on_deal.id} <= {a.id for a in timeline}
    await uow.rollback()


async def test_work_an_owner_change_moves_visibility_in_the_same_transaction(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, rep = tenants[0], admin(tenants[0]), executive(tenants[0])
    west = west_manager(mine)
    deal = seeded(mine, "opportunities")
    uow, services = await begin(app_engine, rep)
    task = await services.tasks.create(rep, todo(("opportunity", deal)))
    activity = (await services.activities.log(rep, note("opportunity", deal))).activity
    await uow.commit()
    assert task.id not in await task_ids(app_engine, west)

    uow, services = await begin(app_engine, boss)
    current = await services.opportunities.get(boss, deal)
    await services.opportunities.assign(
        boss,
        deal,
        OpportunityAssign(owner_id=mine.west_manager, expected_updated_at=current.updated_at),
    )
    await uow.commit()

    assert await stored_owner(app_engine, mine, Task, task.id) == mine.west_manager
    assert await stored_owner(app_engine, mine, Activity, activity.id) == mine.west_manager
    assert task.id in await task_ids(app_engine, west)  # path 1: West's deal now
    assert task.id in await task_ids(app_engine, rep)  # path 2: still assigned to the rep
    uow, services = await begin(app_engine, west)
    assert (await services.activities.get(west, activity.id)).id == activity.id
    await uow.rollback()
    uow, services = await begin(app_engine, rep)
    with pytest.raises(NotFound):  # activities follow the record only (path 3)
        await services.activities.get(rep, activity.id)
    await uow.rollback()


async def make_stale(
    engine: AsyncEngine, tenant: Tenant, model: type[Task] | type[Activity], record_id: UUID
) -> None:
    """Break the L1-2 invariant on purpose: store the West manager as the related owner, which
    the North manager cannot see. As ``crm_app`` under RLS, an Org Admin context."""
    uow, _ = await begin(engine, admin(tenant))
    await uow.session.execute(
        update(model).where(model.id == record_id).values(related_owner_id=tenant.west_manager)
    )
    await uow.commit()


async def reassign_customer(
    engine: AsyncEngine, ctx: RequestContext, tenant: Tenant, to: UUID
) -> None:
    uow, services = await begin(engine, ctx)
    customer = await services.customers.get(ctx, tenant.customer)
    data = CustomerAssign(
        owner_id=to, reassign_linked=False, expected_updated_at=customer.updated_at
    )
    await services.customers.assign(ctx, tenant.customer, data)
    await uow.commit()


async def customer_owner(engine: AsyncEngine, tenant: Tenant) -> UUID:
    uow, services = await begin(engine, admin(tenant))
    owner: UUID = (await services.customers.get(admin(tenant), tenant.customer)).owner.id
    await uow.rollback()
    return owner


async def test_work_a_hidden_stale_task_rolls_the_owner_change_back(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Decision B: the manager's conditional UPDATE cannot see the stale task; the yes-or-no
    integrity check finds it and the whole reassignment rolls back. Nothing names the row."""
    mine, boss, north = tenants[0], admin(tenants[0]), manager(tenants[0])
    uow, services = await begin(app_engine, boss)
    visible = await services.tasks.create(boss, todo(("customer", mine.customer)))
    stale = await services.tasks.create(
        boss, todo(("customer", mine.customer), assignee_id=mine.west_manager)
    )
    await uow.commit()
    await make_stale(app_engine, mine, Task, stale.id)

    with pytest.raises(RelatedOwnerOutOfSync) as error:
        await reassign_customer(app_engine, north, mine, mine.manager)
    assert str(stale.id) not in str(error.value)
    assert str(mine.west_manager) not in str(error.value)

    assert await customer_owner(app_engine, mine) == mine.executive
    assert await stored_owner(app_engine, mine, Task, visible.id) == mine.executive
    assert await stored_owner(app_engine, mine, Task, stale.id) == mine.west_manager
    uow, services = await begin(app_engine, boss)
    filters = AuditFilter(record_types=frozenset({RecordType.CUSTOMER}))
    assert (await services.audit.search(boss, filters, PageRequest())).total_items == 0
    await uow.rollback()


async def test_work_a_hidden_stale_activity_rolls_the_owner_change_back(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, north = tenants[0], admin(tenants[0]), manager(tenants[0])
    uow, services = await begin(app_engine, boss)
    stale = (await services.activities.log(boss, note("customer", mine.customer))).activity
    await uow.commit()
    await make_stale(app_engine, mine, Activity, stale.id)

    with pytest.raises(RelatedOwnerOutOfSync):
        await reassign_customer(app_engine, north, mine, mine.manager)

    assert await customer_owner(app_engine, mine) == mine.executive
    assert await stored_owner(app_engine, mine, Activity, stale.id) == mine.west_manager


async def test_work_an_org_admin_reaches_and_repairs_every_linked_row(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    stale = await services.tasks.create(
        boss, todo(("customer", mine.customer), assignee_id=mine.west_manager)
    )
    await uow.commit()
    await make_stale(app_engine, mine, Task, stale.id)

    await reassign_customer(app_engine, boss, mine, mine.manager)

    assert await stored_owner(app_engine, mine, Task, stale.id) == mine.manager


# ---------------------------------------------------------------- work: concurrent changes


async def test_work_a_task_moved_to_another_customer_while_the_sync_waits_is_skipped(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The edit holds the task row; the sync's UPDATE waits, then PostgreSQL re-evaluates its
    WHERE on the new row version: the task no longer links the customer and is not touched."""
    mine, boss = tenants[0], admin(tenants[0])
    other = await customer_for(app_engine, boss, "Other Ltd", owner_id=mine.west_manager)
    uow, services = await begin(app_engine, boss)
    moving = await services.tasks.create(boss, todo(("customer", mine.customer)))
    await uow.commit()

    edit, edit_services = await begin(engine_for("crm_worker"), boss)
    to_other = TaskUpdate.model_validate(
        {
            "related": {"type": "customer", "id": str(other.id)},
            "expected_updated_at": moving.updated_at.isoformat(),
        }
    )
    await edit_services.tasks.update(boss, moving.id, to_other, moving.updated_at)
    await edit.session.flush()  # the row is locked by the edit

    sync, sync_services = await begin(app_engine, boss)
    customer = await sync_services.customers.get(boss, mine.customer)
    data = CustomerAssign(
        owner_id=mine.manager, reassign_linked=False, expected_updated_at=customer.updated_at
    )
    await sync_services.customers.assign(boss, mine.customer, data)
    waiting = asyncio.ensure_future(sync.commit())  # the handlers run here (R-5)
    try:
        await asyncio.sleep(0.3)
        assert not waiting.done()
    finally:  # the edit always ends and the sync's commit always finishes
        await edit.commit()
        await waiting

    assert await customer_owner(app_engine, mine) == mine.manager
    assert await stored_owner(app_engine, mine, Task, moving.id) == mine.west_manager


async def test_work_an_activity_cannot_be_moved_so_the_sync_never_races_a_move(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Revision 0007 grants no UPDATE on an activity's related-record columns (LLD 2.5.5):
    the move is refused by PostgreSQL, and the sync then stores the new owner."""
    mine, boss = tenants[0], admin(tenants[0])
    other = await customer_for(app_engine, boss, "Other Ltd", owner_id=mine.west_manager)
    uow, services = await begin(app_engine, boss)
    activity = (await services.activities.log(boss, note("customer", mine.customer))).activity
    await uow.commit()

    move, _ = await begin(engine_for("crm_worker"), boss)
    with pytest.raises(DBAPIError) as error:
        await move.session.execute(
            update(Activity).where(Activity.id == activity.id).values(customer_id=other.id)
        )
    assert sqlstate(error.value) == PERMISSION_DENIED
    await move.rollback()

    await reassign_customer(app_engine, boss, mine, mine.manager)
    assert await stored_owner(app_engine, mine, Activity, activity.id) == mine.manager


async def test_work_concurrent_edits_are_not_overwritten_by_the_sync(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The sync writes ``related_owner_id`` only (``updated_at`` keeps the row's own value):
    the edit's title, status and timestamp survive, and the owner is the new one."""
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    task = await services.tasks.create(boss, todo(("customer", mine.customer)))
    activity = (await services.activities.log(boss, note("customer", mine.customer))).activity
    await uow.commit()

    edit, edit_services = await begin(engine_for("crm_worker"), boss)
    renamed = await edit_services.tasks.update(
        boss,
        task.id,
        TaskUpdate(
            title="Renamed", status=TaskStatus.IN_PROGRESS, expected_updated_at=task.updated_at
        ),
        task.updated_at,
    )
    reworded = await edit_services.activities.update(
        boss,
        activity.id,
        ActivityUpdate(subject="Reworded", expected_updated_at=activity.updated_at),
        activity.updated_at,
    )
    await edit.session.flush()

    sync, sync_services = await begin(app_engine, boss)
    customer = await sync_services.customers.get(boss, mine.customer)
    data = CustomerAssign(
        owner_id=mine.manager, reassign_linked=False, expected_updated_at=customer.updated_at
    )
    await sync_services.customers.assign(boss, mine.customer, data)
    waiting = asyncio.ensure_future(sync.commit())
    try:
        await asyncio.sleep(0.3)
        assert not waiting.done()
    finally:  # the edit always ends and the sync's commit always finishes
        await edit.commit()
        await waiting

    uow, services = await begin(app_engine, boss)
    after_task = await services.tasks.get(boss, task.id)
    after_activity = await services.activities.get(boss, activity.id)
    await uow.rollback()
    assert (after_task.title, after_task.status) == ("Renamed", TaskStatus.IN_PROGRESS)
    assert after_task.updated_at == renamed.updated_at
    assert after_activity.subject == "Reworded"
    assert after_activity.updated_at == reworded.updated_at
    assert await stored_owner(app_engine, mine, Task, task.id) == mine.manager
    assert await stored_owner(app_engine, mine, Activity, activity.id) == mine.manager


async def test_work_an_edit_after_the_sync_keeps_its_expected_timestamp(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """A sync is not an edit: a client holding the pre-sync ``updated_at`` is not stale."""
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    task = await services.tasks.create(boss, todo(("customer", mine.customer)))
    await uow.commit()
    await reassign_customer(app_engine, boss, mine, mine.manager)

    uow, services = await begin(app_engine, boss)
    done = await services.tasks.update(
        boss,
        task.id,
        TaskUpdate(status=TaskStatus.COMPLETED, expected_updated_at=task.updated_at),
        task.updated_at,
    )
    await uow.commit()
    assert done.status is TaskStatus.COMPLETED
    assert await stored_owner(app_engine, mine, Task, task.id) == mine.manager


async def test_work_a_failing_owner_sync_rolls_the_owner_change_back(
    app_engine: AsyncEngine, tenants: Tenants, monkeypatch: pytest.MonkeyPatch
) -> None:
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    task = await services.tasks.create(boss, todo(("customer", mine.customer)))
    await uow.commit()

    uow, services = await begin(app_engine, boss)

    async def broken(*args: Any, **kwargs: Any) -> int:
        raise RuntimeError("broken")

    monkeypatch.setattr(type(services.activities), "sync_related_owner", broken)
    customer = await services.customers.get(boss, mine.customer)
    data = CustomerAssign(owner_id=mine.west_manager, expected_updated_at=customer.updated_at)
    await services.customers.assign(boss, mine.customer, data)
    with pytest.raises(RuntimeError, match="broken"):
        await uow.commit()
    monkeypatch.undo()

    uow, services = await begin(app_engine, boss)
    assert (await services.customers.get(boss, mine.customer)).owner.id == mine.executive
    await uow.rollback()
    assert await stored_owner(app_engine, mine, Task, task.id) == mine.executive


async def test_rb_03_a_viewer_without_scope_sees_no_task(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, viewer = tenants[0], admin(tenants[0]), viewer_without_scope(tenants[0])
    uow, services = await begin(app_engine, boss)
    await services.tasks.create(boss, todo(assignee_id=mine.west_manager))
    await uow.commit()

    assert await task_ids(app_engine, viewer) == set()
    uow, services = await begin(app_engine, viewer)
    assert not (await services.tasks.my_tasks(viewer, MyTaskGroup.UPCOMING, PageRequest())).items
    summary = await services.tasks.my_tasks_summary(viewer)
    assert set(summary.model_dump().values()) == {0}
    assert await services.activities.recent(viewer) == []
    await uow.rollback()


async def test_t_iso_tasks_and_activities_stay_in_their_organization(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, theirs = tenants
    uow, services = await begin(app_engine, admin(mine))
    task = await services.tasks.create(admin(mine), todo(("customer", mine.customer)))
    activity = (
        await services.activities.log(admin(mine), note("customer", mine.customer))
    ).activity
    await uow.commit()

    assert task.id not in await task_ids(app_engine, admin(theirs))
    uow, services = await begin(app_engine, admin(theirs))
    with pytest.raises(NotFound):
        await services.tasks.get(admin(theirs), task.id)
    with pytest.raises(NotFound):
        await services.activities.get(admin(theirs), activity.id)
    key = RecordKey(RecordType.CUSTOMER, mine.customer)
    # Mine stores another owner, yet their UPDATE changes nothing and their yes-or-no check
    # answers no: RLS and the organization filter keep both inside their organization.
    assert await services.tasks.sync_related_owner(admin(theirs), key, theirs.admin) == 0
    assert await services.activities.sync_related_owner(admin(theirs), key, theirs.admin) == 0
    await uow.rollback()
    assert await stored_owner(app_engine, mine, Task, task.id) == mine.executive
