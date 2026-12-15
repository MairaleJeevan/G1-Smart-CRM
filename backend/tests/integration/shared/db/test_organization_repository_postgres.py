"""``SqlOrganizationRepository`` and its services on real PostgreSQL, as ``crm_app``."""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.repository.sql import SqlOrganizationRepository
from g1crm.modules.organization.service import (
    OrganizationSummary,
    OrganizationView,
    UserSummary,
    UserView,
)
from g1crm.modules.organization.service.impl import (
    OrganizationServiceImpl,
    PipelineServiceImpl,
    TeamServiceImpl,
    UserDirectoryImpl,
)
from g1crm.shared.context import RequestContext, Role, UserStatus, ViewerScope
from g1crm.shared.db.uow import UnitOfWork
from g1crm.shared.errors import NotFound
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, VisibilityPolicy
from tests.factories import user_context
from tests.integration.shared.db.support import REAL_POSTGRES, T0, Tenant, make_uow

pytestmark = REAL_POSTGRES

type Tenants = tuple[Tenant, Tenant]
UNKNOWN = "Unknown user"


@pytest_asyncio.fixture
async def uow(app_engine: AsyncEngine, tenants: Tenants) -> AsyncIterator[UnitOfWork]:
    """A transaction of the first tenant; the second tenant's rows exist beside it."""
    unit = make_uow(app_engine)
    await unit.begin(tenants[0].id, tenants[0].admin)
    yield unit
    await unit.rollback()


def admin(tenant: Tenant) -> RequestContext:
    return user_context(Role.ORG_ADMIN, user_id=tenant.admin, organization_id=tenant.id)


def manager(tenant: Tenant) -> RequestContext:
    return user_context(
        Role.SALES_MANAGER,
        user_id=tenant.manager,
        organization_id=tenant.id,
        team_id=tenant.north,
        team_member_ids=frozenset({tenant.manager, tenant.executive, tenant.former}),
    )


def executive(tenant: Tenant) -> RequestContext:
    return user_context(
        Role.SALES_EXECUTIVE,
        user_id=tenant.executive,
        organization_id=tenant.id,
        team_id=tenant.north,
    )


def viewer_without_scope(tenant: Tenant) -> RequestContext:
    return user_context(
        Role.VIEWER,
        user_id=tenant.west_manager,
        organization_id=tenant.id,
        viewer_scope=ViewerScope.TEAM,
    )


@pytest.mark.asyncio
async def test_user_listings_follow_the_role(uow: UnitOfWork, tenants: Tenants) -> None:
    mine = tenants[0]
    directory = UserDirectoryImpl(SqlOrganizationRepository(uow.session))

    everyone = await directory.list_users(admin(mine))
    assert [u.full_name for u in everyone] == [
        "Acme Asha",
        "Acme eshan",
        "Acme Leela",
        "Acme Meera",
        "Acme Wasim",
    ]
    assert all(isinstance(u, UserView) for u in everyone)
    former = next(u for u in everyone if u.id == mine.former)
    assert isinstance(former, UserView)
    assert (former.status, former.deactivated_at) == (UserStatus.DEACTIVATED, T0)

    team = await directory.list_users(manager(mine))
    assert [u.id for u in team] == [mine.executive, mine.manager]  # active only
    assert all(type(u) is UserSummary for u in team)
    assert [u.id for u in await directory.list_users(executive(mine))] == [mine.executive]
    assert await directory.list_users(viewer_without_scope(mine)) == []


@pytest.mark.asyncio
async def test_names_and_get_user_hide_everyone_out_of_scope(
    uow: UnitOfWork, tenants: Tenants
) -> None:
    mine, other = tenants
    directory = UserDirectoryImpl(SqlOrganizationRepository(uow.session))
    missing = uuid4()
    asked = frozenset({mine.admin, mine.executive, mine.former, other.admin, missing})

    assert await directory.names(admin(mine), asked) == {
        mine.admin: "Acme Asha",
        mine.executive: "Acme eshan",
        mine.former: "Acme Leela",
        other.admin: UNKNOWN,
        missing: UNKNOWN,
    }
    assert await directory.names(executive(mine), asked) == {
        i: "Acme eshan" if i == mine.executive else UNKNOWN for i in asked
    }
    assert await directory.names(admin(mine), frozenset()) == {}

    own = await directory.get_user(viewer_without_scope(mine), mine.west_manager)
    assert isinstance(own, UserView)
    for context, target in [
        (admin(mine), other.admin),
        (admin(mine), missing),
        (manager(mine), mine.west_manager),
    ]:
        with pytest.raises(NotFound):
            await directory.get_user(context, target)


@pytest.mark.asyncio
async def test_teams_stages_and_settings(uow: UnitOfWork, tenants: Tenants) -> None:
    mine, other = tenants
    repo = SqlOrganizationRepository(uow.session)
    teams, pipeline = TeamServiceImpl(repo), PipelineServiceImpl(repo)

    listed = await teams.list_teams(executive(mine))
    assert [(t.name, t.manager.full_name, t.member_count) for t in listed] == [
        ("north", "Acme Meera", 3),
        ("West", "Acme Wasim", 1),
    ]
    detail = await teams.get_team(executive(mine), mine.north)
    assert [m.id for m in detail.members] == [mine.executive, mine.manager]
    assert await repo.team_member_ids(
        config(mine), VisibilityPolicy().scope_for(admin(mine)), mine.north
    ) == {mine.manager, mine.executive, mine.former}
    with pytest.raises(NotFound):
        await teams.get_team(admin(mine), other.north)

    stages = await pipeline.list_stages(executive(mine))
    assert [(s.name, s.type) for s in stages] == [
        ("New", PipelineStageType.OPEN),
        ("Won", PipelineStageType.WON),
    ]
    with pytest.raises(NotFound):
        await pipeline.get_stage(admin(mine), other.open_stage)

    service = OrganizationServiceImpl(repo)
    full = await service.settings(admin(mine))
    assert isinstance(full, OrganizationView)
    assert (full.id, full.name, full.ai_monthly_token_limit) == (mine.id, "Acme", 1000)
    assert type(await service.settings(executive(mine))) is OrganizationSummary


def config(tenant: Tenant) -> OrgScope:
    return OrgScope(tenant.id, OrgScopePurpose.ORGANIZATION_CONFIG)


@pytest.mark.asyncio
async def test_rls_stops_a_query_scoped_to_the_wrong_organization(
    uow: UnitOfWork, tenants: Tenants
) -> None:
    """The second layer (HLD 6.1): even if the application asked for another organization's
    rows, the transaction's tenant decides what PostgreSQL returns."""
    other = tenants[1]
    repo, scope = SqlOrganizationRepository(uow.session), config(other)
    visible = VisibilityPolicy().scope_for(admin(other))

    assert await repo.get_organization(scope) is None
    assert await repo.list_users(scope, visible, active_only=False) == []
    assert await repo.get_user(scope, visible, other.admin) is None
    assert await repo.user_names(scope, visible, frozenset({other.admin})) == {}
    assert await repo.team_member_ids(scope, visible, other.north) == frozenset()
    assert await repo.list_teams(scope) == []
    assert await repo.get_team(scope, other.north) is None
    assert await repo.team_members(scope, other.north, active_only=False) == []
    assert await repo.manager_names(scope) == {}
    assert await repo.member_counts(scope) == {}
    assert await repo.list_stages(scope) == []
    assert await repo.get_stage(scope, other.open_stage) is None
