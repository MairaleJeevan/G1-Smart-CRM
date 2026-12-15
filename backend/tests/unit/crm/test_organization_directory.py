"""Who sees which users, teams and settings (USR-API-01 to 03, TEAM-API-01/02, ORG-API-01).

Runs the services over the in-memory implementation of ``OrganizationRepository``, with two
organizations in the same tables. No database: row-level security is not exercised.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from g1crm.modules.organization.api.router import build_router
from g1crm.modules.organization.domain.records import OrganizationRecord, TeamRecord, UserRecord
from g1crm.modules.organization.repository.memory import OrganizationTables
from g1crm.modules.organization.repository.sql import SqlOrganizationRepository
from g1crm.modules.organization.service import (
    OrganizationService,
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
from g1crm.shared.context import (
    OrganizationStatus,
    RequestContext,
    Role,
    UserStatus,
    ViewerScope,
)
from g1crm.shared.errors import NotFound, PermissionDenied, ValidationFailed
from tests.factories import system_context, user_context
from tests.support.fake_session import FakeSession

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
ORG, OTHER_ORG = uuid4(), uuid4()
NORTH, WEST, FOREIGN_TEAM = uuid4(), uuid4(), uuid4()
ADMIN, MANAGER, EXEC, LEFT, WEST_MANAGER, WEST_EXEC, VIEWER = (uuid4() for _ in range(7))
FOREIGN = uuid4()
UNKNOWN = "Unknown user"
NORTH_IDS = frozenset({MANAGER, EXEC, LEFT})


def user(
    id: UUID,
    name: str,
    role: Role,
    team: UUID | None = None,
    status: UserStatus = UserStatus.ACTIVE,
    org: UUID = ORG,
) -> UserRecord:
    return UserRecord(
        organization_id=org,
        id=id,
        full_name=name,
        email=f"{name.split()[0].lower()}@example.com",
        role=role,
        team_id=team,
        timezone="Asia/Kolkata",
        status=status,
        invited_by=ADMIN if org == ORG and id != ADMIN else None,
        deactivated_at=T0 if status is UserStatus.DEACTIVATED else None,
        created_at=T0,
        updated_at=T0,
    )


def team(id: UUID, name: str, manager: UUID, org: UUID = ORG) -> TeamRecord:
    return TeamRecord(
        organization_id=org, id=id, name=name, manager_id=manager, created_at=T0, updated_at=T0
    )


def organization(id: UUID, name: str) -> OrganizationRecord:
    return OrganizationRecord(
        id=id,
        name=name,
        business_email="office@example.com",
        contact_number="+911234567",
        default_country="IN",
        currency="INR",
        default_timezone="Asia/Kolkata",
        viewer_scope=ViewerScope.ORGANIZATION,
        ai_enabled=True,
        ideal_customer_profile="Mid-size firms",
        status=OrganizationStatus.ACTIVE,
        status_reason=None,
        ai_monthly_token_limit=1000,
        updated_at=T0,
    )


TABLES = OrganizationTables(
    users=[
        user(ADMIN, "Asha Rao", Role.ORG_ADMIN),
        user(MANAGER, "Meera Das", Role.SALES_MANAGER, NORTH),
        user(EXEC, "Eshan Roy", Role.SALES_EXECUTIVE, NORTH),
        user(LEFT, "Leela Sen", Role.SALES_EXECUTIVE, NORTH, UserStatus.DEACTIVATED),
        user(WEST_MANAGER, "Wasim Khan", Role.SALES_MANAGER, WEST),
        user(WEST_EXEC, "Waheeda Ali", Role.SALES_EXECUTIVE, WEST),
        user(VIEWER, "Vani Bose", Role.VIEWER),
        user(FOREIGN, "Farid Aziz", Role.ORG_ADMIN, org=OTHER_ORG),
    ],
    teams=[
        team(WEST, "West", WEST_MANAGER),
        team(NORTH, "North", MANAGER),
        team(FOREIGN_TEAM, "Foreign", FOREIGN, OTHER_ORG),
    ],
    stages=[],
    organizations=[organization(ORG, "Acme"), organization(OTHER_ORG, "Rival")],
)


def ctx(
    role: Role,
    user_id: UUID,
    team_id: UUID | None = None,
    members: frozenset[UUID] = frozenset(),
    viewer_scope: ViewerScope | None = None,
) -> RequestContext:
    return user_context(
        role,
        user_id=user_id,
        organization_id=ORG,
        team_id=team_id,
        team_member_ids=members,
        viewer_scope=viewer_scope,
    )


ADMIN_CTX = ctx(Role.ORG_ADMIN, ADMIN)
MANAGER_CTX = ctx(Role.SALES_MANAGER, MANAGER, NORTH, NORTH_IDS)
EXEC_CTX = ctx(Role.SALES_EXECUTIVE, EXEC, NORTH)
VIEWER_ORG_CTX = ctx(Role.VIEWER, VIEWER)
VIEWER_TEAM_CTX = ctx(Role.VIEWER, VIEWER, NORTH, NORTH_IDS, ViewerScope.TEAM)
VIEWER_NONE_CTX = ctx(Role.VIEWER, VIEWER, viewer_scope=ViewerScope.TEAM)

directory = UserDirectoryImpl(TABLES)
teams = TeamServiceImpl(TABLES)
ALL_ACTIVE = {ADMIN, MANAGER, EXEC, WEST_MANAGER, WEST_EXEC, VIEWER}


# ---------------------------------------------------------------- list_users


@pytest.mark.asyncio
async def test_org_admin_gets_every_user_in_full_by_name() -> None:
    users = await directory.list_users(ADMIN_CTX)

    assert {u.id for u in users} == ALL_ACTIVE | {LEFT}  # inactive too; no other organization
    assert [u.full_name for u in users] == sorted(u.full_name for u in users)
    assert all(isinstance(u, UserView) for u in users)
    left = next(u for u in users if u.id == LEFT)
    assert isinstance(left, UserView) and left.status is UserStatus.DEACTIVATED
    assert left.invited_by is not None and left.invited_by.full_name == "Asha Rao"


@pytest.mark.parametrize(
    ("context", "expected"),
    [
        (MANAGER_CTX, {MANAGER, EXEC}),
        (EXEC_CTX, {EXEC}),
        (VIEWER_ORG_CTX, ALL_ACTIVE),
        (VIEWER_TEAM_CTX, {MANAGER, EXEC}),
        (VIEWER_NONE_CTX, set()),
    ],
    ids=["manager", "executive", "viewer-organization", "viewer-team", "viewer-none"],
)
@pytest.mark.asyncio
async def test_other_roles_get_active_summaries_in_scope(
    context: RequestContext, expected: set[UUID]
) -> None:
    users = await directory.list_users(context)

    assert {u.id for u in users} == expected
    for u in users:
        assert type(u) is UserSummary
        assert set(u.model_dump()) == {"id", "full_name", "role", "team_id"}


# ---------------------------------------------------------------- get_user


@pytest.mark.asyncio
async def test_get_user_is_full_for_an_admin_and_a_summary_for_others_in_scope() -> None:
    assert isinstance(await directory.get_user(ADMIN_CTX, EXEC), UserView)
    assert type(await directory.get_user(MANAGER_CTX, EXEC)) is UserSummary
    assert type(await directory.get_user(VIEWER_ORG_CTX, ADMIN)) is UserSummary


@pytest.mark.parametrize("context", [MANAGER_CTX, EXEC_CTX, VIEWER_TEAM_CTX, VIEWER_NONE_CTX])
@pytest.mark.asyncio
async def test_everyone_can_read_their_own_user_in_full(context: RequestContext) -> None:
    me = await directory.get_user(context, context.user_id)
    assert isinstance(me, UserView) and me.email.endswith("@example.com")


@pytest.mark.asyncio
async def test_the_inviter_of_a_non_admin_stays_hidden() -> None:
    me = await directory.get_user(EXEC_CTX, EXEC)
    assert isinstance(me, UserView) and me.invited_by is not None
    assert me.invited_by.full_name == UNKNOWN


@pytest.mark.asyncio
async def test_invisible_foreign_and_unknown_users_give_the_same_error() -> None:
    messages = set()
    for context, target in [
        (EXEC_CTX, MANAGER),
        (MANAGER_CTX, WEST_EXEC),
        (VIEWER_NONE_CTX, EXEC),
        (ADMIN_CTX, FOREIGN),
        (ADMIN_CTX, uuid4()),
    ]:
        with pytest.raises(NotFound) as caught:
            await directory.get_user(context, target)
        messages.add((str(caught.value), tuple(caught.value.details)))
    assert len(messages) == 1


# ---------------------------------------------------------------- names


@pytest.mark.asyncio
async def test_names_are_plain_strings_for_the_requested_ids_only() -> None:
    names = await directory.names(ADMIN_CTX, frozenset({EXEC, LEFT}))
    assert names == {EXEC: "Eshan Roy", LEFT: "Leela Sen"}  # former users keep their name


@pytest.mark.parametrize(
    ("context", "known"),
    [
        (ADMIN_CTX, ALL_ACTIVE | {LEFT}),
        (MANAGER_CTX, NORTH_IDS),
        (EXEC_CTX, {EXEC}),
        (VIEWER_ORG_CTX, ALL_ACTIVE | {LEFT}),
        (VIEWER_TEAM_CTX, NORTH_IDS | {VIEWER}),
        (VIEWER_NONE_CTX, {VIEWER}),
    ],
    ids=["admin", "manager", "executive", "viewer-organization", "viewer-team", "viewer-none"],
)
@pytest.mark.asyncio
async def test_names_hide_users_outside_the_callers_visibility(
    context: RequestContext, known: set[UUID]
) -> None:
    missing = uuid4()
    asked = frozenset(ALL_ACTIVE | {LEFT, FOREIGN, missing})

    names = await directory.names(context, asked)

    assert set(names) == asked  # callers may index every ID they asked for
    assert {i for i, name in names.items() if name != UNKNOWN} == known
    assert names[FOREIGN] == names[missing] == UNKNOWN  # indistinguishable


@pytest.mark.asyncio
async def test_names_of_no_ids_is_empty() -> None:
    assert await directory.names(EXEC_CTX, frozenset()) == {}


@pytest.mark.asyncio
async def test_a_system_context_has_no_user_visibility() -> None:
    system = system_context(organization_id=ORG)
    with pytest.raises(PermissionDenied):
        await directory.names(system, frozenset({EXEC}))
    with pytest.raises(PermissionDenied):
        await directory.list_users(system)


# ---------------------------------------------------------------- teams and assignment


@pytest.mark.asyncio
async def test_team_member_ids_stay_inside_the_callers_visibility() -> None:
    assert await directory.team_member_ids(ADMIN_CTX, WEST) == {WEST_MANAGER, WEST_EXEC}
    assert await directory.team_member_ids(MANAGER_CTX, NORTH) == NORTH_IDS
    assert await directory.team_member_ids(MANAGER_CTX, WEST) == frozenset()
    assert await directory.team_member_ids(ADMIN_CTX, FOREIGN_TEAM) == frozenset()


@pytest.mark.asyncio
async def test_assignable_users_are_active_owners_in_scope() -> None:
    async def ids(context: RequestContext) -> set[UUID]:
        return {u.id for u in await directory.assignable_users(context)}

    assert await ids(ADMIN_CTX) == ALL_ACTIVE - {VIEWER}
    assert await ids(MANAGER_CTX) == {MANAGER, EXEC}
    assert await ids(EXEC_CTX) == {EXEC}
    with pytest.raises(PermissionDenied):
        await ids(VIEWER_ORG_CTX)
    for target in (WEST_EXEC, FOREIGN):
        with pytest.raises(NotFound):
            await directory.assert_can_assign_to(MANAGER_CTX, target)
    # LLD 3.8.7: a user in scope who is not active is named as such (422), not hidden.
    with pytest.raises(ValidationFailed) as error:
        await directory.assert_can_assign_to(MANAGER_CTX, LEFT)
    assert [(d.field, d.code) for d in error.value.details] == [
        ("body.owner_id", "user_not_active")
    ]


@pytest.mark.asyncio
async def test_every_role_lists_team_names_and_managers() -> None:
    for context in (ADMIN_CTX, EXEC_CTX, VIEWER_NONE_CTX):
        views = await teams.list_teams(context)
        assert [(t.name, t.manager.full_name, t.member_count) for t in views] == [
            ("North", "Meera Das", 3),
            ("West", "Wasim Khan", 2),
        ]


@pytest.mark.asyncio
async def test_team_members_are_for_admins_and_the_own_team() -> None:
    admin_view = await teams.get_team(ADMIN_CTX, NORTH)
    own_view = await teams.get_team(EXEC_CTX, NORTH)

    assert {m.id for m in admin_view.members} == NORTH_IDS
    assert {m.id for m in own_view.members} == {MANAGER, EXEC}  # active only
    for context, target in [(EXEC_CTX, WEST), (ADMIN_CTX, FOREIGN_TEAM)]:
        with pytest.raises(NotFound):
            await teams.get_team(context, target)


# ---------------------------------------------------------------- organization settings


@pytest.mark.asyncio
async def test_settings_are_full_for_an_admin_and_a_summary_for_others() -> None:
    service: OrganizationService = OrganizationServiceImpl(TABLES)

    full = await service.settings(ADMIN_CTX)
    assert isinstance(full, OrganizationView)
    assert (full.id, full.name, full.ai_monthly_token_limit) == (ORG, "Acme", 1000)

    for context in (MANAGER_CTX, EXEC_CTX, VIEWER_ORG_CTX, VIEWER_NONE_CTX):
        summary = await service.settings(context)
        assert type(summary) is OrganizationSummary
        assert set(summary.model_dump()) == {
            "id",
            "name",
            "currency",
            "default_country",
            "default_timezone",
            "status",
            "ai_enabled",
        }


@pytest.mark.asyncio
async def test_settings_of_a_missing_organization_are_not_found() -> None:
    with pytest.raises(NotFound):
        await OrganizationServiceImpl(OrganizationTables([], [], [])).settings(ADMIN_CTX)


# ---------------------------------------------------------------- over SQL, and over HTTP


@pytest.mark.asyncio
async def test_services_run_on_the_sql_repository_without_writing() -> None:
    # FakeSession has only ``execute`` and ``add``: a commit would raise AttributeError.
    session = FakeSession()
    repo = SqlOrganizationRepository(session)  # type: ignore[arg-type]

    users = UserDirectoryImpl(repo)
    assert await users.list_users(EXEC_CTX) == []
    assert await users.names(EXEC_CTX, frozenset({MANAGER})) == {MANAGER: UNKNOWN}
    assert await TeamServiceImpl(repo).list_teams(EXEC_CTX) == []
    assert await PipelineServiceImpl(repo).list_stages(EXEC_CTX) == []

    assert session.added == []
    assert all(sql.startswith("SELECT") for sql in session.statements)
    assert all(ORG in params.values() for params in session.params)
    assert [EXEC] in session.params[0].values()  # list_users: self only
    assert [EXEC] in session.params[1].values()  # names: self only


@pytest.mark.parametrize(("context", "full"), [(ADMIN_CTX, True), (MANAGER_CTX, False)])
@pytest.mark.asyncio
async def test_the_users_route_sends_full_fields_only_to_admins(
    context: RequestContext, full: bool
) -> None:
    app = FastAPI()
    app.include_router(
        build_router(
            lambda: context, lambda: directory, lambda: teams, lambda: PipelineServiceImpl(TABLES)
        )
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        rows = (await client.get("/users")).json()["data"]

    summary = {"id", "full_name", "role", "team_id"}
    assert rows and all((set(row) > summary) if full else (set(row) == summary) for row in rows)
    assert all(("email" in row) is full for row in rows)
