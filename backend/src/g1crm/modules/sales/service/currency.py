"""``CurrencyUsagePort`` of organization for opportunities (LLD 3.15.2, R-15).

Built by composition roots; it needs only the opportunity store.
"""

from g1crm.modules.sales.repository.port import OpportunityStore
from g1crm.shared.context import Permission, RequestContext
from g1crm.shared.readonly import read_only
from g1crm.shared.visibility import VisibilityPolicy


class OpportunityCurrencyUsage:
    def __init__(
        self, opportunities: OpportunityStore, policy: VisibilityPolicy | None = None
    ) -> None:
        self._opportunities = opportunities
        self._policy = policy or VisibilityPolicy()

    @read_only
    async def has_monetary_value(self, ctx: RequestContext) -> bool:
        """ORG-01: any opportunity (each has a value), asked by an Org Admin only."""
        ctx.require(Permission.ORG_ADMINISTER)
        return bool(await self._opportunities.visible(self._policy.scope_for(ctx)))
