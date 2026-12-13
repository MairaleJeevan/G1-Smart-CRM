"""Tasks, activities and reporting (FRD §3.10, §3.11, TASK-02 to 07, ACT-01 to 04, §9,
DASH-01 to 11, R-3 visibility). The real demo wiring with a fixed clock."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import KARAN, PRIYA, RAHUL, VIKRAM, demo_id
from g1crm.modules.reporting.service import RangeName
from g1crm.modules.sales.service import OpportunityAssign
from g1crm.modules.work.service import (
    ActivityCreate,
    ActivityUpdate,
    MyTaskGroup,
    TaskCreate,
    TaskFilter,
    TaskStatus,
    TaskUpdate,
    TimelineFilter,
)
from g1crm.shared.errors import NotFound, PermissionDenied, ValidationFailed
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.records import RecordKey, RecordType
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    NOW,
    PRIYA_CTX,
    RAHUL_CTX,
    VIEWER_CTX,
    ctx,
    services,
)

ALL = PageRequest(page=1, page_size=100)
SUNRISE = demo_id("customer", "sunrise")
UNIFORMS = demo_id("deal", "sunrise-uniforms")
PRIYA_LEAD = demo_id("lead", 2)
RAHUL_TASK = demo_id("task", 3)  # overdue, related to Rahul's deal


@pytest.fixture
def s() -> DemoServices:
    return services()


def task(**extra: object) -> TaskCreate:
    data: dict[str, object] = {"title": "Call back", "due_at": NOW + timedelta(days=2)}
    data.update(extra)
    return TaskCreate.model_validate(data)


# ---------------------------------------------------------------- tasks


@pytest.mark.asyncio
async def test_task_assignee_rules(s: DemoServices) -> None:
    mine = await s.tasks.create(PRIYA_CTX, task())
    assert mine.assignee.id == PRIYA and mine.status is TaskStatus.PENDING

    with pytest.raises(NotFound) as outside:  # TASK-02: executives assign only to themselves
        await s.tasks.create(PRIYA_CTX, task(assignee_id=RAHUL))
    assert outside.value.details[0].field == "body.assignee_id"
    team = await s.tasks.create(MANAGER_CTX, task(assignee_id=RAHUL))
    assert team.assignee.id == RAHUL
    with pytest.raises(NotFound):
        await s.tasks.create(MANAGER_CTX, task(assignee_id=KARAN))  # other team


@pytest.mark.asyncio
async def test_completing_and_reopening(s: DemoServices) -> None:
    created = await s.tasks.create(PRIYA_CTX, task(related={"type": "lead", "id": str(PRIYA_LEAD)}))

    done = await s.tasks.update(
        PRIYA_CTX,
        created.id,
        TaskUpdate(status=TaskStatus.COMPLETED, expected_updated_at=created.updated_at),
        created.updated_at,
    )
    assert done.completed_at == NOW  # TASK-05
    reopened = await s.tasks.update(
        PRIYA_CTX,
        done.id,
        TaskUpdate(status=TaskStatus.PENDING, expected_updated_at=done.updated_at),
        done.updated_at,
    )
    assert reopened.completed_at is None
    assert reopened.related is not None and reopened.related.label == "Pooja Agarwal"


@pytest.mark.asyncio
async def test_task_visibility_and_update_rights(s: DemoServices) -> None:
    with pytest.raises(NotFound):  # R-3: Rahul's deal is not visible to Priya
        await s.tasks.get(PRIYA_CTX, RAHUL_TASK)
    rahul_task = await s.tasks.get(RAHUL_CTX, RAHUL_TASK)
    assert rahul_task.is_overdue  # TASK-04

    delegated = await s.tasks.create(MANAGER_CTX, task(assignee_id=PRIYA))
    seen = await s.tasks.get(PRIYA_CTX, delegated.id)  # path 2: assigned to me
    assert "edit" in seen.allowed_actions
    with pytest.raises(PermissionDenied):  # TASK-07: not assignee, creator or editor
        await s.tasks.update(
            VIEWER_CTX,
            delegated.id,
            TaskUpdate(title="x", expected_updated_at=seen.updated_at),
            seen.updated_at,
        )


@pytest.mark.asyncio
async def test_my_tasks_groups_and_filters(s: DemoServices) -> None:
    summary = await s.tasks.my_tasks_summary(RAHUL_CTX)
    overdue = await s.tasks.my_tasks(RAHUL_CTX, MyTaskGroup.OVERDUE, ALL)
    listed = await s.tasks.list(ADMIN_CTX, TaskFilter(overdue=True), ALL, SortSpec("due_at"))

    assert summary.overdue == overdue.total_items >= 1
    assert all(t.is_overdue for t in overdue.items)
    assert all(t.is_overdue for t in listed.items)
    due = [t.due_at for t in listed.items]
    assert due == sorted(due)


# ---------------------------------------------------------------- activities


@pytest.mark.asyncio
async def test_activity_rules(s: DemoServices) -> None:
    related = {"type": "opportunity", "id": str(UNIFORMS)}
    with pytest.raises(ValidationFailed) as future:
        await s.activities.log(
            PRIYA_CTX,
            ActivityCreate.model_validate(
                {
                    "type": "call",
                    "subject": "Later",
                    "related": related,
                    "occurred_at": NOW + timedelta(minutes=5),
                }
            ),
        )
    assert future.value.details[0].code == "occurred_in_future"
    with pytest.raises(ValidationFailed):  # duration only for calls and meetings
        await s.activities.log(
            PRIYA_CTX,
            ActivityCreate.model_validate(
                {"type": "note", "subject": "Note", "related": related, "duration_minutes": 10}
            ),
        )
    with pytest.raises(ValidationFailed):  # follow-up only for calls and meetings (ACT-04)
        await s.activities.log(
            PRIYA_CTX,
            ActivityCreate.model_validate(
                {
                    "type": "email",
                    "subject": "Mail",
                    "related": related,
                    "follow_up_task": task().model_dump(),
                }
            ),
        )


@pytest.mark.asyncio
async def test_call_with_follow_up_and_creator_only_edits(s: DemoServices) -> None:
    logged = await s.activities.log(
        PRIYA_CTX,
        ActivityCreate.model_validate(
            {
                "type": "call",
                "subject": "Pricing call",
                "duration_minutes": 20,
                "related": {"type": "opportunity", "id": str(UNIFORMS)},
                "follow_up_task": task(title="Send revised quote").model_dump(),
            }
        ),
    )
    assert logged.follow_up_task is not None
    assert (
        logged.follow_up_task.related is not None and logged.follow_up_task.related.id == UNIFORMS
    )

    with pytest.raises(PermissionDenied):
        await s.activities.update(
            MANAGER_CTX,
            logged.activity.id,
            ActivityUpdate(subject="x", expected_updated_at=logged.activity.updated_at),
            logged.activity.updated_at,
        )
    edited = await s.activities.update(
        PRIYA_CTX,
        logged.activity.id,
        ActivityUpdate(
            subject="Pricing call (edited)", expected_updated_at=logged.activity.updated_at
        ),
        logged.activity.updated_at,
    )
    assert edited.subject == "Pricing call (edited)"


@pytest.mark.asyncio
async def test_customer_timeline_combines_contacts_and_deals(s: DemoServices) -> None:
    key = RecordKey(RecordType.CUSTOMER, SUNRISE)
    combined = await s.activities.timeline(ADMIN_CTX, key, TimelineFilter(), ALL)
    own = await s.activities.timeline(ADMIN_CTX, key, TimelineFilter(combined=False), ALL)

    types = {a.related.type for a in combined.items}
    assert RecordType.OPPORTUNITY in types  # CUST-02
    assert own.total_items < combined.total_items
    times = [a.occurred_at for a in combined.items]
    assert times == sorted(times, reverse=True)  # ACT-02


@pytest.mark.asyncio
async def test_recent_activities_respect_visibility(s: DemoServices) -> None:
    everything = await s.activities.recent(ADMIN_CTX, 50)
    priya = await s.activities.recent(PRIYA_CTX, 50)

    assert len(priya) < len(everything)
    owners = {a.related.visible for a in priya}
    assert owners == {True}


# ---------------------------------------------------------------- reporting


@pytest.mark.asyncio
async def test_dashboard_is_computed_from_records(s: DemoServices) -> None:
    view = await s.reporting.dashboard(ADMIN_CTX, RangeName.THIS_YEAR)
    m = view.metrics
    summary = await s.opportunities.pipeline_summary(ADMIN_CTX)

    assert m.active_opportunities.count == sum(c.count for c in summary.columns)
    assert m.active_opportunities.value == sum(c.total_value for c in summary.columns)
    assert m.lead_status.total == m.total_leads
    assert m.leads_by_score_category.not_scored == m.total_leads  # the demo never scores
    assert m.win_rate == round(m.won.count / (m.won.count + m.lost.count), 4)
    assert view.scope.kind == "organization"


@pytest.mark.asyncio
async def test_manager_figures_equal_the_sum_of_the_team(s: DemoServices) -> None:
    team = await s.reporting.dashboard(MANAGER_CTX, RangeName.THIS_YEAR)
    members = [
        await s.reporting.dashboard(MANAGER_CTX, RangeName.THIS_YEAR, user_id=u)
        for u in (VIKRAM, PRIYA, RAHUL)
    ]

    assert team.metrics.active_opportunities.value == sum(
        (m.metrics.active_opportunities.value for m in members), Decimal("0")
    )
    assert team.metrics.won.count == sum(m.metrics.won.count for m in members)
    with pytest.raises(NotFound):
        await s.reporting.dashboard(MANAGER_CTX, RangeName.THIS_YEAR, user_id=KARAN)
    with pytest.raises(PermissionDenied):
        await s.reporting.dashboard(PRIYA_CTX, RangeName.THIS_YEAR, user_id=PRIYA)


@pytest.mark.asyncio
async def test_won_deal_stays_credited_after_reassignment(s: DemoServices) -> None:
    won_id = demo_id("deal", "greenfield-expansion")  # won by Priya
    deal = await s.opportunities.get(ADMIN_CTX, won_id)
    await s.opportunities.assign(
        ADMIN_CTX, won_id, OpportunityAssign(owner_id=RAHUL, expected_updated_at=deal.updated_at)
    )

    report = await s.reporting.sales_performance(
        ADMIN_CTX, RangeName.THIS_YEAR, None, None, SortSpec("user")
    )
    priya = next(r for r in report.rows if r.user.id == PRIYA)
    assert priya.won_value >= deal.value  # FRD D2
    assert {t.team_name for t in report.teams} == {"North Region (demo)", "West Region (demo)"}


@pytest.mark.asyncio
async def test_performance_report_needs_the_permission_and_exports_csv(s: DemoServices) -> None:
    with pytest.raises(PermissionDenied):
        await s.reporting.sales_performance(
            PRIYA_CTX, RangeName.THIS_MONTH, None, None, SortSpec("user")
        )

    csv_text = await s.reporting.sales_performance_csv(
        MANAGER_CTX, RangeName.THIS_YEAR, None, None, SortSpec("won_value")
    )
    lines = csv_text.strip().splitlines()
    assert lines[0].startswith("user,leads_owned,leads_converted,won_count")
    assert len(lines) == 1 + 3  # the North team only


@pytest.mark.asyncio
async def test_custom_range_validation(s: DemoServices) -> None:
    with pytest.raises(ValidationFailed):
        await s.reporting.dashboard(ADMIN_CTX, RangeName.CUSTOM)
    with pytest.raises(ValidationFailed):
        await s.reporting.dashboard(ADMIN_CTX, RangeName.CUSTOM, date(2026, 5, 2), date(2026, 5, 1))
    with pytest.raises(ValidationFailed):
        await s.reporting.dashboard(ADMIN_CTX, RangeName.CUSTOM, date(2025, 1, 1), date(2026, 6, 1))
    view = await s.reporting.dashboard(
        ADMIN_CTX, RangeName.CUSTOM, date(2026, 11, 1), date(2026, 12, 31)
    )
    assert view.range.from_ == date(2026, 11, 1)


@pytest.mark.asyncio
async def test_archived_records_do_not_count(s: DemoServices) -> None:
    before = await s.reporting.dashboard(ADMIN_CTX, RangeName.THIS_YEAR)
    await s.leads.archive(ADMIN_CTX, PRIYA_LEAD)
    after = await s.reporting.dashboard(ADMIN_CTX, RangeName.THIS_YEAR)

    assert after.metrics.total_leads == before.metrics.total_leads - 1


def test_ctx_helper_builds_viewers() -> None:
    from g1crm.shared.context import Role

    assert ctx(Role.VIEWER, KARAN).viewer_scope is not None
