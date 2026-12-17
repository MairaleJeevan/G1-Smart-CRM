"""Gateway request and result types (LLD 6.3.1). No ``anthropic`` type leaves the gateway:
transcript messages are plain mappings and content blocks are opaque objects that the loop
appends unchanged (thinking blocks included, 6.14.3)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel

from g1crm.modules.ai.prompts.registry import PromptSpec

type AttemptOutcome = Literal[
    "ok", "timeout", "connection", "http_429", "http_529", "http_5xx", "http_4xx"
]
type Message = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class TokenUsage:
    input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    output_tokens: int = 0  # includes thinking tokens

    @property
    def counted(self) -> int:
        """All four counts (AI-50; D6-24)."""
        return (
            self.input_tokens
            + self.cache_creation_input_tokens
            + self.cache_read_input_tokens
            + self.output_tokens
        )

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            self.input_tokens + other.input_tokens,
            self.cache_creation_input_tokens + other.cache_creation_input_tokens,
            self.cache_read_input_tokens + other.cache_read_input_tokens,
            self.output_tokens + other.output_tokens,
        )


@dataclass(frozen=True, slots=True)
class AttemptRecord:
    """One HTTP attempt. No prompt or output text."""

    outcome: AttemptOutcome
    duration_ms: int
    usage: TokenUsage | None
    anthropic_request_id: str | None


def total_usage(attempts: Sequence[AttemptRecord]) -> TokenUsage:
    usage = TokenUsage()
    for attempt in attempts:
        if attempt.usage is not None:
            usage = usage + attempt.usage
    return usage


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """A strict, read-only tool as the model sees it (6.8.6). The gateway turns the argument
    model into the API's JSON Schema."""

    name: str
    description: str
    arguments: type[BaseModel]


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    input: object  # raw model output: validated by the executor, never trusted here


@dataclass(frozen=True, slots=True)
class StructuredRequest[T: BaseModel]:
    prompt: PromptSpec
    user_content: str  # the encoded data block (6.10.2)
    output_schema: type[T]
    deadline: float  # monotonic time


@dataclass(frozen=True, slots=True)
class GatewayResult[T: BaseModel]:
    parsed: T
    model: str
    attempts: tuple[AttemptRecord, ...]
    usage: TokenUsage


@dataclass(frozen=True, slots=True)
class ConversationRequest:
    prompt: PromptSpec
    tools: Sequence[ToolDefinition]  # role-filtered, sorted by name
    messages: Sequence[Message]
    deadline: float
    # The tool call the server would make first for this question. An adapter may return it as
    # its first turn instead of asking the model; the loop runs it like any other call.
    first_call: ToolCall | None = None


@dataclass(frozen=True, slots=True)
class GatewayTurn:
    stop_reason: Literal["end_turn", "tool_use"]
    content: Sequence[object]  # appended unchanged to the transcript
    text: str
    tool_calls: Sequence[ToolCall]
    model: str
    attempts: tuple[AttemptRecord, ...]
    usage: TokenUsage
