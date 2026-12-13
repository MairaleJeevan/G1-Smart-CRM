"""The service container of the HTTP composition root (LLD 1.8.2).

``ServiceContainer`` builds module services for **one** unit of work, so every service of a
request shares its transaction. Event handlers receive it (``UnitOfWork.bind``). Module
services are added as one ``cached_property`` each when their modules exist (F6); ``impl``
modules are imported only here and in the worker's composition root.

X-6 (``OrganizationPlatformPort`` built by the composition root with a ``crm_platform``
unit of work) is **deferred, pending an explicit platform transaction design** (Project
Owner decision, F4a review). LLD 3.7 requires platform endpoints to use a
``PlatformContext`` and never to open a tenant transaction (the one exception is the
first-admin invitation of PLAT-03). The tenant ``UnitOfWork`` always sets ``app.org_id`` and
is not used or changed for this. No port, platform unit of work or ``crm_platform`` engine
is built here until that design, the port (organization module, F6) and the ``crm_platform``
credential settings (RB-02) exist. This is an outstanding F4a dependency.
"""

from g1crm.shared.db.uow import UnitOfWork
from g1crm.shared.events import ServiceContainerProtocol
from g1crm.shared.settings import Settings


class ServiceContainer(ServiceContainerProtocol):
    """Builds module services for one unit of work. Services share the same transaction."""

    def __init__(self, uow: UnitOfWork, settings: Settings) -> None:
        self._uow = uow
        self._settings = settings

    @property
    def uow(self) -> UnitOfWork:
        return self._uow

    @property
    def settings(self) -> Settings:
        return self._settings
