"""PostgreSQL organization reads and the async interface, offline (no database, no network).

Checks the compiled SQL (organization filter, visibility filter, selected columns), the row
mappings and the scope checks. The fake session returns canned rows whatever the statement
says, so nothing here proves row-level security or behaviour against PostgreSQL.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.repository.memory import OrganizationTables
from g1crm.modules.organization.repository.models import Organization, PipelineStage, Team, User
from g1crm.modules.organization.repository.port import OrganizationRepository
from g1crm.modules.organization.repository.sql import SqlOrganizationRepository
from g1crm.shared.context import OrganizationStatus, Role, UserStatus, ViewerScope
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, ScopeKind, VisibilityScope
from tests.support.fake_session import FakeSession

ORG = UUID("0190a000-0000-7000-8000-000000000001")
OTHER_ORG = UUID("0190a000-0000-7000-8000-000000000002")
ME = UUID("0190a000-0000-7000-8000-0000000000a1")
PEER = UUID("0190a000-0000-7000-8000-0000000000a2")
STRANGER = UUID("0190a000-0000-7000-8000-0000000000a3")
TEAM = UUID("0190a000-0000-7000-8000-0000000000b1")
STAGE = UUID("0190a000-0000-7000-8000-0000000000c1")
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
T1 = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)

CONFIG = OrgScope(ORG, OrgScopePurpose.ORGANIZATION_CONFIG)


def visible(
    kind: ScopeKind = ScopeKind.OWNERS,
    owners: frozenset[UUID] = frozenset({ME, PEER}),
    organization_id: UUID = ORG,
) -> VisibilityScope:
    return VisibilityScope(
        organization_id=organization_id,
        kind=kind,
        owner_ids=owners if kind is ScopeKind.OWNERS else frozenset(),
        include_unassigned_leads=True,
        assignee_id=ME,
        read_only=False,
    )


def repository(session: FakeSession) -> SqlOrganizationRepository:
    return SqlOrganizationRepository(session)  # type: ignore[arg-type]


def where(sql: str) -> str:
    return sql.split("WHERE", 1)[1]


def selected(sql: str) -> str:
    return " ".join(sql.split("FROM", 1)[0].removeprefix("SELECT").split())


def user_row(**changes: Any) -> User:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": ME,
        "full_name": "Meera Das",
        "email": "meera@example.com",
        "role": "sales_executive",
        "team_id": TEAM,
        "timezone": "Asia/Kolkata",
        "status": "active",
        "invited_by": PEER,
        "activated_at": T1,
        "deactivated_at": None,
        "created_at": T0,
        "updated_at": T1,
    }
    return User(**(values | changes))


type Call = Callable[[OrganizationRepository, OrgScope], Awaitable[Any]]
USER_READS: dict[str, Callable[[OrganizationRepository, OrgScope, VisibilityScope], Any]] = {
    "list_users": lambda r, s, v: r.list_users(s, v, active_only=False),
    "get_user": lambda r, s, v: r.get_user(s, v, ME),
    "user_names": lambda r, s, v: r.user_names(s, v, frozenset({ME, STRANGER})),
    "team_member_ids": lambda r, s, v: r.team_member_ids(s, v, TEAM),
}
OTHER_READS: dict[str, Call] = {
    "get_organization": lambda r, s: r.get_organization(s),
    "list_teams": lambda r, s: r.list_teams(s),
    "get_team": lambda r, s: r.get_team(s, TEAM),
    "team_members": lambda r, s: r.team_members(s, TEAM, active_only=True),
    "manager_names": lambda r, s: r.manager_names(s),
    "member_counts": lambda r, s: r.member_counts(s),
    "list_stages": lambda r, s: r.list_stages(s),
    "get_stage": lambda r, s: r.get_stage(s, STAGE),
}
ALL_READS: dict[str, Call] = OTHER_READS | {
    name: (lambda r, s, read=read: read(r, s, visible())) for name, read in USER_READS.items()
}


# ---------------------------------------------------------------- interface and scoping


def test_both_implementations_fit_the_interface() -> None:
    demo: OrganizationRepository = OrganizationTables([], [], [])
    sql: OrganizationRepository = repository(FakeSession())
    assert demo is not None and sql is not None


def test_every_public_method_is_covered_and_none_writes() -> None:
    public = {n for n in vars(SqlOrganizationRepository) if not n.startswith("_")}
    assert public == set(ALL_READS)


@pytest.mark.parametrize("name", list(ALL_READS))
@pytest.mark.asyncio
async def test_every_read_is_one_select_filtered_by_the_organization(name: str) -> None:
    session = FakeSession()

    await ALL_READS[name](repository(session), CONFIG)

    # FakeSession has no commit, flush or rollback: calling one would raise here.
    assert len(session.statements) == 1 and session.added == []
    sql = session.statements[0]
    assert sql.startswith("SELECT")
    column = "organizations.id = " if name == "get_organization" else ".organization_id = "
    assert column in where(sql)
    assert ORG in session.params[0].values()


@pytest.mark.parametrize("name", list(ALL_READS))
@pytest.mark.parametrize(
    "purpose", [p for p in OrgScopePurpose if p is not OrgScopePurpose.ORGANIZATION_CONFIG]
)
@pytest.mark.asyncio
async def test_reads_need_the_organization_config_purpose(
    name: str, purpose: OrgScopePurpose
) -> None:
    session = FakeSession()
    for repo in (repository(session), OrganizationTables([], [], [])):
        with pytest.raises(ScopeViolation):
            await ALL_READS[name](repo, OrgScope(ORG, purpose))
    assert session.statements == []


@pytest.mark.parametrize("name", list(USER_READS))
@pytest.mark.asyncio
async def test_a_visibility_scope_of_another_organization_is_refused(name: str) -> None:
    session = FakeSession()
    foreign = visible(ScopeKind.ORGANIZATION, organization_id=OTHER_ORG)
    for repo in (repository(session), OrganizationTables([], [], [])):
        with pytest.raises(ScopeViolation):
            await USER_READS[name](repo, CONFIG, foreign)
    assert session.statements == []


# ---------------------------------------------------------------- visibility in SQL


@pytest.mark.parametrize("name", list(USER_READS))
@pytest.mark.asyncio
async def test_owner_scope_limits_users_to_the_visible_ids(name: str) -> None:
    session = FakeSession()

    await USER_READS[name](repository(session), CONFIG, visible())

    assert "users.id IN (" in where(session.statements[0])
    assert [ME, PEER] in session.params[0].values()


@pytest.mark.parametrize("name", list(USER_READS))
@pytest.mark.asyncio
async def test_scope_none_matches_no_user(name: str) -> None:
    session = FakeSession()

    await USER_READS[name](repository(session), CONFIG, visible(ScopeKind.NONE))

    assert "false" in where(session.statements[0])


@pytest.mark.asyncio
async def test_organization_scope_adds_no_user_filter() -> None:
    session = FakeSession()

    await repository(session).list_users(CONFIG, visible(ScopeKind.ORGANIZATION), active_only=False)

    assert "users.id IN" not in where(session.statements[0])


@pytest.mark.asyncio
async def test_active_only_filters_the_status_and_lists_are_ordered() -> None:
    session = FakeSession()
    repo = repository(session)

    await repo.list_users(CONFIG, visible(), active_only=True)
    await repo.list_users(CONFIG, visible(), active_only=False)
    await repo.team_members(CONFIG, TEAM, active_only=True)
    await repo.team_members(CONFIG, TEAM, active_only=False)

    filtered = ["users.status = " in where(sql) for sql in session.statements]
    assert filtered == [True, False, True, False]
    assert "active" in session.params[0].values() and "active" in session.params[2].values()
    assert all("ORDER BY lower(users.full_name), users.id" in sql for sql in session.statements)


# ---------------------------------------------------------------- selected columns


@pytest.mark.asyncio
async def test_user_names_reads_only_id_and_display_name() -> None:
    session = FakeSession([(ME, "Meera Das")])

    names = await repository(session).user_names(CONFIG, visible(), frozenset({ME, STRANGER}))

    assert names == {ME: "Meera Das"}  # the unmatched ID is left out
    assert selected(session.statements[0]) == "users.id, users.full_name"
    assert "users.status" not in session.statements[0]  # former users keep their name
    assert [ME, STRANGER] in session.params[0].values()


@pytest.mark.asyncio
async def test_user_names_without_ids_runs_no_query() -> None:
    session = FakeSession()
    assert await repository(session).user_names(CONFIG, visible(), frozenset()) == {}
    assert session.statements == []


@pytest.mark.asyncio
async def test_team_member_ids_reads_only_ids() -> None:
    session = FakeSession([ME, PEER])
    ids = await repository(session).team_member_ids(CONFIG, visible(), TEAM)
    assert ids == {ME, PEER}
    assert selected(session.statements[0]) == "users.id"
    assert TEAM in session.params[0].values()


@pytest.mark.asyncio
async def test_manager_names_reads_only_managers_of_the_organization() -> None:
    session = FakeSession([(PEER, "Pooja Rao")])

    assert await repository(session).manager_names(CONFIG) == {PEER: "Pooja Rao"}

    sql, params = session.statements[0], session.params[0]
    assert selected(sql) == "users.id, users.full_name"
    assert "users.id IN (SELECT teams.manager_id" in sql
    assert "teams.organization_id = " in sql and "users.organization_id = " in sql
    assert list(params.values()) == [ORG, ORG]


@pytest.mark.asyncio
async def test_member_counts_are_grouped_by_team() -> None:
    session = FakeSession([(TEAM, 3)])
    assert await repository(session).member_counts(CONFIG) == {TEAM: 3}
    assert "GROUP BY users.team_id" in session.statements[0]
    assert "users.team_id IS NOT NULL" in session.statements[0]


# ---------------------------------------------------------------- mappings


@pytest.mark.asyncio
async def test_user_rows_map_to_records() -> None:
    record = await repository(FakeSession([user_row()])).get_user(CONFIG, visible(), ME)

    assert record is not None
    assert (record.organization_id, record.id, record.team_id) == (ORG, ME, TEAM)
    assert (record.full_name, record.email) == ("Meera Das", "meera@example.com")
    assert record.role is Role.SALES_EXECUTIVE and record.status is UserStatus.ACTIVE
    assert (record.timezone, record.invited_by) == ("Asia/Kolkata", PEER)
    assert (record.activated_at, record.deactivated_at) == (T1, None)
    assert (record.created_at, record.updated_at) == (T0, T1)


@pytest.mark.asyncio
async def test_team_and_stage_rows_map_to_records() -> None:
    team_row = Team(
        organization_id=ORG, id=TEAM, name="North", manager_id=PEER, created_at=T0, updated_at=T1
    )
    stage_row = PipelineStage(
        organization_id=ORG, id=STAGE, name="Won", position=6, type="won", updated_at=T1
    )

    team_session, stage_session = FakeSession([team_row]), FakeSession([stage_row])
    (team,) = await repository(team_session).list_teams(CONFIG)
    (stage,) = await repository(stage_session).list_stages(CONFIG)

    assert (team.id, team.name, team.manager_id) == (TEAM, "North", PEER)
    assert (team.created_at, team.updated_at) == (T0, T1)
    assert (stage.name, stage.position, stage.type) == ("Won", 6, PipelineStageType.WON)
    assert "ORDER BY lower(teams.name), teams.id" in team_session.statements[0]
    assert "ORDER BY pipeline_stages.position" in stage_session.statements[0]


@pytest.mark.asyncio
async def test_the_organization_row_maps_to_settings() -> None:
    row = Organization(
        id=ORG,
        name="Acme",
        business_email="hello@example.com",
        contact_number="+911234567",
        default_country="IN",
        currency="INR",
        default_timezone="Asia/Kolkata",
        viewer_scope="team",
        ai_enabled=True,
        ideal_customer_profile="Mid-size firms",
        status="suspended",
        status_reason="Billing",
        ai_monthly_token_limit=5_000_000,
        updated_at=T1,
    )

    record = await repository(FakeSession([row])).get_organization(CONFIG)

    assert record is not None and (record.id, record.name) == (ORG, "Acme")
    assert record.viewer_scope is ViewerScope.TEAM
    assert (record.status, record.status_reason) == (OrganizationStatus.SUSPENDED, "Billing")
    assert (record.currency, record.ai_monthly_token_limit) == ("INR", 5_000_000)


@pytest.mark.asyncio
async def test_missing_rows_are_none() -> None:
    repo = repository(FakeSession())
    assert await repo.get_user(CONFIG, visible(), STRANGER) is None
    assert await repo.get_organization(CONFIG) is None
    assert await repo.get_team(CONFIG, TEAM) is None
    assert await repo.get_stage(CONFIG, STAGE) is None
