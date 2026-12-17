"""The ``deal_scope`` of the deal tools' results (``g1crm.modules.ai.validation.deals``).

Totals come from ``OpportunityService.pipeline_summary`` with the caller's context, so they
hold only deals the caller may see. Nothing here widens a scope.
"""

from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from g1crm.modules.ai.gateway.requests import ToolCall
from g1crm.modules.ai.tools.handles import HandleKind
from g1crm.modules.ai.tools.registry import ToolInvocation
from g1crm.modules.ai.validation.deals import (
    LABELS,
    STATEMENTS,
    Covers,
    DealScope,
    OpenDealTotal,
    asks_for_own_deals,
    asks_only_for_open_deal_totals,
)
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.visibility import ScopeKind, VisibilityPolicy


def visible_deals(ctx: RequestContext) -> Covers:
    match VisibilityPolicy().scope_for(ctx).kind:
        case ScopeKind.ORGANIZATION:
            return "organization"
        case ScopeKind.NONE:
            return "none"
        case ScopeKind.OWNERS:
            return "own" if ctx.role is Role.SALES_EXECUTIVE else "team"


def deal_scope(ctx: RequestContext) -> DealScope:
    covers = visible_deals(ctx)
    return DealScope(user_can_see=covers, statement=STATEMENTS[covers])


def first_deal_call(question: str) -> ToolCall | None:
    """The call that answers a plain question about open-deal totals, else ``None``: then the
    model chooses its tools. Only a suggestion: the executor checks it like any other call, and
    the caller's scope decides what it returns."""
    if not asks_only_for_open_deal_totals(question):
        return None
    arguments = {"owner": "me"} if asks_for_own_deals(question) else {}
    return ToolCall(f"call_{uuid4().hex}", "get_pipeline_summary", arguments)


async def deal_totals(
    inv: ToolInvocation[Any], owner_ids: frozenset[UUID] = frozenset()
) -> DealScope:
    """The open-deal totals of everything the caller can see, of the caller's own deals and,
    when the model filtered by another user, of that user. The model's filter can therefore
    never hide the total, and the total can never pass for the caller's own deals."""
    ctx, scope = inv.ctx, deal_scope(inv.ctx)

    async def total(covers: Covers, label: str, owners: frozenset[UUID]) -> OpenDealTotal:
        summary = await inv.services.opportunities.pipeline_summary(ctx, owner_ids=owners)
        value = sum((c.total_value for c in summary.columns), Decimal("0"))
        return OpenDealTotal(
            covers=covers,
            label=label,
            open_deals=sum(c.count for c in summary.columns),
            open_value=f"{value:.2f}",
        )

    if scope.user_can_see == "none":
        return scope
    me = frozenset({ctx.user_id}) if ctx.user_id is not None else frozenset()
    totals = [await total(scope.user_can_see, LABELS[scope.user_can_see], frozenset())]
    if me and scope.user_can_see != "own" and ctx.role is not Role.VIEWER:  # viewers own nothing
        totals.append(await total("own", LABELS["own"], me))
    if owner_ids and owner_ids != me:
        names = [
            entry.label
            for entry in inv.handles.issued().values()
            if entry.kind is HandleKind.USER and entry.id in owner_ids
        ]
        totals.append(await total("user", f"Deals of {', '.join(names)}", owner_ids))
    return scope.model_copy(update={"open_deal_totals": totals})
