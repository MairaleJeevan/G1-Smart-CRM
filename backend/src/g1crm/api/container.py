"""The service container of the HTTP composition root (LLD 1.8.2).

``ServiceContainer`` builds module services for **one** unit of work, so every service of a
request shares its transaction. Event handlers receive it (``UnitOfWork.bind``). Module
services are added as one ``cached_property`` each when their modules exist (F6); ``impl``
modules are imported only here and in the worker's composition root.

Composed over PostgreSQL (F6 Part 1): audit, organization settings, user directory, teams and
pipeline stages. The CRM services and notifications are **not**: they name linked records the
caller cannot see (VIS-09) and run organization-wide integrity checks, for which no
``OrgScopePurpose`` is approved (T-ARCH-08), so the SQL repositories do not offer those
reads. Asking for one raises ``ServiceNotComposed``; nothing is silently skipped.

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

from g1crm.modules.audit.repository.sql import SqlAuditRepository
from g1crm.modules.audit.service import AuditService
from g1crm.modules.audit.service.impl import AuditServiceImpl
from g1crm.modules.customers.service import ContactService, CustomerService
from g1crm.modules.leads.repository.sql import SqlLeadRepository
from g1crm.modules.leads.service import LeadService
from g1crm.modules.leads.service.currency import LeadCurrencyUsage
from g1crm.modules.notifications.service import NotificationService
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
from g1crm.modules.sales.repository.sql import SqlOpportunityRepository
from g1crm.modules.sales.service import OpportunityService
from g1crm.modules.sales.service.currency import OpportunityCurrencyUsage
from g1crm.shared.clock import Clock, SystemClock
from g1crm.shared.context import RequestContext
from g1crm.shared.db.uow import UnitOfWork
from g1crm.shared.events import DomainEvent, ServiceContainerProtocol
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

    # ------------------------------------------------------------------ not composed yet
    def _not_composed(self, name: str) -> ServiceNotComposed:
        return ServiceNotComposed(
            f"The {name} service has no PostgreSQL composition yet: its organization-wide "
            "reads need an approved OrgScopePurpose (T-ARCH-08)."
        )

    @property
    def customers(self) -> CustomerService:
        raise self._not_composed("customers")

    @property
    def contacts(self) -> ContactService:
        raise self._not_composed("contacts")

    @property
    def opportunities(self) -> OpportunityService:
        raise self._not_composed("opportunities")

    @property
    def leads(self) -> LeadService:
        raise self._not_composed("leads")

    @property
    def notifications(self) -> NotificationService:
        raise self._not_composed("notifications")
