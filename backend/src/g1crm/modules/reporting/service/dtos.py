"""Dashboard and report DTOs (LLD 3.8.13; FRD §9).

``DashboardView`` follows LLD 3.8.13; the demo adds ``lead_status`` and ``leads_by_source``
(for the status distribution and source charts). The lead-source, lead-conversion and
pipeline reports and the team rows of the performance report are demo additions to the LLD
endpoint list; every figure is computed from stored records on each request (DASH-03).
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Final

from pydantic import ConfigDict, Field

from g1crm.modules.leads.service import LeadSource, LeadStatusCounts
from g1crm.modules.organization.service import StageView
from g1crm.modules.sales.service import OpportunitySummary
from g1crm.shared.fields import Money, View
from g1crm.shared.records import UserRef

PERFORMANCE_SORTS: Final = frozenset(
    {
        "user",
        "leads_owned",
        "leads_converted",
        "won_count",
        "won_value",
        "lost_count",
        "win_rate",
        "tasks_completed",
        "tasks_on_time_ratio",
    }
)


class RangeName(StrEnum):
    THIS_MONTH = "this_month"
    LAST_MONTH = "last_month"
    THIS_QUARTER = "this_quarter"
    THIS_YEAR = "this_year"
    CUSTOM = "custom"


class ScopeName(StrEnum):
    ORGANIZATION = "organization"
    TEAM = "team"
    SELF = "self"
    VIEWER_ORGANIZATION = "viewer_organization"
    VIEWER_TEAM = "viewer_team"
    NONE = "none"


class RangeView(View):
    model_config = ConfigDict(frozen=True, populate_by_name=True, serialize_by_alias=True)

    name: RangeName
    from_: date = Field(alias="from")
    to: date
    timezone: str


class ScopeView(View):
    kind: ScopeName
    user: UserRef | None


class CountValueView(View):
    count: int
    value: Money


class StageTotal(View):
    stage: StageView
    count: int
    value: Money


class UpcomingCloses(View):
    count: int
    value: Money
    next: list[OpportunitySummary]


class ScoreCategories(View):
    high: int
    medium: int
    low: int
    not_scored: int


class SourceCount(View):
    source: LeadSource
    created: int
    converted: int
    conversion_rate: float | None


class DashboardMetrics(View):
    total_leads: int
    qualified_leads: int
    lead_conversion_rate: float | None
    active_opportunities: CountValueView
    pipeline_by_stage: list[StageTotal]
    won: CountValueView
    lost: CountValueView
    win_rate: float | None
    upcoming_closes: UpcomingCloses
    pending_tasks: int
    overdue_follow_ups: int
    leads_by_score_category: ScoreCategories
    lead_status: LeadStatusCounts
    leads_by_source: list[SourceCount]


class DashboardView(View):
    range: RangeView
    scope: ScopeView
    generated_at: datetime
    metrics: DashboardMetrics


class PerformanceRow(View):
    """LLD 3.8.13. No AI field (DASH-12)."""

    user: UserRef
    leads_owned: int
    leads_converted: int
    won_count: int
    won_value: Money
    lost_count: int
    win_rate: float | None
    tasks_completed: int
    tasks_on_time_ratio: float | None


class OwnershipSummary(View):
    """USR-API-10 (ORG-04): what an Org Admin would reassign. Archived records and converted
    leads are not counted: they keep their owner."""

    leads: int
    customers: int
    contacts: int
    open_opportunities: int
    open_tasks: int


class TeamRow(View):
    team_id: str
    team_name: str
    members: int
    leads_owned: int
    leads_converted: int
    won_count: int
    won_value: Money
    lost_count: int
    win_rate: float | None
    tasks_completed: int


class PerformanceReport(View):
    range: RangeView
    rows: list[PerformanceRow]
    teams: list[TeamRow]


class LeadReport(View):
    range: RangeView
    total: int
    qualified: int
    converted: int
    conversion_rate: float | None
    status: LeadStatusCounts
    sources: list[SourceCount]


class OwnerOutcome(View):
    user: UserRef
    won_count: int
    won_value: Money
    lost_count: int
    lost_value: Money
    win_rate: float | None


class PipelineReport(View):
    range: RangeView
    active: CountValueView
    stages: list[StageTotal]
    won: CountValueView
    lost: CountValueView
    win_rate: float | None
    average_won_value: Money | None
    by_owner: list[OwnerOutcome]


def ratio(part: int | Decimal, whole: int | Decimal) -> float | None:
    return round(float(part) / float(whole), 4) if whole else None
