"""Lead tools: ``search_leads``, ``get_lead_details`` (LLD 6.8.2)."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel

from g1crm.modules.ai.tools.definitions.common import (
    STRICT_ARGS,
    ActivityBrief,
    HandleRef,
    Limit,
    OwnerRef,
    RecordOut,
    Text,
    UserOut,
    brief,
    clip,
    dates,
    limit_of,
    local_day,
    money,
    owner_filter,
    record_out,
    resolve_record,
    user_out,
)
from g1crm.modules.ai.tools.handles import HandleKind
from g1crm.modules.ai.tools.registry import ServiceCall, ToolInvocation, ToolResult, ToolSpec
from g1crm.modules.leads.service import (
    LeadFilter,
    LeadService,
    LeadSource,
    LeadStatus,
    LeadSummary,
)
from g1crm.modules.work.service import ActivityService, TimelineFilter
from g1crm.shared.pagination import PageRequest, SortDirection, SortSpec
from g1crm.shared.records import RecordKey, RecordType


class ScoreCategory(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SearchLeadsArgs(BaseModel):
    model_config = STRICT_ARGS
    text: Text | None = None
    status: list[LeadStatus] | None = None
    owner: OwnerRef | None = None
    source: list[LeadSource] | None = None
    score_category: list[ScoreCategory] | None = None
    created_from: date | None = None
    created_to: date | None = None
    limit: Limit | None = None


class LeadRow(BaseModel):
    ref: str
    name: str
    company_name: str | None
    status: str
    source: str
    owner: UserOut | None
    score: int | None
    score_category: str | None
    score_status: str
    created_at: str


class LeadRows(ToolResult):
    total_matching: int
    rows: list[LeadRow]


def _row(lead: LeadSummary, inv: ToolInvocation[SearchLeadsArgs]) -> LeadRow:
    name = f"{lead.first_name} {lead.last_name}"
    return LeadRow(
        ref=inv.handles.issue(HandleKind.LEAD, lead.id, name, archived=lead.archived),
        name=name,
        company_name=lead.company_name,
        status=lead.status,
        source=lead.source,
        owner=user_out(lead.owner, inv.handles),
        score=lead.ai_score,
        score_category=lead.ai_category,
        score_status=lead.ai_score_status,
        created_at=local_day(lead.created_at, inv.ctx),
    )


async def search_leads(inv: ToolInvocation[SearchLeadsArgs]) -> ToolResult:
    a = inv.args
    owner = owner_filter(a.owner, "owner", inv.ctx, inv.handles)
    start, end = dates(a.created_from, a.created_to)
    filters = LeadFilter(
        statuses=frozenset(a.status or ()),
        owner_ids=owner.ids,
        unassigned=owner.unassigned,
        sources=frozenset(a.source or ()),
        created_from=start,
        created_to=end,
        q=a.text,
    )
    page = await inv.services.leads.list(
        inv.ctx,
        filters,
        PageRequest(page_size=limit_of(a.limit)),
        SortSpec("created_at", SortDirection.DESC),
    )
    items = list(page.items)
    if a.score_category:
        wanted = {str(c) for c in a.score_category}
        items = [lead for lead in items if lead.ai_category in wanted]
    return LeadRows(total_matching=page.total_items, rows=[_row(lead, inv) for lead in items])


class LeadDetailsArgs(BaseModel):
    model_config = STRICT_ARGS
    lead: HandleRef


class LeadDetails(ToolResult):
    ref: str
    name: str
    company_name: str | None
    status: str
    source: str
    owner: UserOut | None
    customer: RecordOut | None
    job_title: str | None
    industry: str | None
    company_size: str | None
    estimated_budget: str | None
    timeline: str
    decision_maker: str
    requirements: str | None
    notes: str | None
    score: int | None
    score_category: str | None
    score_status: str
    score_stale: bool
    scored_at: str | None
    created_at: str
    recent_activities: list[ActivityBrief]


async def get_lead_details(inv: ToolInvocation[LeadDetailsArgs]) -> ToolResult:
    _, lead_id = resolve_record(inv.args.lead, HandleKind.LEAD, "lead", inv.handles)
    lead = await inv.services.leads.get(inv.ctx, lead_id)
    activities = await inv.services.activities.timeline(
        inv.ctx, RecordKey(RecordType.LEAD, lead_id), TimelineFilter(), PageRequest(page_size=5)
    )
    name = f"{lead.first_name} {lead.last_name}"
    return LeadDetails(
        ref=inv.handles.issue(HandleKind.LEAD, lead.id, name, archived=lead.archived),
        name=name,
        company_name=lead.company_name,
        status=lead.status,
        source=lead.source,
        owner=user_out(lead.owner, inv.handles),
        customer=record_out(lead.customer, inv.handles),
        job_title=lead.job_title,
        industry=lead.industry,
        company_size=lead.company_size,
        estimated_budget=money(lead.estimated_budget),
        timeline=lead.timeline,
        decision_maker=lead.decision_maker,
        requirements=clip(lead.requirements, 1000),
        notes=clip(lead.notes, 1000),
        score=lead.ai.score,
        score_category=lead.ai.category,
        score_status=lead.ai.status,
        score_stale=lead.ai.stale,
        scored_at=local_day(lead.ai.scored_at, inv.ctx) if lead.ai.scored_at else None,
        created_at=local_day(lead.created_at, inv.ctx),
        recent_activities=[
            brief(x.id, x.type, x.occurred_at, x.subject, inv.ctx, inv.handles)
            for x in activities.items
        ],
    )


TOOLS = (
    ToolSpec(
        name="search_leads",
        description=(
            "Search the leads the user can see. Filters: text (name, company, email or phone "
            "match), status, owner ('me', 'unassigned' or a user ref such as U1), source, "
            "score_category, created_from/created_to (ISO dates), limit (1-50, default 20). "
            "Returns lead refs, names, companies, status, source, owner and AI score fields."
        ),
        arguments=SearchLeadsArgs,
        calls=(ServiceCall(LeadService, "list"),),
        run=search_leads,
    ),
    ToolSpec(
        name="get_lead_details",
        description=(
            "Details of one lead by its ref (for example L1): qualification fields, "
            "requirements, notes, AI score fields and the five most recent activities."
        ),
        arguments=LeadDetailsArgs,
        calls=(ServiceCall(LeadService, "get"), ServiceCall(ActivityService, "timeline")),
        run=get_lead_details,
    ),
)
