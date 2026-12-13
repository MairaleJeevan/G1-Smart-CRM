"""Public package of the ai module (LLD 1.2). ``impl`` is imported only by composition roots."""

from g1crm.modules.ai.service.dtos import (
    AIScoreResultView,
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
from g1crm.modules.ai.service.interface import AIService

__all__ = [
    "AIScoreResultView",
    "AIService",
    "AIStatusView",
    "AIUsageView",
    "ChatRequest",
    "ConversationSummary",
    "ConversationView",
    "CriterionView",
    "FollowUpDraft",
    "FollowUpRequest",
    "MessageView",
    "RecommendedActionView",
]
