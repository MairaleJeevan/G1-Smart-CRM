"""Public AI service (LLD 6.2.2, 6.14; R-11): the operations the API and other callers use.
``ctx`` is always first. Implemented by ``AIOrchestrator`` (``impl``)."""

from collections.abc import AsyncIterator
from typing import Any, Protocol
from uuid import UUID

from g1crm.modules.ai.service.dtos import (
    AIScoreResultView,
    AIStatusView,
    ChatRequest,
    ConversationSummary,
    ConversationView,
    FollowUpDraft,
    FollowUpRequest,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.readonly import read_only


class AIService(Protocol):
    @read_only
    async def status(self, ctx: RequestContext) -> AIStatusView: ...

    async def score_lead(self, ctx: RequestContext, lead_id: UUID) -> AIScoreResultView: ...

    async def generate_followup(
        self, ctx: RequestContext, lead_id: UUID, request: FollowUpRequest
    ) -> FollowUpDraft: ...

    async def prepare_answer(self, ctx: RequestContext, request: ChatRequest) -> Any: ...

    def answer(self, ctx: RequestContext, prepared: Any) -> AsyncIterator[dict[str, Any]]: ...

    @read_only
    async def conversations(self, ctx: RequestContext) -> list[ConversationSummary]: ...

    @read_only
    async def get_conversation(
        self, ctx: RequestContext, conversation_id: UUID
    ) -> ConversationView: ...
