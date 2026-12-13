"""A fake Anthropic client for tests: real SDK ``Message`` objects and real SDK errors, no
network access and no API key. Every request is recorded for inspection."""

import json
from collections.abc import Callable
from typing import Any

import anthropic
import httpx2
from anthropic.types import Message

MODEL = "claude-opus-5-5"
_REQUEST = httpx2.Request("POST", "https://api.anthropic.invalid/v1/messages")


def message(
    content: list[dict[str, Any]],
    stop_reason: str = "end_turn",
    *,
    model: str = MODEL,
    stop_details: dict[str, Any] | None = None,
    usage: tuple[int, int] = (100, 50),
) -> Message:
    data: dict[str, Any] = {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": usage[0], "output_tokens": usage[1]},
    }
    if stop_details is not None:
        data["stop_details"] = stop_details
    return Message.model_validate(data)


def text(value: str, **kwargs: Any) -> Message:
    return message([{"type": "text", "text": value}], **kwargs)


def json_text(value: dict[str, Any], **kwargs: Any) -> Message:
    return text(json.dumps(value), **kwargs)


def tool_use(name: str, args: dict[str, Any], call_id: str = "toolu_1") -> Message:
    return message(
        [
            {"type": "thinking", "thinking": "", "signature": "sig"},
            {"type": "tool_use", "id": call_id, "name": name, "input": args},
        ],
        "tool_use",
    )


def status_error(
    cls: type[anthropic.APIStatusError],
    status: int,
    headers: dict[str, str] | None = None,
    *,
    message: str = "test error",
    body: object = None,
) -> anthropic.APIStatusError:
    response = httpx2.Response(status, request=_REQUEST, headers=headers or {})
    return cls(message, response=response, body=body)


# The API's per-request limits on strict schemas (structured outputs, "schema complexity
# limits"). Counted here independently of the gateway, the way the API counts them.
STRICT_TOOLS_LIMIT = 20
STRICT_OPTIONAL_LIMIT = 24
STRICT_UNION_LIMIT = 16
TOO_COMPLEX = "Schema is too complex for compilation."


def _count(node: object) -> tuple[int, int]:
    optional = unions = 0
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            required = node.get("required", [])
            for name, prop in props.items():
                if name not in required:
                    optional += 1
                if isinstance(prop, dict) and (
                    "anyOf" in prop or isinstance(prop.get("type"), list)
                ):
                    unions += 1
        for value in node.values():
            o, u = _count(value)
            optional, unions = optional + o, unions + u
    elif isinstance(node, list):
        for item in node:
            o, u = _count(item)
            optional, unions = optional + o, unions + u
    return optional, unions


def strict_limit_error(request: dict[str, Any]) -> anthropic.BadRequestError | None:
    """The 400 the API returns for a request whose strict schemas exceed its limits."""
    schemas = [t["input_schema"] for t in request.get("tools", ()) if t.get("strict")]
    output = request.get("output_config", {}).get("format", {}).get("schema")
    if output is not None:
        schemas.append(output)
    optional = sum(_count(s)[0] for s in schemas)
    unions = sum(_count(s)[1] for s in schemas)
    strict_tools = sum(1 for t in request.get("tools", ()) if t.get("strict"))
    if (
        strict_tools > STRICT_TOOLS_LIMIT
        or optional > STRICT_OPTIONAL_LIMIT
        or unions > STRICT_UNION_LIMIT
    ):
        body = {"type": "error", "error": {"type": "invalid_request_error", "message": TOO_COMPLEX}}
        error = status_error(anthropic.BadRequestError, 400, message=TOO_COMPLEX, body=body)
        assert isinstance(error, anthropic.BadRequestError)
        return error
    return None


def timeout_error() -> anthropic.APITimeoutError:
    return anthropic.APITimeoutError(request=_REQUEST)


Reply = Message | BaseException | Callable[[dict[str, Any]], Message]


class _Messages:
    def __init__(self, owner: "FakeAnthropic") -> None:
        self._owner = owner

    async def create(self, **kwargs: Any) -> Message:
        self._owner.requests.append(kwargs)
        rejected = strict_limit_error(kwargs) if self._owner.enforce_limits else None
        if rejected is not None:  # like the API: rejected before any reply is used
            raise rejected
        if not self._owner.replies:
            raise AssertionError("The fake client has no reply left.")
        reply = self._owner.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        if callable(reply):
            return reply(kwargs)
        return reply


class FakeAnthropic:
    """Stands in for ``anthropic.AsyncAnthropic``: ``with_options(...).messages.create``."""

    def __init__(self, *replies: Reply, enforce_limits: bool = True) -> None:
        self.enforce_limits = enforce_limits
        self.replies: list[Reply] = list(replies)
        self.requests: list[dict[str, Any]] = []
        self.options: list[dict[str, Any]] = []
        self.messages = _Messages(self)

    def with_options(self, **options: Any) -> "FakeAnthropic":
        self.options.append(options)
        return self


def scoring_output(**overrides: Any) -> dict[str, Any]:
    def c(rating: str, reason: str) -> dict[str, str]:
        return {"rating": rating, "reason": reason}

    value: dict[str, Any] = {
        "score": 72,
        "criteria": {
            "budget": c("strong", "A budget in line with a typical deal is stated."),
            "authority": c("partial", "The title is senior but the decision role is unclear."),
            "need": c("strong", "The requirements describe a specific need."),
            "timeline": c("partial", "The purchase is planned within a few months."),
            "fit": c("unknown", "No ideal customer profile is defined."),
            "engagement": c("strong", "There were several recent calls."),
        },
        "explanation": "A well qualified lead with a clear need and budget.",
        "positive_factors": ["Clear requirements."],
        "negative_factors": ["Decision role unclear."],
        "missing_information": ["An ideal customer profile."],
        "recommended_action": {"type": "call", "description": "Call to confirm the timeline."},
    }
    value.update(overrides)
    return value
