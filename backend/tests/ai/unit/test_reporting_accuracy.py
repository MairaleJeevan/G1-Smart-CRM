"""AI validation (2026-12-13): the reporting tools agree with the CRM services and with an
independent recount of the records, say which period each figure covers, and every tool
runs only declared, read-only service methods after strict argument validation.

The recount reads the in-memory tables directly (organization-wide, archived excluded) and
uses the range the tool reports, in the organization's time zone. Fixed clock: 2026-12-15.
"""

import json
from dataclasses import fields
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest

from g1crm.api.demo_data import ORG
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.gateway.requests import ToolCall
from g1crm.modules.ai.tools.definitions import build_registry
from g1crm.modules.ai.tools.executor import ToolExecutor
from g1crm.modules.ai.tools.handles import HandleTable
from g1crm.modules.leads.domain.status import LeadStatus
from g1crm.modules.reporting.service import RangeName
from g1crm.shared.pagination import SortDirection, SortSpec
from g1crm.shared.readonly import is_read_only
from tests.unit.crm.support import ADMIN_CTX, MANAGER_CTX, NOW, services

RANGES: list[dict[str, Any]] = [
    {"range": "this_month"},
    {"range": "last_month"},
    {"range": "this_quarter"},
    {"range": "this_year"},
    {"range": "custom", "from_date": "2026-11-15", "to_date": "2026-12-05"},
]


def crm_of(s: Any) -> CrmServices:
    return CrmServices(**{f.name: getattr(s, f.name) for f in fields(CrmServices)})


async def run(s: Any, name: str, args: dict[str, Any], ctx: Any = ADMIN_CTX) -> dict[str, Any]:
    outcome = await ToolExecutor(build_registry(), crm_of(s)).execute(
        ctx, ToolCall("toolu_1", name, args), HandleTable(), NOW
    )
    assert not outcome.is_error, outcome.content
    payload = outcome.content.split(">", 1)[1].rsplit("</crm_data>", 1)[0]
    result: dict[str, Any] = json.loads(payload)
    return result


def local_day(moment: datetime) -> date:
    return moment.astimezone(ADMIN_CTX.timezone).date()


def within(moment: datetime | None, period: dict[str, str]) -> bool:
    if moment is None:
        return False
    day = local_day(moment)
    return date.fromisoformat(period["from_date"]) <= day <= date.fromisoformat(period["to_date"])


def money(value: Decimal) -> str:
    return f"{value:.2f}"


# ---------------------------------------------------------------- A. reporting accuracy


@pytest.mark.asyncio
@pytest.mark.parametrize("args", RANGES, ids=[a["range"] for a in RANGES])
async def test_sales_summary_matches_an_independent_recount(args: dict[str, Any]) -> None:
    s = services()
    out = await run(s, "get_sales_summary", args)
    period = out["range"]
    leads = [r for r in s.tables.leads.all_rows(ORG) if r.archived_at is None]
    deals = [r for r in s.tables.opportunities.all_rows(ORG) if r.archived_at is None]

    created = [r for r in leads if within(r.created_at, period)]
    cohort = [r for r in created if r.status is LeadStatus.CONVERTED]
    qualified = [r for r in created if r.status in (LeadStatus.QUALIFIED, LeadStatus.CONVERTED)]
    assert out["leads_created_in_range"] == len(created)
    assert out["of_those_now_converted"] == len(cohort)
    assert out["of_those_now_qualified_or_converted"] == len(qualified)
    by_source = sum(row["of_those_now_converted"] for row in out["leads_by_source"])
    assert by_source == len(cohort)

    open_deals = [r for r in deals if r.is_open]
    open_value = sum((r.value for r in open_deals), Decimal("0"))
    assert out["open_pipeline_now"] == {"count": len(open_deals), "value": money(open_value)}
    stages = out["open_pipeline_by_stage_now"]
    assert sum(row["count"] for row in stages) == len(open_deals)
    assert sum(Decimal(row["value"]) for row in stages) == open_value

    closed = [r for r in deals if not r.is_open and within(r.closed_at, period)]
    won = [r for r in closed if r.stage_type == "won"]
    lost = [r for r in closed if r.stage_type != "won"]
    assert out["won_closed_in_range"] == {
        "count": len(won),
        "value": money(sum((r.value for r in won), Decimal("0"))),
    }
    assert out["lost_closed_in_range"] == {
        "count": len(lost),
        "value": money(sum((r.value for r in lost), Decimal("0"))),
    }
    if closed:
        assert out["win_rate_closed_in_range"] == pytest.approx(len(won) / len(closed), abs=1e-4)
    else:
        assert out["win_rate_closed_in_range"] is None


@pytest.mark.asyncio
async def test_lead_conversion_is_a_cohort_and_the_tool_says_so() -> None:
    """Confirmed defect (live demo, this_month): the tool reported an unlabelled
    ``lead_conversion_rate`` of 0.0 while a lead was converted that month (it had been
    created the month before). The figure is a cohort; the output now says so."""
    s = services()
    leads = [r for r in s.tables.leads.all_rows(ORG) if r.archived_at is None]
    differing = []
    for args in RANGES:
        out = await run(s, "get_sales_summary", args)
        period = out["range"]
        during = sum(1 for r in leads if within(r.converted_at, period))
        cohort = sum(
            1 for r in leads if within(r.created_at, period) and r.converted_at is not None
        )
        assert out["of_those_now_converted"] == cohort
        if during != cohort:
            differing.append(out)

    assert differing  # the seed has a range where the two readings disagree
    for out in differing:
        notes = " ".join(out["notes"])
        assert "not the number of conversions that happened during the range" in notes
        assert "cannot report how many conversions happened during a range" in notes
        assert "lead_conversion_rate" not in out and "total_leads" not in out


@pytest.mark.asyncio
@pytest.mark.parametrize("ctx", [ADMIN_CTX, MANAGER_CTX], ids=["org_admin", "sales_manager"])
async def test_sales_summary_is_the_dashboard_of_the_callers_scope(ctx: Any) -> None:
    s = services()
    out = await run(s, "get_sales_summary", {"range": "this_quarter"}, ctx)
    m = (await s.reporting.dashboard(ctx, RangeName.THIS_QUARTER)).metrics

    assert out["leads_created_in_range"] == m.total_leads
    assert out["of_those_now_converted"] == m.lead_status.converted
    assert out["open_pipeline_now"]["count"] == m.active_opportunities.count
    assert out["won_closed_in_range"]["count"] == m.won.count
    assert out["pending_tasks_now"] == m.pending_tasks
    assert out["overdue_follow_ups_now"] == m.overdue_follow_ups


@pytest.mark.asyncio
async def test_team_performance_matches_the_report_and_explains_missing_owners() -> None:
    s = services()
    out = await run(s, "get_team_performance", {"range": "this_year"})
    report = await s.reporting.sales_performance(
        ADMIN_CTX, RangeName.THIS_YEAR, None, None, SortSpec("won_value", SortDirection.DESC)
    )
    summary = await run(s, "get_sales_summary", {"range": "this_year"})

    assert [r["user"]["name"] for r in out["rows"]] == [r.user.full_name for r in report.rows]
    for row, expected in zip(out["rows"], report.rows, strict=True):
        assert row["leads_created_in_range"] == expected.leads_owned
        assert row["of_those_now_converted"] == expected.leads_converted
        assert row["won_closed_in_range"] == expected.won_count
        assert row["lost_closed_in_range"] == expected.lost_count
        assert row["tasks_completed_in_range"] == expected.tasks_completed

    # Won and lost reconcile with the dashboard; leads owned by nobody are in no row.
    rows = out["rows"]
    assert sum(r["won_closed_in_range"] for r in rows) == summary["won_closed_in_range"]["count"]
    assert sum(r["lost_closed_in_range"] for r in rows) == summary["lost_closed_in_range"]["count"]
    period = out["range"]
    row_users = {u.id for u in (r.user for r in report.rows)}
    outside = [
        r
        for r in s.tables.leads.all_rows(ORG)
        if r.archived_at is None and within(r.created_at, period) and r.owner_id not in row_users
    ]
    assert (
        sum(r["leads_created_in_range"] for r in rows) + len(outside)
        == summary["leads_created_in_range"]
    )
    assert "can be lower than get_sales_summary" in " ".join(out["notes"])


@pytest.mark.asyncio
async def test_pipeline_summary_matches_the_open_deals() -> None:
    s = services()
    out = await run(s, "get_pipeline_summary", {})
    open_deals = [
        r for r in s.tables.opportunities.all_rows(ORG) if r.archived_at is None and r.is_open
    ]

    assert sum(row["count"] for row in out["stages"]) == len(open_deals)
    assert sum(Decimal(row["total_value"]) for row in out["stages"]) == sum(
        (r.value for r in open_deals), Decimal("0")
    )


# ---------------------------------------------------------------- B. tool execution


class _Untouchable:
    """A service that fails the test if a tool reaches it."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"service reached before validation: {name}")


TOOL_NAMES = build_registry().names()


def test_the_catalogue_has_the_thirteen_tools() -> None:
    assert len(TOOL_NAMES) == 13


@pytest.mark.asyncio
@pytest.mark.parametrize("name", TOOL_NAMES)
async def test_every_tool_validates_arguments_strictly_before_any_service_call(
    name: str,
) -> None:
    untouchable = CrmServices(**{f.name: _Untouchable() for f in fields(CrmServices)})
    executor = ToolExecutor(build_registry(), untouchable)

    for bad in (
        {"organization_id": "00000000-0000-0000-0000-000000000001"},  # unknown field
        {"limit": "5", "range": 7, "ref": 3, "text": 9},  # wrong types, no coercion
        ["not", "an", "object"],
    ):
        outcome = await executor.execute(
            ADMIN_CTX, ToolCall("toolu_1", name, bad), HandleTable(), NOW
        )
        assert outcome.is_error and outcome.record.rejection_reason == "invalid_parameters"


def test_every_declared_service_call_is_read_only_on_an_approved_crm_service() -> None:
    registry = build_registry()
    approved = {f.type for f in fields(CrmServices)}
    implementations = crm_of(services())
    by_protocol = {f.type: getattr(implementations, f.name) for f in fields(CrmServices)}

    for name in registry.names():
        spec = registry.get(name)
        assert spec is not None and spec.access == "read_only" and spec.calls
        for call in spec.calls:
            assert call.protocol in approved, f"{name}: {call.protocol}"
            assert is_read_only(getattr(call.protocol, call.method)), f"{name}: {call.method}"
            concrete = getattr(by_protocol[call.protocol], call.method)
            assert is_read_only(concrete), f"{name}: implementation of {call.method}"


@pytest.mark.asyncio
async def test_a_failing_tool_is_contained_and_reveals_nothing() -> None:
    class Broken:
        def __getattr__(self, name: str) -> Any:
            async def fail(*_: Any, **__: Any) -> Any:
                raise RuntimeError("secret detail sk-not-real")

            return fail

    s = services()
    crm = crm_of(s)
    broken = CrmServices(
        **{**{f.name: getattr(crm, f.name) for f in fields(crm)}, "reporting": Broken()}
    )
    outcome = await ToolExecutor(build_registry(), broken).execute(
        ADMIN_CTX,
        ToolCall("toolu_1", "get_sales_summary", {"range": "this_month"}),
        HandleTable(),
        NOW,
    )

    assert outcome.is_error and outcome.content == "The tool failed"
    assert outcome.record.decision == "allowed" and "sk-" not in outcome.content
