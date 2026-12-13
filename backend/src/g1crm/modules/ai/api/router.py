"""AI routes (LLD 3.8.17 to 3.8.19), plus ``GET /ai/status`` for the Copilot UI.

- ``POST /ai/leads/{lead_id}/score``: Lead Intelligence. **Synchronous** here (200 with the
  validated result) because this build has no worker; LLD AISC-API-01 enqueues a job (202).
- ``POST /ai/leads/{lead_id}/follow-up``: Follow-up Assistant (AIFU-API-01).
- ``POST /ai/chat``: Sales Intelligence and Reporting (AIAS-API-01), a ``text/event-stream``
  of ``conversation``, ``progress``, ``answer``, ``error`` and ``done`` events. Errors before
  the stream opens are ordinary ERR-01 responses.
- ``GET /ai/conversations`` and ``GET /ai/conversations/{id}`` (AIAS-API-02, 03).

No route takes an organization, user, tool name or record ID for the model: identity comes
from the request context only (AI-32, AI-33).
"""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any, Final
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from g1crm.modules.ai.service import (
    AIScoreResultView,
    AIService,
    AIStatusView,
    ChatRequest,
    ConversationSummary,
    ConversationView,
    FollowUpDraft,
    FollowUpRequest,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope

KEEP_ALIVE_SECONDS: Final = 15.0  # 6.14.3: an SSE comment so proxies keep the stream open


def _sse(event: dict[str, Any]) -> str:
    return f"event: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False)}\n\n"


async def _with_keep_alive(events: AsyncIterator[dict[str, Any]]) -> AsyncIterator[str]:
    iterator = aiter(events)
    pending: asyncio.Task[dict[str, Any]] | None = None
    try:
        while True:
            if pending is None:
                pending = asyncio.ensure_future(anext(iterator))
            done, _ = await asyncio.wait({pending}, timeout=KEEP_ALIVE_SECONDS)
            if not done:
                yield ": keep-alive\n\n"
                continue
            try:
                event = pending.result()
            except StopAsyncIteration:
                return
            pending = None
            yield _sse(event)
    finally:
        if pending is not None and not pending.done():
            pending.cancel()  # client gone: stop the loop (3.8.19)
        aclose = getattr(iterator, "aclose", None)
        if aclose is not None:
            await aclose()


def build_router(context: Callable[..., Any], ai: Callable[..., Any]) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Service = Annotated[AIService, Depends(ai)]  # noqa: N806
    router = APIRouter()

    @router.get("/ai/status", response_model=DataEnvelope[AIStatusView])
    async def status(ctx: Ctx, service: Service) -> DataEnvelope[AIStatusView]:
        return DataEnvelope[AIStatusView](data=await service.status(ctx))

    @router.post("/ai/leads/{lead_id}/score", response_model=DataEnvelope[AIScoreResultView])
    async def score(lead_id: UUID, ctx: Ctx, service: Service) -> DataEnvelope[AIScoreResultView]:
        return DataEnvelope[AIScoreResultView](data=await service.score_lead(ctx, lead_id))

    @router.post("/ai/leads/{lead_id}/follow-up", response_model=DataEnvelope[FollowUpDraft])
    async def follow_up(
        lead_id: UUID, body: FollowUpRequest, ctx: Ctx, service: Service
    ) -> DataEnvelope[FollowUpDraft]:
        draft = await service.generate_followup(ctx, lead_id, body)
        return DataEnvelope[FollowUpDraft](data=draft)

    @router.post("/ai/chat", response_class=StreamingResponse)
    async def chat(body: ChatRequest, ctx: Ctx, service: Service) -> StreamingResponse:
        prepared = await service.prepare_answer(ctx, body)
        return StreamingResponse(
            _with_keep_alive(service.answer(ctx, prepared)),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    @router.get("/ai/conversations", response_model=DataEnvelope[list[ConversationSummary]])
    async def conversations(ctx: Ctx, service: Service) -> DataEnvelope[list[ConversationSummary]]:
        return DataEnvelope[list[ConversationSummary]](data=await service.conversations(ctx))

    @router.get(
        "/ai/conversations/{conversation_id}", response_model=DataEnvelope[ConversationView]
    )
    async def conversation(
        conversation_id: UUID, ctx: Ctx, service: Service
    ) -> DataEnvelope[ConversationView]:
        view = await service.get_conversation(ctx, conversation_id)
        return DataEnvelope[ConversationView](data=view)

    return router
