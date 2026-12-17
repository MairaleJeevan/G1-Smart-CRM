"""The AI provider of this process: one explicit choice, shared by ``/api/v1`` and demo mode.

``G1CRM_AI_PROVIDER`` decides. There is no fallback: if the chosen provider fails, the request
fails. Nothing is contacted here, and with AI off no gateway exists.
"""

from g1crm.modules.ai.gateway.client import ClaudeGateway, ClientFactory
from g1crm.modules.ai.gateway.ollama import OllamaClientFactory, OllamaGateway
from g1crm.modules.ai.gateway.policy import PolicyTable, local_policies
from g1crm.modules.ai.gateway.port import AIGateway
from g1crm.modules.ai.service.impl import AISwitch
from g1crm.shared.settings import Settings


def build_gateway(
    settings: Settings, claude_client: ClientFactory, ollama_client: OllamaClientFactory
) -> AIGateway | None:
    """``None`` when AI is off, or when Claude is chosen without ``G1CRM_ANTHROPIC_API_KEY``
    (the AI endpoints then answer 503 "not configured")."""
    if not settings.ai_enabled:
        return None
    if settings.ai_provider == "ollama":
        policies = local_policies(settings.ollama_model)
        return OllamaGateway(lambda: ollama_client(settings), policies)
    client = claude_client(settings)
    return ClaudeGateway(client, PolicyTable(settings.ai_model)) if client else None


def build_switch(settings: Settings) -> AISwitch:
    return AISwitch(
        deployment_enabled=settings.ai_enabled,
        key_configured=settings.anthropic_api_key is not None,
        model=settings.active_ai_model,
        provider=settings.ai_provider,
    )
