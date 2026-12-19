"""ClaudeGateway (LLD 6.3) against a fake client: request assembly, stop-reason checks,
error mapping and retries. No network, no API key."""

from typing import Any, cast

import anthropic
import pytest
from pydantic import SecretStr

from g1crm.modules.ai.gateway.client import (
    MAX_STRICT_UNION_PARAMS,
    ClaudeGateway,
    build_client,
    schema_complexity,
    strict_schema,
    tool_params,
)
from g1crm.modules.ai.gateway.errors import (
    GatewayInvalidResponse,
    GatewayRateLimited,
    GatewayRefused,
    GatewayUnavailable,
)
from g1crm.modules.ai.gateway.policy import AIFeature, PolicyTable
from g1crm.modules.ai.gateway.requests import (
    ConversationRequest,
    StructuredRequest,
    ToolDefinition,
)
from g1crm.modules.ai.prompts.registry import build_spec
from g1crm.modules.ai.prompts.schemas.scoring_v1 import ScoringOutputV1
from g1crm.modules.ai.tools.definitions.leads import SearchLeadsArgs
from tests.ai.fakes import (
    FakeAnthropic,
    json_text,
    message,
    scoring_output,
    status_error,
    strict_limit_error,
    text,
    timeout_error,
    tool_use,
)
from tests.conftest import make_settings


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def no_sleep(_: float) -> None:
    return None


def gateway(client: FakeAnthropic, clock: Clock | None = None) -> ClaudeGateway:
    return ClaudeGateway(
        cast(anthropic.AsyncAnthropic, client),
        PolicyTable("claude-opus-5-5"),
        sleep=no_sleep,
        clock=clock or Clock(),
    )


def scoring_request(deadline: float = 1100.0) -> StructuredRequest[ScoringOutputV1]:
    return StructuredRequest(build_spec(AIFeature.SCORING), "<data/>", ScoringOutputV1, deadline)


def conversation(deadline: float = 1060.0) -> ConversationRequest:
    return ConversationRequest(
        build_spec(AIFeature.ASSISTANT),
        [ToolDefinition("search_leads", "Search leads.", SearchLeadsArgs)],
        [{"role": "user", "content": "question"}],
        deadline,
    )


# ---------------------------------------------------------------- client construction


def test_no_client_when_ai_is_off_or_has_no_key() -> None:
    assert build_client(make_settings()) is None
    assert build_client(make_settings(ai_enabled=True)) is None
    key_only = make_settings(anthropic_api_key=SecretStr("sk-test-not-real"))
    assert build_client(key_only) is None


def test_client_uses_the_configured_key_explicit_timeout_and_no_sdk_retries() -> None:
    settings = make_settings(ai_enabled=True, anthropic_api_key=SecretStr("sk-test-not-real"))
    client = build_client(settings)

    assert client is not None
    assert client.api_key == "sk-test-not-real"
    assert client.max_retries == 0
    assert client.timeout == 30.0


def test_settings_never_echo_the_key() -> None:
    settings = make_settings(anthropic_api_key=SecretStr("sk-test-secret-value"))

    assert "sk-test-secret-value" not in repr(settings)
    assert "sk-test-secret-value" not in str(settings.model_dump())


def test_unknown_model_and_empty_key_are_refused_at_start_up() -> None:
    with pytest.raises(ValueError, match="G1CRM_AI_MODEL"):
        make_settings(ai_model="claude-unknown")
    with pytest.raises(ValueError, match="G1CRM_ANTHROPIC_API_KEY"):
        make_settings(anthropic_api_key=SecretStr(""))


# ---------------------------------------------------------------- request assembly


@pytest.mark.asyncio
async def test_structured_request_shape_and_parse() -> None:
    client = FakeAnthropic(json_text(scoring_output()))

    result = await gateway(client).structured(AIFeature.SCORING, scoring_request())

    assert result.parsed.score == 72
    assert result.model == "claude-opus-5-5"
    assert result.usage.counted == 150
    request = client.requests[0]
    assert request["model"] == "claude-opus-5-5"
    assert request["max_tokens"] == 8000
    assert request["output_config"]["effort"] == "medium"
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "thinking" not in request and "tool_choice" not in request
    assert client.options == [{"timeout": 90.0, "max_retries": 0}]


def test_strict_schema_requires_every_property_and_forbids_extras() -> None:
    schema = strict_schema(SearchLeadsArgs)

    assert schema["additionalProperties"] is False
    assert sorted(schema["required"]) == sorted(schema["properties"])


@pytest.mark.asyncio
async def test_conversation_turn_sends_strict_tools_and_returns_calls() -> None:
    client = FakeAnthropic(tool_use("search_leads", {"text": "acme"}))

    turn = await gateway(client).converse(AIFeature.ASSISTANT, conversation())

    assert turn.stop_reason == "tool_use"
    assert [(c.name, c.input) for c in turn.tool_calls] == [("search_leads", {"text": "acme"})]
    assert len(turn.content) == 2  # thinking block kept for the transcript
    request = client.requests[0]
    assert request["tools"][0]["strict"] is True
    assert request["tools"][0]["input_schema"]["additionalProperties"] is False
    assert request["output_config"] == {"effort": "low"}
    assert request["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}


# ---------------------------------------------------------------- response checks


@pytest.mark.asyncio
async def test_refusal_is_raised_with_its_category() -> None:
    client = FakeAnthropic(
        message([], "refusal", stop_details={"type": "refusal", "category": "cyber"})
    )

    with pytest.raises(GatewayRefused) as caught:
        await gateway(client).structured(AIFeature.SCORING, scoring_request())

    assert caught.value.code == "ai_refused"
    assert caught.value.detail == "category=cyber"
    assert len(client.requests) == 1  # never retried (D6-9)


@pytest.mark.asyncio
async def test_max_tokens_output_is_never_parsed() -> None:
    client = FakeAnthropic(text('{"score": 7', stop_reason="max_tokens"))

    with pytest.raises(GatewayInvalidResponse) as caught:
        await gateway(client).structured(AIFeature.SCORING, scoring_request())

    assert caught.value.error_code == "max_tokens"


@pytest.mark.asyncio
async def test_schema_failure_is_invalid_response() -> None:
    client = FakeAnthropic(json_text(scoring_output(score=150)))

    with pytest.raises(GatewayInvalidResponse) as caught:
        await gateway(client).structured(AIFeature.SCORING, scoring_request())

    assert caught.value.error_code == "schema_validation"
    assert caught.value.usage.counted == 150  # usage is still reported for settlement


@pytest.mark.asyncio
async def test_a_response_from_another_model_is_refused() -> None:
    client = FakeAnthropic(json_text(scoring_output(), model="claude-sonnet-5-5"))

    with pytest.raises(GatewayUnavailable) as caught:
        await gateway(client).structured(AIFeature.SCORING, scoring_request())

    assert caught.value.error_code == "model_mismatch"


@pytest.mark.asyncio
async def test_unexpected_stop_reason() -> None:
    client = FakeAnthropic(text("x", stop_reason="pause_turn"))

    with pytest.raises(GatewayInvalidResponse) as caught:
        await gateway(client).converse(AIFeature.ASSISTANT, conversation())

    assert caught.value.error_code == "unexpected_stop"


# ---------------------------------------------------------------- errors and retries


@pytest.mark.asyncio
async def test_interactive_timeout_is_not_retried() -> None:
    client = FakeAnthropic(timeout_error())

    with pytest.raises(GatewayUnavailable) as caught:
        await gateway(client).converse(AIFeature.ASSISTANT, conversation())

    assert caught.value.error_code == "timeout"
    assert len(client.requests) == 1


@pytest.mark.asyncio
async def test_interactive_overload_is_retried_once() -> None:
    client = FakeAnthropic(status_error(anthropic.OverloadedError, 529), text("Done."))

    turn = await gateway(client).converse(AIFeature.ASSISTANT, conversation())

    assert turn.text == "Done."
    assert [a.outcome for a in turn.attempts] == ["http_529", "ok"]


@pytest.mark.asyncio
async def test_interactive_rate_limit_after_the_retry_is_rate_limited() -> None:
    error = status_error(anthropic.RateLimitError, 429, {"retry-after": "120"})
    client = FakeAnthropic(error, status_error(anthropic.RateLimitError, 429, {"retry-after": "7"}))

    with pytest.raises(GatewayRateLimited) as caught:
        await gateway(client).converse(AIFeature.ASSISTANT, conversation())

    assert caught.value.code == "rate_limited"
    assert caught.value.retry_after == 7
    assert len(caught.value.attempts) == 2


@pytest.mark.asyncio
async def test_scoring_transport_retries_twice() -> None:
    client = FakeAnthropic(
        status_error(anthropic.InternalServerError, 500),
        timeout_error(),
        json_text(scoring_output()),
    )

    result = await gateway(client).structured(AIFeature.SCORING, scoring_request())

    assert [a.outcome for a in result.attempts] == ["http_5xx", "timeout", "ok"]


@pytest.mark.parametrize(
    ("cls", "status", "code"),
    [
        (anthropic.AuthenticationError, 401, "config_401"),
        (anthropic.PermissionDeniedError, 403, "config_403"),
        (anthropic.NotFoundError, 404, "config_404"),
        (anthropic.BadRequestError, 400, "request_400"),
    ],
)
@pytest.mark.asyncio
async def test_configuration_and_request_errors_map_to_unavailable(
    cls: type[anthropic.APIStatusError], status: int, code: str
) -> None:
    client = FakeAnthropic(status_error(cls, status))

    with pytest.raises(GatewayUnavailable) as caught:
        await gateway(client).structured(AIFeature.SCORING, scoring_request())

    assert caught.value.error_code == code
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


@pytest.mark.asyncio
async def test_no_call_after_the_deadline() -> None:
    clock = Clock()
    client = FakeAnthropic()

    with pytest.raises(GatewayUnavailable) as caught:
        await gateway(client, clock).structured(AIFeature.SCORING, scoring_request(deadline=1000.5))

    assert caught.value.error_code == "deadline"
    assert client.requests == []


# ---------------------------------------------------------------- strict schema limits


def _registry_tools() -> list[ToolDefinition]:
    from g1crm.modules.ai.tools.definitions import build_registry

    registry = build_registry()
    specs = [registry.get(name) for name in registry.names()]
    return [ToolDefinition(s.name, s.description, s.arguments) for s in specs if s is not None]


def test_complexity_counts_nullable_fields_as_unions() -> None:
    optional, unions = schema_complexity(strict_schema(SearchLeadsArgs))

    assert optional == 0  # every property is required (nullable where optional)
    assert unions == len(SearchLeadsArgs.model_fields)


def test_the_full_tool_set_needs_the_strict_budget() -> None:
    every_union = sum(schema_complexity(strict_schema(t.arguments))[1] for t in _registry_tools())

    assert every_union > MAX_STRICT_UNION_PARAMS  # why "all strict" was rejected


@pytest.mark.parametrize("without", [(), ("get_team_performance",)])
def test_tool_params_stay_within_the_api_limits_for_every_role(without: tuple[str, ...]) -> None:
    tools = [t for t in _registry_tools() if t.name not in without]

    params = tool_params(tools)

    assert [p["name"] for p in params] == sorted(t.name for t in tools)
    assert strict_limit_error({"tools": params}) is None
    strict = [p for p in params if p["strict"]]
    assert {"get_lead_details", "get_pipeline_summary", "get_sales_summary"} <= {
        p["name"] for p in strict
    }
    assert all(p["input_schema"]["additionalProperties"] is False for p in params)


def test_all_strict_tools_are_rejected_like_the_api() -> None:
    params = [{**p, "strict": True} for p in tool_params(_registry_tools())]

    error = strict_limit_error({"tools": params})

    assert error is not None and error.status_code == 400


@pytest.mark.asyncio
async def test_a_rejected_request_logs_the_api_message_but_not_the_request(
    caplog: pytest.LogCaptureFixture,
) -> None:
    body = {"error": {"type": "invalid_request_error", "message": "Schema is too complex."}}
    client = FakeAnthropic(status_error(anthropic.BadRequestError, 400, body=body))

    with caplog.at_level("WARNING", logger="g1crm.modules.ai.gateway.client"):
        with pytest.raises(GatewayUnavailable) as caught:
            await gateway(client).converse(AIFeature.ASSISTANT, conversation())

    assert caught.value.error_code == "request_400"
    record = next(r for r in caplog.records if r.getMessage() == "Anthropic request rejected")
    assert record.__dict__["anthropic_error_type"] == "invalid_request_error"
    assert record.__dict__["anthropic_error_message"] == "Schema is too complex."
    assert "sk-" not in caplog.text and "messages" not in record.__dict__


@pytest.mark.parametrize(
    ("feature", "timeout", "retries", "deadline"),
    [
        (AIFeature.SCORING, 90.0, 2, 100.0),
        (AIFeature.FOLLOWUP, 90.0, 0, 100.0),
        (AIFeature.ASSISTANT, 60.0, 0, 60.0),
    ],
)
def test_one_claude_attempt_can_use_nearly_the_whole_deadline(
    feature: AIFeature, timeout: float, retries: int, deadline: float
) -> None:
    """Raised by the Project Owner on 2026-12-19: a 30 s attempt was cut off before a
    thinking model could answer, and retried. A timed-out attempt is no longer retried;
    a quick failure still is (test_scoring_transport_retries_twice)."""
    policy = PolicyTable("claude-opus-5-5").for_feature(feature)

    assert (policy.timeout_seconds, policy.max_retries, policy.deadline_seconds) == (
        timeout,
        retries,
        deadline,
    )
    assert deadline - timeout < policy.min_time_for_retry_seconds  # no second long attempt


class SlowClaude(FakeAnthropic):
    """Each attempt uses its whole time limit before its reply arrives."""

    def __init__(self, clock: Clock, *replies: Any) -> None:
        super().__init__(*replies)
        self.clock = clock

    def with_options(self, **options: Any) -> "FakeAnthropic":
        self.clock.now += options["timeout"]
        return super().with_options(**options)


@pytest.mark.asyncio
async def test_a_scoring_attempt_that_times_out_is_not_retried() -> None:
    clock = Clock()
    client = SlowClaude(clock, timeout_error(), json_text(scoring_output()))

    with pytest.raises(GatewayUnavailable) as raised:
        await gateway(client, clock).structured(AIFeature.SCORING, scoring_request())

    assert client.options == [{"timeout": 90.0, "max_retries": 0}]  # one attempt, 90 s
    assert [a.outcome for a in raised.value.attempts] == ["timeout"]
