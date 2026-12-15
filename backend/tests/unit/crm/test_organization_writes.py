"""Organization changes: users, teams, pipeline stages and settings (LLD 3.8.2 to 3.8.6).

Runs the real demo wiring (services, events, in-memory tables). No database: row locks,
grants and row-level security are proven by the PostgreSQL tests only.
"""

import dataclasses
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import (
    ADMIN,
    DEMO_VIEWER,
    FATIMA,
    KARAN,
    ORG,
    PRIYA,
    RAHUL,
    SNEHA,
    TEAM_NORTH,
    TEAM_WEST,
    VIKRAM,
    stage_id,
)
from g1crm.modules.audit.service import AuditAction, AuditFilter
from g1crm.modules.organization.domain.records import UserRecord
from g1crm.modules.organization.service import (
    OrganizationSettingsUpdate,
    ProfileUpdate,
    StageCreate,
    StageOrder,
    StageRename,
    TeamCreate,
    TeamRename,
    UserUpdate,
)
from g1crm.modules.organization.service.impl import ReadOnlyWiring, UserDirectoryImpl
from g1crm.shared.context import RequestContext, Role, UserStatus
from g1crm.shared.errors import (
    ContextChanged,
    CurrencyLocked,
    DuplicateName,
    G1Error,
    InvalidState,
    LastOrgAdmin,
    ManagesTeam,
    NotFound,
    PermissionDenied,
    ProtectedStage,
    StaleRecord,
    TeamNotEmpty,
    ValidationFailed,
)
from g1crm.shared.pagination import PageRequest, SortDirection
from g1crm.shared.records import RecordType
from tests.factories import user_context
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    NORTH,
    NOW,
    PRIYA_CTX,
    VIEWER_CTX,
    FixedClock,
    ctx,
    services,
)

pytestmark = pytest.mark.asyncio
VIEWER = DEMO_VIEWER.id
FOREIGN_ADMIN_CTX = user_context(Role.ORG_ADMIN)  # another organization


def stored(s: DemoServices, user_id: UUID) -> UserRecord:
    user = s.tables.organization.users.get(ORG, user_id)
    assert user is not None
    return user


def patch(s: DemoServices, user_id: UUID, **values: object) -> tuple[UserUpdate, datetime]:
    at = stored(s, user_id).updated_at
    return UserUpdate.model_validate({**values, "expected_updated_at": at}), at


async def audit_of(s: DemoServices, kind: RecordType, record_id: UUID) -> list[AuditAction]:
    page = await s.audit.search(
        ADMIN_CTX,
        AuditFilter(record_types=frozenset({kind}), record_id=record_id),
        PageRequest(),
        SortDirection.DESC,
    )
    return [entry.action for entry in page.items]


# ---------------------------------------------------------------- who may write


def _writes(s: DemoServices) -> dict[str, Callable[[RequestContext], Awaitable[object]]]:
    at = stored(s, PRIYA).updated_at
    update = UserUpdate(full_name="New Name", expected_updated_at=at)
    settings = OrganizationSettingsUpdate(name="New Name", expected_updated_at=at)
    return {
        "update_user": lambda c: s.directory.update_user(c, PRIYA, update, at),
        "deactivate": lambda c: s.directory.deactivate(c, PRIYA, at),
        "reactivate": lambda c: s.directory.reactivate(c, PRIYA, at),
        "update_settings": lambda c: s.organization.update_settings(c, settings, at),
        "set_ai_enabled": lambda c: s.organization.set_ai_enabled(c, True, at),
        "closure_state": lambda c: s.organization.closure_state(c),
        "create_team": lambda c: s.teams.create(c, TeamCreate(name="East", manager_id=VIKRAM)),
        "rename_team": lambda c: s.teams.rename(
            c, TEAM_NORTH, TeamRename(name="East", expected_updated_at=at)
        ),
        "delete_team": lambda c: s.teams.delete(c, TEAM_NORTH),
        "add_stage": lambda c: s.pipeline.add_stage(c, StageCreate(name="Demo given")),
        "rename_stage": lambda c: s.pipeline.rename_stage(
            c, stage_id("Proposal"), StageRename(name="Offer", expected_updated_at=at)
        ),
        "reorder_stages": lambda c: s.pipeline.reorder_stages(c, StageOrder(stage_ids=(uuid4(),))),
        "remove_stage": lambda c: s.opportunities.remove_stage(c, stage_id("Proposal")),
    }


@pytest.mark.parametrize("name", sorted(_writes(services())))
@pytest.mark.parametrize("context", [MANAGER_CTX, PRIYA_CTX, VIEWER_CTX], ids=lambda c: c.role)
async def test_only_an_org_admin_changes_the_organization(
    name: str, context: RequestContext
) -> None:
    s = services()
    before = s.tables.snapshot()

    with pytest.raises(PermissionDenied):
        await _writes(s)[name](context)

    assert s.tables.snapshot() == before


@pytest.mark.parametrize("name", sorted(_writes(services())))
async def test_an_admin_of_another_organization_finds_nothing(name: str) -> None:
    s = services()
    before = s.tables.snapshot()

    with pytest.raises(NotFound):
        await _writes(s)[name](FOREIGN_ADMIN_CTX)

    assert s.tables.snapshot() == before


async def test_a_directory_wired_for_reading_cannot_write() -> None:
    s = services()
    reader = UserDirectoryImpl(s.tables.organization)
    data, at = patch(s, PRIYA, full_name="New Name")

    with pytest.raises(ReadOnlyWiring):
        await reader.update_user(ADMIN_CTX, PRIYA, data, at)


# ---------------------------------------------------------------- users


async def test_a_user_update_is_saved_and_audited() -> None:
    s = services()
    data, at = patch(s, PRIYA, full_name="Priya N", team_id=TEAM_WEST)

    view = await s.directory.update_user(ADMIN_CTX, PRIYA, data, at)

    assert (view.full_name, view.team_id, view.updated_at) == ("Priya N", TEAM_WEST, NOW)
    assert stored(s, PRIYA).email == "priya@example.com"
    assert await audit_of(s, RecordType.USER, PRIYA) == [AuditAction.UPDATED]


async def test_a_stale_user_update_is_refused() -> None:
    s = services()
    data, _ = patch(s, PRIYA, full_name="Priya N")

    with pytest.raises(StaleRecord):
        await s.directory.update_user(ADMIN_CTX, PRIYA, data, NOW)


async def test_org_03_the_last_active_admin_keeps_the_role_and_stays_active() -> None:
    s = services()
    data, at = patch(s, ADMIN, role=Role.VIEWER)

    with pytest.raises(LastOrgAdmin):
        await s.directory.update_user(ADMIN_CTX, ADMIN, data, at)
    with pytest.raises(LastOrgAdmin):
        await s.directory.deactivate(ADMIN_CTX, ADMIN, at)

    # A deactivated admin does not count as another admin; an active one does.
    table = s.tables.organization.users
    second = dataclasses.replace(
        stored(s, VIEWER), role=Role.ORG_ADMIN, status=UserStatus.DEACTIVATED
    )
    table.replace(second)
    with pytest.raises(LastOrgAdmin):
        await s.directory.deactivate(ADMIN_CTX, ADMIN, at)
    table.replace(dataclasses.replace(second, status=UserStatus.ACTIVE))
    assert (await s.directory.deactivate(ADMIN_CTX, ADMIN, at)).status is UserStatus.DEACTIVATED


async def test_a_team_manager_keeps_role_and_team_until_the_team_is_gone() -> None:
    s = services()
    for change in ({"role": Role.SALES_EXECUTIVE}, {"team_id": TEAM_WEST}, {"team_id": None}):
        data, at = patch(s, VIKRAM, **change)
        with pytest.raises(ManagesTeam):
            await s.directory.update_user(ADMIN_CTX, VIKRAM, data, at)


async def test_an_org_admin_has_no_team() -> None:
    s = services()
    data, at = patch(s, PRIYA, role=Role.ORG_ADMIN)
    assert (await s.directory.update_user(ADMIN_CTX, PRIYA, data, at)).team_id is None

    data, at = patch(s, RAHUL, role=Role.ORG_ADMIN, team_id=TEAM_NORTH)
    with pytest.raises(ValidationFailed) as error:
        await s.directory.update_user(ADMIN_CTX, RAHUL, data, at)
    assert error.value.details[0].code == "team_not_allowed"


async def test_a_team_of_another_organization_is_not_found() -> None:
    s = services()
    data, at = patch(s, PRIYA, team_id=uuid4())

    with pytest.raises(NotFound) as error:
        await s.directory.update_user(ADMIN_CTX, PRIYA, data, at)
    assert error.value.details[0].field == "body.team_id"


async def test_deactivation_keeps_the_records_and_blocks_new_assignments() -> None:
    s = services()
    at = stored(s, PRIYA).updated_at
    owned = [r.id for r in s.tables.leads.all_rows(ORG) if r.owner_id == PRIYA]

    view = await s.directory.deactivate(ADMIN_CTX, PRIYA, at)

    assert (view.status, view.deactivated_at) == (UserStatus.DEACTIVATED, NOW)
    assert [r.id for r in s.tables.leads.all_rows(ORG) if r.owner_id == PRIYA] == owned
    with pytest.raises(ValidationFailed) as error:
        await s.directory.assert_can_assign_to(ADMIN_CTX, PRIYA)
    assert error.value.details[0].code == "user_not_active"
    with pytest.raises(InvalidState):
        await s.directory.deactivate(ADMIN_CTX, PRIYA, NOW)

    active = await s.directory.reactivate(ADMIN_CTX, PRIYA, NOW)
    assert (active.status, active.deactivated_at) == (UserStatus.ACTIVE, None)
    assert await audit_of(s, RecordType.USER, PRIYA) == [AuditAction.STATUS_CHANGED] * 2


async def test_everybody_edits_only_their_own_profile() -> None:
    s = services()
    viewer = ctx(Role.VIEWER, VIEWER)

    view = await s.directory.update_profile(viewer, ProfileUpdate(full_name="Dev P"))

    assert (view.id, view.full_name) == (VIEWER, "Dev P")
    assert stored(s, PRIYA).full_name == "Priya Nair"
    with pytest.raises(ValidationError):
        ProfileUpdate.model_validate({"role": "org_admin"})


async def test_d3_43_a_context_is_current_only_while_role_and_team_are_unchanged() -> None:
    s = services()
    for context in (ADMIN_CTX, MANAGER_CTX, PRIYA_CTX):
        await s.directory.assert_context_current(context)

    users = s.tables.organization.users
    original = stored(s, VIKRAM)
    for changed in (
        dataclasses.replace(original, role=Role.SALES_EXECUTIVE),
        dataclasses.replace(original, status=UserStatus.DEACTIVATED),
        dataclasses.replace(original, team_id=TEAM_WEST),
    ):
        users.replace(changed)
        with pytest.raises(ContextChanged):
            await s.directory.assert_context_current(MANAGER_CTX)
    users.replace(original)

    users.replace(dataclasses.replace(stored(s, RAHUL), team_id=TEAM_WEST))  # a member left
    with pytest.raises(ContextChanged):
        await s.directory.assert_context_current(MANAGER_CTX)


# ---------------------------------------------------------------- teams


async def test_a_team_lives_from_creation_to_deletion() -> None:
    s = services()
    users = s.tables.organization.users
    users.replace(dataclasses.replace(stored(s, VIEWER), role=Role.SALES_MANAGER))

    team = await s.teams.create(ADMIN_CTX, TeamCreate(name="East", manager_id=VIEWER))
    assert (team.manager.id, team.member_count) == (VIEWER, 1)
    assert stored(s, VIEWER).team_id == team.id
    with pytest.raises(ManagesTeam):
        await s.teams.create(ADMIN_CTX, TeamCreate(name="South", manager_id=VIEWER))

    assert isinstance(s.clock, FixedClock)
    s.clock.current += timedelta(minutes=1)
    renamed = await s.teams.rename(
        ADMIN_CTX, team.id, TeamRename(name="Far East", expected_updated_at=team.updated_at)
    )
    assert renamed.name == "Far East"

    s.clock.current += timedelta(minutes=1)
    await s.teams.delete(ADMIN_CTX, team.id)
    assert stored(s, VIEWER).team_id is None
    assert team.id not in {t.id for t in await s.teams.list_teams(ADMIN_CTX)}
    assert await audit_of(s, RecordType.TEAM, team.id) == [
        AuditAction.DELETED,
        AuditAction.UPDATED,
        AuditAction.CREATED,
    ]


async def test_org_05_a_team_with_other_members_is_not_deleted() -> None:
    s = services()
    users = s.tables.organization.users
    for member in (PRIYA, RAHUL):  # deactivated members still belong to the team
        users.replace(dataclasses.replace(stored(s, member), status=UserStatus.DEACTIVATED))

    with pytest.raises(TeamNotEmpty):
        await s.teams.delete(ADMIN_CTX, TEAM_NORTH)


async def test_team_names_are_unique_and_managers_are_active_sales_managers() -> None:
    s = services()
    at = next(t for t in await s.teams.list_teams(ADMIN_CTX) if t.id == TEAM_NORTH).updated_at

    with pytest.raises(DuplicateName):
        await s.teams.rename(
            ADMIN_CTX, TEAM_NORTH, TeamRename(name="west region (DEMO)", expected_updated_at=at)
        )
    with pytest.raises(ValidationFailed) as error:
        await s.teams.create(ADMIN_CTX, TeamCreate(name="East", manager_id=PRIYA))
    assert error.value.details[0].code == "not_a_sales_manager"
    with pytest.raises(NotFound):
        await s.teams.create(ADMIN_CTX, TeamCreate(name="East", manager_id=uuid4()))


# ---------------------------------------------------------------- pipeline stages


async def test_stages_are_added_before_won_renamed_and_reordered() -> None:
    s = services()
    added = await s.pipeline.add_stage(ADMIN_CTX, StageCreate(name="Trial"))
    names = [x.name for x in await s.pipeline.list_stages(ADMIN_CTX)]
    assert names[-3:] == ["Trial", "Won", "Lost"]

    with pytest.raises(DuplicateName):
        await s.pipeline.add_stage(ADMIN_CTX, StageCreate(name=" trial "))
    renamed = await s.pipeline.rename_stage(
        ADMIN_CTX, added.id, StageRename(name="Pilot", expected_updated_at=added.updated_at)
    )
    assert renamed.name == "Pilot"

    ids = [x.id for x in await s.pipeline.list_stages(ADMIN_CTX)]
    wanted = (ids[1], ids[0], *ids[2:])
    after = await s.pipeline.reorder_stages(ADMIN_CTX, StageOrder(stage_ids=wanted))
    assert tuple(x.id for x in after) == wanted
    assert [x.position for x in after] == list(range(len(ids)))


async def test_org_06_a_new_order_lists_every_stage_exactly_once() -> None:
    s = services()
    ids = tuple(x.id for x in await s.pipeline.list_stages(ADMIN_CTX))

    for wrong in (ids[:-1], (*ids[:-1], ids[0]), (*ids[:-1], uuid4())):
        with pytest.raises(ValidationFailed) as error:
            await s.pipeline.reorder_stages(ADMIN_CTX, StageOrder(stage_ids=wrong))
        assert error.value.details[0].code == "incomplete_order"


@pytest.mark.parametrize("name", ["Won", "Lost"])
async def test_opp_02_won_and_lost_are_never_removed(name: str) -> None:
    s = services()
    with pytest.raises(ProtectedStage):
        await s.opportunities.remove_stage(ADMIN_CTX, stage_id(name), stage_id("Proposal"))


# ---------------------------------------------------------------- settings


def settings_patch(**values: object) -> OrganizationSettingsUpdate:
    return OrganizationSettingsUpdate.model_validate({**values, "expected_updated_at": NOW})


async def test_settings_are_saved_and_audited() -> None:
    s = services()
    at = s.tables.organization.organizations[ORG].updated_at

    view = await s.organization.set_ai_enabled(ADMIN_CTX, True, at)
    view = await s.organization.update_settings(
        ADMIN_CTX, settings_patch(name="Renamed", ideal_customer_profile="Mills"), view.updated_at
    )

    assert (view.ai_enabled, view.name, view.ideal_customer_profile) == (True, "Renamed", "Mills")
    assert await audit_of(s, RecordType.ORGANIZATION, ORG) == [AuditAction.SETTINGS_CHANGED] * 2
    with pytest.raises(StaleRecord):
        await s.organization.update_settings(ADMIN_CTX, settings_patch(name="Again"), at)


async def test_org_01_the_currency_is_locked_by_any_deal_or_lead_budget() -> None:
    s = services()
    at = s.tables.organization.organizations[ORG].updated_at

    async def change() -> str:
        view = await s.organization.update_settings(ADMIN_CTX, settings_patch(currency="USD"), at)
        return view.currency

    with pytest.raises(CurrencyLocked):
        await change()
    for deal in list(s.tables.opportunities.all_rows(ORG)):
        s.tables.opportunities.table.remove(ORG, deal.id)
    with pytest.raises(CurrencyLocked):  # lead budgets remain
        await change()
    leads = s.tables.leads.table
    for n, lead in enumerate(list(s.tables.leads.all_rows(ORG))):
        # The last one is archived: it still counts.
        leads.replace(
            dataclasses.replace(
                lead, estimated_budget=lead.estimated_budget if n == 0 else None, archived_at=NOW
            )
        )
    with pytest.raises(CurrencyLocked):
        await change()
    for lead in list(s.tables.leads.all_rows(ORG)):
        leads.replace(dataclasses.replace(lead, estimated_budget=None))
    assert await change() == "USD"


# ---------------------------------------------------------------- audit trail


async def test_the_audit_trail_is_for_org_admins_of_the_organization() -> None:
    s = services()
    for context in (MANAGER_CTX, PRIYA_CTX, VIEWER_CTX):
        with pytest.raises(PermissionDenied):
            await s.audit.search(context, AuditFilter(), PageRequest())

    mine = await s.audit.search(ADMIN_CTX, AuditFilter(), PageRequest(page_size=100))
    other = await s.audit.search(FOREIGN_ADMIN_CTX, AuditFilter(), PageRequest())
    assert mine.total_items > 0 and other.total_items == 0


async def test_audit_filters_combine_and_dates_are_local_and_inclusive() -> None:
    s = services()
    users = AuditFilter(record_types=frozenset({RecordType.USER}))
    data, at = patch(s, PRIYA, full_name="Priya N")
    await s.directory.update_user(ADMIN_CTX, PRIYA, data, at)

    async def total(filters: AuditFilter) -> int:
        return (await s.audit.search(ADMIN_CTX, filters, PageRequest())).total_items

    today = NOW.astimezone(UTC).date()
    assert await total(users) == 1
    on_day = dataclasses.replace(users, occurred_from=today, occurred_to=today)
    assert await total(on_day) == 1
    assert await total(dataclasses.replace(users, actor_user_id=PRIYA)) == 0
    assert await total(dataclasses.replace(users, actions=frozenset({AuditAction.DELETED}))) == 0
    with pytest.raises(ValidationFailed):
        await total(AuditFilter(occurred_from=today, occurred_to=today.replace(day=1)))


async def test_names_used_above_are_the_demo_teams() -> None:
    """Guards the fixture: the D3-43 test relies on these being the whole team."""
    s = services()
    members = {u.id for u in s.tables.organization.users.rows(ORG) if u.team_id == TEAM_NORTH}
    west = {u.id for u in s.tables.organization.users.rows(ORG) if u.team_id == TEAM_WEST}
    assert members == NORTH and west == {SNEHA, KARAN, FATIMA}
    assert issubclass(ContextChanged, G1Error)
