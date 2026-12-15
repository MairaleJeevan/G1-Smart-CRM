"""``ServiceContainer`` (LLD 1.8.2): one unit of work, and an honest refusal of what cannot
run over PostgreSQL yet (``work``, RB-03). A recording session, no database."""

from typing import Any

import pytest

from g1crm.api.container import ServiceContainer, ServiceNotComposed
from g1crm.modules.reporting.service import RangeName
from g1crm.shared.context import Role
from g1crm.shared.db.uow import UnitOfWork, UnitOfWorkStateError
from g1crm.shared.events import DomainEvent, EventBus
from tests.api.test_deps import recording_uow
from tests.conftest import make_settings
from tests.factories import user_context
from tests.unit.crm.support import NOW

COMPOSED = (
    "audit",
    "organization",
    "users",
    "teams",
    "pipeline",
    "customers",
    "contacts",
    "opportunities",
    "leads",
    "notifications",
    "reporting",
)


class Happened(DomainEvent):
    pass


async def begun() -> tuple[ServiceContainer, UnitOfWork, list[str], Any]:
    uow, log = recording_uow()
    ctx = user_context(Role.ORG_ADMIN)
    await uow.begin(ctx.organization_id, ctx.user_id)
    return ServiceContainer(uow, make_settings()), uow, log, ctx


@pytest.mark.parametrize("name", COMPOSED)
@pytest.mark.asyncio
async def test_a_service_is_built_once_per_unit_of_work(name: str) -> None:
    container, _, log, _ = await begun()

    assert getattr(container, name) is getattr(container, name)
    assert "commit" not in log


@pytest.mark.parametrize("name", COMPOSED)
def test_no_service_exists_before_the_transaction(name: str) -> None:
    uow, _ = recording_uow()
    with pytest.raises(UnitOfWorkStateError):
        getattr(ServiceContainer(uow, make_settings()), name)


@pytest.mark.asyncio
async def test_every_service_shares_the_session_of_the_unit_of_work() -> None:
    container, uow, _, _ = await begun()
    services: Any = container
    stores = [
        services.customers._customers,
        services.customers._contacts,
        services.contacts._contacts,
        services.opportunities._repo,
        services.leads._repo,
        services.notifications._store,
    ]
    assert all(store._session is uow.session for store in stores)
    assert services.leads._opportunities is services.opportunities


@pytest.mark.asyncio
async def test_rb_03_the_tasks_service_is_refused_by_name() -> None:
    container, _, _, _ = await begun()
    with pytest.raises(ServiceNotComposed, match="tasks"):
        container.tasks  # noqa: B018


@pytest.mark.asyncio
async def test_rb_03_a_report_that_counts_tasks_fails_instead_of_showing_zero() -> None:
    container, _, _, ctx = await begun()
    reporting: Any = container.reporting
    with pytest.raises(ServiceNotComposed, match="tasks"):
        await reporting._tasks.metrics(ctx, RangeName.TODAY)


@pytest.mark.asyncio
async def test_an_event_that_needs_an_uncomposed_service_rolls_everything_back() -> None:
    """Nothing is skipped silently: the handler's refusal reaches ``commit``."""

    async def needs_tasks(ctx: Any, container: Any, event: DomainEvent) -> None:
        container.tasks  # noqa: B018

    container, uow, log, ctx = await begun()
    uow._event_bus = EventBus()
    uow._event_bus.subscribe(Happened, needs_tasks)
    uow.bind(ctx, container)
    uow.publish(
        Happened(organization_id=ctx.organization_id, occurred_at=NOW, actor_user_id=ctx.user_id)
    )

    with pytest.raises(ServiceNotComposed):
        await uow.commit()
    assert "commit" not in log and log[-2:] == ["rollback", "close"]
