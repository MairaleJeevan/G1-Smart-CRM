"""``OllamaGateway``: a local Ollama model behind the ``AIGateway`` contract.

Local demonstrations only: settings accept a loopback address only and refuse this provider in
production. Like ``ClaudeGateway`` it has no database, service or tool access (contracts C6,
C11): a tool call is returned to the assistant loop, and only the executor runs it, after the
role check and the strict validation of its arguments.

Reasoning never leaves this module. The template of a thinking model such as ``qwen3:4b`` opens
the reasoning block itself, so with ``think: false`` the reasoning arrives as ordinary content,
often without any tag to find it by. Therefore:

- a conversation is sent with ``think: true``: Ollama returns the reasoning in its own field,
  which is not read. A model without that capability is refused by Ollama (HTTP 400);
- a structured request is sent with ``think: false`` and a JSON grammar (``format``), which
  leaves no room for text outside the JSON;
- ``visible_text`` is the second line of defence for tags that still reach the content.

A small reasoning model can spend the whole time limit on choosing a tool. When the server
already knows the first call (``ConversationRequest.first_call``), that turn is returned without
asking the model; the model then only writes the answer.

One attempt per call, with no retries: a local model that timed out would only time out again.
"""

import asyncio
import json
import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final
from uuid import uuid4

import httpx2
from pydantic import BaseModel, ValidationError

from g1crm.modules.ai.gateway.errors import GatewayInvalidResponse, GatewayUnavailable
from g1crm.modules.ai.gateway.policy import AIFeature, ClientPolicy, PolicyTable
from g1crm.modules.ai.gateway.requests import (
    AttemptOutcome,
    AttemptRecord,
    ConversationRequest,
    GatewayResult,
    GatewayTurn,
    Message,
    StructuredRequest,
    TokenUsage,
    ToolCall,
    ToolDefinition,
    total_usage,
)
from g1crm.shared.settings import Settings

# Ollama's default context is small and older input is dropped without an error. The size is
# explicit, and a request that may not fit is refused instead of being answered from part of it.
CONTEXT_TOKENS: Final = 16_384
CHARS_PER_TOKEN: Final = 3  # the conservative estimate of LLD 6.8.5
TEMPERATURE: Final = 0.2

logger = logging.getLogger(__name__)

Clock = Callable[[], float]
HttpClientFactory = Callable[[], httpx2.AsyncClient]
# The composition root's factory (tests inject a mock transport). Nothing is contacted by it.
OllamaClientFactory = Callable[[Settings], httpx2.AsyncClient]


def build_ollama_client(settings: Settings) -> httpx2.AsyncClient:
    """``trust_env=False``: a proxy variable must not send CRM data off this computer.
    Redirects are not followed, for the same reason."""
    return httpx2.AsyncClient(
        base_url=settings.ollama_base_url, trust_env=False, follow_redirects=False
    )


# ---------------------------------------------------------------- reasoning

_REASONING_END: Final = re.compile(r"<\s*/\s*think(?:ing)?\s*>", re.IGNORECASE)
_REASONING_TAG: Final = re.compile(r"<\s*/?\s*think(?:ing)?\b", re.IGNORECASE)


def visible_text(content: str) -> str | None:
    """The text after the last reasoning block, or ``None`` when a block is not closed, so
    reasoning and answer cannot be told apart. The opening tag may be missing."""
    ends = list(_REASONING_END.finditer(content))
    visible = content[ends[-1].end() :] if ends else content
    return None if _REASONING_TAG.search(visible) else visible.strip()


# ---------------------------------------------------------------- schemas

# Not sent in a grammar (long repetitions make it fail to compile) or in a tool definition.
# Pydantic enforces every one of them on the reply.
_DROPPED: Final = frozenset({"title", "default", "minLength", "maxLength", "$defs"})


def _inline(node: Any, defs: Mapping[str, Any]) -> Any:
    """The schema without ``$ref``, which Ollama drops from tool parameters."""
    if isinstance(node, list):
        return [_inline(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        return _inline(defs[str(node["$ref"]).rsplit("/", 1)[-1]], defs)
    return {
        # ``properties`` holds names chosen by the model class: none may be dropped.
        key: {name: _inline(prop, defs) for name, prop in value.items()}
        if key == "properties"
        else _inline(value, defs)
        for key, value in node.items()
        if key not in _DROPPED
    }


def output_format(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    inlined: dict[str, Any] = _inline(schema, schema.get("$defs", {}))
    return inlined


def _parameter(prop: dict[str, Any]) -> dict[str, Any]:
    """``X or null`` as a plain optional ``X`` (a decimal, ``number or string``, as a number),
    with the limits Ollama drops put in words."""
    options = [o for o in prop.get("anyOf", ()) if o.get("type") != "null"]
    if options:
        prop = {**{k: v for k, v in prop.items() if k != "anyOf"}, **options[0]}
    hints = [prop["description"]] if "description" in prop else []
    if prop.get("format") == "date":
        hints.append("Date as YYYY-MM-DD.")
    if "minimum" in prop and "maximum" in prop:
        hints.append(f"From {prop['minimum']} to {prop['maximum']}.")
    return {**prop, "description": " ".join(hints)} if hints else prop


def tool_param(tool: ToolDefinition) -> dict[str, Any]:
    schema = output_format(tool.arguments)
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": {
                "type": "object",
                "required": schema.get("required", []),
                "properties": {
                    name: _parameter(prop) for name, prop in schema.get("properties", {}).items()
                },
            },
        },
    }


# ---------------------------------------------------------------- messages


def to_ollama_messages(messages: Sequence[Message]) -> list[dict[str, Any]]:
    """The loop's transcript as Ollama messages. An assistant turn holds the blocks this
    gateway returned; a user turn after it holds the executor's ``tool_result`` blocks."""
    out: list[dict[str, Any]] = []
    names: dict[str, str] = {}
    for message in messages:
        role, content = str(message["role"]), message["content"]
        if isinstance(content, str):
            out.append({"role": role, "content": content})
        elif role == "assistant":
            names.update({block["id"]: block["function"]["name"] for block in content})
            out.append({"role": "assistant", "content": "", "tool_calls": list(content)})
        else:
            for block in content:
                call_id, text = block["tool_use_id"], block["content"]
                out.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "tool_name": names[call_id],
                        "content": f"Error: {text}" if block.get("is_error") else text,
                    }
                )
    return out


# ---------------------------------------------------------------- reply


class _Function(BaseModel):
    name: str
    arguments: dict[str, Any]


class _Call(BaseModel):
    function: _Function


class _ReplyMessage(BaseModel):
    """``thinking`` is deliberately not declared, so it is dropped while parsing."""

    content: str = ""
    tool_calls: list[_Call] | None = None


class _Reply(BaseModel):
    model: str
    message: _ReplyMessage
    done: bool
    done_reason: str | None = None
    prompt_eval_count: int = 0
    eval_count: int = 0
    # Set when the local server only relays to a model hosted elsewhere.
    remote_model: str | None = None
    remote_host: str | None = None


class OllamaGateway:
    def __init__(
        self,
        client_factory: HttpClientFactory,
        policies: PolicyTable,
        *,
        clock: Clock = time.monotonic,
    ) -> None:
        self._client_factory = client_factory
        self._policies = policies
        self._clock = clock

    def policy(self, feature: AIFeature) -> ClientPolicy:
        return self._policies.for_feature(feature)

    # ------------------------------------------------------------ transport

    async def _post(
        self, payload: Mapping[str, Any], seconds: float
    ) -> tuple[AttemptOutcome, str, bytes]:
        """(outcome, error code, body). Neither exceptions nor error bodies are passed on:
        they can name the server and repeat the prompt."""
        try:
            async with asyncio.timeout(seconds), self._client_factory() as client:
                response = await client.post("/api/chat", json=payload, timeout=seconds)
        except (TimeoutError, httpx2.TimeoutException):
            logger.warning("The local Ollama server did not answer in time")
            return "timeout", "timeout", b""
        except httpx2.RequestError:
            logger.warning("The local Ollama server cannot be reached; is it running?")
            return "connection", "connection", b""
        status = response.status_code
        if status == 200:
            return "ok", "", response.content
        if status == 404:
            logger.warning("The configured Ollama model is not installed")
            return "http_4xx", "config_404", b""
        logger.warning("The local Ollama server rejected a request", extra={"status": status})
        if status >= 500:
            return "http_5xx", "http_5xx", b""
        return "http_4xx", f"request_{status}", b""

    async def _chat(
        self, policy: ClientPolicy, deadline: float, payload: Mapping[str, Any]
    ) -> tuple[_Reply, tuple[AttemptRecord, ...]]:
        left = deadline - self._clock()
        if left <= 1.0:
            raise GatewayUnavailable("deadline")
        size = len(json.dumps(payload, ensure_ascii=False))
        if size // CHARS_PER_TOKEN + policy.max_output_tokens > CONTEXT_TOKENS:
            logger.warning("An AI request is too long for the local model")
            raise GatewayUnavailable("context_too_long")
        body = {
            "model": policy.model,
            "stream": False,
            # An error instead of dropped input, where the server supports it.
            "truncate": False,
            "shift": False,
            "options": {
                "num_ctx": CONTEXT_TOKENS,
                "num_predict": policy.max_output_tokens,
                "temperature": TEMPERATURE,
            },
            **payload,
        }

        started = self._clock()
        outcome, code, content = await self._post(body, min(policy.timeout_seconds, left))
        duration = int((self._clock() - started) * 1000)
        if outcome != "ok":
            raise GatewayUnavailable(code, (AttemptRecord(outcome, duration, None, None),))
        try:
            reply = _Reply.model_validate_json(content)
        except ValidationError:
            attempt = AttemptRecord("ok", duration, None, None)
            raise GatewayInvalidResponse("invalid_response", (attempt,)) from None

        usage = TokenUsage(input_tokens=reply.prompt_eval_count, output_tokens=reply.eval_count)
        attempts = (AttemptRecord("ok", duration, usage, None),)
        if reply.remote_host or reply.remote_model:
            logger.warning("The configured Ollama model is not a local model")
            raise GatewayUnavailable("remote_model", attempts)
        if reply.model != policy.model:
            raise GatewayUnavailable("model_mismatch", attempts)
        if reply.done_reason == "length":
            raise GatewayInvalidResponse("max_tokens", attempts)
        if not reply.done or reply.done_reason != "stop":
            raise GatewayInvalidResponse("unexpected_stop", attempts)
        return reply, attempts

    # ------------------------------------------------------------ features

    async def structured[T: BaseModel](
        self, feature: AIFeature, request: StructuredRequest[T]
    ) -> GatewayResult[T]:
        # Ollama uses ``format`` as a grammar only; the model sees the schema, with its length
        # limits, in the system text.
        schema = json.dumps(request.output_schema.model_json_schema(), ensure_ascii=False)
        system = (
            f"{request.prompt.system_text}\n\n"
            f"Answer only with JSON that matches this JSON Schema:\n{schema}"
        )
        payload = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": request.user_content},
            ],
            "format": output_format(request.output_schema),
            "think": False,
        }
        reply, attempts = await self._chat(self.policy(feature), request.deadline, payload)
        if reply.message.tool_calls:
            raise GatewayInvalidResponse("unexpected_stop", attempts)
        text = visible_text(reply.message.content)
        if text is None:
            raise GatewayInvalidResponse("reasoning", attempts)
        try:
            parsed = request.output_schema.model_validate_json(text)
        except ValidationError:
            raise GatewayInvalidResponse("schema_validation", attempts) from None
        return GatewayResult(parsed, reply.model, attempts, total_usage(attempts))

    @staticmethod
    def _tool_turn(
        calls: Sequence[ToolCall], model: str, attempts: tuple[AttemptRecord, ...]
    ) -> GatewayTurn:
        blocks = [
            {"id": call.id, "function": {"name": call.name, "arguments": call.input}}
            for call in calls
        ]
        return GatewayTurn("tool_use", blocks, "", calls, model, attempts, total_usage(attempts))

    async def converse(self, feature: AIFeature, request: ConversationRequest) -> GatewayTurn:
        if request.first_call is not None:
            return self._tool_turn([request.first_call], self.policy(feature).model, ())
        payload = {
            "messages": [
                {"role": "system", "content": request.prompt.system_text},
                *to_ollama_messages(request.messages),
            ],
            "tools": [tool_param(t) for t in sorted(request.tools, key=lambda t: t.name)],
            "think": True,
        }
        reply, attempts = await self._chat(self.policy(feature), request.deadline, payload)
        if reply.message.tool_calls:
            # Own IDs: unique in the transcript whatever the server sends. The text of a turn
            # that asks for tools is not used and not kept.
            calls = [
                ToolCall(f"call_{uuid4().hex}", call.function.name, call.function.arguments)
                for call in reply.message.tool_calls
            ]
            return self._tool_turn(calls, reply.model, attempts)
        text = visible_text(reply.message.content)
        if text is None:
            raise GatewayInvalidResponse("reasoning", attempts)
        if not text:
            raise GatewayInvalidResponse("empty_answer", attempts)
        return GatewayTurn(
            "end_turn", [text], text, [], reply.model, attempts, total_usage(attempts)
        )
