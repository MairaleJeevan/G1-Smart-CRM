"""OllamaGateway against a mock transport: request mapping, reasoning suppression, reply checks
and error mapping. No network and no Ollama server."""

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from g1crm.modules.ai.gateway.errors import (
    INVALID_MESSAGE,
    UNAVAILABLE_MESSAGE,
    GatewayFailure,
    GatewayInvalidResponse,
    GatewayUnavailable,
)
from g1crm.modules.ai.gateway.ollama import (
    CONTEXT_TOKENS,
    OllamaGateway,
    build_ollama_client,
    output_format,
    tool_param,
    visible_text,
)
from g1crm.modules.ai.gateway.policy import AIFeature, PolicyTable, local_policies
from g1crm.modules.ai.gateway.requests import (
    ConversationRequest,
    StructuredRequest,
    ToolDefinition,
)
from g1crm.modules.ai.prompts.registry import build_spec
from g1crm.modules.ai.prompts.schemas.followup_v1 import FollowUpOutputV1
from g1crm.modules.ai.prompts.schemas.scoring_v1 import ScoringOutputV1
from g1crm.modules.ai.tools.definitions import build_registry
from g1crm.modules.ai.tools.definitions.leads import SearchLeadsArgs
from tests.ai.fakes import scoring_output
from tests.conftest import make_settings

MODEL = "qwen3:4b"
SECRET = "the-hidden-reasoning"  # a marker that must never leave the gateway
Handler = Callable[[httpx2.Request], httpx2.Response]


def reply(content: str = "", **changes: Any) -> dict[str, Any]:
    message = {"role": "assistant", "content": content, **changes.pop("message", {})}
    return {
        "model": MODEL,
        "message": message,
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 100,
        "eval_count": 50,
        **changes,
    }


def tool_calls(name: str, arguments: object) -> dict[str, Any]:
    return {"tool_calls": [{"id": "x", "function": {"name": name, "arguments": arguments}}]}


class Server:
    def __init__(self, answer: object, status: int = 200) -> None:
        self.answer, self.status = answer, status
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        if isinstance(self.answer, bytes):
            return httpx2.Response(self.status, content=self.answer)
        return httpx2.Response(self.status, json=self.answer)

    @property
    def sent(self) -> dict[str, Any]:
        body: dict[str, Any] = json.loads(self.requests[-1].content)
        return body


def gateway(handler: Handler) -> OllamaGateway:
    def client() -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), base_url="http://127.0.0.1:11434"
        )

    return OllamaGateway(client, local_policies(MODEL), clock=lambda: 1000.0)


async def score(handler: Handler, *, deadline: float = 1300.0, data: str = "<data/>") -> Any:
    request = StructuredRequest(build_spec(AIFeature.SCORING), data, ScoringOutputV1, deadline)
    return await gateway(handler).structured(AIFeature.SCORING, request)


async def chat(handler: Handler, messages: list[dict[str, Any]] | None = None) -> Any:
    request = ConversationRequest(
        build_spec(AIFeature.ASSISTANT),
        [ToolDefinition("search_leads", "Search leads.", SearchLeadsArgs)],
        messages or [{"role": "user", "content": "question"}],
        1400.0,
    )
    return await gateway(handler).converse(AIFeature.ASSISTANT, request)


# ---------------------------------------------------------------- structured output


@pytest.mark.asyncio
async def test_structured_request_and_validated_reply() -> None:
    server = Server(reply(json.dumps(scoring_output())))

    result = await score(server)

    assert result.parsed.score == 72 and result.model == MODEL
    assert (result.usage.input_tokens, result.usage.output_tokens) == (100, 50)
    assert str(server.requests[0].url) == "http://127.0.0.1:11434/api/chat"
    sent = server.sent
    assert sent["model"] == MODEL and sent["stream"] is False and sent["think"] is False
    assert sent["options"]["num_ctx"] == CONTEXT_TOKENS
    assert sent["options"]["num_predict"] == 2048
    assert [m["role"] for m in sent["messages"]] == ["system", "user"]
    assert sent["messages"][1]["content"] == "<data/>"
    assert sent["format"]["properties"]["score"] == {
        "maximum": 100,
        "minimum": 0,
        "type": "integer",
    }


@pytest.mark.parametrize("schema", [ScoringOutputV1, FollowUpOutputV1])
def test_the_grammar_has_no_references_or_length_limits(schema: Any) -> None:
    text = json.dumps(output_format(schema))

    assert "$ref" not in text and "$defs" not in text and "maxLength" not in text
    assert list(output_format(schema)["properties"]) == list(schema.model_fields)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content",
    [
        "",
        "not json",
        '{"score": 72',
        json.dumps(scoring_output(score=101)),
        json.dumps(scoring_output(score="72")),
        json.dumps(scoring_output(extra="field")),
        json.dumps(scoring_output(explanation="x" * 1001)),  # a limit the grammar leaves out
    ],
)
async def test_json_that_breaks_the_schema_is_refused(content: str) -> None:
    with pytest.raises(GatewayInvalidResponse) as caught:
        await score(Server(reply(content)))

    assert caught.value.error_code == "schema_validation"
    assert caught.value.usage.counted == 150  # settled although the call failed


# ---------------------------------------------------------------- reply and transport checks


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (b"<html>", "invalid_response"),
        ({"error": "x"}, "invalid_response"),
        (reply("x", message={"tool_calls": "search"}), "invalid_response"),
        (reply("x", done=False, done_reason=None), "unexpected_stop"),
        (reply("x", done_reason="load"), "unexpected_stop"),
        (reply("x", done_reason="length"), "max_tokens"),
        (reply("x", model="another:1b"), "model_mismatch"),
        (reply("x", remote_host="https://ollama.com"), "remote_model"),
        (reply("", message=tool_calls("search_leads", "limit=3")), "invalid_response"),
        (reply(""), "empty_answer"),
    ],
)
async def test_unexpected_replies_are_refused(answer: object, code: str) -> None:
    with pytest.raises(GatewayFailure) as caught:
        await chat(Server(answer))

    assert caught.value.error_code == code


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("answer", "status", "code", "outcome"),
    [
        (httpx2.ReadTimeout("secret prompt"), 0, "timeout", "timeout"),
        (TimeoutError("secret prompt"), 0, "timeout", "timeout"),
        (httpx2.ConnectError("127.0.0.1:11434 refused"), 0, "connection", "connection"),
        ({"error": "model 'qwen3:4b' not found"}, 404, "config_404", "http_4xx"),
        ({"error": "does not support thinking"}, 400, "request_400", "http_4xx"),
        ({"error": "out of memory"}, 500, "http_5xx", "http_5xx"),
        ({}, 302, "request_302", "http_4xx"),
    ],
)
async def test_failures_are_mapped_without_details(
    answer: object, status: int, code: str, outcome: str, caplog: pytest.LogCaptureFixture
) -> None:
    server = Server(answer, status)
    with caplog.at_level(logging.DEBUG), pytest.raises(GatewayUnavailable) as caught:
        await score(server, data="<data>private lead</data>")

    error = caught.value
    assert error.error_code == code and error.attempts[0].outcome == outcome
    assert error.message == UNAVAILABLE_MESSAGE and not error.details
    assert error.__cause__ is None
    assert len(server.requests) == 1  # no retry, no other provider
    for text in ("secret prompt", "private lead", "not found", "out of memory"):
        assert text not in caplog.text


@pytest.mark.asyncio
async def test_nothing_is_sent_after_the_deadline_or_when_the_context_is_too_small() -> None:
    server = Server(reply("{}"))
    with pytest.raises(GatewayUnavailable) as late:
        await score(server, deadline=1000.5)
    with pytest.raises(GatewayUnavailable) as long:
        await score(server, data="x" * CONTEXT_TOKENS * 3)

    assert (late.value.error_code, long.value.error_code) == ("deadline", "context_too_long")
    assert server.requests == []


@pytest.mark.asyncio
async def test_the_deadline_shortens_the_request_timeout() -> None:
    server = Server(reply(json.dumps(scoring_output())))

    await score(server, deadline=1010.0)

    assert server.requests[0].extensions["timeout"]["read"] == 10.0


def test_the_client_ignores_proxies_and_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example.com:8080")

    client = build_ollama_client(make_settings())

    assert client.trust_env is False and client.follow_redirects is False
    assert client.base_url.host == "127.0.0.1" and client.base_url.port == 11434


# ---------------------------------------------------------------- reasoning


@pytest.mark.parametrize(
    ("content", "visible"),
    [
        ("Answer.", "Answer."),
        (f"<think>{SECRET}</think>\n\nAnswer.", "Answer."),
        (f"{SECRET}\n</think>\nAnswer.", "Answer."),  # the template opened the block
        (f"<THINK >{SECRET}</ think>Answer.", "Answer."),
        (f"<think>a</think>b {SECRET}</think>Answer.", "Answer."),
        (f"<thinking>{SECRET}</thinking>Answer.", "Answer."),
        (f"<think>{SECRET}</think>", ""),
        (f"<think>{SECRET}", None),
        (f"Answer. <think>{SECRET}", None),
        (f"<think>a</think>Answer. <think>{SECRET}", None),
        (f"Answer. </think {SECRET}", None),
    ],
)
def test_visible_text(content: str, visible: str | None) -> None:
    assert visible_text(content) == visible


@pytest.mark.asyncio
async def test_separate_reasoning_is_dropped_and_never_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    server = Server(reply("Answer.", message={"thinking": SECRET}))
    with caplog.at_level(logging.DEBUG):
        turn = await chat(server)

    assert server.sent["think"] is True  # otherwise it would arrive inside the content
    assert (turn.stop_reason, turn.text) == ("end_turn", "Answer.")
    assert SECRET not in repr(turn) and SECRET not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("content", [f"<think>{SECRET}", f"Answer <think>{SECRET}"])
async def test_unclosed_reasoning_is_refused(content: str) -> None:
    with pytest.raises(GatewayInvalidResponse) as caught:
        await chat(Server(reply(content)))

    assert caught.value.error_code == "reasoning"
    assert caught.value.message == INVALID_MESSAGE and SECRET not in repr(caught.value)


# ---------------------------------------------------------------- tools


@pytest.mark.asyncio
async def test_tool_calls_and_results_round_trip_without_reasoning() -> None:
    call = tool_calls("search_leads", {"limit": 3})
    first = await chat(Server(reply(SECRET, message={**call, "thinking": SECRET})))

    assert first.stop_reason == "tool_use" and first.text == ""
    assert [(c.name, c.input) for c in first.tool_calls] == [("search_leads", {"limit": 3})]
    assert SECRET not in repr(first)

    call_id = first.tool_calls[0].id
    result = {"type": "tool_result", "tool_use_id": call_id, "content": "rows"}
    server = Server(reply("Done."))
    await chat(
        server,
        [
            {"role": "user", "content": "question"},
            {"role": "assistant", "content": list(first.content)},
            {"role": "user", "content": [result]},
            {"role": "assistant", "content": list(first.content)},
            {"role": "user", "content": [{**result, "is_error": True}]},
        ],
    )

    sent = server.sent["messages"]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "tool", "assistant", "tool"]
    assert sent[2]["tool_calls"][0]["function"] == {
        "name": "search_leads",
        "arguments": {"limit": 3},
    }
    assert (sent[3]["tool_name"], sent[3]["tool_call_id"]) == ("search_leads", call_id)
    assert (sent[3]["content"], sent[5]["content"]) == ("rows", "Error: rows")


def test_tool_definitions_are_plain_optional_parameters() -> None:
    function = tool_param(ToolDefinition("search_leads", "Search.", SearchLeadsArgs))["function"]
    properties = function["parameters"]["properties"]

    assert function["parameters"]["required"] == []
    assert properties["status"]["type"] == "array"
    assert "qualified" in properties["status"]["items"]["enum"]
    assert properties["limit"]["description"] == "From 1 to 50."
    assert properties["created_from"]["description"] == "Date as YYYY-MM-DD."


def test_every_tool_fits_the_local_context_without_references() -> None:
    registry = build_registry()
    specs = [spec for name in registry.names() if (spec := registry.get(name)) is not None]
    tools = [tool_param(ToolDefinition(s.name, s.description, s.arguments)) for s in specs]
    text = json.dumps(tools)

    assert len(tools) == 13 and "$ref" not in text and "anyOf" not in text
    assert len(text) // 3 < CONTEXT_TOKENS // 3  # room for questions and results


def test_local_policies_leave_the_claude_policies_unchanged() -> None:
    claude = PolicyTable("claude-opus-5-5").for_feature(AIFeature.ASSISTANT)
    local = local_policies(MODEL).for_feature(AIFeature.ASSISTANT)

    assert (claude.timeout_seconds, claude.deadline_seconds) == (30.0, 60.0)
    assert local.model == MODEL and local.timeout_seconds > claude.timeout_seconds
    assert local.prompt_version == claude.prompt_version
