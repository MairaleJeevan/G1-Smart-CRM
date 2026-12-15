"""F6 Part 1 writes on real PostgreSQL, as ``crm_app`` through ``UnitOfWork``.

What only the database can prove: the grants allow exactly these writes and locks, the
deferred keys and unique positions hold at commit, row-level security keeps the other tenant
out, and a locked user cannot change until the other transaction ends.
"""

import asyncio
from datetime import datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from g1crm.api.container import ServiceContainer
from g1crm.modules.audit.service import AuditAction, AuditFilter
from g1crm.modules.leads.repository.sql import SqlLeadRepository
from g1crm.modules.notifications.domain.records import NotificationRecord, NotificationType
from g1crm.modules.notifications.repository.port import personal_scope
from g1crm.modules.notifications.repository.sql import SqlNotificationRepository
from g1crm.modules.organization.repository.models import Team, User
from g1crm.modules.organization.service import (
    OrganizationSettingsUpdate,
    OrganizationView,
    StageCreate,
    StageOrder,
    TeamCreate,
    TeamRename,
    UserUpdate,
    UserView,
)
from g1crm.shared.context import RequestContext, Role, UserStatus
from g1crm.shared.db.uow import UnitOfWork
from g1crm.shared.errors import ContextChanged, CurrencyLocked, NotFound
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.visibility import VisibilityPolicy
from tests.conftest import make_settings
from tests.integration.shared.db.conftest import EngineFor
from tests.integration.shared.db.support import REAL_POSTGRES, T0, Tenant, make_uow, sqlstate
from tests.integration.shared.db.test_organization_repository_postgres import (
    admin,
    executive,
    manager,
)

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

type Tenants = tuple[Tenant, Tenant]
LOCK_NOT_AVAILABLE = "55P03"


async def begin(engine: AsyncEngine, ctx: RequestContext) -> tuple[UnitOfWork, ServiceContainer]:
    uow = make_uow(engine)
    await uow.begin(ctx.organization_id, ctx.user_id)
    container = ServiceContainer(uow, make_settings())
    uow.bind(ctx, container)
    return uow, container


async def full_user(services: ServiceContainer, ctx: RequestContext, user_id: UUID) -> UserView:
    user = await services.users.get_user(ctx, user_id)
    assert isinstance(user, UserView)
    return user


async def test_user_changes_are_committed_and_audited(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, ctx)
    update = UserUpdate(full_name="Eshan R", team_id=mine.west, expected_updated_at=T0)
    changed = await services.users.update_user(ctx, mine.executive, update, T0)
    await services.users.deactivate(ctx, mine.executive, changed.updated_at)
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    user = await full_user(services, ctx, mine.executive)
    assert (user.full_name, user.team_id, user.status) == (
        "Eshan R",
        mine.west,
        UserStatus.DEACTIVATED,
    )
    filters = AuditFilter(record_types=frozenset({RecordType.USER}), record_id=mine.executive)
    entries = await services.audit.search(ctx, filters, PageRequest())
    assert {e.action for e in entries.items} == {AuditAction.UPDATED, AuditAction.STATUS_CHANGED}
    await uow.rollback()


async def test_a_rolled_back_change_leaves_neither_the_row_nor_its_audit_entry(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, ctx)
    await services.users.deactivate(ctx, mine.executive, T0)
    await uow.rollback()

    uow, services = await begin(app_engine, ctx)
    assert (await full_user(services, ctx, mine.executive)).status is UserStatus.ACTIVE
    filters = AuditFilter(record_types=frozenset({RecordType.USER}))
    assert (await services.audit.search(ctx, filters, PageRequest())).total_items == 0
    await uow.rollback()


async def test_a_team_is_created_renamed_and_deleted_in_real_transactions(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The manager's membership and the team point at each other: deferred keys."""
    mine, ctx = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, ctx)
    update = UserUpdate(role=Role.SALES_MANAGER, expected_updated_at=T0)
    await services.users.update_user(ctx, mine.executive, update, T0)
    team = await services.teams.create(ctx, TeamCreate(name="East", manager_id=mine.executive))
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    rename = TeamRename(name="Far East", expected_updated_at=team.updated_at)
    assert (await services.teams.rename(ctx, team.id, rename)).member_count == 1
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    await services.teams.delete(ctx, team.id)
    await uow.commit()

    uow, _ = await begin(app_engine, ctx)
    assert (await uow.session.execute(select(Team).where(Team.id == team.id))).first() is None
    row = await uow.session.get(User, (mine.id, mine.executive))
    assert row is not None and row.team_id is None
    await uow.rollback()


async def test_stages_are_inserted_reordered_and_deleted(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Positions are unique at commit only, so a swap needs no temporary values."""
    mine, ctx = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, ctx)
    added = await services.pipeline.add_stage(ctx, StageCreate(name="Trial"))
    assert [s.name for s in await services.pipeline.list_stages(ctx)] == ["New", "Trial", "Won"]
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    order = StageOrder(stage_ids=(added.id, mine.won_stage, mine.open_stage))
    await services.pipeline.reorder_stages(ctx, order)
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    assert [s.name for s in await services.pipeline.list_stages(ctx)] == ["Trial", "Won", "New"]
    await services.pipeline.remove_stage(ctx, added.id)
    await uow.commit()


async def test_opp_03_the_database_refuses_a_stage_that_still_holds_a_deal(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, ctx)
    with pytest.raises(IntegrityError):
        await services.pipeline.remove_stage(ctx, mine.open_stage)
        await uow.commit()
    await uow.rollback()


async def test_settings_change_but_the_used_currency_does_not(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    ctx = admin(tenants[0])
    uow, services = await begin(app_engine, ctx)
    view = await services.organization.set_ai_enabled(ctx, True, T0)
    data = OrganizationSettingsUpdate(name="Acme Two", expected_updated_at=view.updated_at)
    await services.organization.update_settings(ctx, data, view.updated_at)
    await uow.commit()

    uow, services = await begin(app_engine, ctx)
    stored = await services.organization.settings(ctx)
    assert isinstance(stored, OrganizationView)
    assert (stored.name, stored.ai_enabled) == ("Acme Two", True)
    currency = OrganizationSettingsUpdate(currency="USD", expected_updated_at=stored.updated_at)
    with pytest.raises(CurrencyLocked):  # the seeded opportunity has a value
        await services.organization.update_settings(ctx, currency, stored.updated_at)
    await uow.rollback()


async def test_another_tenant_s_records_cannot_be_changed(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, other = tenants
    ctx = admin(mine)
    uow, services = await begin(app_engine, ctx)
    with pytest.raises(NotFound):
        await services.users.deactivate(ctx, other.executive, T0)
    with pytest.raises(NotFound):
        await services.teams.delete(ctx, other.north)
    with pytest.raises(NotFound):
        await services.pipeline.remove_stage(ctx, other.open_stage)
    with pytest.raises(NotFound):
        await services.users.assert_can_assign_to(ctx, other.executive)
    await uow.rollback()


# ---------------------------------------------------------------- locks


async def _wait_for_lock(uow: UnitOfWork) -> None:
    await uow.session.execute(text("SET LOCAL lock_timeout = '300ms'"))


async def test_an_assignment_holds_its_new_owner_until_it_ends(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """T-API-64 (d): the target is not deactivated between the check and the commit."""
    mine, ctx = tenants[0], admin(tenants[0])
    uow, services = await begin(app_engine, ctx)
    await services.users.assert_can_assign_to(ctx, mine.executive)

    second = engine_for("crm_worker")  # its own connection, the same crm_tenant grants
    blocked, blocked_services = await begin(second, ctx)
    await _wait_for_lock(blocked)
    with pytest.raises(DBAPIError) as error:
        await blocked_services.users.deactivate(ctx, mine.executive, T0)
    assert sqlstate(error.value) == LOCK_NOT_AVAILABLE
    await blocked.rollback()
    await uow.rollback()

    free, free_services = await begin(second, ctx)
    await free_services.users.deactivate(ctx, mine.executive, T0)
    await free.rollback()


async def test_d3_43_the_re_read_sees_a_change_committed_after_the_context_was_loaded(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], manager(tenants[0])
    uow, services = await begin(app_engine, ctx)
    await full_names(uow)  # the old rows are in the session's identity map

    other, other_services = await begin(engine_for("crm_worker"), admin(mine))
    move = UserUpdate(team_id=mine.west, expected_updated_at=T0)
    await other_services.users.update_user(admin(mine), mine.executive, move, T0)
    await other.commit()

    with pytest.raises(ContextChanged):
        await services.users.assert_context_current(ctx)
    await uow.rollback()


async def full_names(uow: UnitOfWork) -> list[str]:
    return [u.full_name for u in (await uow.session.execute(select(User))).scalars()]


async def test_a_lead_locked_by_one_transaction_waits_in_another(
    engine_for: EngineFor, app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, ctx = tenants[0], admin(tenants[0])
    scope = VisibilityPolicy().scope_for(ctx)
    uow, _ = await begin(app_engine, ctx)
    locked = await SqlLeadRepository(uow.session).lock_many(scope, [mine.lead, tenants[1].lead])
    assert [lead.id for lead in locked] == [mine.lead]  # never the other tenant's

    second, _ = await begin(engine_for("crm_worker"), ctx)
    await _wait_for_lock(second)
    with pytest.raises(DBAPIError) as error:
        await SqlLeadRepository(second.session).get(scope, mine.lead, for_update=True)
    assert sqlstate(error.value) == LOCK_NOT_AVAILABLE
    await second.rollback()
    await asyncio.sleep(0)
    await uow.rollback()


# ---------------------------------------------------------------- notifications


def notification(tenant: Tenant, recipient: UUID, at: datetime) -> NotificationRecord:
    return NotificationRecord(
        organization_id=tenant.id,
        id=uuid4(),
        recipient_id=recipient,
        type=NotificationType.RECORD_ASSIGNED,
        actor_id=tenant.admin,
        target=RecordKey(RecordType.LEAD, tenant.lead),
        created_at=at,
    )


async def test_notifications_are_written_for_others_and_read_by_the_recipient_only(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine = tenants[0]
    records = [notification(mine, mine.executive, T0.replace(minute=n)) for n in range(3)]
    uow, _ = await begin(app_engine, admin(mine))
    for record in records:
        await SqlNotificationRepository(uow.session).add(personal_scope(admin(mine)), record)
    await uow.commit()

    me = personal_scope(executive(mine))
    uow, _ = await begin(app_engine, executive(mine))
    store = SqlNotificationRepository(uow.session)
    page, total = await store.page(me, PageRequest(page_size=2), unread_only=True)
    assert (list(page), total) == ([records[2], records[1]], 3)
    assert await store.mark_read(me, records[0].id, T0)
    assert await store.unread_count(me) == 2
    await store.mark_all_read(me, T0)
    assert await store.unread_count(me) == 0
    await uow.commit()

    uow, _ = await begin(app_engine, admin(mine))
    theirs = personal_scope(admin(mine))
    store = SqlNotificationRepository(uow.session)
    assert await store.mark_read(theirs, records[0].id, T0) is False
    assert await store.unread_count(theirs) == 1  # the admin's own seeded one
    await uow.rollback()
