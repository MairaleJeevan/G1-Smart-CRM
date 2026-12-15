"""``CurrencyUsagePort`` of organization for leads (LLD 3.15.2, R-15).

Built by composition roots. It is separate from ``LeadServiceImpl`` because it needs only the
lead store, so the organization service can be composed without the whole lead service.
"""

from g1crm.modules.leads.repository.port import LeadStore
from g1crm.shared.context import Permission, RequestContext
from g1crm.shared.readonly import read_only
from g1crm.shared.visibility import VisibilityPolicy


class LeadCurrencyUsage:
    def __init__(self, leads: LeadStore, policy: VisibilityPolicy | None = None) -> None:
        self._leads = leads
        self._policy = policy or VisibilityPolicy()

    @read_only
    async def has_monetary_value(self, ctx: RequestContext) -> bool:
        """ORG-01: any lead with a budget. Only an Org Admin may ask: their scope is the whole
        organization, so nothing can be missed."""
        ctx.require(Permission.ORG_ADMINISTER)
        leads = await self._leads.visible(self._policy.scope_for(ctx))
        return any(lead.estimated_budget is not None for lead in leads)
