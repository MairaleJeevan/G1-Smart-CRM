"""``AuditServiceImpl`` (imported only by composition roots)."""

from datetime import date, datetime, time, timedelta

from g1crm.modules.audit.domain.entries import AuditQuery
from g1crm.modules.audit.repository.port import AuditRepository
from g1crm.modules.audit.service.dtos import AuditEntryCreate, AuditEntryView, AuditFilter
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext
from g1crm.shared.errors import ErrorDetail, ValidationFailed
from g1crm.shared.ids import new_id
from g1crm.shared.pagination import Page, PageRequest, SortDirection
from g1crm.shared.readonly import read_only
from g1crm.shared.records import RecordKey
from g1crm.shared.visibility import OrgScopePurpose, VisibilityPolicy


class AuditServiceImpl:
    def __init__(
        self, table: AuditRepository, clock: Clock, policy: VisibilityPolicy | None = None
    ) -> None:
        self._table = table
        self._clock = clock
        self._policy = policy or VisibilityPolicy()

    async def record(self, ctx: RequestContext, entry: AuditEntryCreate) -> None:
        await self._table.append(
            ctx.organization_id,
            AuditEntryView(
                id=new_id(),
                record=entry.record,
                action=entry.action,
                changes=entry.changes,
                actor_id=ctx.actor.user_id,
                occurred_at=self._clock.now(),
            ),
            actor_kind=ctx.actor.kind,
        )

    @read_only
    async def history(self, ctx: RequestContext, record: RecordKey) -> list[AuditEntryView]:
        """Newest first; entries of the same instant in reverse order of recording. The
        caller has checked that the record is visible (LEAD-08, OPP-14)."""
        scope = self._policy.org_scope(ctx, OrgScopePurpose.AUDIT_READ)
        return await self._table.history(scope, record)

    @read_only
    async def history_page(
        self, ctx: RequestContext, record: RecordKey, page: PageRequest
    ) -> Page[AuditEntryView]:
        query = AuditQuery(record_types=frozenset({record.type}), record_id=record.id)
        scope = self._policy.org_scope(ctx, OrgScopePurpose.AUDIT_READ)
        items, total = await self._table.search(scope, query, page, newest_first=True)
        return Page.of(items, page, total)

    @read_only
    async def search(
        self,
        ctx: RequestContext,
        filters: AuditFilter,
        page: PageRequest,
        direction: SortDirection = SortDirection.DESC,
    ) -> Page[AuditEntryView]:
        ctx.require(Permission.AUDIT_VIEW)
        first, last = filters.occurred_from, filters.occurred_to
        if first is not None and last is not None and first > last:
            raise ValidationFailed(
                "The date range ends before it starts.",
                details=[
                    ErrorDetail("query.occurred_from", "invalid_range", "Check the date range.")
                ],
            )

        def midnight(day: date | None) -> datetime | None:
            return None if day is None else datetime.combine(day, time.min, ctx.timezone)

        query = AuditQuery(
            actor_user_id=filters.actor_user_id,
            record_types=filters.record_types,
            record_id=filters.record_id,
            actions=filters.actions,
            since=midnight(first),
            before=midnight(last + timedelta(days=1) if last is not None else None),
        )
        items, total = await self._table.search(
            self._policy.org_scope(ctx, OrgScopePurpose.AUDIT_READ),
            query,
            page,
            newest_first=direction is SortDirection.DESC,
        )
        return Page.of(items, page, total)
