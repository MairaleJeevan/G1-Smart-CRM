"""``AIOrchestrator``: the central AI feature service (LLD 6.2.2, 6.14).

One orchestrator implements the three LLD feature services, which the Copilot presents as
four capabilities:

- **Lead Intelligence**: ``score_lead`` (``AIScoringService``, rubric scoring, 6.14.1).
- **Follow-up Assistant**: ``generate_followup`` (``FollowUpService``, 6.14.2). A draft
  only: nothing is sent or saved.
- **Sales Intelligence** and **Reporting**: ``answer`` (``AssistantService``, 6.14.3), the
  server-side tool loop over the read-only ``tools-v1`` catalogue (pipeline, deals, tasks,
  activities; dashboard and team performance).

For every request it checks the permission, the AI switch (deployment and organization),
the API key, record rights and the one-interactive-request-per-user rule (D3-29); reserves
usage before each Claude call and settles it after; validates every response (6.11) before
returning anything; and logs references only, never content (AIP12).

It never writes CRM data: no tool, builder or validator has a write path (AIP4). It reads
only through the public module services with the caller's context (C3, C7).

Storage (AI-6): conversations, usage, score records and AI logs go to the ports of
``ai.repository.port``. The authenticated API passes the PostgreSQL implementations (each
call in its own short unit of work: AIP8); demo mode and the evaluation harness keep the
in-memory defaults and store no score records or logs.

Differences from the LLD in this build (no worker, no revision 0012):
- scoring runs in the request; the validated result is stored in ``ai_score_records`` but the
  lead's own score columns are not updated (``sec.apply_ai_score`` needs revision 0012).
"""

import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel

from g1crm.modules.ai.assistant.loop import AssistantLoop, FinalText, LoopStats, QuestionTooBroad
from g1crm.modules.ai.context_builders.assistant_history import (
    AssistantHistoryBuilder,
    PriorPair,
    current_link,
)
from g1crm.modules.ai.context_builders.followup import FollowUpContextBuilder
from g1crm.modules.ai.context_builders.scoring import ScoringContextBuilder
from g1crm.modules.ai.context_builders.untrusted import (
    DataBlockKind,
    encode_data_block,
    encode_user_element,
)
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.gateway.errors import (
    NOT_CONFIGURED_MESSAGE,
    GatewayFailure,
    GatewayInvalidResponse,
    GatewayUnavailable,
    failure_code,
)
from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.gateway.port import AIGateway
from g1crm.modules.ai.gateway.requests import GatewayResult, StructuredRequest
from g1crm.modules.ai.prompts.registry import PromptRegistry, PromptSpec
from g1crm.modules.ai.prompts.schemas.followup_v1 import FollowUpOutputV1
from g1crm.modules.ai.prompts.schemas.scoring_v1 import ScoringOutputV1
from g1crm.modules.ai.repository.memory import ConversationStore
from g1crm.modules.ai.repository.port import (
    AIRecords,
    ConversationRepository,
    LogEntry,
    ScoreRecord,
    UsageMeterPort,
)
from g1crm.modules.ai.service.dtos import (
    AIScoreResultView,
    AIState,
    AIStatusView,
    AIUsageView,
    ChatRequest,
    ConversationSummary,
    ConversationView,
    CriterionView,
    FollowUpDraft,
    FollowUpRequest,
    MessageView,
    RecommendedActionView,
)
from g1crm.modules.ai.tools.definitions import build_registry
from g1crm.modules.ai.tools.definitions.deal_scope import first_deal_call
from g1crm.modules.ai.tools.executor import ToolExecutor
from g1crm.modules.ai.tools.handles import LINKABLE, HandleTable
from g1crm.modules.ai.usage.estimate import estimate
from g1crm.modules.ai.usage.meter import Reservation
from g1crm.modules.ai.validation.answer import EmptyAnswer, LinkTarget, validate_answer
from g1crm.modules.ai.validation.deals import ground_deals
from g1crm.modules.ai.validation.followup import check_followup
from g1crm.modules.ai.validation.scoring import check_scoring
from g1crm.modules.leads.service import LeadStatus
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext, Role
from g1crm.shared.errors import (
    AIDisabled,
    AILimitReached,
    AnswerInProgress,
    ErrorDetail,
    G1Error,
    NotFound,
    PermissionDenied,
    RecordArchived,
    RecordReadOnly,
    ValidationFailed,
)
from g1crm.shared.records import RecordLink, RecordType
from g1crm.shared.settings import AIProvider

logger = logging.getLogger(__name__)

ROLE_NAMES: Final = {
    Role.ORG_ADMIN: "Org Admin",
    Role.SALES_MANAGER: "Sales Manager",
    Role.SALES_EXECUTIVE: "Sales Executive",
    Role.VIEWER: "Viewer",
}
CRITERIA: Final = ("budget", "authority", "need", "timeline", "fit", "engagement")
ERROR_EVENT_MESSAGES: Final = {
    "ai_unavailable": "The AI service is not available right now. Please try again later.",
    "ai_refused": "The AI service declined this request.",
    "ai_invalid_response": "The AI service returned a response that could not be used.",
    "question_too_broad": "The question needs too many steps. Please ask something narrower.",
    "ai_limit_reached": "The monthly AI limit has been reached.",
}
SCORING_PREAMBLE: Final = "Assess the lead described by this data.\n\n"
FOLLOWUP_PREAMBLE: Final = "Draft the follow-up described by this data.\n\n"


@dataclass(frozen=True, slots=True)
class AISwitch:
    """Deployment settings the orchestrator needs. The key itself is never passed here."""

    deployment_enabled: bool
    key_configured: bool  # the Claude key, whichever provider is selected
    model: str
    provider: AIProvider = "claude"

    @property
    def provider_configured(self) -> bool:
        """Ollama needs no key."""
        return self.provider == "ollama" or self.key_configured


def category_of(score: int) -> str:
    """FRD AI-05, LLD 2.3.4 generated column."""
    return "high" if score >= 70 else "medium" if score >= 40 else "low"


_LOG_FEATURES: Final[dict[AIFeature, Literal["lead_scoring", "followup", "assistant"]]] = {
    AIFeature.SCORING: "lead_scoring",
    AIFeature.FOLLOWUP: "followup",
    AIFeature.ASSISTANT: "assistant",
}

LogOutcome = Literal[
    "success", "invalid_response", "timeout", "error", "limit_reached", "ai_disabled"
]


def _outcome(error: G1Error | None) -> LogOutcome:
    """``ai_logs.outcome`` (LLD 2.3.10)."""
    if error is None:
        return "success"
    if isinstance(error, AILimitReached):
        return "limit_reached"
    if isinstance(error, AIDisabled):
        return "ai_disabled"
    if isinstance(error, GatewayInvalidResponse):
        return "invalid_response"
    if isinstance(error, GatewayFailure) and error.error_code == "timeout":
        return "timeout"
    return "error"


@dataclass(slots=True)
class _Log:
    """One AI log entry: references and counts only (AIP12, AI-41)."""

    feature: AIFeature
    ctx: RequestContext
    prompt_version: str
    started: float = field(default_factory=time.monotonic)
    input_records: int = 0
    input_fields: tuple[str, ...] = ()
    tokens: int = 0
    attempts: int = 0
    tool_calls: int = 0
    started_at: datetime | None = None
    rubric_version: str | None = None

    def write(self, outcome: str, error_code: str | None = None) -> None:
        logger.info(
            "AI request finished",
            extra={
                "ai_feature": str(self.feature),
                "ai_outcome": outcome,
                "ai_error_code": error_code,
                "ai_prompt_version": self.prompt_version,
                "ai_input_records": self.input_records,
                "ai_input_fields": ",".join(self.input_fields),
                "ai_tokens": self.tokens,
                "ai_attempts": self.attempts,
                "ai_tool_calls": self.tool_calls,
                "duration_ms": int((time.monotonic() - self.started) * 1000),
                "reference_id": self.ctx.correlation_id,
            },
        )


@dataclass(frozen=True, slots=True)
class PreparedAnswer:
    ctx: RequestContext
    conversation_id: UUID
    question_message_id: UUID
    question: str
    history: tuple[PriorPair, ...]


class AIOrchestrator:
    def __init__(
        self,
        *,
        services: CrmServices,
        gateway: AIGateway | None,
        switch: AISwitch,
        meter: UsageMeterPort,
        clock: Clock,
        monotonic: Callable[[], float] = time.monotonic,
        conversations: ConversationRepository | None = None,
        records: AIRecords | None = None,
    ) -> None:
        self._services = services
        self._gateway = gateway
        self._switch = switch
        self._meter = meter
        self._clock = clock
        self._monotonic = monotonic
        self._tools = build_registry()
        self._prompts = PromptRegistry(self._tools.fingerprint())
        self._scoring = ScoringContextBuilder(services, clock)
        self._followup = FollowUpContextBuilder(services)
        self._history = AssistantHistoryBuilder(services)
        self._executor = ToolExecutor(self._tools, services)
        self._conversations: ConversationRepository = conversations or ConversationStore()
        self._records = records
        self._busy: set[tuple[UUID, UUID]] = set()

    # ------------------------------------------------------------------ guards

    def _state(self, ctx: RequestContext) -> AIState:
        if not (self._switch.deployment_enabled and ctx.org.ai_enabled):
            return "disabled"
        if not self._switch.provider_configured or self._gateway is None:
            return "not_configured"
        return "ready"

    def _check(self, ctx: RequestContext, permission: Permission) -> AIGateway:
        ctx.require(permission)
        state = self._state(ctx)
        if state == "disabled":
            raise AIDisabled("AI features are turned off.")
        if state == "not_configured" or self._gateway is None:
            raise GatewayUnavailable(
                "not_configured",
                message=NOT_CONFIGURED_MESSAGE,
                details=[
                    ErrorDetail(
                        "settings",
                        "not_configured",
                        "AI is enabled but G1CRM_ANTHROPIC_API_KEY is not set on the server.",
                    )
                ],
            )
        return self._gateway

    def _begin(self, ctx: RequestContext) -> tuple[UUID, UUID]:
        key = (ctx.organization_id, ctx.user_id)
        if key in self._busy:
            raise AnswerInProgress("An answer is already in progress.")
        self._busy.add(key)
        return key

    def _end(self, key: tuple[UUID, UUID]) -> None:
        self._busy.discard(key)

    async def _editable_lead(self, ctx: RequestContext, lead_id: UUID) -> None:
        """AI-02, AI-20: the caller can edit the lead; not archived or converted."""
        lead = await self._services.leads.get(ctx, lead_id)
        if lead.archived:
            raise RecordArchived("The lead is archived.")
        if lead.status is LeadStatus.CONVERTED:
            raise RecordReadOnly("The lead is converted.")
        if "edit" not in lead.allowed_actions:
            raise PermissionDenied("This action is not allowed.")

    async def _reserve(self, ctx: RequestContext, spec: PromptSpec, chars: int) -> Reservation:
        policy = self._policy(spec.feature)
        return await self._meter.reserve(
            ctx.organization_id, estimate(spec, policy, chars), self._clock.now()
        )

    def _policy(self, feature: AIFeature) -> Any:
        if self._gateway is None:  # pragma: no cover - guarded by _check
            raise GatewayUnavailable("not_configured")
        return self._gateway.policy(feature)

    @staticmethod
    def _encode(payload: BaseModel, kind: DataBlockKind) -> str:
        try:
            return encode_data_block(payload, kind=kind)
        except ValueError:
            # CL6-2: data that cannot form a valid request is never sent.
            raise ValidationFailed(
                "The record contains data that cannot be sent to the AI."
            ) from None

    async def _structured[T: BaseModel](
        self,
        ctx: RequestContext,
        gateway: AIGateway,
        spec: PromptSpec,
        schema: type[T],
        user_content: str,
        log: _Log,
        check: Callable[[T], str | None],
    ) -> GatewayResult[T]:
        """One structured call with the AI-C4 schema retry (6.11.1, 6.13.2)."""
        policy = gateway.policy(spec.feature)
        deadline = self._monotonic() + policy.deadline_seconds
        retries = policy.schema_retries
        while True:
            reservation = await self._reserve(ctx, spec, len(user_content))
            try:
                result = await gateway.structured(
                    spec.feature, StructuredRequest(spec, user_content, schema, deadline)
                )
            except GatewayFailure as failure:
                await self._meter.settle(reservation, failure.usage.counted)
                log.tokens += failure.usage.counted
                log.attempts += len(failure.attempts)
                can_retry = (
                    isinstance(failure, GatewayInvalidResponse)
                    and failure.error_code == "schema_validation"
                    and retries > 0
                    and deadline - self._monotonic() >= policy.min_time_for_retry_seconds
                )
                if can_retry:
                    retries -= 1
                    continue
                raise
            await self._meter.settle(reservation, result.usage.counted)
            log.tokens += result.usage.counted
            log.attempts += len(result.attempts)
            rule = check(result.parsed)
            if rule is None:
                return result
            if retries > 0 and deadline - self._monotonic() >= policy.min_time_for_retry_seconds:
                retries -= 1
                continue
            raise GatewayInvalidResponse(rule, result.attempts)

    def _log(self, feature: AIFeature, ctx: RequestContext, spec: PromptSpec) -> _Log:
        log = _Log(feature, ctx, spec.logged_version)
        log.started_at = self._clock.now()
        log.rubric_version = spec.rubric_version
        return log

    async def _finish(
        self,
        log: _Log,
        error: G1Error | None,
        model: str | None = None,
        score_record_id: UUID | None = None,
    ) -> None:
        """Write the log line, and the ``ai_logs`` row when records are stored (AIP12)."""
        code = None
        if error is not None:
            code = failure_code(error) if isinstance(error, GatewayFailure) else error.code
            code = getattr(error, "error_code", code)
        log.write("success" if error is None else "error", code)
        if self._records is None or log.ctx.user_id is None:
            return
        started = log.started_at or self._clock.now()
        await self._records.log(
            log.ctx.organization_id,
            log.ctx.user_id,
            LogEntry(
                feature=_LOG_FEATURES[log.feature],
                started_at=started,
                duration_ms=int((time.monotonic() - log.started) * 1000),
                model=model or self._switch.model,
                prompt_version=log.prompt_version,
                rubric_version=log.rubric_version,
                input_record_count=log.input_records,
                input_fields=log.input_fields,
                tokens=log.tokens,
                attempts=max(log.attempts, 1),
                outcome=_outcome(error),
                error_code=code,
                score_record_id=score_record_id,
            ),
        )

    # ------------------------------------------------------------------ status

    async def status(self, ctx: RequestContext) -> AIStatusView:
        usage = await self._meter.snapshot(ctx.organization_id, self._clock.now())
        features = [
            name
            for name, permission in (
                ("lead_intelligence", Permission.AI_SCORE),
                ("follow_up_assistant", Permission.AI_FOLLOWUP),
                ("sales_intelligence", Permission.AI_ASSISTANT),
                ("reporting", Permission.AI_ASSISTANT),
            )
            if ctx.has(permission)
        ]
        return AIStatusView(
            state=self._state(ctx),
            deployment_enabled=self._switch.deployment_enabled,
            organization_enabled=ctx.org.ai_enabled,
            key_configured=self._switch.key_configured,
            provider=self._switch.provider,
            model=self._switch.model,
            features=features,
            tools=[d.name for d in self._tools.definitions_for(ctx)],
            usage=AIUsageView(
                month=usage.month,
                tokens_used=usage.tokens_used,
                limit=usage.limit,
                percent=usage.percent,
            ),
        )

    # ------------------------------------------------------------------ Lead Intelligence

    async def score_lead(self, ctx: RequestContext, lead_id: UUID) -> AIScoreResultView:
        gateway = self._check(ctx, Permission.AI_SCORE)
        await self._editable_lead(ctx, lead_id)
        spec = self._prompts.get(AIFeature.SCORING)
        log = self._log(AIFeature.SCORING, ctx, spec)
        key = self._begin(ctx)
        try:
            built = await self._scoring.build(ctx, lead_id)
            log.input_records, log.input_fields = len(built.input_records), built.input_fields
            content = SCORING_PREAMBLE + self._encode(built.payload, DataBlockKind.SCORING_INPUT)
            result = await self._structured(
                ctx, gateway, spec, ScoringOutputV1, content, log, check_scoring
            )
        except G1Error as error:
            await self._finish(log, error)
            raise
        finally:
            self._end(key)
        out = result.parsed
        record_id = None
        if self._records is not None and ctx.user_id is not None:
            record_id = await self._records.save_score(
                ctx.organization_id,
                ctx.user_id,
                ScoreRecord(
                    lead_id=lead_id,
                    score=out.score,
                    criteria=[
                        {
                            "criterion": name,
                            "rating": getattr(out.criteria, name).rating.value,
                            "reason": getattr(out.criteria, name).reason,
                        }
                        for name in CRITERIA
                    ],
                    explanation=out.explanation,
                    positive_factors=list(out.positive_factors),
                    negative_factors=list(out.negative_factors),
                    missing_information=list(out.missing_information),
                    recommended_action_type=out.recommended_action.type.value,
                    recommended_action_description=out.recommended_action.description,
                    rubric_version=spec.rubric_version or "",
                    prompt_version=spec.prompt_version,
                    model=result.model,
                ),
            )
        await self._finish(log, None, result.model, record_id)
        return AIScoreResultView(
            lead_id=lead_id,
            score=out.score,
            category=category_of(out.score),
            criteria=[
                CriterionView(
                    criterion=name,
                    rating=getattr(out.criteria, name).rating.value,
                    reason=getattr(out.criteria, name).reason,
                )
                for name in CRITERIA
            ],
            explanation=out.explanation,
            positive_factors=list(out.positive_factors),
            negative_factors=list(out.negative_factors),
            missing_information=list(out.missing_information),
            recommended_action=RecommendedActionView(
                type=out.recommended_action.type.value,
                description=out.recommended_action.description,
            ),
            model=result.model,
            rubric_version=spec.rubric_version or "",
            prompt_version=spec.prompt_version,
            created_at=self._clock.now(),
        )

    # ------------------------------------------------------------------ Follow-up Assistant

    async def generate_followup(
        self, ctx: RequestContext, lead_id: UUID, request: FollowUpRequest
    ) -> FollowUpDraft:
        gateway = self._check(ctx, Permission.AI_FOLLOWUP)
        await self._editable_lead(ctx, lead_id)
        spec = self._prompts.get(AIFeature.FOLLOWUP)
        log = self._log(AIFeature.FOLLOWUP, ctx, spec)
        key = self._begin(ctx)
        try:
            built = await self._followup.build(
                ctx,
                lead_id,
                channel=request.channel,
                purpose=request.purpose,
                tone=request.tone,
                language=request.language,
                latest_explanation=None,  # no stored score records in this build
            )
            log.input_records, log.input_fields = len(built.input_records), built.input_fields
            data = self._encode(built.payload, DataBlockKind.FOLLOWUP_INPUT)
            content = FOLLOWUP_PREAMBLE + data
            if request.extra_instructions:
                content += "\n\nExtra instructions from the salesperson:\n" + encode_user_element(
                    request.extra_instructions, element="extra_instructions"
                )
            refs = set(built.activity_types)
            types = set(built.activity_types.values())

            def check(output: FollowUpOutputV1) -> str | None:
                return check_followup(output, request.channel, refs, types, data)

            result = await self._structured(
                ctx, gateway, spec, FollowUpOutputV1, content, log, check
            )
        except G1Error as error:
            await self._finish(log, error)
            raise
        finally:
            self._end(key)
        await self._finish(log, None, result.model)
        out = result.parsed
        return FollowUpDraft(
            draft_id=uuid4(),
            subject=out.subject,
            body=out.body,
            next_action=out.next_action,
            model=result.model,
        )

    # ------------------------------------------------ Sales Intelligence, Reporting

    async def prepare_answer(self, ctx: RequestContext, request: ChatRequest) -> PreparedAnswer:
        """Everything that can fail before the stream opens (3.8.19): 403, 404, 409, 429."""
        self._check(ctx, Permission.AI_ASSISTANT)
        now = self._clock.now()
        if request.conversation_id is not None:
            row = await self._conversations.get(
                ctx.organization_id, ctx.user_id, request.conversation_id
            )
            if row is None:
                raise NotFound("Not found.")
        else:
            row = None
        key = self._begin(ctx)
        try:
            spec = self._prompts.get(AIFeature.ASSISTANT)
            reservation = await self._reserve(ctx, spec, len(request.question))
            await self._meter.settle(reservation, 0)  # limit check only (429 before the stream)
        except AILimitReached:
            self._end(key)
            raise
        if row is None:
            row = await self._conversations.create(
                ctx.organization_id, ctx.user_id, request.question, now
            )
        history: list[PriorPair] = []
        pending: str | None = None
        for message in row.messages:
            if message.role == "user":
                pending = message.content
            elif pending is not None:
                history.append(PriorPair(pending, message.content, message.record_links))
                pending = None
        question = await self._conversations.add_message(row, "user", request.question, (), now)
        return PreparedAnswer(ctx, row.id, question.id, request.question, tuple(history))

    async def answer(
        self, ctx: RequestContext, prepared: PreparedAnswer
    ) -> AsyncIterator[dict[str, Any]]:
        """The 3.8.19 event stream. Errors after the stream opens become ``error`` events.
        ``ctx`` must be the context that prepared the answer."""
        if ctx is not prepared.ctx:
            raise PermissionDenied("This action is not allowed.")
        key = (ctx.organization_id, ctx.user_id)
        spec = self._prompts.get(AIFeature.ASSISTANT)
        log = self._log(AIFeature.ASSISTANT, ctx, spec)
        stats = LoopStats()
        try:
            yield {
                "event": "conversation",
                "data": {
                    "conversation_id": str(prepared.conversation_id),
                    "question_message_id": str(prepared.question_message_id),
                },
            }
            gateway = self._check(ctx, Permission.AI_ASSISTANT)
            policy = gateway.policy(AIFeature.ASSISTANT)
            deadline = self._monotonic() + policy.deadline_seconds
            handles = HandleTable()
            messages = await self._initial_messages(ctx, prepared, handles)
            loop = AssistantLoop(
                gateway, self._executor, self._tools, self._monotonic, self._clock.now
            )
            chars = sum(len(str(m["content"])) for m in messages)
            first_call = first_deal_call(prepared.question)

            async def reserve() -> object:
                return await self._reserve(ctx, spec, chars)

            async def settle(reservation: object, counted: int) -> None:
                if isinstance(reservation, Reservation):
                    await self._meter.settle(reservation, counted)

            final: FinalText | None = None
            async for event in loop.run(
                ctx, spec, messages, handles, deadline, stats, reserve, settle, first_call
            ):
                if isinstance(event, FinalText):
                    final = event
                else:
                    data: dict[str, Any] = {
                        "stage": event.stage,
                        "tool_calls_used": event.tool_calls_used,
                    }
                    if event.tool:
                        data["tool"] = event.tool
                    yield {"event": "progress", "data": data}
            if final is None:  # pragma: no cover - the loop always ends with text or raises
                raise GatewayInvalidResponse("empty_answer")
            linkable = {
                ref: LinkTarget(str(entry.kind), entry.id, entry.label, entry.archived)
                for ref, entry in handles.issued().items()
                if entry.kind in LINKABLE
            }
            if not final.text.strip():
                raise GatewayInvalidResponse("empty_answer")
            text = ground_deals(
                final.text,
                question=prepared.question,
                scopes=[o.deal_scope for o in stats.outcomes if o.deal_scope is not None],
                sources=[
                    prepared.question,
                    *(o.content for o in stats.outcomes),
                    *(pair.answer for pair in prepared.history),
                ],
                currency=ctx.org.currency,
            )
            try:
                validated = validate_answer(text, linkable)
            except EmptyAnswer:
                raise GatewayInvalidResponse("empty_answer") from None
            row = await self._conversations.get(
                ctx.organization_id, ctx.user_id, prepared.conversation_id
            )
            if row is None:  # pragma: no cover - conversations are never deleted mid-answer
                raise NotFound("Not found.")
            stored = await self._conversations.add_message(
                row,
                "assistant",
                validated.content,
                tuple((link.type, link.id) for link in validated.links),
                self._clock.now(),
            )
            log.tokens, log.attempts = stats.usage.counted, stats.turns
            log.tool_calls = len(stats.tool_calls)
            await self._finish(log, None, final.model)
            yield {
                "event": "answer",
                "data": {
                    "message_id": str(stored.id),
                    "content": validated.content,
                    "record_links": [
                        RecordLink(
                            type=RecordType(link.type),
                            id=link.id,
                            label=link.label,
                            visible=True,
                            archived=link.archived,
                        ).model_dump(mode="json")
                        for link in validated.links
                    ],
                    "model": final.model,
                    "ai_generated": True,
                },
            }
        except G1Error as error:
            code = self._event_code(error)
            log.tokens, log.attempts = stats.usage.counted, stats.turns
            log.tool_calls = len(stats.tool_calls)
            await self._finish(log, error)
            yield {
                "event": "error",
                "data": {
                    "code": code,
                    "message": ERROR_EVENT_MESSAGES[code],
                    "reference_id": ctx.correlation_id,
                },
            }
        finally:
            self._end(key)
        yield {"event": "done", "data": {}}

    @staticmethod
    def _event_code(error: G1Error) -> str:
        if isinstance(error, QuestionTooBroad):
            return "question_too_broad"
        if isinstance(error, AILimitReached):
            return "ai_limit_reached"
        if error.code in ("ai_refused", "ai_invalid_response"):
            return error.code
        return "ai_unavailable"  # timeouts, 5xx, connection, Anthropic 429 (G6-10)

    async def _initial_messages(
        self, ctx: RequestContext, prepared: PreparedAnswer, handles: HandleTable
    ) -> list[dict[str, Any]]:
        """6.7.4: date in the user's time zone, role name and currency; then the last three
        question and answer pairs as turns; then the question in its own element."""
        today = self._clock.now().astimezone(ctx.timezone).date().isoformat()
        role = ROLE_NAMES.get(ctx.role, "User") if ctx.role else "User"
        preamble = (
            f"Today's date: {today} ({ctx.timezone.key}). User role: {role}. "
            f"Organization currency: {ctx.org.currency}.\n\n"
        )
        pairs = await self._history.build(ctx, prepared.history, handles)
        messages: list[dict[str, Any]] = []
        for question, answer in pairs:
            messages.append(
                {"role": "user", "content": encode_user_element(question, element="question")}
            )
            messages.append({"role": "assistant", "content": answer})
        messages.append(
            {"role": "user", "content": encode_user_element(prepared.question, element="question")}
        )
        first = messages[0]
        messages[0] = {**first, "content": preamble + str(first["content"])}
        return messages

    # ------------------------------------------------------------------ conversations

    async def conversations(self, ctx: RequestContext) -> list[ConversationSummary]:
        ctx.require(Permission.AI_ASSISTANT)
        return [
            ConversationSummary(
                id=row.id,
                title=row.title,
                last_message_at=row.last_message_at,
                created_at=row.created_at,
            )
            for row in await self._conversations.list(ctx.organization_id, ctx.user_id)
        ]

    async def get_conversation(
        self, ctx: RequestContext, conversation_id: UUID
    ) -> ConversationView:
        """AIAS-API-03: each stored record link is re-checked against current visibility;
        a record no longer visible is returned with ``visible: false`` and no label."""
        ctx.require(Permission.AI_ASSISTANT)
        row = await self._conversations.get(ctx.organization_id, ctx.user_id, conversation_id)
        if row is None:
            raise NotFound("Not found.")
        messages: list[MessageView] = []
        for message in row.messages:
            links: list[RecordLink] = []
            for record_type, record_id in message.record_links:
                link = await current_link(ctx, self._services, record_type, record_id)
                links.append(
                    link
                    if link is not None
                    else RecordLink(
                        type=RecordType(record_type),
                        id=record_id,
                        label="",
                        visible=False,
                        archived=False,
                    )
                )
            messages.append(
                MessageView(
                    id=message.id,
                    role=message.role,
                    content=message.content,
                    record_links=links,
                    created_at=message.created_at,
                )
            )
        return ConversationView(id=row.id, title=row.title, messages=messages)


__all__ = ["AIOrchestrator", "AISwitch", "PreparedAnswer", "category_of"]
