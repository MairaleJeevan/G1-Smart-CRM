"""Reservation estimates (LLD 6.12.3): fixed prompt size + input characters ÷ 3 + the
policy's output tokens. Conservative; no tokenizer library (AIP13)."""

from g1crm.modules.ai.gateway.policy import ClientPolicy
from g1crm.modules.ai.prompts.registry import PromptSpec


def estimate(spec: PromptSpec, policy: ClientPolicy, input_chars: int) -> int:
    return spec.fixed_input_tokens + input_chars // 3 + 1 + policy.max_output_tokens
