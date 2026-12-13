"""Scoring context builder (LLD 6.7.2).

Reads only public ``@read_only`` methods. ``LeadService.get_scoring_input`` and
``ActivityService.recent_for`` of the LLD do not exist yet (G6-4): ``LeadService.get`` and
``ActivityService.timeline`` are used instead, and only the AI-03 fields are copied, so the
name, email, phone, owner and creator are never sent (T-AI-04). There is no organization
settings service, so ``ideal_customer_profile`` is null (G6-4).
"""

from uuid import UUID

from g1crm.modules.ai.context_builders.common import BuiltInput, activity_inputs, truncate
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.prompts.schemas.scoring_v1 import LinkedCustomerInput, ScoringInputV1
from g1crm.modules.work.service import TimelineFilter
from g1crm.shared.clock import Clock
from g1crm.shared.context import RequestContext
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey, RecordType

ACTIVITY_LIMIT = 10


class ScoringContextBuilder:
    def __init__(self, services: CrmServices, clock: Clock) -> None:
        self._services = services
        self._clock = clock

    async def build(self, ctx: RequestContext, lead_id: UUID) -> BuiltInput[ScoringInputV1]:
        lead = await self._services.leads.get(ctx, lead_id)
        page = await self._services.activities.timeline(
            ctx,
            RecordKey(RecordType.LEAD, lead_id),
            TimelineFilter(),
            PageRequest(page_size=ACTIVITY_LIMIT),
        )
        records: list[tuple[str, UUID]] = [("lead", lead.id)]
        fields = [
            "lead.company_name",
            "lead.job_title",
            "lead.industry",
            "lead.company_size",
            "lead.source",
            "lead.estimated_budget",
            "lead.timeline",
            "lead.decision_maker",
            "lead.status",
            "lead.created_at",
        ]
        linked = None
        if lead.customer is not None and lead.customer.visible:
            customer = await self._services.customers.get(ctx, lead.customer.id)
            linked = LinkedCustomerInput(
                industry=customer.industry,
                company_size=str(customer.company_size) if customer.company_size else None,
            )
            records.append(("customer", customer.id))
            fields.extend(("customer.industry", "customer.company_size"))
        activities, types = activity_inputs(ctx, list(page.items), fields)
        records.extend(("activity", a.id) for a in page.items)
        age = (self._clock.now() - lead.created_at).days
        payload = ScoringInputV1(
            company_name=lead.company_name,
            job_title=lead.job_title,
            industry=lead.industry,
            company_size=str(lead.company_size) if lead.company_size else None,
            source=str(lead.source),
            estimated_budget=(
                f"{lead.estimated_budget:.2f}" if lead.estimated_budget is not None else None
            ),
            currency=ctx.org.currency,
            requirements=truncate(lead.requirements, 5000, "lead.requirements", fields),
            timeline=str(lead.timeline),
            decision_maker=str(lead.decision_maker),
            status=str(lead.status),
            notes=truncate(lead.notes, 5000, "lead.notes", fields),
            linked_customer=linked,
            lead_age_days=max(0, age),
            ideal_customer_profile=None,
            activities=activities,
        )
        return BuiltInput(payload, tuple(records), tuple(fields), types)
