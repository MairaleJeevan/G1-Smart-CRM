"""Reporting tools: ``get_sales_summary``, ``get_team_performance`` (LLD 6.8.2).

``get_team_performance`` is for Org Admins and Sales Managers only, and carries no AI score
(DASH-12).
"""

from datetime import date

from pydantic import BaseModel

from g1crm.modules.ai.tools.definitions.common import (
    STRICT_ARGS,
    UserOut,
    money,
    user_out,
)
from g1crm.modules.ai.tools.registry import ServiceCall, ToolInvocation, ToolResult, ToolSpec
from g1crm.modules.reporting.service import RangeName, ReportingService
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
    created: int
    converted: int


class SalesSummary(ToolResult):
    range: Range
    scope: str
    currency: str
    total_leads: int
    qualified_leads: int
    lead_conversion_rate: float | None
    active_opportunities: CountValue
    pipeline_by_stage: list[StageTotalOut]
    won: CountValue
    lost: CountValue
    win_rate: float | None
    upcoming_closes: CountValue
    pending_tasks: int
    overdue_follow_ups: int
    leads_by_source: list[SourceOut]


async def get_sales_summary(inv: ToolInvocation[RangeArgs]) -> ToolResult:
    a = inv.args
    view = await inv.services.reporting.dashboard(inv.ctx, a.range, a.from_date, a.to_date)
    m = view.metrics
    return SalesSummary(
        range=Range(
            name=view.range.name,
            from_date=view.range.from_.isoformat(),
            to_date=view.range.to.isoformat(),
        ),
        scope=view.scope.kind,
        currency=inv.ctx.org.currency,
        total_leads=m.total_leads,
        qualified_leads=m.qualified_leads,
        lead_conversion_rate=m.lead_conversion_rate,
        active_opportunities=CountValue(
            count=m.active_opportunities.count, value=money(m.active_opportunities.value)
        ),
        pipeline_by_stage=[
            StageTotalOut(stage=s.stage.name, count=s.count, value=money(s.value))
            for s in m.pipeline_by_stage
        ],
        won=CountValue(count=m.won.count, value=money(m.won.value)),
        lost=CountValue(count=m.lost.count, value=money(m.lost.value)),
        win_rate=m.win_rate,
        upcoming_closes=CountValue(
            count=m.upcoming_closes.count, value=money(m.upcoming_closes.value)
        ),
        pending_tasks=m.pending_tasks,
        overdue_follow_ups=m.overdue_follow_ups,
        leads_by_source=[
            SourceOut(source=s.source, created=s.created, converted=s.converted)
            for s in m.leads_by_source
        ],
    )


class PerformanceOut(BaseModel):
    user: UserOut | None
    leads_owned: int
    leads_converted: int
    won_count: int
    won_value: str | None
    lost_count: int
    win_rate: float | None
    tasks_completed: int
    tasks_on_time_ratio: float | None


class TeamPerformance(ToolResult):
    range: Range
    currency: str
    rows: list[PerformanceOut]


async def get_team_performance(inv: ToolInvocation[RangeArgs]) -> ToolResult:
    a = inv.args
    report = await inv.services.reporting.sales_performance(
        inv.ctx, a.range, a.from_date, a.to_date, SortSpec("won_value", SortDirection.DESC)
    )
    return TeamPerformance(
        range=Range(
            name=report.range.name,
            from_date=report.range.from_.isoformat(),
            to_date=report.range.to.isoformat(),
        ),
        currency=inv.ctx.org.currency,
        rows=[
            PerformanceOut(
                user=user_out(r.user, inv.handles),
                leads_owned=r.leads_owned,
                leads_converted=r.leads_converted,
                won_count=r.won_count,
                won_value=money(r.won_value),
                lost_count=r.lost_count,
                win_rate=r.win_rate,
                tasks_completed=r.tasks_completed,
                tasks_on_time_ratio=r.tasks_on_time_ratio,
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
        calls=(ServiceCall(ReportingService, "dashboard"),),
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
