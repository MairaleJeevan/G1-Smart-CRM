"""Reporting tools: ``get_sales_summary``, ``get_team_performance`` (LLD 6.8.2).

Outputs name the period each figure covers (created in the range, closed in the range, or
now) and carry fixed ``notes``, so the model cannot present a cohort figure as activity in
the range. Names, descriptions and argument schemas (``tools-v1``) are unchanged.

``get_team_performance`` is for Org Admins and Sales Managers only, and carries no AI score
(DASH-12).
"""

from datetime import date
from typing import Final

from pydantic import BaseModel

from g1crm.modules.ai.tools.definitions.common import (
    STRICT_ARGS,
    UserOut,
    money,
    user_out,
)
from g1crm.modules.ai.tools.definitions.deal_scope import deal_scope, deal_totals
from g1crm.modules.ai.tools.registry import ServiceCall, ToolInvocation, ToolResult, ToolSpec
from g1crm.modules.ai.validation.deals import DealScope
from g1crm.modules.reporting.service import RangeName, ReportingService
from g1crm.modules.sales.service import OpportunityService
from g1crm.shared.context import Role
from g1crm.shared.pagination import SortDirection, SortSpec


class RangeArgs(BaseModel):
    model_config = STRICT_ARGS
    range: RangeName
    from_date: date | None = None
    to_date: date | None = None


class Range(BaseModel):
    name: str
    from_date: str
    to_date: str


class CountValue(BaseModel):
    count: int
    value: str | None


class StageTotalOut(BaseModel):
    stage: str
    count: int
    value: str | None


class SourceOut(BaseModel):
    source: str
    created_in_range: int
    of_those_now_converted: int


# What each figure covers, in words the model can repeat (AI validation, 2026-12-13). The
# dashboard's lead figures are a cohort (FRD §9.1: leads created in the range, by their
# status now), not conversions that happened in the range; pipeline figures are a snapshot.
SALES_SUMMARY_NOTES: Final = (
    "Lead figures cover leads CREATED in the range, counted by their status NOW. "
    "of_those_now_converted includes leads converted after the range ended; "
    "it is not the number of conversions that happened during the range.",
    "This tool cannot report how many conversions happened during a range. "
    "If asked, say so instead of using of_those_now_converted.",
    "open_pipeline_now and open_pipeline_by_stage_now are open deals today, whatever the range.",
    "won_closed_in_range and lost_closed_in_range are deals closed within the range; "
    "win_rate_closed_in_range is won / (won + lost) by count.",
    "open_closing_next_30_days, pending_tasks_now and overdue_follow_ups_now are as of today.",
    "Values are in the currency field; archived records are excluded.",
)

TEAM_PERFORMANCE_NOTES: Final = (
    "One row per active, non-viewer user in your scope. Records owned by nobody, by a viewer "
    "or by an inactive user are in no row, so row totals can be lower than get_sales_summary.",
    "leads_created_in_range counts leads created in the range by their owner NOW; "
    "of_those_now_converted is how many of them are converted now (not conversions during "
    "the range).",
    "Won and lost deals are those closed within the range, credited to the owner at closing.",
    "tasks_completed_in_range counts tasks completed within the range; on_time_ratio is the "
    "share of them completed by their due time.",
    "If truncated is true, some users are missing: do not total the rows.",
)


class SalesSummary(ToolResult):
    deal_scope: DealScope
    range: Range
    scope: str
    currency: str
    leads_created_in_range: int
    of_those_now_qualified_or_converted: int
    of_those_now_converted: int
    of_those_conversion_rate: float | None
    leads_by_source: list[SourceOut]
    open_pipeline_now: CountValue
    open_pipeline_by_stage_now: list[StageTotalOut]
    won_closed_in_range: CountValue
    lost_closed_in_range: CountValue
    win_rate_closed_in_range: float | None
    open_closing_next_30_days: CountValue
    pending_tasks_now: int
    overdue_follow_ups_now: int
    notes: tuple[str, ...] = SALES_SUMMARY_NOTES


async def get_sales_summary(inv: ToolInvocation[RangeArgs]) -> ToolResult:
    a = inv.args
    view = await inv.services.reporting.dashboard(inv.ctx, a.range, a.from_date, a.to_date)
    m = view.metrics
    return SalesSummary(
        deal_scope=await deal_totals(inv),
        range=Range(
            name=view.range.name,
            from_date=view.range.from_.isoformat(),
            to_date=view.range.to.isoformat(),
        ),
        scope=view.scope.kind,
        currency=inv.ctx.org.currency,
        leads_created_in_range=m.total_leads,
        of_those_now_qualified_or_converted=m.qualified_leads,
        of_those_now_converted=m.lead_status.converted,
        of_those_conversion_rate=m.lead_conversion_rate,
        leads_by_source=[
            SourceOut(
                source=s.source, created_in_range=s.created, of_those_now_converted=s.converted
            )
            for s in m.leads_by_source
        ],
        open_pipeline_now=CountValue(
            count=m.active_opportunities.count, value=money(m.active_opportunities.value)
        ),
        open_pipeline_by_stage_now=[
            StageTotalOut(stage=s.stage.name, count=s.count, value=money(s.value))
            for s in m.pipeline_by_stage
        ],
        won_closed_in_range=CountValue(count=m.won.count, value=money(m.won.value)),
        lost_closed_in_range=CountValue(count=m.lost.count, value=money(m.lost.value)),
        win_rate_closed_in_range=m.win_rate,
        open_closing_next_30_days=CountValue(
            count=m.upcoming_closes.count, value=money(m.upcoming_closes.value)
        ),
        pending_tasks_now=m.pending_tasks,
        overdue_follow_ups_now=m.overdue_follow_ups,
    )


class PerformanceOut(BaseModel):
    user: UserOut | None
    leads_created_in_range: int
    of_those_now_converted: int
    won_closed_in_range: int
    won_value: str | None
    lost_closed_in_range: int
    win_rate_closed_in_range: float | None
    tasks_completed_in_range: int
    on_time_ratio: float | None


class TeamPerformance(ToolResult):
    deal_scope: DealScope
    range: Range
    currency: str
    rows: list[PerformanceOut]
    notes: tuple[str, ...] = TEAM_PERFORMANCE_NOTES


async def get_team_performance(inv: ToolInvocation[RangeArgs]) -> ToolResult:
    a = inv.args
    report = await inv.services.reporting.sales_performance(
        inv.ctx, a.range, a.from_date, a.to_date, SortSpec("won_value", SortDirection.DESC)
    )
    return TeamPerformance(
        deal_scope=deal_scope(inv.ctx),
        range=Range(
            name=report.range.name,
            from_date=report.range.from_.isoformat(),
            to_date=report.range.to.isoformat(),
        ),
        currency=inv.ctx.org.currency,
        rows=[
            PerformanceOut(
                user=user_out(r.user, inv.handles),
                leads_created_in_range=r.leads_owned,
                of_those_now_converted=r.leads_converted,
                won_closed_in_range=r.won_count,
                won_value=money(r.won_value),
                lost_closed_in_range=r.lost_count,
                win_rate_closed_in_range=r.win_rate,
                tasks_completed_in_range=r.tasks_completed,
                on_time_ratio=r.tasks_on_time_ratio,
            )
            for r in report.rows
        ],
    )


_RANGE_HELP = (
    "range is this_month, last_month, this_quarter, this_year or custom (custom needs "
    "from_date and to_date, ISO dates, at most 366 days)."
)

TOOLS = (
    ToolSpec(
        name="get_sales_summary",
        description=(
            "Dashboard metrics for the user's scope over a date range: leads, conversion, "
            "active pipeline, won and lost deals, win rate, upcoming closes, pending tasks, "
            "overdue follow-ups and leads by source. " + _RANGE_HELP
        ),
        arguments=RangeArgs,
        calls=(
            ServiceCall(ReportingService, "dashboard"),
            ServiceCall(OpportunityService, "pipeline_summary"),
        ),
        run=get_sales_summary,
    ),
    ToolSpec(
        name="get_team_performance",
        description=(
            "Sales performance per user over a date range: leads owned and converted, won and "
            "lost deals, win rate, tasks completed. " + _RANGE_HELP
        ),
        arguments=RangeArgs,
        calls=(ServiceCall(ReportingService, "sales_performance"),),
        run=get_team_performance,
        allowed_roles=frozenset({Role.ORG_ADMIN, Role.SALES_MANAGER}),
    ),
)
