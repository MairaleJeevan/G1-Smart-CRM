"""Archive-versus-link races and the lock order of LLD 3.9.1, over two PostgreSQL sessions.

A record that is being linked is locked ``FOR SHARE`` and a record that changes
``FOR UPDATE``, in the order leads, customers, contacts, opportunities. One session is
``crm_app``, the other ``crm_worker`` (the same ``crm_tenant`` grants); nothing here runs as
a superuser.
"""

import asyncio
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from g1crm.api.container import ServiceContainer
from g1crm.modules.customers.repository.models import Contact, Customer
from g1crm.modules.customers.repository.sql import SqlCustomerRepository
from g1crm.modules.customers.service import (
    ContactAssign,
    ContactUpdate,
    CustomerAssign,
    CustomerCreate,
)
from g1crm.modules.leads.repository.models import Lead
from g1crm.modules.leads.repository.sql import SqlLeadRepository
from g1crm.modules.leads.service import (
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
from g1crm.modules.sales.repository.models import Opportunity
from g1crm.modules.sales.repository.sql import SqlOpportunityRepository
from g1crm.modules.sales.service import OpportunityUpdate
from g1crm.shared.context import RequestContext
from g1crm.shared.db.uow import UnitOfWork
from g1crm.shared.errors import G1Error, NotFound, OpenOpportunities, StaleRecord, ValidationFailed
from g1crm.shared.visibility import VisibilityPolicy
from tests.integration.shared.db.conftest import EngineFor
from tests.integration.shared.db.support import REAL_POSTGRES, Tenant, sqlstate
from tests.integration.shared.db.test_crm_services_postgres import (
    CLOSE,
    begin,
    customer_for,
    deal_for,
    new_deal,
    person,
    qualified_lead,
    west_manager,
)
from tests.integration.shared.db.test_organization_repository_postgres import (
    admin,
    executive,
    manager,
)

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

type Tenants = tuple[Tenant, Tenant]
DEADLOCK = "40P01"
LOCK_NOT_AVAILABLE = "55P03"
TABLES = {"leads": Lead, "customers": Customer, "contacts": Contact, "opportunities": Opportunity}


async def waits(awaitable: Awaitable[Any]) -> "asyncio.Task[Any]":
    """Start it on its own session and check that it is blocked by the other one."""
    task = asyncio.ensure_future(awaitable)
    await asyncio.sleep(0.3)
    assert not task.done(), "expected a wait for a lock"
    return task  # type: ignore[return-value]


async def counts(engine: AsyncEngine, ctx: RequestContext) -> dict[str, int]:
    uow, _ = await begin(engine, ctx)
    found = {}
    for name, model in TABLES.items():
        result = await uow.session.execute(select(func.count()).select_from(model))
        found[name] = int(result.scalar_one())
    await uow.rollback()
    return found


# ---------------------------------------------------------------- the links under test


class Scene:
    """Two linkable targets of each kind and one editable record of each linking kind."""

    def __init__(self, engine: AsyncEngine, tenant: Tenant) -> None:
        self.engine, self.tenant, self.boss = engine, tenant, admin(tenant)

    async def build(self) -> "Scene":
        engine, boss = self.engine, self.boss
        self.customer = (await customer_for(engine, boss, "Globex")).id
        uow, services = await begin(engine, boss)
        self.contact = (await services.contacts.create(boss, person()))[0].id
        self.loose = (await services.contacts.create(boss, person()))[0]
        self.lead = (
            await services.leads.create(
                boss,
                LeadCreate(
                    first_name="Ila",
                    last_name="Sen",
                    email="ila@example.com",
                    source=LeadSource.EVENT,
                ),
            )
        )[0]
        await uow.commit()
        self.deal = await deal_for(engine, boss, self.tenant, self.tenant.customer)
        return self

    def target(self, kind: str) -> UUID:
        return {"customers": self.customer, "contacts": self.contact, "leads": self.lead.id}[kind]


async def deal_to_customer(s: ServiceContainer, x: Scene) -> Any:
    return await s.opportunities.create(x.boss, new_deal(x.tenant, x.customer))


async def moved_deal_to_customer(s: ServiceContainer, x: Scene) -> Any:
    data = OpportunityUpdate(customer_id=x.customer, expected_updated_at=x.deal.updated_at)
    return await s.opportunities.update(x.boss, x.deal.id, data, x.deal.updated_at)


async def contact_to_customer(s: ServiceContainer, x: Scene) -> Any:
    return await s.contacts.create(x.boss, person(x.customer))


async def moved_contact_to_customer(s: ServiceContainer, x: Scene) -> Any:
    data = ContactUpdate(customer_id=x.customer, expected_updated_at=x.loose.updated_at)
    return await s.contacts.update(x.boss, x.loose.id, data, x.loose.updated_at)


async def lead_to_customer(s: ServiceContainer, x: Scene) -> Any:
    data = LeadUpdate(customer_id=x.customer, expected_updated_at=x.lead.updated_at)
    return await s.leads.update(x.boss, x.lead.id, data, x.lead.updated_at)


async def deal_to_contact(s: ServiceContainer, x: Scene) -> Any:
    data = new_deal(x.tenant, x.customer, customer_id=None, primary_contact_id=x.contact)
    return await s.opportunities.create(x.boss, data)


async def deal_to_lead(s: ServiceContainer, x: Scene) -> Any:
    data = new_deal(x.tenant, x.customer, associated_lead_id=x.lead.id)
    return await s.opportunities.create(x.boss, data)


LINKS: dict[str, tuple[str, Callable[[ServiceContainer, Scene], Awaitable[Any]]]] = {
    "deal.create-customer": ("customers", deal_to_customer),
    "deal.update-customer": ("customers", moved_deal_to_customer),
    "contact.create-customer": ("customers", contact_to_customer),
    "contact.update-customer": ("customers", moved_contact_to_customer),
    "lead.update-customer": ("customers", lead_to_customer),
    "deal.create-contact": ("contacts", deal_to_contact),
    "deal.create-lead": ("leads", deal_to_lead),
}


# ---------------------------------------------------------------- archive first


@pytest.mark.parametrize("link", sorted(LINKS))
async def test_cust_06_a_link_waits_for_the_archive_and_is_refused(
    link: str, engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    kind, use = LINKS[link]
    scene, worker = await Scene(app_engine, tenants[0]).build(), engine_for("crm_worker")
    boss, before = scene.boss, await counts(app_engine, scene.boss)

    first, services = await begin(app_engine, boss)
    await getattr(services, kind).archive(boss, scene.target(kind))
    second, second_services = await begin(worker, boss)
    waiting = await waits(use(second_services, scene))
    await first.commit()

    with pytest.raises(ValidationFailed) as error:
        await waiting
    assert [d.code for d in error.value.details] == ["linked_record_archived"]
    await second.rollback()
    assert await counts(app_engine, boss) == before

    # A retry is refused in the same way, without a wait, until the record is restored.
    again, services = await begin(worker, boss)
    with pytest.raises(ValidationFailed) as error:
        await use(services, scene)
    assert [d.code for d in error.value.details] == ["linked_record_archived"]
    await again.rollback()
    uow, services = await begin(app_engine, boss)
    await getattr(services, kind).restore(boss, scene.target(kind))
    await uow.commit()
    retry, services = await begin(worker, boss)
    assert await use(services, scene)
    await retry.commit()


@pytest.mark.parametrize("link", sorted(LINKS))
async def test_a_link_goes_through_when_the_archive_is_rolled_back(
    link: str, engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    kind, use = LINKS[link]
    scene = await Scene(app_engine, tenants[0]).build()
    first, services = await begin(app_engine, scene.boss)
    await getattr(services, kind).archive(scene.boss, scene.target(kind))
    second, second_services = await begin(engine_for("crm_worker"), scene.boss)
    waiting = await waits(use(second_services, scene))

    await first.rollback()

    assert await waiting
    await second.commit()


async def test_lead_12_a_conversion_is_refused_whole_when_its_customer_is_archived(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss = tenants[0], admin(tenants[0])
    lead = await qualified_lead(app_engine, boss)
    customer = await customer_for(app_engine, boss, "Globex")
    before = await counts(app_engine, boss)
    request = converting(mine, lead.updated_at, customer.id)

    first, services = await begin(app_engine, boss)
    await services.customers.archive(boss, customer.id)
    second, second_services = await begin(engine_for("crm_worker"), boss)
    waiting = await waits(second_services.leads.convert(boss, lead.id, request))
    await first.commit()
    with pytest.raises(ValidationFailed) as error:
        await waiting
    assert [d.code for d in error.value.details] == ["linked_record_archived"]
    await second.rollback()

    assert await counts(app_engine, boss) == before
    uow, services = await begin(app_engine, boss)
    assert (await services.leads.get(boss, lead.id)).status is LeadStatus.QUALIFIED
    await services.customers.restore(boss, customer.id)
    result = await services.leads.convert(boss, lead.id, request)  # the same request, again
    assert result.lead.status is LeadStatus.CONVERTED
    await uow.commit()


def converting(mine: Tenant, updated_at: Any, customer: UUID) -> ConversionRequest:
    return ConversionRequest(
        customer=ConversionCustomer(action=CustomerAction.LINK, customer_id=customer),
        contact=ConversionContact(action=ContactAction.CREATE, new=person()),
        opportunity=ConversionOpportunity(
            create=True,
            name="Rollout",
            value=Decimal("5.00"),
            stage_id=mine.open_stage,
            expected_close_date=CLOSE,
        ),
        expected_updated_at=updated_at,
    )


# ---------------------------------------------------------------- link first


async def test_aud_11_an_archive_waits_for_the_link_and_sees_its_result(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    scene, worker = await Scene(app_engine, tenants[0]).build(), engine_for("crm_worker")
    boss = scene.boss
    for commit in (False, True):
        first, services = await begin(app_engine, boss)
        await moved_deal_to_customer(services, scene)
        second, second_services = await begin(worker, boss)
        waiting = await waits(second_services.customers.archive(boss, scene.customer))
        if commit:
            await first.commit()
            with pytest.raises(OpenOpportunities):
                await waiting
        else:
            await first.rollback()
            assert (await waiting).archived
        await second.rollback()


async def test_two_links_to_one_customer_do_not_wait_for_each_other(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    scene = await Scene(app_engine, tenants[0]).build()
    first, services = await begin(app_engine, scene.boss)
    second, second_services = await begin(engine_for("crm_worker"), scene.boss)
    await second.session.execute(text("SET LOCAL lock_timeout = '300ms'"))

    await deal_to_customer(services, scene)
    await contact_to_customer(second_services, scene)

    await second.commit()
    await first.commit()


# ---------------------------------------------------------------- checked again after the wait


async def test_vis_10_a_customer_that_leaves_the_scope_is_not_linked(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, ctx = tenants[0], admin(tenants[0]), manager(tenants[0])
    first, services = await begin(app_engine, boss)
    customer = await services.customers.get(boss, mine.customer)
    away = CustomerAssign(owner_id=mine.west_manager, expected_updated_at=customer.updated_at)
    await services.customers.assign(boss, mine.customer, away)

    second, second_services = await begin(engine_for("crm_worker"), ctx)
    waiting = await waits(second_services.opportunities.create(ctx, new_deal(mine, mine.customer)))
    await first.commit()

    with pytest.raises(NotFound) as error:
        await waiting
    assert [d.code for d in error.value.details] == ["not_found"]
    await second.rollback()


@pytest.mark.parametrize("hidden", [False, True])
async def test_frd_3_8_a_contact_that_moves_away_is_not_linked_with_its_old_customer(
    hidden: bool, engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """``hidden``: the caller changes only the customer of a deal whose contact they cannot
    see. The yes-or-no check locks that contact too, and names nothing."""
    mine, boss, ctx = tenants[0], admin(tenants[0]), executive(tenants[0])
    worker = engine_for("crm_worker")
    target = await customer_for(app_engine, ctx, "Globex")
    uow, services = await begin(app_engine, boss)
    contact, _ = await services.contacts.create(boss, person(target.id))
    await uow.commit()
    if hidden:
        # A deal with the contact alone: naming the customer later must match the contact.
        data = {"customer_id": None, "primary_contact_id": contact.id, "owner_id": mine.executive}
    else:
        contact = await give_contact(app_engine, boss, contact, mine.executive)
        data = {"owner_id": mine.executive}
    deal = await deal_for(app_engine, boss, mine, mine.customer, **data)

    first, services = await begin(app_engine, boss)
    away = ContactUpdate(customer_id=None, expected_updated_at=contact.updated_at)
    await services.contacts.update(boss, contact.id, away, contact.updated_at)

    second, second_services = await begin(worker, ctx)
    links: dict[str, Any] = {"customer_id": target.id}
    if not hidden:
        links["primary_contact_id"] = contact.id
    change = OpportunityUpdate(**links, expected_updated_at=deal.updated_at)
    waiting = await waits(
        second_services.opportunities.update(ctx, deal.id, change, deal.updated_at)
    )
    await first.commit()

    with pytest.raises(ValidationFailed) as error:
        await waiting
    assert [d.code for d in error.value.details] == ["contact_not_of_customer"]
    assert "Uma" not in str(error.value)
    await second.rollback()


async def give_contact(engine: AsyncEngine, boss: RequestContext, contact: Any, owner: UUID) -> Any:
    uow, services = await begin(engine, boss)
    data = ContactAssign(owner_id=owner, expected_updated_at=contact.updated_at)
    changed = await services.contacts.assign(boss, contact.id, data)
    await uow.commit()
    return changed


async def test_another_organization_s_record_is_neither_locked_nor_linked(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, other = tenants
    uow, services = await begin(app_engine, admin(mine))
    with pytest.raises(NotFound):
        await services.customers.require_linkable(admin(mine), other.customer, "body.customer_id")
    with pytest.raises(NotFound):
        await services.customers.require_linkable(
            west_manager(mine), mine.customer, "body.customer_id"
        )

    # Neither row is held: both can still be locked by another session.
    for tenant in (other, mine):
        second, _ = await begin(engine_for("crm_worker"), admin(tenant))
        await second.session.execute(text("SET LOCAL lock_timeout = '300ms'"))
        scope = VisibilityPolicy().scope_for(admin(tenant))
        store = SqlCustomerRepository(second.session)
        assert await store.get(scope, tenant.customer, for_update=True) is not None
        await second.rollback()
    await uow.rollback()


# ---------------------------------------------------------------- errors, rollback and retry


async def test_a_link_that_times_out_leaves_nothing_and_can_be_retried(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    scene, worker = await Scene(app_engine, tenants[0]).build(), engine_for("crm_worker")
    boss, before = scene.boss, await counts(app_engine, scene.boss)
    first, services = await begin(app_engine, boss)
    await services.customers.archive(boss, scene.customer)

    second, second_services = await begin(worker, boss)
    await second.session.execute(text("SET LOCAL lock_timeout = '300ms'"))
    await second_services.customers.create(boss, CustomerCreate(name="Written before the wait"))
    with pytest.raises(DBAPIError) as error:
        await deal_to_customer(second_services, scene)
    assert sqlstate(error.value) == LOCK_NOT_AVAILABLE
    await second.rollback()
    await first.rollback()
    assert await counts(app_engine, boss) == before

    retry, services = await begin(worker, boss)
    await deal_to_customer(services, scene)
    await retry.commit()
    after = await counts(app_engine, boss)
    assert after == before | {"opportunities": before["opportunities"] + 1}


async def test_a_deadlock_aborts_one_transaction_whole_and_its_retry_succeeds(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Locks taken on purpose against the order. PostgreSQL aborts one side: nothing of it is
    kept, the other side commits, and the same request then succeeds."""
    mine, boss = tenants[0], admin(tenants[0])
    engines = {"app": app_engine, "worker": engine_for("crm_worker")}
    scope = VisibilityPolicy().scope_for(boss)

    async def lock(uow: UnitOfWork, kind: str) -> None:
        if kind == "lead":
            await SqlLeadRepository(uow.session).get(scope, mine.lead, for_update=True)
        else:
            store = SqlCustomerRepository(uow.session)
            await store.get(scope, mine.customer, for_update=True)

    open_ = {name: await begin(engine, boss) for name, engine in engines.items()}
    for name, (uow, services) in open_.items():
        await services.customers.create(boss, CustomerCreate(name=f"By {name}"))
        await lock(uow, "lead" if name == "app" else "customer")
    results = await asyncio.gather(
        lock(open_["app"][0], "customer"),
        lock(open_["worker"][0], "lead"),
        return_exceptions=True,
    )

    failed = [r for r in results if r is not None]
    assert len(failed) == 1 and isinstance(failed[0], DBAPIError)
    assert sqlstate(failed[0]) == DEADLOCK
    victim, winner = ("app", "worker") if results[0] is not None else ("worker", "app")
    await open_[victim][0].rollback()
    await open_[winner][0].commit()

    async def names() -> set[str]:
        uow, _ = await begin(engines[victim], boss)
        found = await uow.session.execute(select(Customer.name).where(Customer.name.like("By %")))
        await uow.rollback()
        return set(found.scalars())

    assert await names() == {f"By {winner}"}
    uow, services = await begin(engines[victim], boss)
    for kind in ("lead", "customer"):
        await lock(uow, kind)
    await services.customers.create(boss, CustomerCreate(name=f"By {victim}"))
    await uow.commit()
    assert await names() == {f"By {winner}", f"By {victim}"}


# ---------------------------------------------------------------- no deadlock in the services


async def test_a_waiting_deal_does_not_hold_up_the_cust_07_cascade(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The cascade locks contacts, then deals. A deal that is given one of those contacts
    waits for it without holding the deal, or the two would deadlock."""
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    contact, _ = await services.contacts.create(boss, person(mine.customer))
    await uow.commit()
    contact = await give_contact(app_engine, boss, contact, mine.executive)
    deal = await deal_for(app_engine, boss, mine, mine.customer, owner_id=mine.executive)

    first, services = await begin(app_engine, boss)
    step = (boss, mine.customer, mine.executive, mine.west_manager)
    assert await services.contacts.reassign_for_customer(*step) >= 1
    second, second_services = await begin(engine_for("crm_worker"), boss)
    link = OpportunityUpdate(primary_contact_id=contact.id, expected_updated_at=deal.updated_at)
    waiting = await waits(
        second_services.opportunities.update(boss, deal.id, link, deal.updated_at)
    )
    assert await services.opportunities.reassign_open_for_customer(*step) == 2
    await first.commit()

    with pytest.raises(StaleRecord):  # the cascade changed the deal: the user reloads
        await waiting
    await second.rollback()


async def test_a_waiting_contact_does_not_hold_up_a_reassignment(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """ORG-04 locks customers, then contacts; so does a contact that changes customer."""
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    contact, _ = await services.contacts.create(boss, person())
    await uow.commit()
    contact = await give_contact(app_engine, boss, contact, mine.executive)

    first, services = await begin(app_engine, boss)
    assert await services.customers.reassign_owned(boss, mine.executive, mine.manager) == 1
    second, second_services = await begin(engine_for("crm_worker"), boss)
    link = ContactUpdate(customer_id=mine.customer, expected_updated_at=contact.updated_at)
    waiting = await waits(
        second_services.contacts.update(boss, contact.id, link, contact.updated_at)
    )
    assert await services.contacts.reassign_owned(boss, mine.executive, mine.manager) == 2
    await first.commit()

    with pytest.raises(StaleRecord):
        await waiting
    await second.rollback()


async def test_org_04_waits_for_a_conversion_without_holding_its_customer(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, boss, ctx = tenants[0], admin(tenants[0]), executive(tenants[0])
    lead = await qualified_lead(app_engine, ctx)
    second, second_services = await begin(engine_for("crm_worker"), ctx)
    scope = VisibilityPolicy().scope_for(ctx)
    await SqlLeadRepository(second.session).get(scope, lead.id, for_update=True)

    first, services = await begin(app_engine, boss)
    data = ReassignRecords(to_user_id=mine.manager, record_types=frozenset(ReassignableType))
    await services.users.request_reassignment(boss, mine.executive, data)
    waiting = await waits(first.commit())  # the handlers run here: leads first

    request = converting(mine, lead.updated_at, mine.customer)
    result = await second_services.leads.convert(ctx, lead.id, request)
    await second.commit()
    await waiting

    assert result.opportunity is not None
    uow, services = await begin(app_engine, boss)
    owners = {
        "lead": (await services.leads.get(boss, lead.id)).owner,
        "customer": (await services.customers.get(boss, mine.customer)).owner,
    }
    await uow.rollback()
    assert owners["lead"] is not None and owners["lead"].id == mine.executive  # converted: stays
    assert owners["customer"] is not None and owners["customer"].id == mine.manager


async def test_linking_archiving_and_reassigning_at_once_never_deadlock(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Two sessions repeat conflicting requests on the same few records. Business refusals are
    expected; a database error is not. No open deal ends up on an archived customer."""
    mine, boss = tenants[0], admin(tenants[0])
    scene = await Scene(app_engine, mine).build()
    spare = (await customer_for(app_engine, boss, "Spare")).id
    refusals: set[str] = set()
    done = 0

    async def once(engine: AsyncEngine, work: Callable[[ServiceContainer], Awaitable[Any]]) -> None:
        nonlocal done
        uow, services = await begin(engine, boss)
        try:
            await work(services)
            await uow.commit()
            done += 1
        except G1Error as error:
            refusals.add(type(error).__name__)
            await uow.rollback()

    async def link_deal(s: ServiceContainer, customer: UUID, contact: UUID | None) -> None:
        at = (await s.opportunities.get(boss, scene.deal.id)).updated_at
        data = OpportunityUpdate(
            customer_id=customer,
            primary_contact_id=contact,
            associated_lead_id=scene.lead.id,
            expected_updated_at=at,
        )
        await s.opportunities.update(boss, scene.deal.id, data, at)

    async def link_contact(s: ServiceContainer, customer: UUID) -> None:
        at = (await s.contacts.get(boss, scene.loose.id)).updated_at
        data = ContactUpdate(customer_id=customer, expected_updated_at=at)
        await s.contacts.update(boss, scene.loose.id, data, at)

    async def move_customer(s: ServiceContainer, owner: UUID) -> None:
        at = (await s.customers.get(boss, scene.customer)).updated_at
        data = CustomerAssign(owner_id=owner, reassign_linked=True, expected_updated_at=at)
        await s.customers.assign(boss, scene.customer, data)

    async def flip(s: ServiceContainer, kind: str, record_id: UUID) -> None:
        service: Any = getattr(s, kind)
        view = await service.get(boss, record_id)
        await (service.restore if view.archived else service.archive)(boss, record_id)

    async def reassign(s: ServiceContainer, source: UUID, target: UUID) -> None:
        kinds = frozenset(ReassignableType)
        data = ReassignRecords(to_user_id=target, record_types=kinds)
        await s.users.request_reassignment(boss, source, data)

    linking: list[Callable[[ServiceContainer], Awaitable[Any]]] = [
        lambda s: link_contact(s, scene.customer),
        lambda s: link_deal(s, scene.customer, scene.loose.id),
        lambda s: link_deal(s, spare, None),
        lambda s: link_contact(s, spare),
        lambda s: lead_to_customer(s, scene),
        lambda s: deal_to_lead(s, scene),
    ]
    moving: list[Callable[[ServiceContainer], Awaitable[Any]]] = [
        lambda s: move_customer(s, mine.manager),
        lambda s: flip(s, "customers", scene.customer),
        lambda s: reassign(s, mine.manager, mine.admin),
        lambda s: flip(s, "contacts", scene.loose.id),
        lambda s: flip(s, "leads", scene.lead.id),
        lambda s: move_customer(s, mine.admin),
        lambda s: flip(s, "customers", spare),
    ]

    async def stream(
        engine: AsyncEngine, work: list[Callable[[ServiceContainer], Awaitable[Any]]], rounds: int
    ) -> None:
        for _ in range(rounds):
            for item in work:
                await once(engine, item)

    async with asyncio.timeout(60):
        await asyncio.gather(  # a deadlock would raise DBAPIError here
            stream(app_engine, linking, 12), stream(engine_for("crm_worker"), moving, 10)
        )

    assert done > 30 and refusals <= {
        "ValidationFailed",
        "StaleRecord",
        "OpenOpportunities",
        "InvalidState",
        "NotFound",
        "RecordArchived",
        "RecordReadOnly",
    }
    uow, _ = await begin(app_engine, boss)
    broken = await uow.session.execute(
        select(func.count())
        .select_from(Opportunity)
        .join(Customer, Customer.id == Opportunity.customer_id)
        .where(
            Opportunity.stage_type == "open",
            Opportunity.archived_at.is_(None),
            Customer.archived_at.is_not(None),
        )
    )
    assert broken.scalar_one() == 0
    await uow.rollback()


# ---------------------------------------------------------------- shared links, races, order


async def test_two_conversions_linking_one_contact_do_not_wait_for_each_other(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """LEAD-12 with ``link`` for both the customer and the contact: each conversion locks the
    two linked rows ``FOR SHARE`` (D3-44), so two of them never wait for each other."""
    mine, boss = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, boss)
    contact, _ = await services.contacts.create(boss, person(mine.customer))
    await uow.commit()
    leads = [await qualified_lead(app_engine, boss) for _ in range(2)]

    first, services = await begin(app_engine, boss)
    second, second_services = await begin(engine_for("crm_worker"), boss)
    await second.session.execute(text("SET LOCAL lock_timeout = '300ms'"))

    results = [
        await services.leads.convert(boss, leads[0].id, linking(mine, leads[0], contact.id)),
        await second_services.leads.convert(boss, leads[1].id, linking(mine, leads[1], contact.id)),
    ]
    await second.commit()
    await first.commit()

    for result in results:
        assert result.lead.status is LeadStatus.CONVERTED
        assert result.contact.id == contact.id
        assert result.customer is not None and result.customer.id == mine.customer
        assert result.opportunity is not None


def linking(mine: Tenant, lead: Any, contact: UUID) -> ConversionRequest:
    return ConversionRequest(
        customer=ConversionCustomer(action=CustomerAction.LINK, customer_id=mine.customer),
        contact=ConversionContact(action=ContactAction.LINK, contact_id=contact),
        opportunity=ConversionOpportunity(
            create=True,
            name="Shared contact",
            value=Decimal("5.00"),
            stage_id=mine.open_stage,
            expected_close_date=CLOSE,
        ),
        expected_updated_at=lead.updated_at,
    )


@pytest.mark.parametrize("archive_first", [True, False])
async def test_cust_06_archiving_a_contact_while_a_deal_edit_links_it(
    archive_first: bool, engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """``PATCH`` of a deal learns its links from the deal, which comes later in the order. It
    locks the contact first, so the archive and the link see each other's result:

    - archive first: the link waits, then is refused with ``linked_record_archived``;
    - link first: the archive waits; after a rollback or a commit of the link it archives."""
    mine, boss = tenants[0], admin(tenants[0])
    worker = engine_for("crm_worker")
    uow, services = await begin(app_engine, boss)
    contact, _ = await services.contacts.create(boss, person(mine.customer))
    await uow.commit()
    deal = await deal_for(app_engine, boss, mine, mine.customer)
    link = OpportunityUpdate(primary_contact_id=contact.id, expected_updated_at=deal.updated_at)

    if archive_first:
        first, services = await begin(app_engine, boss)
        await services.contacts.archive(boss, contact.id)
        second, second_services = await begin(worker, boss)
        waiting = await waits(
            second_services.opportunities.update(boss, deal.id, link, deal.updated_at)
        )
        await first.commit()
        with pytest.raises(ValidationFailed) as error:
            await waiting
        assert [d.code for d in error.value.details] == ["linked_record_archived"]
        await second.rollback()
        uow, services = await begin(app_engine, boss)
        assert (await services.opportunities.get(boss, deal.id)).primary_contact is None
        await uow.rollback()
        return

    for commit in (False, True):
        first, services = await begin(app_engine, boss)
        await services.opportunities.update(boss, deal.id, link, deal.updated_at)
        second, second_services = await begin(worker, boss)
        waiting = await waits(second_services.contacts.archive(boss, contact.id))
        await (first.commit() if commit else first.rollback())
        assert (await waiting).archived
        await second.rollback()  # keep the contact active for the next round

    uow, services = await begin(app_engine, boss)
    linked = (await services.opportunities.get(boss, deal.id)).primary_contact
    assert linked is not None and linked.id == contact.id
    assert not (await services.contacts.get(boss, contact.id)).archived
    await uow.rollback()


async def test_a_deal_edit_waits_for_its_lead_without_holding_the_deal(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Deadlock-sensitive pair. ORG-04 locks leads, then deals. A deal edit that links a lead
    starts from the deal, the opposite way round. Under the order of 3.9.1 it locks the lead
    first and holds nothing while it waits; if it held the deal, the other side's next lock
    would wait for it, and PostgreSQL would have to abort one of them (40P01)."""
    scene = await Scene(app_engine, tenants[0]).build()
    boss = scene.boss
    scope = VisibilityPolicy().scope_for(boss)

    holder, _ = await begin(engine_for("crm_worker"), boss)
    await holder.session.execute(text("SET LOCAL lock_timeout = '300ms'"))
    assert await SqlLeadRepository(holder.session).get(scope, scene.lead.id, for_update=True)

    editor, services = await begin(app_engine, boss)
    change = OpportunityUpdate(
        associated_lead_id=scene.lead.id, expected_updated_at=scene.deal.updated_at
    )
    waiting = await waits(
        services.opportunities.update(boss, scene.deal.id, change, scene.deal.updated_at)
    )

    # The next lock in the order is free: the waiting edit does not hold its deal.
    deals = SqlOpportunityRepository(holder.session)
    assert await deals.get(scope, scene.deal.id, for_update=True) is not None
    await holder.rollback()

    edited = await waiting
    await editor.commit()
    assert edited.associated_lead is not None and edited.associated_lead.id == scene.lead.id
