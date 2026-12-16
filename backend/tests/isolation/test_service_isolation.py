"""T-ISO-03 and T-ISO-04 (LLD 1.17) for customers, contacts, leads and opportunities.

Service level, in memory: there is no authenticated route before F5. The expected records of
each role are written here from FRD §4.2, not computed with ``VisibilityPolicy``. Tasks and
activities follow R-3 with RB-03 option (a) (Project Owner decision 2026-12-16): a Viewer
whose scope is ``NONE`` sees no task.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import pytest

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import DEMO_VIEWER, KARAN, ORG, TEAM_NORTH
from g1crm.modules.customers.service import (
    ContactAssign,
    ContactFilter,
    ContactUpdate,
    CustomerAssign,
    CustomerFilter,
    CustomerUpdate,
)
from g1crm.modules.leads.service import LeadFilter, LeadStatus, LeadUpdate
from g1crm.modules.reporting.service import RangeName
from g1crm.modules.sales.service import (
    OpportunityAssign,
    OpportunityFilter,
    OpportunityUpdate,
    StageMove,
)
from g1crm.modules.work.service import TaskFilter
from g1crm.shared.context import RequestContext, Role, ViewerScope
from g1crm.shared.errors import NotFound
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.records import RecordKey, RecordType
from tests.factories import user_context
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    NORTH,
    NOW,
    PRIYA_CTX,
    VIEWER_CTX,
    WEST,
    WEST_MANAGER_CTX,
    services,
)

pytestmark = pytest.mark.asyncio
EVERYBODY = NORTH | WEST
PRIYA_ONLY = frozenset({PRIYA_CTX.user_id})


def _viewer(team: UUID | None, members: frozenset[UUID]) -> RequestContext:
    return user_context(
        Role.VIEWER,
        user_id=DEMO_VIEWER.id,
        organization_id=ORG,
        team_id=team,
        team_member_ids=members,
        viewer_scope=ViewerScope.TEAM,
    )


@dataclass(frozen=True)
class Case:
    """FRD §4.2: whose records the role sees, and whether it sees unassigned leads."""

    context: RequestContext
    owners: frozenset[UUID]
    unassigned_leads: bool


CASES = {
    "org_admin": Case(ADMIN_CTX, EVERYBODY, True),
    "north_manager": Case(MANAGER_CTX, NORTH, True),
    "west_manager": Case(WEST_MANAGER_CTX, WEST, True),
    "executive": Case(PRIYA_CTX, PRIYA_ONLY, True),
    "viewer_organization": Case(VIEWER_CTX, EVERYBODY, True),
    "viewer_team": Case(_viewer(TEAM_NORTH, NORTH), NORTH, False),
    "viewer_without_team": Case(_viewer(None, frozenset()), frozenset(), False),
    "other_organization": Case(user_context(Role.ORG_ADMIN), frozenset(), False),
}


async def _ids(page: Callable[[PageRequest], Awaitable[Any]]) -> set[UUID]:
    result = await page(PageRequest(page_size=100))
    assert result.total_items == len(result.items), "the fixture fits one page"
    return {item.id for item in result.items}


def _rows(s: DemoServices) -> dict[str, dict[UUID, UUID | None]]:
    """Every record of the organization: ID → owner."""
    return {
        name: {r.id: r.owner_id for r in table.all_rows(ORG)}
        for name, table in {
            "leads": s.tables.leads,
            "customers": s.tables.customers,
            "contacts": s.tables.contacts,
            "opportunities": s.tables.opportunities,
        }.items()
    }


def _expected(s: DemoServices, case: Case, name: str) -> set[UUID]:
    return {
        record_id
        for record_id, owner in _rows(s)[name].items()
        if owner in case.owners or (owner is None and case.unassigned_leads)
    }


def _lists(s: DemoServices, c: RequestContext) -> dict[str, Callable[[PageRequest], Any]]:
    by = SortSpec("created_at")
    return {
        "leads": lambda p: s.leads.list(c, LeadFilter(), p, by),
        "customers": lambda p: s.customers.list(c, CustomerFilter(), p, by),
        "contacts": lambda p: s.contacts.list(c, ContactFilter(), p, by),
        "opportunities": lambda p: s.opportunities.list(c, OpportunityFilter(), p, by),
    }


ORGANIZATION_WIDE = frozenset({"org_admin", "viewer_organization"})


def _owner_of(s: DemoServices, key: RecordKey) -> UUID | None:
    rows = _rows(s)
    table = {
        RecordType.LEAD: "leads",
        RecordType.CUSTOMER: "customers",
        RecordType.CONTACT: "contacts",
        RecordType.OPPORTUNITY: "opportunities",
    }[key.type]
    return rows[table][key.id]


def _related_visible(s: DemoServices, case: Case, key: RecordKey | None) -> bool:
    if key is None:
        return False
    owner = _owner_of(s, key)
    if owner is None:
        return key.type is RecordType.LEAD and case.unassigned_leads
    return owner in case.owners


@pytest.mark.parametrize("role", sorted(CASES))
async def test_t_iso_04_tasks_and_activities_follow_r_3(role: str) -> None:
    """Tasks: the related record (path 1) or the assignment (path 2); activities: the related
    record only (path 3). A Viewer without a scope sees no task (RB-03 option (a))."""
    s, case = services(), CASES[role]
    c = case.context
    same_org = c.organization_id == ORG
    tasks = [t for t in s.tables.work.tasks.rows(ORG) if t.archived_at is None]
    activities = [a for a in s.tables.work.activities.rows(ORG) if a.archived_at is None]
    assert len(activities) < 50, "the fixture fits one page of recent activities"

    expected_tasks = {
        t.id
        for t in tasks
        if same_org
        and role != "viewer_without_team"
        and (
            role in ORGANIZATION_WIDE
            or _related_visible(s, case, t.related)
            or t.assignee_id == c.user_id
        )
    }
    expected_activities = {
        a.id
        for a in activities
        if same_org and (role in ORGANIZATION_WIDE or _related_visible(s, case, a.related))
    }

    listed = await _ids(lambda p: s.tasks.list(c, TaskFilter(), p, SortSpec("due_at")))
    assert listed == expected_tasks
    assert {a.id for a in await s.activities.recent(c, 50)} == expected_activities
    for t in tasks:
        if t.id in expected_tasks:
            assert (await s.tasks.get(c, t.id)).id == t.id
        else:
            with pytest.raises(NotFound):
                await s.tasks.get(c, t.id)
    for a in activities:
        if a.id in expected_activities:
            assert (await s.activities.get(c, a.id)).id == a.id
        else:
            with pytest.raises(NotFound):
                await s.activities.get(c, a.id)


@pytest.mark.parametrize("name", ["leads", "customers", "contacts", "opportunities"])
@pytest.mark.parametrize("role", sorted(CASES))
async def test_t_iso_04_list_and_get_return_exactly_the_role_s_records(
    role: str, name: str
) -> None:
    s, case = services(), CASES[role]
    expected = _expected(s, case, name)

    assert await _ids(_lists(s, case.context)[name]) == expected
    for record_id in _rows(s)[name]:
        for read in (getattr(s, name).get, getattr(s, name).get_ref):
            if record_id in expected:
                assert (await read(case.context, record_id)).id == record_id
            else:
                with pytest.raises(NotFound):
                    await read(case.context, record_id)


@pytest.mark.parametrize("role", sorted(CASES))
async def test_t_iso_04_search_and_dashboard_count_only_the_role_s_records(role: str) -> None:
    s, case = services(), CASES[role]
    expected = _expected(s, case, "leads")

    matching = {
        r.id
        for r in s.tables.leads.all_rows(ORG)
        if r.id in expected and "demo" in (r.company_name or "")
    }
    assert {x.id for x in await s.leads.search(case.context, "demo", 100)} == matching
    assert (await s.leads.status_counts(case.context)).total == len(expected)

    dashboard = await s.reporting.dashboard(case.context, RangeName.THIS_MONTH)
    open_deals = {d.id for d in s.tables.opportunities.all_rows(ORG) if d.is_open}
    assert dashboard.metrics.active_opportunities.count == len(
        open_deals & _expected(s, case, "opportunities")
    )


def _by_id(s: DemoServices, c: RequestContext) -> dict[str, Callable[[UUID], Awaitable[object]]]:
    """Every service method that takes the ID of one of the four record types."""
    at = NOW
    stage = next(iter(s.tables.opportunities.all_rows(ORG))).stage_id
    return {
        "leads.history": lambda i: s.leads.history(c, i),
        "leads.scoring_input": lambda i: s.leads.get_scoring_input(c, i),
        "leads.followup_input": lambda i: s.leads.get_followup_input(c, i),
        "leads.update": lambda i: s.leads.update(c, i, LeadUpdate(expected_updated_at=at), at),
        "leads.assign": lambda i: s.leads.assign(c, i, KARAN, at),
        "leads.change_status": lambda i: s.leads.change_status(
            c, i, LeadStatus.CONTACTED, None, at
        ),
        "leads.archive": lambda i: s.leads.archive(c, i),
        "leads.restore": lambda i: s.leads.restore(c, i),
        "customers.history": lambda i: s.customers.history(c, i),
        "customers.update": lambda i: s.customers.update(
            c, i, CustomerUpdate(expected_updated_at=at), at
        ),
        "customers.assign": lambda i: s.customers.assign(
            c, i, CustomerAssign(owner_id=KARAN, expected_updated_at=at)
        ),
        "customers.archive": lambda i: s.customers.archive(c, i),
        "customers.restore": lambda i: s.customers.restore(c, i),
        "contacts.history": lambda i: s.contacts.history(c, i),
        "contacts.update": lambda i: s.contacts.update(
            c, i, ContactUpdate(expected_updated_at=at), at
        ),
        "contacts.assign": lambda i: s.contacts.assign(
            c, i, ContactAssign(owner_id=KARAN, expected_updated_at=at)
        ),
        "contacts.archive": lambda i: s.contacts.archive(c, i),
        "contacts.restore": lambda i: s.contacts.restore(c, i),
        "opportunities.history": lambda i: s.opportunities.history(c, i),
        "opportunities.update": lambda i: s.opportunities.update(
            c, i, OpportunityUpdate(expected_updated_at=at), at
        ),
        "opportunities.move_stage": lambda i: s.opportunities.move_stage(
            c, i, StageMove(stage_id=stage, expected_updated_at=at)
        ),
        "opportunities.assign": lambda i: s.opportunities.assign(
            c, i, OpportunityAssign(owner_id=KARAN, expected_updated_at=at)
        ),
        "opportunities.archive": lambda i: s.opportunities.archive(c, i),
        "opportunities.restore": lambda i: s.opportunities.restore(c, i),
    }


@pytest.mark.parametrize("method", sorted(_by_id(services(), ADMIN_CTX)))
async def test_t_iso_03_not_visible_is_not_found_and_changes_nothing(method: str) -> None:
    """Another organization, another team and an ID that does not exist answer alike."""
    s = services()
    name = method.split(".")[0]
    records = _rows(s)[name]
    a_record = next(i for i, owner in records.items() if owner in NORTH)
    before = s.tables.snapshot()
    messages = set()

    for case, record_id in (
        (CASES["other_organization"], a_record),
        (CASES["west_manager"], a_record),
        (CASES["org_admin"], uuid4()),
    ):
        with pytest.raises(NotFound) as error:
            await _by_id(s, case.context)[method](record_id)
        messages.add(str(error.value))

    assert len(messages) == 1
    assert s.tables.snapshot() == before
