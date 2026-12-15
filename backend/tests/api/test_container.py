"""``ServiceContainer`` (LLD 1.8.2): one unit of work, and an honest refusal of what cannot
run over PostgreSQL yet. A recording session, no database."""

from typing import Any
from uuid import uuid4

import pytest

from g1crm.api.container import ServiceContainer, ServiceNotComposed
from g1crm.modules.organization.service import ReassignableType, UserRecordsReassignmentRequested
from g1crm.shared.context import Role
from g1crm.shared.db.uow import UnitOfWork, UnitOfWorkStateError
from tests.api.test_deps import recording_uow
from tests.conftest import make_settings
from tests.factories import user_context
from tests.unit.crm.support import NOW

COMPOSED = ("audit", "organization", "users", "teams", "pipeline")
NOT_COMPOSED = ("customers", "contacts", "opportunities", "leads", "notifications")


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


@pytest.mark.parametrize("name", NOT_COMPOSED)
@pytest.mark.asyncio
async def test_an_undecided_composition_is_refused_by_name(name: str) -> None:
    container, _, _, _ = await begun()
    with pytest.raises(ServiceNotComposed, match=name):
        getattr(container, name)


@pytest.mark.asyncio
async def test_an_event_that_needs_an_uncomposed_service_rolls_everything_back() -> None:
    """Nothing is skipped silently: the handler's refusal reaches ``commit``."""
    from g1crm.api.events_wiring import build_event_bus

    container, uow, log, ctx = await begun()
    uow._event_bus = build_event_bus()
    uow.bind(ctx, container)
    uow.publish(
        UserRecordsReassignmentRequested(
            organization_id=ctx.organization_id,
            occurred_at=NOW,
            actor_user_id=ctx.user_id,
            from_user_id=uuid4(),
            to_user_id=uuid4(),
            record_types=frozenset(ReassignableType),
        )
    )

    with pytest.raises(ServiceNotComposed):
        await uow.commit()
    assert "commit" not in log and log[-2:] == ["rollback", "close"]
