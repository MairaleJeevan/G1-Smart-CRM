"""Notification service (imported only by composition roots, LLD 1.8.1).

Inside the class, ``list`` is the LLD method name, so annotations avoid the built-in.
"""

from typing import Final
from uuid import UUID

from g1crm.modules.customers.service import ContactService, CustomerService
from g1crm.modules.leads.service import LeadService
from g1crm.modules.notifications.domain.records import NotificationRecord, NotificationType
from g1crm.modules.notifications.repository.port import NotificationStore, personal_scope
from g1crm.modules.notifications.service.dtos import NotificationTarget, NotificationView
from g1crm.modules.organization.service import UserDirectory
from g1crm.modules.sales.service import OpportunityService
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext
from g1crm.shared.errors import NotFound
from g1crm.shared.ids import new_id
from g1crm.shared.pagination import Page, PageRequest
from g1crm.shared.readonly import read_only
from g1crm.shared.records import RecordKey, RecordLink, RecordType, UserRef

UNKNOWN_USER: Final = "Unknown user"


class NotificationServiceImpl:
    def __init__(
        self,
        store: NotificationStore,
        leads: LeadService,
        customers: CustomerService,
        contacts: ContactService,
        opportunities: OpportunityService,
        directory: UserDirectory,
        clock: Clock,
    ) -> None:
        self._store = store
        self._leads = leads
        self._customers = customers
        self._contacts = contacts
        self._opportunities = opportunities
        self._directory = directory
        self._clock = clock

    async def _link(self, ctx: RequestContext, key: RecordKey) -> RecordLink | None:
        try:
            match key.type:
                case RecordType.LEAD:
                    return await self._leads.link(ctx, key.id)
                case RecordType.CUSTOMER:
                    return await self._customers.link(ctx, key.id)
                case RecordType.CONTACT:
                    return await self._contacts.link(ctx, key.id)
                case RecordType.OPPORTUNITY:
                    return await self._opportunities.link(ctx, key.id)
                case _:
                    return None  # tasks: not resolved until the work module is in service
        except NotFound:
            return None

    async def _target(self, ctx: RequestContext, key: RecordKey) -> NotificationTarget:
        link = await self._link(ctx, key)
        # An archived record opens only for users who can restore it (D3-20).
        if (
            link is None
            or not link.visible
            or (link.archived and not ctx.has(Permission.RECORD_ARCHIVE))
        ):
            return NotificationTarget(
                type=key.type, id=key.id, label=None, visible=False, archived=False
            )
        return NotificationTarget(
            type=key.type, id=key.id, label=link.label, visible=True, archived=link.archived
        )

    @read_only
    async def list(
        self, ctx: RequestContext, unread_only: bool, page: PageRequest
    ) -> Page[NotificationView]:
        records, total = await self._store.page(personal_scope(ctx), page, unread_only=unread_only)
        names = await self._directory.names(
            ctx, frozenset(r.actor_id for r in records if r.actor_id is not None)
        )
        views = [
            NotificationView(
                id=r.id,
                type=r.type,
                actor=(
                    UserRef(id=r.actor_id, full_name=names.get(r.actor_id, UNKNOWN_USER))
                    if r.actor_id is not None
                    else None
                ),
                target=await self._target(ctx, r.target) if r.target is not None else None,
                created_at=r.created_at,
                read_at=r.read_at,
            )
            for r in records
        ]
        return Page.of(views, page, total)

    @read_only
    async def unread_count(self, ctx: RequestContext) -> int:
        return await self._store.unread_count(personal_scope(ctx))

    async def mark_read(self, ctx: RequestContext, notification_id: UUID) -> None:
        if not await self._store.mark_read(personal_scope(ctx), notification_id, self._clock.now()):
            raise NotFound("Notification not found.")

    async def mark_all_read(self, ctx: RequestContext) -> None:
        await self._store.mark_all_read(personal_scope(ctx), self._clock.now())

    async def notify_assigned(
        self, ctx: RequestContext, recipient_id: UUID | None, record: RecordKey
    ) -> None:
        if recipient_id is None or recipient_id == ctx.user_id:
            return
        await self._store.add(
            personal_scope(ctx),
            NotificationRecord(
                organization_id=ctx.organization_id,
                id=new_id(),
                recipient_id=recipient_id,
                type=NotificationType.RECORD_ASSIGNED,
                actor_id=ctx.user_id,
                target=record,
                created_at=self._clock.now(),
            ),
        )
