"""``AssistantLoop`` (LLD 6.14.3): the bounded server-side tool loop.

- The transcript keeps each assistant turn's content blocks unchanged (thinking included)
  and adds one user message with all tool results of that turn, in call order.
- Ends at ``end_turn`` (answer), at the 10th tool call (the next requested call is not run),
  or when less than 5 seconds remain for another turn: both are ``question_too_broad``.
- ``first_call`` is offered to the gateway for the first turn only, and only when the user's
  role has that tool. The executor checks and runs it like a call chosen by the model.
- Text in a turn that also requests tools is ignored; only the final text is the answer.
- Progress events carry tool names only, never arguments or results.
- Every Claude call is preceded by a usage reservation and followed by its settlement.

The loop runs tools only through the executor and writes nothing (C7).
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final, Literal, Protocol

from g1crm.modules.ai.gateway.errors import GatewayFailure
from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.gateway.requests import (
    ConversationRequest,
    GatewayTurn,
    TokenUsage,
    ToolCall,
)
from g1crm.modules.ai.prompts.registry import PromptSpec
from g1crm.modules.ai.tools.executor import ToolCallRecord, ToolExecutor, ToolOutcome
from g1crm.modules.ai.tools.handles import HandleTable
from g1crm.modules.ai.tools.registry import ToolRegistry
from g1crm.shared.context import RequestContext
from g1crm.shared.errors import G1Error

MAX_TOOL_CALLS: Final = 10  # FRD AI-31
MIN_SECONDS_FOR_TURN: Final = 5.0


class QuestionTooBroad(G1Error):
    code = "question_too_broad"
    http_status = 422

    def __init__(self, error_code: str) -> None:
        super().__init__("The question needs too many steps. Please narrow it down.")
        self.error_code = error_code  # tool_limit | deadline


class Converser(Protocol):
    """What the loop needs from an ``AIGateway`` (kept structural: no SDK import here)."""

    async def converse(self, feature: AIFeature, request: ConversationRequest) -> GatewayTurn: ...


@dataclass(frozen=True, slots=True)
class Progress:
    stage: Literal["thinking", "tool"]
    tool: str | None
    tool_calls_used: int


@dataclass(frozen=True, slots=True)
class FinalText:
    text: str
    model: str


@dataclass(slots=True)
class LoopStats:
    turns: int = 0
    usage: TokenUsage = field(default_factory=TokenUsage)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    # What the model was given, to check its answer. In memory only: never logged or stored.
    outcomes: list[ToolOutcome] = field(default_factory=list)


Reserve = Callable[[], Awaitable[object]]
Settle = Callable[[object, int], Awaitable[None]]


class AssistantLoop:
    def __init__(
        self,
        gateway: Converser,
        executor: ToolExecutor,
        registry: ToolRegistry,
        clock: Callable[[], float],
        now: Callable[[], datetime],
    ) -> None:
        self._gateway = gateway
        self._executor = executor
        self._registry = registry
        self._clock = clock
        self._now = now

    async def run(
        self,
        ctx: RequestContext,
        spec: PromptSpec,
        initial_messages: list[dict[str, Any]],
        handles: HandleTable,
        deadline: float,
        stats: LoopStats,
        reserve: Reserve,
        settle: Settle,
        first_call: ToolCall | None = None,
    ) -> AsyncIterator[Progress | FinalText]:
        tools = self._registry.definitions_for(ctx)
        messages: list[dict[str, Any]] = list(initial_messages)
        if first_call is not None and first_call.name not in {t.name for t in tools}:
            first_call = None
        used = 0
        while True:
            if deadline - self._clock() < MIN_SECONDS_FOR_TURN:
                raise QuestionTooBroad("deadline")
            yield Progress("thinking", None, used)
            reservation = await reserve()
            try:
                turn: GatewayTurn = await self._gateway.converse(
                    AIFeature.ASSISTANT,
                    ConversationRequest(spec, tools, list(messages), deadline, first_call),
                )
            except GatewayFailure as failure:
                stats.usage = stats.usage + failure.usage
                await settle(reservation, failure.usage.counted)
                raise
            except BaseException:
                await settle(reservation, 0)
                raise
            first_call = None
            stats.turns += 1
            stats.usage = stats.usage + turn.usage
            await settle(reservation, turn.usage.counted)
            if turn.stop_reason == "end_turn":
                yield FinalText(turn.text, turn.model)
                return
            messages.append({"role": "assistant", "content": list(turn.content)})
            results: list[dict[str, Any]] = []
            for call in turn.tool_calls:
                if used >= MAX_TOOL_CALLS:
                    raise QuestionTooBroad("tool_limit")
                used += 1
                yield Progress("tool", call.name, used)
                outcome = await self._executor.execute(ctx, call, handles, self._now())
                stats.tool_calls.append(outcome.record)
                stats.outcomes.append(outcome)
                results.append(outcome.as_block())
            messages.append({"role": "user", "content": results})
