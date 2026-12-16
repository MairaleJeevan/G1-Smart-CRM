"""AI-6: the orchestrator stores every validated score and one ``ai_logs`` entry per request
through the ``AIRecords`` port (references and counts only, AIP12). Fake Claude client: no
network, no key, no paid call."""

import asyncio
from dataclasses import dataclass, field, replace
from uuid import UUID, uuid4

import anthropic
import pytest

from g1crm.api.demo import build_demo_services
from g1crm.api.demo_data import DEMO_ADMIN, DEMO_ORG_SETTINGS, DEMO_ORGANIZATION_ID
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.gateway.client import ClaudeGateway
from g1crm.modules.ai.gateway.policy import PolicyTable
from g1crm.modules.ai.repository.port import LogEntry, ScoreRecord
from g1crm.modules.ai.service.dtos import FollowUpRequest
from g1crm.modules.ai.service.impl import AIOrchestrator, AISwitch
from g1crm.modules.ai.usage.meter import UsageMeter
from g1crm.modules.leads.service import LeadStatus
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.errors import G1Error
from tests.ai.fakes import FakeAnthropic, json_text, scoring_output, status_error
from tests.conftest import make_settings
from tests.factories import user_context

MODEL = make_settings().ai_model


@dataclass
class RecordingSink:
    scores: list[tuple[UUID, UUID, ScoreRecord]] = field(default_factory=list)
    logs: list[tuple[UUID, UUID, LogEntry]] = field(default_factory=list)

    async def save_score(self, organization_id: UUID, user_id: UUID, record: ScoreRecord) -> UUID:
        self.scores.append((organization_id, user_id, record))
        return uuid4()

    async def log(self, organization_id: UUID, user_id: UUID, entry: LogEntry) -> None:
        self.logs.append((organization_id, user_id, entry))


def setup(*replies: object) -> tuple[AIOrchestrator, RecordingSink, RequestContext, UUID]:
    demo = build_demo_services()
    sink = RecordingSink()
    orchestrator = AIOrchestrator(
        services=CrmServices(
            leads=demo.leads,
            customers=demo.customers,
            contacts=demo.contacts,
            opportunities=demo.opportunities,
            tasks=demo.tasks,
            activities=demo.activities,
            reporting=demo.reporting,
            directory=demo.directory,
            pipeline=demo.pipeline,
        ),
        gateway=ClaudeGateway(FakeAnthropic(*replies), PolicyTable(MODEL)),  # type: ignore[arg-type]
        switch=AISwitch(deployment_enabled=True, key_configured=True, model=MODEL),
        meter=UsageMeter(1_000_000),
        clock=demo.clock,
        records=sink,
    )
    ctx = user_context(
        Role.ORG_ADMIN,
        user_id=DEMO_ADMIN.id,
        organization_id=DEMO_ORGANIZATION_ID,
        org=replace(DEMO_ORG_SETTINGS, ai_enabled=True),
    )
    lead = next(
        record
        for record in demo.tables.leads.table.rows(DEMO_ORGANIZATION_ID)
        if record.status is not LeadStatus.CONVERTED and record.archived_at is None
    )
    return orchestrator, sink, ctx, lead.id


def test_a_validated_score_is_stored_and_logged_with_references_only() -> None:
    orchestrator, sink, ctx, lead = setup(json_text(scoring_output()))

    result = asyncio.run(orchestrator.score_lead(ctx, lead))

    [(org, user, record)] = sink.scores
    assert (org, user, record.lead_id) == (DEMO_ORGANIZATION_ID, DEMO_ADMIN.id, lead)
    assert record.score == result.score == 72
    assert [c["criterion"] for c in record.criteria] == [
        "budget",
        "authority",
        "need",
        "timeline",
        "fit",
        "engagement",
    ]
    [(_, _, entry)] = sink.logs
    assert entry.feature == "lead_scoring" and entry.outcome == "success"
    assert entry.score_record_id is not None and entry.tokens > 0
    assert entry.rubric_version and entry.prompt_version
    assert "explanation" not in repr(entry).lower()  # no content in the log entry


def test_a_failed_request_is_logged_and_nothing_is_stored() -> None:
    refused = status_error(anthropic.BadRequestError, 400, message="invalid request")
    orchestrator, sink, ctx, lead = setup(refused)

    with pytest.raises(G1Error):
        asyncio.run(orchestrator.score_lead(ctx, lead))

    assert sink.scores == []
    [(_, _, entry)] = sink.logs
    assert entry.outcome in ("error", "timeout") and entry.error_code


def test_a_follow_up_draft_is_logged_but_not_stored() -> None:
    draft = {
        "subject": "Next steps",
        "body": "Hi there,\n\nI wanted to follow up on your requirements.\n\nBest regards",
        "next_action": "Call on Monday.",
        "referenced_activities": [],
    }
    orchestrator, sink, ctx, lead = setup(json_text(draft))

    asyncio.run(
        orchestrator.generate_followup(
            ctx,
            lead,
            FollowUpRequest.model_validate(
                {"channel": "email", "purpose": "introduction", "tone": "friendly"}
            ),
        )
    )

    assert sink.scores == []
    assert [entry.feature for _, _, entry in sink.logs] == ["followup"]
