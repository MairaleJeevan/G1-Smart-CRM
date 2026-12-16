"""Demo mode wiring (Project Owner decision for the presentation demo).

When ``G1CRM_DEMO_MODE=true`` (refused in production), ``install_demo`` registers the CRM
under ``/demo/api/v1``:

- the real modules (organization, customers, sales, leads, work, reporting): their domain
  rules, services and routers;
- **in-memory** tables with fictional demo data (``g1crm.api.demo_data``), fresh for each
  application instance;
- one fixed demo Org Admin context for every request (``deps.get_demo_context``): **no
  authentication** and no production tenant isolation.

Every write request is all-or-nothing (LEAD-12): ``demo_unit_of_work`` takes a lock,
snapshots every table and restores the snapshot if the request fails. Domain events are
dispatched in the same request (R-5 order: after the change, before the response).

Nothing here touches the database. Replacing the in-memory tables with the PostgreSQL
repositories (F3/F6) and the demo context with ``get_request_context`` (F4b/F5) leaves the
modules, services and routers unchanged.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Request
from pydantic import BaseModel

from g1crm.api.demo_data import DEMO_ADMIN, DEMO_ORGANIZATION_ID, DemoTables, build_demo_tables
from g1crm.api.deps import get_demo_context
from g1crm.api.events_wiring import build_event_bus
from g1crm.api.public_routes import DEMO_PREFIX
from g1crm.modules.ai.api.router import build_router as ai_router
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.gateway.client import ClaudeGateway, ClientFactory, build_client
from g1crm.modules.ai.gateway.policy import PolicyTable
from g1crm.modules.ai.service.impl import AIOrchestrator, AISwitch
from g1crm.modules.ai.usage.meter import UsageMeter
from g1crm.modules.audit.service.impl import AuditServiceImpl
from g1crm.modules.customers.api.router import build_router as customers_router
from g1crm.modules.customers.service import ContactPoint
from g1crm.modules.customers.service.impl import ContactServiceImpl, CustomerServiceImpl
from g1crm.modules.leads.api.router import build_router as leads_router
from g1crm.modules.leads.service.currency import LeadCurrencyUsage
from g1crm.modules.leads.service.impl import LeadServiceImpl
from g1crm.modules.notifications.service.impl import NotificationServiceImpl
from g1crm.modules.organization.api.router import build_router as organization_router
from g1crm.modules.organization.repository.memory_writes import InMemoryOrganizationWriter
from g1crm.modules.organization.service.impl import (
    OrganizationServiceImpl,
    OrganizationWrites,
    PipelineServiceImpl,
    TeamServiceImpl,
    UserDirectoryImpl,
)
from g1crm.modules.reporting.api.router import build_router as reporting_router
from g1crm.modules.reporting.service.impl import ReportingServiceImpl
from g1crm.modules.sales.api.router import build_router as sales_router
from g1crm.modules.sales.service.currency import OpportunityCurrencyUsage
from g1crm.modules.sales.service.impl import OpportunityServiceImpl
from g1crm.modules.work.api.router import build_router as work_router
from g1crm.modules.work.repository.memory import (
    InMemoryActivityRepository,
    InMemoryTaskRepository,
)
from g1crm.modules.work.service.impl import ActivityServiceImpl, TaskServiceImpl
from g1crm.modules.work.service.related import RelatedRecords
from g1crm.shared.clock import Clock, SystemClock
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope, DuplicateMatch
from g1crm.shared.events import DomainEvent, EventBus, ServiceContainerProtocol
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.settings import Settings

DemoContext = Annotated[RequestContext, Depends(get_demo_context)]
_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


# ---------------------------------------------------------------------------- ports
def _wired[T](service: T | None) -> T:
    if service is None:
        raise RuntimeError("The demo ports are used before wiring finished.")
    return service


class _LatePorts:
    """R-15 ports whose implementations are built after their users (leads and sales sit
    above customers, LLD 1.13). Set once at wiring time, before any request."""

    def __init__(self) -> None:
        self.opportunities: OpportunityServiceImpl | None = None
        self.leads: LeadServiceImpl | None = None

    async def has_open_for_customer(self, ctx: RequestContext, customer_id: UUID) -> bool:
        return await _wired(self.opportunities).has_open_for_customer(ctx, customer_id)

    async def contact_used_with_other_customer(
        self, ctx: RequestContext, contact_id: UUID, customer_id: UUID | None
    ) -> bool:
        return await _wired(self.opportunities).contact_used_with_other_customer(
            ctx, contact_id, customer_id
        )

    async def duplicate_matches(
        self, ctx: RequestContext, point: ContactPoint, exclude_lead_id: UUID | None = None
    ) -> list[DuplicateMatch]:
        return await _wired(self.leads).duplicate_matches(ctx, point, exclude_lead_id)


class _DemoEvents:
    """``EventPublisher`` for the demo: dispatches each event at once, inside the request's
    unit of work, so a handler error rolls the whole request back (R-5)."""

    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self.container: ServiceContainerProtocol | None = None

    async def publish(self, ctx: RequestContext, event: DomainEvent) -> None:
        await self._bus.dispatch(ctx, _wired(self.container), [event])


# ---------------------------------------------------------------------------- seeding
def _seed_related_owners(tables: DemoTables) -> None:
    """Demo seeding only: store the current owner of each seeded task's and activity's
    related record (L1-2), as the work service does on every write."""

    def owner_of(key: RecordKey) -> UUID | None:
        org = DEMO_ORGANIZATION_ID
        match key.type:
            case RecordType.LEAD:
                lead = tables.leads.table.get(org, key.id)
                return lead.owner_id if lead else None
            case RecordType.CUSTOMER:
                customer = tables.customers.table.get(org, key.id)
                return customer.owner_id if customer else None
            case RecordType.CONTACT:
                contact = tables.contacts.table.get(org, key.id)
                return contact.owner_id if contact else None
            case RecordType.OPPORTUNITY:
                deal = tables.opportunities.table.get(org, key.id)
                return deal.owner_id if deal else None
            case _:
                raise ValueError(f"No related owner for {key.type}.")

    tables.work.seed_related_owners(DEMO_ORGANIZATION_ID, owner_of)


# ---------------------------------------------------------------------------- container
@dataclass(slots=True)
class DemoServices:
    tables: DemoTables
    clock: Clock
    audit: AuditServiceImpl
    organization: OrganizationServiceImpl
    directory: UserDirectoryImpl
    teams: TeamServiceImpl
    pipeline: PipelineServiceImpl
    customers: CustomerServiceImpl
    contacts: ContactServiceImpl
    opportunities: OpportunityServiceImpl
    leads: LeadServiceImpl
    tasks: TaskServiceImpl
    activities: ActivityServiceImpl
    reporting: ReportingServiceImpl
    notifications: NotificationServiceImpl
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def build_demo_services(clock: Clock | None = None) -> DemoServices:
    clock = clock or SystemClock()
    tables = build_demo_tables(clock.now())
    _seed_related_owners(tables)
    ports = _LatePorts()
    events = _DemoEvents(build_event_bus())
    audit = AuditServiceImpl(tables.audit, clock)
    writes = OrganizationWrites(
        InMemoryOrganizationWriter(tables.organization), audit, events, clock
    )
    organization = OrganizationServiceImpl(
        tables.organization,
        writes=writes,
        currency_usage=(
            LeadCurrencyUsage(tables.leads),
            OpportunityCurrencyUsage(tables.opportunities),
        ),
    )
    directory = UserDirectoryImpl(tables.organization, writes=writes)
    teams = TeamServiceImpl(tables.organization, writes=writes)
    pipeline = PipelineServiceImpl(tables.organization, writes=writes)
    customers = CustomerServiceImpl(
        tables.customers, tables.contacts, directory, audit, events, ports, clock
    )
    contacts = ContactServiceImpl(
        tables.contacts, tables.customers, customers, directory, audit, ports, ports, events, clock
    )
    opportunities = OpportunityServiceImpl(
        tables.opportunities, customers, contacts, pipeline, directory, audit, events, clock
    )
    leads = LeadServiceImpl(
        tables.leads, directory, customers, contacts, opportunities, audit, events, clock
    )
    opportunities.connect_leads(leads)
    ports.opportunities = opportunities
    ports.leads = leads
    related = RelatedRecords(leads, customers, contacts, opportunities)
    tasks = TaskServiceImpl(InMemoryTaskRepository(tables.work), related, directory, audit, clock)
    activities = ActivityServiceImpl(
        InMemoryActivityRepository(tables.work), related, directory, audit, tasks, clock
    )
    reporting = ReportingServiceImpl(
        leads, customers, contacts, opportunities, tasks, directory, teams, clock
    )
    notifications = NotificationServiceImpl(
        tables.notifications, leads, customers, contacts, opportunities, directory, clock
    )
    services = DemoServices(
        tables=tables,
        clock=clock,
        audit=audit,
        organization=organization,
        directory=directory,
        teams=teams,
        pipeline=pipeline,
        customers=customers,
        contacts=contacts,
        opportunities=opportunities,
        leads=leads,
        tasks=tasks,
        activities=activities,
        reporting=reporting,
        notifications=notifications,
    )
    events.container = services
    return services


def get_demo_services(request: Request) -> DemoServices:
    services = getattr(request.app.state, "demo", None)
    if not isinstance(services, DemoServices):
        raise RuntimeError("Demo mode is not installed.")
    return services


async def demo_unit_of_work(request: Request) -> AsyncIterator[None]:
    """All-or-nothing writes (LEAD-12): one write at a time; a failure restores every table."""
    if request.method in _READ_METHODS:
        yield
        return
    services = get_demo_services(request)
    async with services.lock:
        snapshot = services.tables.snapshot()
        try:
            yield
        except BaseException:
            services.tables.restore(snapshot)
            raise


def _service(name: str) -> Any:
    def dependency(request: Request) -> Any:
        return getattr(get_demo_services(request), name)

    dependency.__name__ = f"get_demo_{name}"
    return dependency


# ---------------------------------------------------------------------------- /info
class DemoActingUser(BaseModel):
    id: UUID
    full_name: str
    role: str
    permissions: list[str]


class DemoInfo(BaseModel):
    mode: str
    storage: str
    authentication: str
    data: str
    organization: dict[str, str]
    acting_user: DemoActingUser


def _info_router() -> APIRouter:
    router = APIRouter()

    @router.get("/info", response_model=DataEnvelope[DemoInfo])
    async def info(ctx: DemoContext) -> DataEnvelope[DemoInfo]:
        return DataEnvelope[DemoInfo](
            data=DemoInfo(
                mode="demo",
                storage="in-memory (lost on restart); no database",
                authentication="none: every request acts as the fixed demo Org Admin",
                data="fictional demo data; not real people or companies",
                organization={
                    "name": "G1 Demo Organization (fictional)",
                    "currency": ctx.org.currency,
                    "country": ctx.org.default_country,
                    "timezone": str(ctx.timezone),
                },
                acting_user=DemoActingUser(
                    id=ctx.user_id,
                    full_name=DEMO_ADMIN.full_name,
                    role=ctx.role.value if ctx.role else "none",
                    permissions=sorted(p.value for p in ctx.permissions),
                ),
            )
        )

    return router


def build_demo_ai(
    services: DemoServices, settings: Settings, client_factory: ClientFactory
) -> AIOrchestrator:
    """The AI orchestrator over the demo services (LLD Section 6). AI stays off unless
    ``G1CRM_AI_ENABLED`` is true; without ``G1CRM_ANTHROPIC_API_KEY`` no client exists and
    the AI endpoints answer 503 "not configured". The key is read only by the gateway."""
    client = client_factory(settings) if settings.ai_enabled else None
    return AIOrchestrator(
        services=CrmServices(
            leads=services.leads,
            customers=services.customers,
            contacts=services.contacts,
            opportunities=services.opportunities,
            tasks=services.tasks,
            activities=services.activities,
            reporting=services.reporting,
            directory=services.directory,
            pipeline=services.pipeline,
        ),
        gateway=ClaudeGateway(client, PolicyTable(settings.ai_model)) if client else None,
        switch=AISwitch(
            deployment_enabled=settings.ai_enabled,
            key_configured=settings.anthropic_api_key is not None,
            model=settings.ai_model,
        ),
        meter=UsageMeter(settings.ai_monthly_token_limit),
        clock=services.clock,
    )


def get_demo_ai(request: Request) -> AIOrchestrator:
    ai = getattr(request.app.state, "demo_ai", None)
    if not isinstance(ai, AIOrchestrator):
        raise RuntimeError("Demo AI is not installed.")
    return ai


def install_demo(
    app: FastAPI, settings: Settings, ai_client_factory: ClientFactory | None = None
) -> None:
    if not settings.demo_mode or settings.is_production:
        return
    app.state.demo = build_demo_services()
    app.state.demo_ai = build_demo_ai(app.state.demo, settings, ai_client_factory or build_client)
    ctx = get_demo_context
    routers = (
        _info_router(),
        organization_router(ctx, _service("directory"), _service("teams"), _service("pipeline")),
        customers_router(ctx, _service("customers"), _service("contacts")),
        sales_router(ctx, _service("opportunities")),
        leads_router(ctx, _service("leads")),
        work_router(ctx, _service("tasks"), _service("activities")),
        reporting_router(ctx, _service("reporting")),
    )
    for router in routers:
        app.include_router(
            router,
            prefix=DEMO_PREFIX,
            tags=["demo"],
            dependencies=[Depends(demo_unit_of_work, scope="function")],
        )
    # AI routes write no CRM data, so they take no write lock: a Claude call never holds the
    # demo's unit of work (the AIP8 rule: nothing is held open during a Claude call).
    app.include_router(ai_router(ctx, get_demo_ai), prefix=DEMO_PREFIX, tags=["demo", "ai"])
