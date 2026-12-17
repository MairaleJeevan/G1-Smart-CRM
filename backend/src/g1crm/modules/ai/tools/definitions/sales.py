"""Opportunity tools: search, details and pipeline summary (LLD 6.8.2). UI "Deals"."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, Field

from g1crm.modules.ai.tools.definitions.common import (
    STRICT_ARGS,
    ActivityBrief,
    HandleRef,
    Limit,
    OwnerFilter,
    OwnerRef,
    RecordOut,
    Text,
    UserOut,
    brief,
    dates,
    invalid_reference,
    limit_of,
    local_day,
    money,
    owner_filter,
    record_out,
    resolve_record,
    user_out,
)
from g1crm.modules.ai.tools.definitions.deal_scope import deal_scope, deal_totals
from g1crm.modules.ai.tools.handles import HandleKind
from g1crm.modules.ai.tools.registry import ServiceCall, ToolInvocation, ToolResult, ToolSpec
from g1crm.modules.ai.validation.deals import DealScope
from g1crm.modules.organization.service import PipelineService
from g1crm.modules.sales.service import (
    DealStatus,
    OpportunityFilter,
    OpportunityService,
    OpportunitySummary,
)
from g1crm.modules.work.service import ActivityService, TimelineFilter
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.records import RecordKey, RecordType

StageName = Annotated[str, Field(min_length=1, max_length=60)]
Amount = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


def _deal_owner(value: str | None, inv: ToolInvocation[Any]) -> OwnerFilter:
    """Deals always have an owner. ``unassigned`` is refused: ignoring it would return every
    visible deal as if it had none."""
    owner = owner_filter(value, "owner", inv.ctx, inv.handles)
    if owner.unassigned:
        raise invalid_reference("owner")
    return owner


class SearchOpportunitiesArgs(BaseModel):
    model_config = STRICT_ARGS
    text: Text | None = None
    stage: list[StageName] | None = None
    owner: OwnerRef | None = None
    customer: HandleRef | None = None
    close_from: date | None = None
    close_to: date | None = None
    value_min: Amount | None = None
    value_max: Amount | None = None
    status: DealStatus | None = None
    limit: Limit | None = None


class OpportunityRow(BaseModel):
    ref: str
    name: str
    customer: RecordOut | None
    stage: str
    value: str | None
    currency: str
    expected_close_date: str
    owner: UserOut | None


class OpportunityRows(ToolResult):
    deal_scope: DealScope
    total_matching: int
    unknown_stages: list[str]
    rows: list[OpportunityRow]


def _row(o: OpportunitySummary, inv: ToolInvocation[SearchOpportunitiesArgs]) -> OpportunityRow:
    return OpportunityRow(
        ref=inv.handles.issue(HandleKind.OPPORTUNITY, o.id, o.name, archived=o.archived),
        name=o.name,
        customer=record_out(o.customer, inv.handles),
        stage=o.stage.name,
        value=money(o.value),
        currency=inv.ctx.org.currency,
        expected_close_date=o.expected_close_date.isoformat(),
        owner=user_out(o.owner, inv.handles),
    )


async def search_opportunities(inv: ToolInvocation[SearchOpportunitiesArgs]) -> ToolResult:
    a = inv.args
    owner = _deal_owner(a.owner, inv)
    # Other filters: the rows are a selection, and open-deal totals would not describe them.
    selective = a.model_dump(exclude={"owner", "status", "limit"}, exclude_none=True)
    scope = (
        await deal_totals(inv, owner.ids)
        if a.status is DealStatus.OPEN and not selective
        else deal_scope(inv.ctx)
    )
    customer_id = (
        resolve_record(a.customer, HandleKind.CUSTOMER, "customer", inv.handles)[1]
        if a.customer
        else None
    )
    start, end = dates(a.close_from, a.close_to)
    stage_ids: frozenset[UUID] = frozenset()
    unknown: list[str] = []
    if a.stage:
        stages = {s.name.casefold(): s.id for s in await inv.services.pipeline.list_stages(inv.ctx)}
        stage_ids = frozenset(stages[n.casefold()] for n in a.stage if n.casefold() in stages)
        unknown = [n for n in a.stage if n.casefold() not in stages]
        if not stage_ids:
            return OpportunityRows(
                deal_scope=scope, total_matching=0, unknown_stages=unknown, rows=[]
            )
    page = await inv.services.opportunities.list(
        inv.ctx,
        OpportunityFilter(
            stage_ids=stage_ids,
            statuses=frozenset({a.status}) if a.status else frozenset(),
            owner_ids=owner.ids,
            customer_id=customer_id,
            close_from=start,
            close_to=end,
            value_min=a.value_min,
            value_max=a.value_max,
            q=a.text,
        ),
        PageRequest(page_size=limit_of(a.limit)),
        SortSpec("expected_close_date"),
    )
    return OpportunityRows(
        deal_scope=scope,
        total_matching=page.total_items,
        unknown_stages=unknown,
        rows=[_row(o, inv) for o in page.items],
    )


class OpportunityDetailsArgs(BaseModel):
    model_config = STRICT_ARGS
    opportunity: HandleRef


class OpportunityDetails(ToolResult):
    ref: str
    name: str
    customer: RecordOut | None
    primary_contact: RecordOut | None
    stage: str
    stage_type: str
    value: str | None
    currency: str
    expected_close_date: str
    close_date_overdue: bool
    owner: UserOut | None
    lost_reason: str | None
    closed_at: str | None
    recent_activities: list[ActivityBrief]


async def get_opportunity_details(inv: ToolInvocation[OpportunityDetailsArgs]) -> ToolResult:
    _, opp_id = resolve_record(
        inv.args.opportunity, HandleKind.OPPORTUNITY, "opportunity", inv.handles
    )
    o = await inv.services.opportunities.get(inv.ctx, opp_id)
    activities = await inv.services.activities.timeline(
        inv.ctx,
        RecordKey(RecordType.OPPORTUNITY, opp_id),
        TimelineFilter(),
        PageRequest(page_size=5),
    )
    return OpportunityDetails(
        ref=inv.handles.issue(HandleKind.OPPORTUNITY, o.id, o.name, archived=o.archived),
        name=o.name,
        customer=record_out(o.customer, inv.handles),
        primary_contact=record_out(o.primary_contact, inv.handles),
        stage=o.stage.name,
        stage_type=o.stage.type,
        value=money(o.value),
        currency=inv.ctx.org.currency,
        expected_close_date=o.expected_close_date.isoformat(),
        close_date_overdue=o.is_close_date_overdue,
        owner=user_out(o.owner, inv.handles),
        lost_reason=o.lost_reason,
        closed_at=local_day(o.closed_at, inv.ctx) if o.closed_at else None,
        recent_activities=[
            brief(x.id, x.type, x.occurred_at, x.subject, inv.ctx, inv.handles)
            for x in activities.items
        ],
    )


class PipelineArgs(BaseModel):
    model_config = STRICT_ARGS
    owner: OwnerRef | None = None


class StageRow(BaseModel):
    stage: str
    count: int
    total_value: str | None


class PipelineResult(ToolResult):
    """``stages`` cover ``owner_filter`` when one was used, else every visible deal."""

    deal_scope: DealScope
    owner_filter: str | None
    currency: str
    stages: list[StageRow]


async def get_pipeline_summary(inv: ToolInvocation[PipelineArgs]) -> ToolResult:
    owner = _deal_owner(inv.args.owner, inv)
    summary = await inv.services.opportunities.pipeline_summary(inv.ctx, owner_ids=owner.ids)
    return PipelineResult(
        deal_scope=await deal_totals(inv, owner.ids),
        owner_filter=inv.args.owner,
        currency=inv.ctx.org.currency,
        stages=[
            StageRow(stage=c.stage.name, count=c.count, total_value=money(c.total_value))
            for c in summary.columns
        ],
    )


TOOLS = (
    ToolSpec(
        name="search_opportunities",
        description=(
            "Search the opportunities (deals) the user can see. Filters: text, stage (stage "
            "names), owner ('me' or a user ref), customer (a customer ref), close_from/close_to "
            "(ISO dates), value_min/value_max, status ('open', 'won' or 'lost'), limit (1-50)."
        ),
        arguments=SearchOpportunitiesArgs,
        calls=(
            ServiceCall(OpportunityService, "list"),
            ServiceCall(OpportunityService, "pipeline_summary"),
            ServiceCall(PipelineService, "list_stages"),
        ),
        run=search_opportunities,
    ),
    ToolSpec(
        name="get_opportunity_details",
        description=(
            "Details of one opportunity by its ref (for example O1): stage, value, close date, "
            "contact, lost reason and the five most recent activities."
        ),
        arguments=OpportunityDetailsArgs,
        calls=(
            ServiceCall(OpportunityService, "get"),
            ServiceCall(ActivityService, "timeline"),
        ),
        run=get_opportunity_details,
    ),
    ToolSpec(
        name="get_pipeline_summary",
        description=(
            "Open pipeline: count and total value per open stage. Optional owner ('me' or a "
            "user ref)."
        ),
        arguments=PipelineArgs,
        calls=(ServiceCall(OpportunityService, "pipeline_summary"),),
        run=get_pipeline_summary,
    ),
)
