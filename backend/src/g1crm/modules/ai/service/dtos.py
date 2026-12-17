"""Public AI DTOs (LLD 6.18; Section 3.8.17 to 3.8.19). Every AI output carries
``ai_generated: true`` (AI-C7)."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from g1crm.modules.ai.prompts.schemas.followup_v1 import Channel, Purpose, Tone
from g1crm.shared.records import RecordLink
from g1crm.shared.settings import AIProvider

type AIState = Literal["disabled", "not_configured", "ready"]


class _View(BaseModel):
    model_config = ConfigDict(frozen=True)


class _Input(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AIUsageView(_View):
    month: str
    tokens_used: int
    limit: int
    percent: float


class AIStatusView(_View):
    """Not in the LLD API catalogue: lets the UI show the disabled and not-configured states
    without making an AI call. Never contains the key or any part of it, or the address of
    a local model server. ``state`` is about the selected ``provider``; ``key_configured`` is
    only about the Claude key."""

    state: AIState
    deployment_enabled: bool
    organization_enabled: bool
    key_configured: bool
    provider: AIProvider
    model: str
    features: list[str]
    tools: list[str]
    usage: AIUsageView


class CriterionView(_View):
    criterion: Literal["budget", "authority", "need", "timeline", "fit", "engagement"]
    rating: Literal["strong", "partial", "weak", "unknown"]
    reason: str


class RecommendedActionView(_View):
    type: str
    description: str


class AIScoreResultView(_View):
    """``AIScoreRecordView`` (3.8.17) fields, returned directly: the demo has no worker and
    no ``ai_score_records`` table, so the result is not stored (see the AI service)."""

    lead_id: UUID
    score: int
    category: Literal["high", "medium", "low"]
    criteria: list[CriterionView]
    explanation: str
    positive_factors: list[str]
    negative_factors: list[str]
    missing_information: list[str]
    recommended_action: RecommendedActionView
    model: str
    rubric_version: str
    prompt_version: str
    created_at: datetime
    ai_generated: Literal[True] = True


class FollowUpRequest(_Input):
    channel: Channel
    purpose: Purpose
    tone: Tone
    extra_instructions: Annotated[str, Field(min_length=1, max_length=500)] | None = None
    # OQ6-8, G6-8: the language comes from the request.
    language: Annotated[str, Field(min_length=2, max_length=40)] = "English"

    @model_validator(mode="after")
    def _custom_needs_instructions(self) -> Self:
        if self.purpose is Purpose.CUSTOM and not self.extra_instructions:
            raise ValueError("extra_instructions is required when purpose is custom (D3-30).")
        return self


class FollowUpDraft(_View):
    draft_id: UUID
    subject: str | None
    body: str
    next_action: str
    model: str
    ai_generated: Literal[True] = True


class ChatRequest(_Input):
    conversation_id: UUID | None = None
    question: Annotated[str, Field(min_length=1, max_length=1000)]


class ConversationSummary(_View):
    id: UUID
    title: str
    last_message_at: datetime
    created_at: datetime


class MessageView(_View):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    record_links: list[RecordLink]
    created_at: datetime


class ConversationView(_View):
    id: UUID
    title: str
    messages: list[MessageView]
