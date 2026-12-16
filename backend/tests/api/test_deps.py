"""``get_uow`` scope, ``ServiceContainer`` and event wiring (LLD 1.8.2, 1.9; roadmap 4.4).

The unit of work runs on a recording fake session (as in tests/unit/shared/db/test_uow.py):
call order and state only, no database.
"""

from datetime import UTC, datetime
from typing import Any, cast
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from g1crm.api.container import ServiceContainer
from g1crm.api.deps import build_uow, get_event_bus, uow_scope
from g1crm.api.events_wiring import SUBSCRIPTIONS, Subscription, build_event_bus
from g1crm.shared.db.engine import Database
from g1crm.shared.db.uow import UnitOfWork, UnitOfWorkStateError
from g1crm.shared.events import DomainEvent, EventBus, ServiceContainerProtocol
from g1crm.shared.jobs.api import SqlJobQueue
from tests.api.support import make_app
from tests.conftest import make_settings
from tests.unit.shared.db.test_uow import FakeSession

ENGINE = create_async_engine("postgresql+asyncpg://nobody@db.invalid/none")  # never connected


def recording_uow() -> tuple[UnitOfWork, list[str]]:
    log: list[str] = []
    session = FakeSession(log)
    holder: list[UnitOfWork] = []
    uow = UnitOfWork(
        ENGINE,
        EventBus(),
        SqlJobQueue(lambda: holder[0]),
        session_factory=lambda: cast(AsyncSession, session),
    )
    holder.append(uow)
    return uow, log


@pytest.mark.asyncio
async def test_a_begun_unit_of_work_commits_after_a_successful_route() -> None:
    uow, log = recording_uow()
    async with uow_scope(uow):
        await uow.begin(uuid4())

    assert log == ["begin", "execute", "flush", "commit", "close"]


@pytest.mark.asyncio
async def test_a_route_error_rolls_back_and_is_re_raised() -> None:
    uow, log = recording_uow()
    with pytest.raises(ValueError):
        async with uow_scope(uow):
            await uow.begin(uuid4())
            raise ValueError("route failed")

    assert "commit" not in log
    assert log[-2:] == ["rollback", "close"]
    assert log.count("rollback") == 1


@pytest.mark.asyncio
async def test_a_failing_commit_rolls_back_and_is_re_raised() -> None:
    log: list[str] = []
    session = FakeSession(log, fail_on="commit")
    holder: list[UnitOfWork] = []
    uow = UnitOfWork(
        ENGINE,
        EventBus(),
        SqlJobQueue(lambda: holder[0]),
        session_factory=lambda: cast(AsyncSession, session),
    )
    holder.append(uow)

    with pytest.raises(RuntimeError):
        async with uow_scope(uow):
            await uow.begin(uuid4())

    assert log[-2:] == ["rollback", "close"]


@pytest.mark.asyncio
async def test_a_unit_of_work_never_begun_opens_nothing_and_is_ended() -> None:
    uow, log = recording_uow()
    async with uow_scope(uow):
        pass

    assert log == []
    with pytest.raises(UnitOfWorkStateError):
        await uow.begin(uuid4())  # ended: cannot be reused


@pytest.mark.asyncio
async def test_a_route_that_commits_is_not_committed_twice() -> None:
    uow, log = recording_uow()
    async with uow_scope(uow):
        await uow.begin(uuid4())
        await uow.commit()

    assert log.count("commit") == 1


def test_build_uow_uses_the_crm_app_engine_and_the_wired_bus() -> None:
    database = Database(ENGINE, health_timeout_seconds=1.0)
    bus = build_event_bus()
    uow = build_uow(database, bus)

    assert isinstance(uow, UnitOfWork)
    assert isinstance(uow.jobs, SqlJobQueue)


def test_the_app_wires_one_event_bus() -> None:
    app = make_app()
    assert isinstance(app.state.event_bus, EventBus)

    class _Request:
        def __init__(self, state_app: Any) -> None:
            self.app = state_app

    assert get_event_bus(cast(Any, _Request(app))) is app.state.event_bus


def _described(subscription: Subscription) -> tuple[str, str, str]:
    handler = cast(Any, subscription.handler)
    module = handler.__module__.removeprefix("g1crm.modules.").removesuffix(".handlers")
    return subscription.event_type.__name__, module, handler.__name__


def test_subscriptions_are_exactly_those_of_the_modules_in_service() -> None:
    """LLD 1.9. Identity (F5), ai and dataio (F7) subscribe to nothing yet; work only to the
    owner changes (L1-2), after the CRM rows of each event."""
    assert [_described(s) for s in SUBSCRIPTIONS] == [
        ("CustomerOwnerChanged", "customers", "move_contacts_with_customer"),
        (
            "CustomerOwnerChanged",
            "sales",
            "move_open_opportunities_with_customer",
        ),
        (
            "UserRecordsReassignmentRequested",
            "leads",
            "reassign_user_records",
        ),
        (
            "UserRecordsReassignmentRequested",
            "customers",
            "reassign_user_records",
        ),
        (
            "UserRecordsReassignmentRequested",
            "sales",
            "reassign_user_records",
        ),
        ("LeadOwnerChanged", "work", "lead_owner_changed"),
        ("CustomerOwnerChanged", "work", "customer_owner_changed"),
        ("ContactOwnerChanged", "work", "contact_owner_changed"),
        ("OpportunityOwnerChanged", "work", "opportunity_owner_changed"),
        ("LeadOwnerChanged", "notifications", "lead_assigned"),
        ("CustomerOwnerChanged", "notifications", "customer_assigned"),
        ("ContactOwnerChanged", "notifications", "contact_assigned"),
        ("OpportunityOwnerChanged", "notifications", "opportunity_assigned"),
    ]


def test_build_event_bus_registers_each_subscription() -> None:
    class Happened(DomainEvent):
        pass

    async def handler(ctx: Any, container: ServiceContainerProtocol, event: Happened) -> None:
        return None

    bus = build_event_bus((Subscription(Happened, handler),))
    assert bus.handlers_for(Happened) == (handler,)
    assert DomainEvent(organization_id=uuid4(), occurred_at=datetime.now(UTC), actor_user_id=None)


def test_service_container_holds_its_unit_of_work_and_settings() -> None:
    uow, _ = recording_uow()
    settings = make_settings()
    container: ServiceContainerProtocol = ServiceContainer(uow, settings)  # checked by mypy
    assert isinstance(container, ServiceContainer)

    assert container.uow is uow
    assert container.settings is settings
