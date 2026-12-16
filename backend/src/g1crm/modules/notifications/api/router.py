"""Notification routes (LLD 3.8.14, NOTIF-API-01 to 04): each user sees and marks only their
own notifications."""

from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, ConfigDict

from g1crm.modules.notifications.service import NotificationService, NotificationView
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope, PagedEnvelope, paged
from g1crm.shared.http import page_request
from g1crm.shared.pagination import PageRequest

Paging = Annotated[PageRequest, Depends(page_request)]


class UnreadCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    unread: int


def build_router(context: Callable[..., Any], notifications: Callable[..., Any]) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Service = Annotated[NotificationService, Depends(notifications)]  # noqa: N806
    router = APIRouter()

    @router.get("/notifications", response_model=PagedEnvelope[NotificationView])
    async def list_notifications(
        ctx: Ctx, service: Service, page: Paging, unread_only: bool = False
    ) -> PagedEnvelope[NotificationView]:
        return paged(await service.list(ctx, unread_only, page))

    @router.get("/notifications/unread-count", response_model=DataEnvelope[UnreadCount])
    async def unread_count(ctx: Ctx, service: Service) -> DataEnvelope[UnreadCount]:
        return DataEnvelope[UnreadCount](data=UnreadCount(unread=await service.unread_count(ctx)))

    @router.post("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
    async def read_all(ctx: Ctx, service: Service) -> Response:
        await service.mark_all_read(ctx)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post("/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
    async def read_one(ctx: Ctx, service: Service, notification_id: UUID) -> Response:
        await service.mark_read(ctx, notification_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router
