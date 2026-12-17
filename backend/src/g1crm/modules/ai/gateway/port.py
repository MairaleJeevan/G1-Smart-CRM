"""``AIGateway``: what the AI service needs from a model provider.

``ClaudeGateway`` (``client``) and ``OllamaGateway`` (``ollama``) are separate adapters of this
contract. The composition root picks exactly one (``g1crm.api.ai_gateway``); nothing here or in
an adapter falls back to the other. Importing this module loads no provider library.
"""

from typing import Protocol

from pydantic import BaseModel

from g1crm.modules.ai.gateway.policy import AIFeature, ClientPolicy
from g1crm.modules.ai.gateway.requests import (
    ConversationRequest,
    GatewayResult,
    GatewayTurn,
    StructuredRequest,
)


class AIGateway(Protocol):
    def policy(self, feature: AIFeature) -> ClientPolicy: ...

    async def structured[T: BaseModel](
        self, feature: AIFeature, request: StructuredRequest[T]
    ) -> GatewayResult[T]: ...

    async def converse(self, feature: AIFeature, request: ConversationRequest) -> GatewayTurn: ...
