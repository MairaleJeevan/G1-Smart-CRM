"""Reporting service (imported only by composition roots, LLD 1.8.1).

Every figure comes from the caller-scoped ``metrics`` of leads, sales and work, so records
outside the caller's scope never count (DASH-01) and archived records are excluded
(DASH-03). Won and lost are credited to ``owner_at_close`` (FRD D2). No AI field is used
(DASH-12): leads always count as "not scored" because the demo does not score.
"""

import csv
import io
from collections.abc import Callable, Iterable
from datetime import date
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from g1crm.modules.customers.service import (
    ContactFilter,
    ContactService,
    CustomerFilter,
    CustomerService,
)
from g1crm.modules.leads.service import LeadFilter, LeadService, LeadStatus
from g1crm.modules.organization.service import (
    TeamService,
    UserDirectory,
    UserSummary,
    UserView,
)
from g1crm.modules.reporting.service.dtos import (
    CountValueView,
    DashboardMetrics,
    DashboardView,
    LeadReport,
    OwnerOutcome,
    OwnershipSummary,
    PerformanceReport,
    PerformanceRow,
    PipelineReport,
    RangeName,
    RangeView,
    ScopeName,
    ScopeView,
    ScoreCategories,
    SourceCount,
    StageTotal,
    TeamRow,
    UpcomingCloses,
    ratio,
)
from g1crm.modules.reporting.service.ranges import resolve_range
from g1crm.modules.sales.service import (
    CountValue,
    DealStatus,
    OpportunityFilter,
    OpportunityService,
)
from g1crm.modules.work.service import TaskFilter, TaskService, TaskStatus
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext, Role, UserStatus, ViewerScope
from g1crm.shared.errors import ErrorDetail, NotFound, PermissionDenied
from g1crm.shared.pagination import PageRequest, SortDirection, SortSpec
from g1crm.shared.readonly import read_only
from g1crm.shared.records import DateRange, UserRef

CSV_COLUMNS: Final = (
    "user",
    "leads_owned",
    "leads_converted",
    "won_count",
    "won_value",
    "lost_count",
    "win_rate",
    "tasks_completed",
    "tasks_on_time_ratio",
)
_FORMULA_START: Final = ("=", "+", "-", "@", "\t", "\r")

type Rows = list[PerformanceRow]


def _cv(total: CountValue) -> CountValueView:
    return CountValueView(count=total.count, value=total.value)


def _csv_cell(value: object) -> str:
    """IMP-08 formula escaping for exported text."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


class ReportingServiceImpl:
    def __init__(
        self,
        leads: LeadService,
        customers: CustomerService,
        contacts: ContactService,
        opportunities: OpportunityService,
        tasks: TaskService,
        directory: UserDirectory,
        teams: TeamService,
        clock: Clock,
    ) -> None:
        self._leads = leads
        self._customers = customers
        self._contacts = contacts
        self._opportunities = opportunities
        self._tasks = tasks
        self._directory = directory
        self._teams = teams
        self._clock = clock

    @read_only
    async def ownership_summary(self, ctx: RequestContext, user_id: UUID) -> OwnershipSummary:
        ctx.require(Permission.ORG_ADMINISTER)
        await self._directory.get_user(ctx, user_id)
        owners, one, newest = frozenset({user_id}), PageRequest(page_size=1), SortSpec("created_at")
        leads = await self._leads.list(
            ctx,
            LeadFilter(owner_ids=owners, statuses=frozenset(LeadStatus) - {LeadStatus.CONVERTED}),
            one,
            newest,
        )
        customers = await self._customers.list(ctx, CustomerFilter(owner_ids=owners), one, newest)
        contacts = await self._contacts.list(ctx, ContactFilter(owner_ids=owners), one, newest)
        opportunities = await self._opportunities.list(
            ctx,
            OpportunityFilter(owner_ids=owners, statuses=frozenset({DealStatus.OPEN})),
            one,
            newest,
        )
        tasks = await self._tasks.list(
            ctx,
            TaskFilter(
                assignee_ids=owners,
                statuses=frozenset({TaskStatus.PENDING, TaskStatus.IN_PROGRESS}),
            ),
            one,
            newest,
        )
        return OwnershipSummary(
            leads=leads.total_items,
            customers=customers.total_items,
            contacts=contacts.total_items,
            open_opportunities=opportunities.total_items,
            open_tasks=tasks.total_items,
        )

    # ------------------------------------------------------------------ helpers
    def _range(
        self, ctx: RequestContext, name: RangeName, start: date | None, end: date | None
    ) -> tuple[DateRange, RangeView]:
        period = resolve_range(ctx, name, start, end, self._clock.now())
        view = RangeView(name=name, from_=period.start, to=period.end, timezone=str(ctx.timezone))
        return period, view

    def _scope_name(self, ctx: RequestContext) -> ScopeName:
        match ctx.role:
            case Role.ORG_ADMIN:
                return ScopeName.ORGANIZATION
            case Role.SALES_MANAGER:
                return ScopeName.TEAM
            case Role.SALES_EXECUTIVE:
                return ScopeName.SELF
            case _:
                if ctx.viewer_scope is ViewerScope.ORGANIZATION:
                    return ScopeName.VIEWER_ORGANIZATION
                return ScopeName.VIEWER_TEAM if ctx.team_id else ScopeName.NONE

    async def _user_filter(
        self, ctx: RequestContext, user_id: UUID | None
    ) -> tuple[frozenset[UUID], UserRef | None]:
        """DASH-01: Org Admins and Managers may filter by a user within their scope."""
        if user_id is None:
            return frozenset(), None
        if ctx.role not in (Role.ORG_ADMIN, Role.SALES_MANAGER):
            raise PermissionDenied("Only Org Admins and Managers can filter by user.")
        in_scope = ctx.role is Role.ORG_ADMIN or user_id in (ctx.team_member_ids | {ctx.user_id})
        names = await self._directory.names(ctx, frozenset({user_id}))
        if not in_scope or names.get(user_id) in (None, "Unknown user"):
            raise NotFound(
                "User not found.",
                details=[ErrorDetail("query.user_id", "not_found", "This user was not found.")],
            )
        return frozenset({user_id}), UserRef(id=user_id, full_name=names[user_id])

    async def _report_users(self, ctx: RequestContext) -> list[UserSummary]:
        """DASH-10: one row per user in scope (Org Admin: organization; Manager: team)."""
        ctx.require(Permission.REPORT_PERFORMANCE)
        # A UserSummary carries no status: that listing is active users only (USR-API-01).
        users: list[UserSummary] = [
            u
            for u in await self._directory.list_users(ctx)
            if not (isinstance(u, UserView) and u.status is not UserStatus.ACTIVE)
            and u.role is not Role.VIEWER
        ]
        if ctx.role is Role.SALES_MANAGER:
            team = ctx.team_member_ids | {ctx.user_id}
            users = [u for u in users if u.id in team]
        return users

    # ------------------------------------------------------------------ dashboard
    @read_only
    async def dashboard(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None = None,
        end: date | None = None,
        user_id: UUID | None = None,
    ) -> DashboardView:
        period, range_view = self._range(ctx, range_name, start, end)
        owners, user = await self._user_filter(ctx, user_id)
        leads = await self._leads.metrics(ctx, period, owners)
        sales = await self._opportunities.metrics(ctx, period, owners)
        tasks = await self._tasks.metrics(ctx, period, owners)
        metrics = DashboardMetrics(
            total_leads=leads.total,
            qualified_leads=leads.qualified,
            lead_conversion_rate=ratio(leads.converted, leads.total),
            active_opportunities=_cv(sales.active),
            pipeline_by_stage=[
                StageTotal(stage=s, count=t.count, value=t.value)
                for s, t in sales.pipeline_by_stage
            ],
            won=_cv(sales.won),
            lost=_cv(sales.lost),
            win_rate=ratio(sales.won.count, sales.won.count + sales.lost.count),
            upcoming_closes=UpcomingCloses(
                count=sales.upcoming_closes.count,
                value=sales.upcoming_closes.value,
                next=list(sales.next_closes),
            ),
            pending_tasks=tasks.pending,
            overdue_follow_ups=tasks.overdue,
            leads_by_score_category=ScoreCategories(
                high=0, medium=0, low=0, not_scored=leads.total
            ),
            lead_status=leads.status_counts,
            leads_by_source=[
                SourceCount(
                    source=row.source,
                    created=row.created,
                    converted=row.converted,
                    conversion_rate=ratio(row.converted, row.created),
                )
                for row in leads.by_source
            ],
        )
        return DashboardView(
            range=range_view,
            scope=ScopeView(kind=self._scope_name(ctx), user=user),
            generated_at=self._clock.now(),
            metrics=metrics,
        )

    # ------------------------------------------------------------------ performance
    async def _performance(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None,
        end: date | None,
        sort: SortSpec,
    ) -> PerformanceReport:
        users = await self._report_users(ctx)
        period, range_view = self._range(ctx, range_name, start, end)
        leads = await self._leads.metrics(ctx, period)
        sales = await self._opportunities.metrics(ctx, period)
        tasks = await self._tasks.metrics(ctx, period)
        rows: Rows = []
        for u in users:
            outcome = sales.by_owner_at_close.get(u.id)
            won = outcome.won if outcome else CountValue(0, Decimal("0.00"))
            lost = outcome.lost if outcome else CountValue(0, Decimal("0.00"))
            completed = tasks.completed_by.get(u.id, 0)
            rows.append(
                PerformanceRow(
                    user=UserRef(id=u.id, full_name=u.full_name),
                    leads_owned=leads.owned_by.get(u.id, 0),
                    leads_converted=leads.converted_by.get(u.id, 0),
                    won_count=won.count,
                    won_value=won.value,
                    lost_count=lost.count,
                    win_rate=ratio(won.count, won.count + lost.count),
                    tasks_completed=completed,
                    tasks_on_time_ratio=ratio(tasks.on_time_by.get(u.id, 0), completed),
                )
            )
        key: Callable[[PerformanceRow], Any] = (
            (lambda r: r.user.full_name.lower())
            if sort.field == "user"
            else (lambda r: getattr(r, sort.field))
        )
        reverse = sort.direction is SortDirection.DESC
        present = [r for r in rows if key(r) is not None]
        present.sort(key=lambda r: (key(r), str(r.user.id)), reverse=reverse)
        rows = present + [r for r in rows if key(r) is None]  # empty values last
        team_ids = {u.team_id for u in users if u.team_id is not None}
        teams = [t for t in await self._teams.list_teams(ctx) if t.id in team_ids]
        by_user = {r.user.id: r for r in rows}
        team_rows = []
        for team in teams:
            members = [by_user[u.id] for u in users if u.team_id == team.id]
            won_count = sum(m.won_count for m in members)
            lost_count = sum(m.lost_count for m in members)
            team_rows.append(
                TeamRow(
                    team_id=str(team.id),
                    team_name=team.name,
                    members=len(members),
                    leads_owned=sum(m.leads_owned for m in members),
                    leads_converted=sum(m.leads_converted for m in members),
                    won_count=won_count,
                    won_value=sum((m.won_value for m in members), Decimal("0.00")),
                    lost_count=lost_count,
                    win_rate=ratio(won_count, won_count + lost_count),
                    tasks_completed=sum(m.tasks_completed for m in members),
                )
            )
        return PerformanceReport(range=range_view, rows=rows, teams=team_rows)

    @read_only
    async def sales_performance(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None,
        end: date | None,
        sort: SortSpec,
    ) -> PerformanceReport:
        return await self._performance(ctx, range_name, start, end, sort)

    @read_only
    async def sales_performance_csv(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None,
        end: date | None,
        sort: SortSpec,
    ) -> str:
        report = await self._performance(ctx, range_name, start, end, sort)
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\r\n")
        writer.writerow(CSV_COLUMNS)
        for r in report.rows:
            values: Iterable[object] = (
                r.user.full_name,
                r.leads_owned,
                r.leads_converted,
                r.won_count,
                f"{r.won_value:.2f}",
                r.lost_count,
                "" if r.win_rate is None else r.win_rate,
                r.tasks_completed,
                "" if r.tasks_on_time_ratio is None else r.tasks_on_time_ratio,
            )
            writer.writerow([_csv_cell(v) for v in values])
        return out.getvalue()

    # ------------------------------------------------------------------ lead and pipeline
    @read_only
    async def lead_report(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None = None,
        end: date | None = None,
        user_id: UUID | None = None,
    ) -> LeadReport:
        period, range_view = self._range(ctx, range_name, start, end)
        owners, _ = await self._user_filter(ctx, user_id)
        leads = await self._leads.metrics(ctx, period, owners)
        return LeadReport(
            range=range_view,
            total=leads.total,
            qualified=leads.qualified,
            converted=leads.converted,
            conversion_rate=ratio(leads.converted, leads.total),
            status=leads.status_counts,
            sources=[
                SourceCount(
                    source=row.source,
                    created=row.created,
                    converted=row.converted,
                    conversion_rate=ratio(row.converted, row.created),
                )
                for row in leads.by_source
            ],
        )

    @read_only
    async def pipeline_report(
        self,
        ctx: RequestContext,
        range_name: RangeName,
        start: date | None = None,
        end: date | None = None,
        user_id: UUID | None = None,
    ) -> PipelineReport:
        period, range_view = self._range(ctx, range_name, start, end)
        owners, _ = await self._user_filter(ctx, user_id)
        sales = await self._opportunities.metrics(ctx, period, owners)
        names = await self._directory.names(ctx, frozenset(sales.by_owner_at_close))
        by_owner = sorted(
            (
                OwnerOutcome(
                    user=UserRef(id=uid, full_name=names.get(uid, "Unknown user")),
                    won_count=o.won.count,
                    won_value=o.won.value,
                    lost_count=o.lost.count,
                    lost_value=o.lost.value,
                    win_rate=ratio(o.won.count, o.won.count + o.lost.count),
                )
                for uid, o in sales.by_owner_at_close.items()
            ),
            key=lambda r: (-r.won_value, r.user.full_name.lower()),
        )
        return PipelineReport(
            range=range_view,
            active=_cv(sales.active),
            stages=[
                StageTotal(stage=s, count=t.count, value=t.value)
                for s, t in sales.pipeline_by_stage
            ],
            won=_cv(sales.won),
            lost=_cv(sales.lost),
            win_rate=ratio(sales.won.count, sales.won.count + sales.lost.count),
            average_won_value=(
                (sales.won.value / sales.won.count).quantize(Decimal("0.01"))
                if sales.won.count
                else None
            ),
            by_owner=by_owner,
        )
