"""``ClaudeGateway``: the only code that talks to Claude (LLD 6.3).

No database, repository, module service or usage access (contracts C6, C11). It keeps no
per-call state. Every attempt uses an explicit timeout and ``max_retries=0``; transport
retries are done here, per policy, so each attempt is observable (D6-28, AIP9).

Request assembly follows 6.3.3: tools (sorted; ``strict`` within the API's schema limits)
and the system text form the cached prefix (breakpoint 1 on the system text);
``output_config.effort`` is always sent; thinking is not sent (adaptive on
``claude-opus-5-5``, display omitted); ``tool_choice`` is not sent (``auto``: forced tool
choice is rejected by the model).

Structured outputs use ``messages.create`` with ``output_config.format`` and validate the
text with the strict Pydantic model **after** the stop-reason check (6.11.1 order). The
SDK's ``messages.parse`` validates inside the call, before the stop reason can be checked,
so a truncated or refused response would surface as a parse error (LLD 6.3.1 names
``messages.parse``; the behaviour of 6.3.4 is kept).
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, Final, cast

import anthropic
from pydantic import BaseModel, ValidationError

from g1crm.modules.ai.gateway.errors import (
    GatewayInvalidResponse,
    GatewayRateLimited,
    GatewayRefused,
    GatewayUnavailable,
)
from g1crm.modules.ai.gateway.policy import AIFeature, ClientPolicy, PolicyTable
from g1crm.modules.ai.gateway.requests import (
    AttemptOutcome,
    AttemptRecord,
    ConversationRequest,
    GatewayResult,
    GatewayTurn,
    StructuredRequest,
    TokenUsage,
    ToolCall,
    ToolDefinition,
    total_usage,
)
from g1crm.shared.settings import Settings

MAX_RETRY_AFTER_SECONDS: Final = 60  # D6-27
# Per-request limits on strict schemas (structured outputs, "schema complexity limits"),
# counted across every strict tool of one request. A request over any of them is rejected
# with HTTP 400 ("Schema is too complex for compilation"), so the gateway never sends one.
MAX_STRICT_TOOLS: Final = 20
MAX_STRICT_OPTIONAL_PARAMS: Final = 24
MAX_STRICT_UNION_PARAMS: Final = 16
_ERROR_MESSAGE_CHARS: Final = 300

logger = logging.getLogger(__name__)
_EPHEMERAL: Final = {"type": "ephemeral"}

Sleep = Callable[[float], Awaitable[None]]
# The composition root's client factory (tests inject a fake client without network access).
ClientFactory = Callable[[Settings], anthropic.AsyncAnthropic | None]
Clock = Callable[[], float]


def build_client(settings: Settings) -> anthropic.AsyncAnthropic | None:
    """The process's one client (6.3.2), or ``None`` when AI is off or has no key.

    The key is passed explicitly, so the SDK never falls back to ambient credentials
    (``ANTHROPIC_API_KEY``, CLI profiles). ``base_url`` is not configurable.
    """
    if not settings.ai_enabled or settings.anthropic_api_key is None:
        return None
    return anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key.get_secret_value(),
        timeout=30.0,
        max_retries=0,
    )


# ---------------------------------------------------------------- schema helpers


def _require_all(node: object) -> None:
    """6.6.1: every object lists all its properties as required (nullable where optional)."""
    if isinstance(node, dict):
        properties = node.get("properties")
        if isinstance(properties, dict):
            node["required"] = list(properties)
            node["additionalProperties"] = False
        for value in node.values():
            _require_all(value)
    elif isinstance(node, list):
        for item in node:
            _require_all(item)


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    schema = anthropic.transform_schema(model.model_json_schema())
    _require_all(schema)
    return schema


def _is_union(node: dict[str, Any]) -> bool:
    return "anyOf" in node or isinstance(node.get("type"), list)


def schema_complexity(schema: object) -> tuple[int, int]:
    """(optional parameters, union-typed parameters) of one schema, as the API counts them:
    every property of every object, ``$defs`` included."""
    optional = unions = 0
    if isinstance(schema, dict):
        properties = schema.get("properties")
        if isinstance(properties, dict):
            required = set(schema.get("required", ()))
            for name, prop in properties.items():
                optional += name not in required
                unions += isinstance(prop, dict) and _is_union(prop)
        for value in schema.values():
            o, u = schema_complexity(value)
            optional, unions = optional + o, unions + u
    elif isinstance(schema, list):
        for item in schema:
            o, u = schema_complexity(item)
            optional, unions = optional + o, unions + u
    return optional, unions


def tool_params(tools: Sequence[ToolDefinition]) -> list[dict[str, Any]]:
    """Tool definitions sorted by name (a stable cache prefix). ``strict`` is set on each tool,
    in that order, while the request stays within the strict-schema limits; a tool past them
    is sent without ``strict``. Either way the executor validates every call against the
    tool's strict Pydantic model before anything runs (6.8.4 step 3), so no argument is
    trusted because of ``strict``."""
    params: list[dict[str, Any]] = []
    strict_tools = optional_used = unions_used = 0
    for tool in sorted(tools, key=lambda t: t.name):
        schema = strict_schema(tool.arguments)
        optional, unions = schema_complexity(schema)
        strict = (
            strict_tools < MAX_STRICT_TOOLS
            and optional_used + optional <= MAX_STRICT_OPTIONAL_PARAMS
            and unions_used + unions <= MAX_STRICT_UNION_PARAMS
        )
        if strict:
            strict_tools += 1
            optional_used += optional
            unions_used += unions
        params.append(
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": schema,
                "strict": strict,
            }
        )
    return params


def tool_param(tool: ToolDefinition) -> dict[str, Any]:
    return tool_params([tool])[0]


# ---------------------------------------------------------------- response helpers


def _usage(response: Any) -> TokenUsage | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    return TokenUsage(
        input_tokens=usage.input_tokens or 0,
        cache_creation_input_tokens=usage.cache_creation_input_tokens or 0,
        cache_read_input_tokens=usage.cache_read_input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
    )


def _text(content: Sequence[Any]) -> str:
    return "".join(block.text for block in content if getattr(block, "type", None) == "text")


def _classify(error: Exception) -> tuple[AttemptOutcome, str]:
    """(attempt outcome, error_code) of 6.3.5."""
    if isinstance(error, anthropic.APITimeoutError | TimeoutError):
        return "timeout", "timeout"
    if isinstance(error, anthropic.APIConnectionError):
        return "connection", "connection"
    if isinstance(error, anthropic.RateLimitError):
        return "http_429", "http_429"
    if isinstance(error, anthropic.OverloadedError):
        return "http_529", "http_529"
    if isinstance(error, anthropic.InternalServerError):
        return "http_5xx", "http_5xx"
    if isinstance(error, anthropic.APIStatusError):
        status = error.status_code
        prefix = "config" if status in (401, 403, 404) else "request"
        return "http_4xx", f"{prefix}_{status}"
    return "http_4xx", "request_unknown"


def _log_api_error(error: Exception, code: str) -> None:
    """The API's own error type and message (never the request), so a rejected request can
    be diagnosed from the log. The browser only ever gets the generic error."""
    if not isinstance(error, anthropic.APIStatusError):
        return
    body = error.body if isinstance(error.body, dict) else {}
    found = body.get("error")
    detail: dict[str, Any] = found if isinstance(found, dict) else {}
    logger.warning(
        "Anthropic request rejected",
        extra={
            "ai_error_code": code,
            "http_status": error.status_code,
            "anthropic_error_type": str(detail.get("type", ""))[:64],
            "anthropic_error_message": str(detail.get("message", error.message))[
                :_ERROR_MESSAGE_CHARS
            ],
            "anthropic_request_id": _request_id(error),
        },
    )


def _retry_after(error: Exception) -> float | None:
    if not isinstance(error, anthropic.APIStatusError):
        return None
    value = error.response.headers.get("retry-after")
    try:
        return min(float(value), MAX_RETRY_AFTER_SECONDS) if value is not None else None
    except ValueError:
        return None


def _request_id(source: object) -> str | None:
    value = getattr(source, "_request_id", None) or getattr(source, "request_id", None)
    return value if isinstance(value, str) else None


class ClaudeGateway:
    def __init__(
        self,
        client: anthropic.AsyncAnthropic,
        policies: PolicyTable,
        *,
        sleep: Sleep = asyncio.sleep,
        clock: Clock = time.monotonic,
    ) -> None:
        self._client = client
        self._policies = policies
        self._sleep = sleep
        self._clock = clock

    def policy(self, feature: AIFeature) -> ClientPolicy:
        return self._policies.for_feature(feature)

    # ------------------------------------------------------------ transport

    async def _call(
        self, policy: ClientPolicy, deadline: float, kwargs: Mapping[str, Any]
    ) -> tuple[Any, tuple[AttemptRecord, ...]]:
        attempts: list[AttemptRecord] = []
        transport_left = policy.max_retries
        overload_left = policy.app_overload_retries
        while True:
            left = deadline - self._clock()
            if left <= 1.0:
                raise GatewayUnavailable("deadline", tuple(attempts)) from None
            timeout = min(policy.timeout_seconds, left)
            started = self._clock()
            try:
                async with asyncio.timeout(timeout + 1.0):
                    response = await self._client.with_options(
                        timeout=timeout, max_retries=0
                    ).messages.create(**kwargs)
            except (anthropic.APIError, TimeoutError) as error:
                outcome, code = _classify(error)
                _log_api_error(error, code)
                attempts.append(
                    AttemptRecord(
                        outcome,
                        int((self._clock() - started) * 1000),
                        None,
                        _request_id(error),
                    )
                )
                wait = _retry_after(error)
                left = deadline - self._clock()
                retryable = outcome in ("timeout", "connection", "http_429", "http_529", "http_5xx")
                if retryable and left >= policy.min_time_for_retry_seconds:
                    if transport_left > 0:
                        transport_left -= 1
                    elif outcome in ("http_429", "http_529") and overload_left > 0:
                        overload_left -= 1
                    else:
                        retryable = False
                    if retryable:
                        backoff = wait if wait is not None else 0.5 * 2 ** (len(attempts) - 1)
                        await self._sleep(min(backoff, max(0.0, left - 1.0)))
                        continue
                if outcome == "http_429":
                    raise GatewayRateLimited(tuple(attempts), int(wait or 30)) from None
                raise GatewayUnavailable(code, tuple(attempts)) from None
            attempts.append(
                AttemptRecord(
                    "ok",
                    int((self._clock() - started) * 1000),
                    _usage(response),
                    _request_id(response),
                )
            )
            return response, tuple(attempts)

    @staticmethod
    def _check_stop(response: Any, attempts: tuple[AttemptRecord, ...], allowed: set[str]) -> str:
        reason = getattr(response, "stop_reason", None)
        if reason == "refusal":
            details = getattr(response, "stop_details", None)
            raise GatewayRefused(attempts, getattr(details, "category", None))
        if reason == "max_tokens":
            raise GatewayInvalidResponse("max_tokens", attempts)
        if reason not in allowed:
            raise GatewayInvalidResponse("unexpected_stop", attempts)
        return cast(str, reason)

    @staticmethod
    def _check_model(
        response: Any, policy: ClientPolicy, attempts: tuple[AttemptRecord, ...]
    ) -> None:
        """6.4.3: only the configured, evaluated model may answer (``model_mismatch``)."""
        if str(getattr(response, "model", "")) != policy.model:
            raise GatewayUnavailable("model_mismatch", attempts)

    def _base(self, policy: ClientPolicy, system_text: str) -> dict[str, Any]:
        return {
            "model": policy.model,
            "max_tokens": policy.max_output_tokens,
            "system": [{"type": "text", "text": system_text, "cache_control": _EPHEMERAL}],
        }

    # ------------------------------------------------------------ features

    async def structured[T: BaseModel](
        self, feature: AIFeature, request: StructuredRequest[T]
    ) -> GatewayResult[T]:
        policy = self.policy(feature)
        kwargs = {
            **self._base(policy, request.prompt.system_text),
            "messages": [{"role": "user", "content": request.user_content}],
            "output_config": {
                "effort": policy.effort,
                "format": {"type": "json_schema", "schema": strict_schema(request.output_schema)},
            },
        }
        response, attempts = await self._call(policy, request.deadline, kwargs)
        self._check_stop(response, attempts, {"end_turn"})
        self._check_model(response, policy, attempts)
        try:
            parsed = request.output_schema.model_validate_json(_text(response.content))
        except ValidationError:
            raise GatewayInvalidResponse("schema_validation", attempts) from None
        return GatewayResult(parsed, str(response.model), attempts, total_usage(attempts))

    async def converse(self, feature: AIFeature, request: ConversationRequest) -> GatewayTurn:
        policy = self.policy(feature)
        messages = [dict(message) for message in request.messages]
        if messages:  # breakpoint 2: the last message, so each turn reuses the prefix
            last = messages[-1]
            content = last.get("content")
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            if isinstance(content, list) and content and isinstance(content[-1], dict):
                content = [*content[:-1], {**content[-1], "cache_control": _EPHEMERAL}]
                messages[-1] = {**last, "content": content}
        kwargs = {
            **self._base(policy, request.prompt.system_text),
            "tools": tool_params(request.tools),
            "messages": messages,
            "output_config": {"effort": policy.effort},
        }
        response, attempts = await self._call(policy, request.deadline, kwargs)
        reason = self._check_stop(response, attempts, {"end_turn", "tool_use"})
        self._check_model(response, policy, attempts)
        content = list(response.content)
        calls = [
            ToolCall(str(block.id), str(block.name), block.input)
            for block in content
            if getattr(block, "type", None) == "tool_use"
        ]
        if reason == "tool_use" and not calls:
            raise GatewayInvalidResponse("unexpected_stop", attempts)
        return GatewayTurn(
            stop_reason="tool_use" if reason == "tool_use" else "end_turn",
            content=content,
            text=_text(content) if reason == "end_turn" else "",
            tool_calls=calls,
            model=str(response.model),
            attempts=attempts,
            usage=total_usage(attempts),
        )
