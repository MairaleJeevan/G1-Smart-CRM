"""Follow-up context builder (LLD 6.7.3).

Sends the lead's first name only: no last name, email, phone or owner (AI-22).
``LeadService.get_followup_input`` does not exist yet, so ``LeadService.get`` is read and
only the AI-22 fields are copied. There is no organization settings service, so the
organization name is null (G6-4); the prompt then signs off with the sender only.
"""

from uuid import UUID

from g1crm.modules.ai.context_builders.common import BuiltInput, activity_inputs, truncate
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.prompts.schemas.followup_v1 import Channel, FollowUpInputV1, Purpose, Tone
from g1crm.modules.work.service import TimelineFilter
from g1crm.shared.context import RequestContext
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey, RecordType

ACTIVITY_LIMIT = 5


class FollowUpContextBuilder:
    def __init__(self, services: CrmServices) -> None:
        self._services = services

    async def build(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        *,
        channel: Channel,
        purpose: Purpose,
        tone: Tone,
        language: str,
        latest_explanation: str | None,
    ) -> BuiltInput[FollowUpInputV1]:
        lead = await self._services.leads.get(ctx, lead_id)
        page = await self._services.activities.timeline(
            ctx,
            RecordKey(RecordType.LEAD, lead_id),
            TimelineFilter(),
            PageRequest(page_size=ACTIVITY_LIMIT),
        )
        sender = await self._services.directory.get_user(ctx, ctx.user_id)
        fields = [
            "lead.first_name",
            "lead.job_title",
            "lead.company_name",
            "lead.industry",
            "lead.status",
            "user.full_name",
        ]
        activities, types = activity_inputs(ctx, list(page.items), fields)
        payload = FollowUpInputV1(
            first_name=lead.first_name,
            job_title=lead.job_title,
            company_name=lead.company_name,
            industry=lead.industry,
            requirements=truncate(lead.requirements, 5000, "lead.requirements", fields),
            status=str(lead.status),
            latest_score_explanation=latest_explanation,
            activities=activities,
            channel=channel,
            purpose=purpose,
            tone=tone,
            language=language,
            sender_name=sender.full_name,
            organization_name=None,
        )
        records = (("lead", lead.id), *(("activity", a.id) for a in page.items))
        return BuiltInput(payload, records, tuple(fields), types)
