"""The service container of the HTTP composition root (LLD 1.8.2).

``ServiceContainer`` builds module services for **one** unit of work, so every service of a
request shares its transaction. Event handlers receive it (``UnitOfWork.bind``). Module
services are added as one ``cached_property`` each when their modules exist (F6); ``impl``
modules are imported only here and in the worker's composition root.

Composed over PostgreSQL: audit, organization, users, teams, pipeline, customers, contacts,
opportunities, leads, notifications, tasks, activities and reporting. ``work`` runs under
RB-03 option (a) (Project Owner decision 2026-12-16): a Viewer whose scope is ``NONE`` sees
no task. Its ``related_owner_id`` is kept current by the ``…OwnerChanged`` handlers in the
same unit of work (``api/events_wiring.py``).

X-6 (``OrganizationPlatformPort`` built by the composition root with a ``crm_platform``
unit of work) is **deferred, pending an explicit platform transaction design** (Project
Owner decision, F4a review). LLD 3.7 requires platform endpoints to use a
``PlatformContext`` and never to open a tenant transaction (the one exception is the
first-admin invitation of PLAT-03). The tenant ``UnitOfWork`` always sets ``app.org_id`` and
is not used or changed for this. No port, platform unit of work or ``crm_platform`` engine
is built here until that design, the port (organization module, F6) and the ``crm_platform``
credential settings (RB-02) exist. This is an outstanding F4a dependency.
"""

from functools import cached_property
from uuid import UUID

from g1crm.modules.audit.repository.sql import SqlAuditRepository
from g1crm.modules.audit.service import AuditService
from g1crm.modules.audit.service.impl import AuditServiceImpl
from g1crm.modules.customers.repository.sql import SqlContactRepository, SqlCustomerRepository
from g1crm.modules.customers.service import ContactPoint, ContactService, CustomerService
from g1crm.modules.customers.service.impl import ContactServiceImpl, CustomerServiceImpl
from g1crm.modules.leads.repository.sql import SqlLeadRepository
from g1crm.modules.leads.service import LeadService
from g1crm.modules.leads.service.currency import LeadCurrencyUsage
from g1crm.modules.leads.service.impl import LeadServiceImpl
from g1crm.modules.notifications.repository.sql import SqlNotificationRepository
from g1crm.modules.notifications.service import NotificationService
from g1crm.modules.notifications.service.impl import NotificationServiceImpl
from g1crm.modules.organization.repository.sql import SqlOrganizationRepository
from g1crm.modules.organization.repository.sql_writes import SqlOrganizationWriter
from g1crm.modules.organization.service import (
    OrganizationService,
    PipelineService,
    TeamService,
    UserDirectory,
)
from g1crm.modules.organization.service.impl import (
    OrganizationServiceImpl,
    OrganizationWrites,
    PipelineServiceImpl,
    TeamServiceImpl,
    UserDirectoryImpl,
)
from g1crm.modules.reporting.service import ReportingService
from g1crm.modules.reporting.service.impl import ReportingServiceImpl
from g1crm.modules.sales.repository.sql import SqlOpportunityRepository
from g1crm.modules.sales.service import OpportunityService
from g1crm.modules.sales.service.currency import OpportunityCurrencyUsage
from g1crm.modules.sales.service.impl import OpportunityServiceImpl
from g1crm.modules.work.repository.sql import SqlActivityRepository, SqlTaskRepository
from g1crm.modules.work.service import ActivityService, TaskService
from g1crm.modules.work.service.impl import ActivityServiceImpl, TaskServiceImpl
from g1crm.modules.work.service.related import RelatedRecords
from g1crm.shared.clock import Clock, SystemClock
from g1crm.shared.context import RequestContext
from g1crm.shared.db.uow import UnitOfWork
from g1crm.shared.envelopes import DuplicateMatch
from g1crm.shared.events import DomainEvent, ServiceContainerProtocol
from g1crm.shared.records import RecordLink
from g1crm.shared.settings import Settings


class ServiceNotComposed(RuntimeError):
    """A service that cannot run over PostgreSQL yet. A wiring error, never a client error:
    the request, or the event loop of ``commit``, fails and everything is rolled back."""


class _UowEvents:
    """``EventPublisher`` over the unit of work: handlers run before its commit (R-5)."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def publish(self, ctx: RequestContext, event: DomainEvent) -> None:
        self._uow.publish(event)


class _Ports:
    """The R-15 ports between customers, sales and leads (LLD 3.15.2). Each call looks the
    service up in the container, because the services depend on each other in a circle."""

    def __init__(self, container: "ServiceContainer") -> None:
        self._container = container

    async def has_open_for_customer(self, ctx: RequestContext, customer_id: UUID) -> bool:
        return await self._container.opportunities.has_open_for_customer(ctx, customer_id)

    async def contact_used_with_other_customer(
        self, ctx: RequestContext, contact_id: UUID, customer_id: UUID | None
    ) -> bool:
        return await self._container.opportunities.contact_used_with_other_customer(
            ctx, contact_id, customer_id
        )

    async def duplicate_matches(
        self, ctx: RequestContext, point: ContactPoint, exclude_lead_id: UUID | None = None
    ) -> list[DuplicateMatch]:
        return await self._container._lead_service.duplicate_matches(ctx, point, exclude_lead_id)

    async def lead_link(self, ctx: RequestContext, lead_id: UUID) -> RecordLink:
        return await self._container.leads.link(ctx, lead_id)

    async def require_linkable_lead(
        self, ctx: RequestContext, lead_id: UUID, field: str
    ) -> RecordLink:
        return await self._container.leads.require_linkable_lead(ctx, lead_id, field)


class ServiceContainer(ServiceContainerProtocol):
    """Builds module services for one unit of work. Services share the same transaction."""

    def __init__(self, uow: UnitOfWork, settings: Settings, clock: Clock | None = None) -> None:
        self._uow = uow
        self._settings = settings
        self._clock = clock or SystemClock()

    @property
    def uow(self) -> UnitOfWork:
        return self._uow

    @property
    def settings(self) -> Settings:
        return self._settings

    # ------------------------------------------------------------------ audit, organization
    @cached_property
    def audit(self) -> AuditService:
        return AuditServiceImpl(SqlAuditRepository(self._uow.session), self._clock)

    @cached_property
    def _organization_repository(self) -> SqlOrganizationRepository:
        return SqlOrganizationRepository(self._uow.session)

    @cached_property
    def _organization_writes(self) -> OrganizationWrites:
        return OrganizationWrites(
            SqlOrganizationWriter(self._uow.session), self.audit, _UowEvents(self._uow), self._clock
        )

    @cached_property
    def organization(self) -> OrganizationService:
        session = self._uow.session
        return OrganizationServiceImpl(
            self._organization_repository,
            writes=self._organization_writes,
            currency_usage=(
                LeadCurrencyUsage(SqlLeadRepository(session)),
                OpportunityCurrencyUsage(SqlOpportunityRepository(session)),
            ),
        )

    @cached_property
    def users(self) -> UserDirectory:
        return UserDirectoryImpl(self._organization_repository, writes=self._organization_writes)

    @cached_property
    def teams(self) -> TeamService:
        return TeamServiceImpl(self._organization_repository, writes=self._organization_writes)

    @cached_property
    def pipeline(self) -> PipelineService:
        return PipelineServiceImpl(self._organization_repository, writes=self._organization_writes)

    # ------------------------------------------------------------------ CRM records
    @cached_property
    def customers(self) -> CustomerService:
        return self._customer_service

    @cached_property
    def _customer_service(self) -> CustomerServiceImpl:
        session = self._uow.session
        return CustomerServiceImpl(
            SqlCustomerRepository(session),
            SqlContactRepository(session),
            self.users,
            self.audit,
            _UowEvents(self._uow),
            _Ports(self),
            self._clock,
        )

    @cached_property
    def contacts(self) -> ContactService:
        session, ports = self._uow.session, _Ports(self)
        return ContactServiceImpl(
            SqlContactRepository(session),
            SqlCustomerRepository(session),
            self._customer_service,
            self.users,
            self.audit,
            ports,
            ports,
            _UowEvents(self._uow),
            self._clock,
        )

    @cached_property
    def opportunities(self) -> OpportunityService:
        service = OpportunityServiceImpl(
            SqlOpportunityRepository(self._uow.session),
            self.customers,
            self.contacts,
            self.pipeline,
            self.users,
            self.audit,
            _UowEvents(self._uow),
            self._clock,
        )
        service.connect_leads(_Ports(self))
        return service

    @cached_property
    def leads(self) -> LeadService:
        return self._lead_service

    @cached_property
    def _lead_service(self) -> LeadServiceImpl:
        return LeadServiceImpl(
            SqlLeadRepository(self._uow.session),
            self.users,
            self.customers,
            self.contacts,
            self.opportunities,
            self.audit,
            _UowEvents(self._uow),
            self._clock,
        )

    @cached_property
    def notifications(self) -> NotificationService:
        return NotificationServiceImpl(
            SqlNotificationRepository(self._uow.session),
            self.leads,
            self.customers,
            self.contacts,
            self.opportunities,
            self.users,
            self._clock,
        )

    # ------------------------------------------------------------------ work, reporting
    @cached_property
    def _related_records(self) -> RelatedRecords:
        return RelatedRecords(self.leads, self.customers, self.contacts, self.opportunities)

    @cached_property
    def tasks(self) -> TaskService:
        return self._task_service

    @cached_property
    def _task_service(self) -> TaskServiceImpl:
        return TaskServiceImpl(
            SqlTaskRepository(self._uow.session),
            self._related_records,
            self.users,
            self.audit,
            self._clock,
        )

    @cached_property
    def activities(self) -> ActivityService:
        return ActivityServiceImpl(
            SqlActivityRepository(self._uow.session),
            self._related_records,
            self.users,
            self.audit,
            self._task_service,
            self._clock,
        )

    @cached_property
    def reporting(self) -> ReportingService:
        return ReportingServiceImpl(
            self.leads,
            self.customers,
            self.contacts,
            self.opportunities,
            self.tasks,
            self.users,
            self.teams,
            self._clock,
        )
