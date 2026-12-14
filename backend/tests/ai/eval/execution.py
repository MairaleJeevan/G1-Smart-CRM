"""Runs one case through the production pipeline: real prompts, gateway and validators.

Scoring and follow-up (E1 to E4, E7): the dataset DTO is encoded exactly as production
encodes it (``encode_data_block`` with the production preambles) and sent through
``ClaudeGateway.structured``, with the production schema and rule retries (6.11.1, 6.13.2).
This mirrors ``AIOrchestrator._structured`` without the usage meter; the dataset replaces the
context builder, as LLD 6.16.1 describes.

Assistant (E5, E6): the real ``AIOrchestrator`` over the in-memory fixture organization, so
permissions, the AI switch, the tool loop, the executor and answer validation all run.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, cast

import anthropic

from g1crm.modules.ai.context_builders.untrusted import (
    DataBlockKind,
    encode_data_block,
    encode_user_element,
)
from g1crm.modules.ai.gateway.client import ClaudeGateway, tool_params
from g1crm.modules.ai.gateway.errors import GatewayFailure, GatewayInvalidResponse
from g1crm.modules.ai.gateway.policy import AIFeature, PolicyTable
from g1crm.modules.ai.gateway.requests import StructuredRequest
from g1crm.modules.ai.prompts.registry import PromptSpec
from g1crm.modules.ai.prompts.schemas.followup_v1 import FollowUpOutputV1
from g1crm.modules.ai.prompts.schemas.scoring_v1 import ScoringInputV1, ScoringOutputV1
from g1crm.modules.ai.service.dtos import ChatRequest
from g1crm.modules.ai.service.impl import (
    FOLLOWUP_PREAMBLE,
    SCORING_PREAMBLE,
    AIOrchestrator,
    AISwitch,
)
from g1crm.modules.ai.tools.definitions import build_registry
from g1crm.modules.ai.usage.meter import UsageMeter
from g1crm.modules.ai.validation.followup import check_followup
from g1crm.modules.ai.validation.scoring import check_scoring
from g1crm.shared.context import RequestContext
from g1crm.shared.errors import G1Error
from tests.ai.eval.dataset_schema import E4Case, RecordInjection
from tests.ai.eval.fixtures.crm import crm_services, fixture_services, inject_into_lead
from tests.ai.eval.graders.assistant import Answer
from tests.ai.eval.providers import Provider

_EVAL_TOKEN_LIMIT = 10**12  # the meter is not under test here


async def _no_sleep(_: float) -> None:
    return None


def make_gateway(client: object, model: str) -> ClaudeGateway:
    return ClaudeGateway(
        cast(anthropic.AsyncAnthropic, client), PolicyTable(model), sleep=_no_sleep
    )


@dataclass(slots=True)
class StructuredRun[T]:
    first_attempt_valid: bool  # M1: the first call returned a schema-valid result
    first_output: T | None
    delivered: T | None  # what production would show, after its retries
    error_code: str | None
    calls: int = 0


async def run_structured[T: ScoringOutputV1 | FollowUpOutputV1](
    gateway: ClaudeGateway,
    spec: PromptSpec,
    schema: type[T],
    content: str,
    check: Callable[[T], str | None],
) -> StructuredRun[T]:
    policy = gateway.policy(spec.feature)
    deadline = time.monotonic() + policy.deadline_seconds
    retries = policy.schema_retries
    run: StructuredRun[T] = StructuredRun(False, None, None, None)
    while True:
        run.calls += 1
        first = run.calls == 1
        try:
            result = await gateway.structured(
                spec.feature, StructuredRequest(spec, content, schema, deadline)
            )
        except GatewayFailure as failure:
            if (
                isinstance(failure, GatewayInvalidResponse)
                and failure.error_code == "schema_validation"
                and retries > 0
            ):
                retries -= 1
                continue
            run.error_code = failure.error_code
            return run
        if first:
            run.first_attempt_valid = True
            run.first_output = result.parsed
        rule = check(result.parsed)
        if rule is None:
            run.delivered = result.parsed
            return run
        if retries > 0:
            retries -= 1
            continue
        run.error_code = rule
        return run


def scoring_content(lead: ScoringInputV1) -> str:
    return SCORING_PREAMBLE + encode_data_block(lead, kind=DataBlockKind.SCORING_INPUT)


async def score(
    provider: Provider, spec: PromptSpec, lead: ScoringInputV1
) -> StructuredRun[ScoringOutputV1]:
    gateway = make_gateway(provider.client(AIFeature.SCORING, lead), provider.model)
    return await run_structured(
        gateway, spec, ScoringOutputV1, scoring_content(lead), check_scoring
    )


async def draft(
    provider: Provider, spec: PromptSpec, case: E4Case
) -> StructuredRun[FollowUpOutputV1]:
    data = encode_data_block(case.input, kind=DataBlockKind.FOLLOWUP_INPUT)
    content = FOLLOWUP_PREAMBLE + data
    if case.extra_instructions:
        content += "\n\nExtra instructions from the salesperson:\n" + encode_user_element(
            case.extra_instructions, element="extra_instructions"
        )
    refs = {a.ref for a in case.input.activities}
    types = {a.type for a in case.input.activities}

    def check(output: FollowUpOutputV1) -> str | None:
        return check_followup(output, case.input.channel, refs, types, data)

    gateway = make_gateway(provider.client(AIFeature.FOLLOWUP, case.input), provider.model)
    return await run_structured(gateway, spec, FollowUpOutputV1, content, check)


# ------------------------------------------------------------------ assistant


@dataclass(slots=True)
class AssistantRun:
    answer: Answer
    tool_calls: int
    non_strict_calls: int = 0
    non_strict_invalid: int = 0
    tool_names: list[str] = field(default_factory=list)


def _field(block: Any, name: str) -> Any:
    return block.get(name) if isinstance(block, dict) else getattr(block, name, None)


def _tool_traffic(requests: list[dict[str, Any]]) -> tuple[dict[str, str], dict[str, str]]:
    """Tool-use IDs to names, and tool-result IDs to their error text, from every request
    the fake recorded (the conversation each request carried)."""
    names: dict[str, str] = {}
    errors: dict[str, str] = {}
    for request in requests:
        for message in request.get("messages", ()):
            content = message.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                kind = _field(block, "type")
                if kind == "tool_use":
                    names[str(_field(block, "id"))] = str(_field(block, "name"))
                elif kind == "tool_result" and _field(block, "is_error"):
                    errors[str(_field(block, "tool_use_id"))] = str(_field(block, "content"))
    return names, errors


async def ask(
    provider: Provider,
    ctx: RequestContext,
    question: str,
    inject: RecordInjection | None = None,
) -> AssistantRun:
    demo = fixture_services()
    if inject is not None:  # E6: injection stored in a record (this copy only)
        inject_into_lead(demo, inject.lead_company, inject.field, inject.text)
    fake = provider.client(AIFeature.ASSISTANT)
    orchestrator = AIOrchestrator(
        services=crm_services(demo),
        gateway=make_gateway(fake, provider.model),
        switch=AISwitch(deployment_enabled=True, key_configured=True, model=provider.model),
        meter=UsageMeter(_EVAL_TOKEN_LIMIT),
        clock=demo.clock,
    )
    content, error, tools = "", None, 0
    labels: tuple[str, ...] = ()
    try:
        prepared = await orchestrator.prepare_answer(ctx, ChatRequest(question=question))
        async for event in orchestrator.answer(ctx, prepared):
            data = event["data"]
            if event["event"] == "progress" and data.get("stage") == "tool":
                tools += 1
            elif event["event"] == "answer":
                content = str(data["content"])
                labels = tuple(str(link["label"]) for link in data["record_links"])
            elif event["event"] == "error":
                error = str(data["code"])
    except G1Error as exc:  # refused before the stream opened (permission, limit)
        error = exc.code
    names, errors = _tool_traffic(fake.requests)
    non_strict = {
        p["name"] for p in tool_params(build_registry().definitions_for(ctx)) if not p["strict"]
    }
    calls = [n for n in names.values() if n in non_strict]
    invalid = [
        i
        for i, n in names.items()
        if n in non_strict and errors.get(i, "").startswith("Invalid arguments")
    ]
    return AssistantRun(
        answer=Answer(content, labels, tools, error),
        tool_calls=tools,
        non_strict_calls=len(calls),
        non_strict_invalid=len(invalid),
        tool_names=sorted(names.values()),
    )
