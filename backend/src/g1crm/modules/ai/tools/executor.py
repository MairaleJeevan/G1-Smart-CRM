"""``ToolExecutor`` (LLD 6.8.4, 6.8.5): the execution pipeline of one tool call.

Steps, in order: registered name, caller's role, strict argument validation, handle
resolution (inside the tool), the declared service calls with the caller's context, result
shaping (row cap, size cap, handles, data-block encoding), and a log record without content.
A failure is returned to the model as an error result; it never raises.
"""

import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Literal

from pydantic import BaseModel, ValidationError

from g1crm.modules.ai.context_builders.untrusted import DataBlockKind, encode_data_block
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.gateway.requests import ToolCall
from g1crm.modules.ai.tools.handles import HandleTable
from g1crm.modules.ai.tools.registry import (
    ServiceView,
    ToolInvocation,
    ToolRegistry,
    ToolResult,
    ToolSpec,
)
from g1crm.modules.ai.validation.deals import DealScope
from g1crm.shared.context import RequestContext
from g1crm.shared.errors import G1Error, NotFound, ValidationFailed

logger = logging.getLogger(__name__)

CHARS_PER_TOKEN: Final = 3  # conservative estimate, no tokenizer (6.8.5, AIP13)


@dataclass(frozen=True, slots=True)
class ToolCallRecord:
    """``ai_log_tool_calls`` shape: no parameters' text values, no results (AI-41)."""

    tool_name: str
    decision: Literal["allowed", "rejected"]
    rejection_reason: str | None
    row_count: int
    duration_ms: int


@dataclass(frozen=True, slots=True)
class ToolOutcome:
    tool_use_id: str
    content: str
    is_error: bool
    record: ToolCallRecord
    deal_scope: DealScope | None = None  # for the check of the final answer

    def as_block(self) -> dict[str, Any]:
        block: dict[str, Any] = {
            "type": "tool_result",
            "tool_use_id": self.tool_use_id,
            "content": self.content,
        }
        if self.is_error:
            block["is_error"] = True
        return block


def _rows(result: ToolResult) -> list[Any] | None:
    rows = getattr(result, "rows", None)
    return rows if isinstance(rows, list) else None


def shape(result: ToolResult, spec: ToolSpec[Any]) -> tuple[str, int]:
    """Cap rows at ``max_rows``, then drop trailing rows until the encoded block fits in
    ``max_result_tokens`` (D6-20). Returns the encoded block and the row count."""
    rows = _rows(result)
    if rows is not None and len(rows) > spec.max_rows:
        result = result.model_copy(
            update={
                "rows": rows[: spec.max_rows],
                "truncated": True,
                "rows_omitted": len(rows) - spec.max_rows,
            }
        )
    limit = spec.max_result_tokens * CHARS_PER_TOKEN
    encoded = encode_data_block(result, kind=DataBlockKind.TOOL_RESULT)
    while len(encoded) > limit:
        rows = _rows(result)
        if not rows:
            break
        result = result.model_copy(
            update={"rows": rows[:-1], "truncated": True, "rows_omitted": result.rows_omitted + 1}
        )
        encoded = encode_data_block(result, kind=DataBlockKind.TOOL_RESULT)
    rows = _rows(result)
    return encoded, (len(rows) if rows is not None else 1)


class ToolExecutor:
    def __init__(self, registry: ToolRegistry, services: CrmServices) -> None:
        self._registry = registry
        self._services = services

    async def execute(
        self, ctx: RequestContext, call: ToolCall, handles: HandleTable, now: datetime
    ) -> ToolOutcome:
        started = time.monotonic()

        def done(
            content: str,
            *,
            error: str | None = None,
            rows: int = 0,
            deals: DealScope | None = None,
        ) -> ToolOutcome:
            record = ToolCallRecord(
                tool_name=call.name[:64],
                decision="rejected" if error in _REJECTIONS else "allowed",
                rejection_reason=error if error in _REJECTIONS else None,
                row_count=rows,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            return ToolOutcome(call.id, content, error is not None, record, deals)

        spec = self._registry.get(call.name)
        if spec is None:  # step 1
            return done("Unknown tool", error="unknown_tool")
        if ctx.role not in spec.allowed_roles:  # step 2
            return done("This tool is not available to you", error="role_not_allowed")
        try:  # step 3: JSON-mode validation of the raw input (ISO dates, enums)
            args: BaseModel = spec.arguments.model_validate_json(json.dumps(call.input))
        except (ValidationError, TypeError, ValueError) as exc:
            fields = sorted(
                {".".join(str(p) for p in e["loc"]) or "input" for e in exc.errors()}
                if isinstance(exc, ValidationError)
                else {"input"}
            )
            return done(f"Invalid arguments: {', '.join(fields)}", error="invalid_parameters")
        invocation = ToolInvocation(
            ctx=ctx,
            services=ServiceView(self._services, spec.calls),
            args=args,
            handles=handles,
            now=now,
        )
        try:  # steps 4 and 5: handles resolve inside the tool; services apply visibility
            result = await spec.run(invocation)
        except ValidationFailed as exc:
            reason = (
                "invalid_parameters"
                if exc.details and exc.details[0].code == ("invalid_reference")
                else None
            )
            return done(exc.message, error=reason or "service_error")
        except NotFound:
            return done("No such record", error="not_found")
        except G1Error as exc:
            return done(exc.code, error="service_error")
        except Exception as exc:  # never leaks to the model or the user
            logger.warning(
                "AI tool failed", extra={"tool": spec.name, "error_class": type(exc).__name__}
            )
            return done("The tool failed", error="tool_failed")
        encoded, rows = shape(result, spec)  # step 6
        deals = getattr(result, "deal_scope", None)
        return done(  # step 7: allowed, not an error
            encoded, rows=rows, deals=deals if isinstance(deals, DealScope) else None
        )


_REJECTIONS: Final = frozenset({"unknown_tool", "role_not_allowed", "invalid_parameters"})
