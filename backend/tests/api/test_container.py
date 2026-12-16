"""``ServiceContainer`` (LLD 1.8.2): one unit of work for every service, ``work`` included
(RB-03 option (a), 2026-12-16). A recording session, no database."""

from typing import Any

import pytest

from g1crm.api.container import ServiceContainer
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
    "tasks",
    "activities",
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
        services.tasks._tasks,
        services.activities._activities,
    ]
    assert all(store._session is uow.session for store in stores)
    assert services.leads._opportunities is services.opportunities


@pytest.mark.asyncio
async def test_work_services_share_one_task_service_and_the_crm_services() -> None:
    container, _, _, _ = await begun()
    services: Any = container
    assert services.activities._tasks is services.tasks
    assert services.tasks._related is services.activities._related
    related = services.tasks._related
    assert related._leads is services.leads and related._opportunities is services.opportunities


@pytest.mark.asyncio
async def test_reporting_counts_tasks_through_the_real_tasks_service() -> None:
    container, _, _, _ = await begun()
    reporting: Any = container.reporting
    assert reporting._tasks is container.tasks


@pytest.mark.asyncio
async def test_a_failing_event_handler_rolls_everything_back() -> None:
    """Nothing is skipped silently: the handler's error reaches ``commit``."""

    async def fails(ctx: Any, container: Any, event: DomainEvent) -> None:
        raise RuntimeError("handler failed")

    container, uow, log, ctx = await begun()
    uow._event_bus = EventBus()
    uow._event_bus.subscribe(Happened, fails)
    uow.bind(ctx, container)
    uow.publish(
        Happened(organization_id=ctx.organization_id, occurred_at=NOW, actor_user_id=ctx.user_id)
    )

    with pytest.raises(RuntimeError, match="handler failed"):
        await uow.commit()
    assert "commit" not in log and log[-2:] == ["rollback", "close"]
