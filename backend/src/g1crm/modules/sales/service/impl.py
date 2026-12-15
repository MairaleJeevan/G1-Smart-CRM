"""Opportunity service (imported only by composition roots, LLD 1.8.1).

Inside the class, ``list`` is the LLD method name, so annotations use module-level aliases.
Visibility first (VIS-08); writes are audited (AUD-01, OPP-14).
"""

import dataclasses
from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from g1crm.modules.audit.service import (
    AuditAction,
    AuditEntryCreate,
    AuditEntryView,
    AuditService,
    diff,
)
from g1crm.modules.customers.service import ContactService, CustomerService
from g1crm.modules.organization.service import (
    PipelineService,
    PipelineStageType,
    StageView,
    UserDirectory,
    resolve_creation_owner,
)
from g1crm.modules.sales.domain.records import (
    OpportunityRecord,
    enter_stage,
    is_close_date_overdue,
)
from g1crm.modules.sales.repository.port import OpportunityStore
from g1crm.modules.sales.service.dtos import (
    CountValue,
    OpportunityAssign,
    OpportunityCreate,
    OpportunityFilter,
    OpportunitySummary,
    OpportunityUpdate,
    OpportunityView,
    OwnerSales,
    PipelineColumn,
    PipelineSummary,
    SalesMetrics,
    StageMove,
)
from g1crm.modules.sales.service.events import OpportunityOwnerChanged
from g1crm.modules.sales.service.interface import LeadReferencePort
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext, Role
from g1crm.shared.errors import ErrorDetail, NotFound, PermissionDenied, ValidationFailed
from g1crm.shared.events import EventPublisher
from g1crm.shared.ids import new_id
from g1crm.shared.inmemory import sort_and_page
from g1crm.shared.pagination import Page, PageRequest, SortSpec
from g1crm.shared.readonly import read_only
from g1crm.shared.record_rules import (
    archived_matches,
    check_archived_filter,
    linked_archived,
    not_found_field,
    record_actions,
    require_archive_change,
    require_changeable,
    require_edit,
    require_fresh,
    require_readable,
)
from g1crm.shared.records import (
    DateRange,
    RecordKey,
    RecordLink,
    RecordRef,
    RecordType,
    UserRef,
    local_date,
)
from g1crm.shared.search import matches_words
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, VisibilityPolicy

NOT_FOUND: Final = "Opportunity not found."
CUSTOMER_FIELD: Final = "body.customer_id"
CONTACT_FIELD: Final = "body.primary_contact_id"
LEAD_FIELD: Final = "body.associated_lead_id"
MOVE_TO_FIELD: Final = "query.move_to_stage_id"
STAGE_FIELD: Final = "body.stage_id"
LINK_FIELDS: Final = frozenset({"customer_id", "primary_contact_id", "associated_lead_id"})
UPCOMING_DAYS: Final = 30
NEXT_CLOSES: Final = 5

type Summaries = list[OpportunitySummary]
type History = list[AuditEntryView]


def _zero() -> CountValue:
    return CountValue(0, Decimal("0.00"))


def _add(total: CountValue, value: Decimal) -> CountValue:
    return CountValue(total.count + 1, total.value + value)


def _move_target(code: str, message: str) -> ValidationFailed:
    return ValidationFailed(message, details=[ErrorDetail(MOVE_TO_FIELD, code, message)])


def _require_reassign_role(ctx: RequestContext) -> None:
    if ctx.role not in (Role.ORG_ADMIN, Role.SALES_MANAGER):
        raise PermissionDenied("Only Org Admins and Managers reassign opportunities.")


class OpportunityServiceImpl:
    def __init__(
        self,
        opportunities: OpportunityStore,
        customers: CustomerService,
        contacts: ContactService,
        pipeline: PipelineService,
        directory: UserDirectory,
        audit: AuditService,
        events: EventPublisher,
        clock: Clock,
        policy: VisibilityPolicy | None = None,
    ) -> None:
        self._repo = opportunities
        self._customers = customers
        self._contacts = contacts
        self._pipeline = pipeline
        self._directory = directory
        self._audit = audit
        self._events = events
        self._clock = clock
        self._policy = policy or VisibilityPolicy()
        self._leads: LeadReferencePort | None = None

    def connect_leads(self, leads: LeadReferencePort) -> None:
        """Composition root: leads is built after sales (it depends on it, LLD 1.13)."""
        self._leads = leads

    # ------------------------------------------------------------------ helpers
    async def _visible(
        self, ctx: RequestContext, opportunity_id: UUID, *, lock: bool = False
    ) -> OpportunityRecord:
        record = await self._repo.get(self._policy.scope_for(ctx), opportunity_id, for_update=lock)
        if record is None:
            raise NotFound(NOT_FOUND)
        require_readable(ctx, record.archived_at, NOT_FOUND)
        return record

    async def _stages(self, ctx: RequestContext) -> dict[UUID, StageView]:
        return {s.id: s for s in await self._pipeline.list_stages(ctx)}

    async def _stage(self, ctx: RequestContext, stage_id: UUID) -> StageView:
        stage = (await self._stages(ctx)).get(stage_id)
        if stage is None:
            raise not_found_field(STAGE_FIELD, "stage")
        return stage

    def _today(self, ctx: RequestContext) -> date:
        return local_date(self._clock.now(), ctx.timezone)

    async def _link(
        self, ctx: RequestContext, kind: RecordType, record_id: UUID | None
    ) -> RecordLink | None:
        if record_id is None:
            return None
        if kind is RecordType.CUSTOMER:
            return await self._customers.link(ctx, record_id)
        if kind is RecordType.CONTACT:
            return await self._contacts.link(ctx, record_id)
        if self._leads is None:
            return None
        return await self._leads.lead_link(ctx, record_id)

    async def _summary(
        self,
        ctx: RequestContext,
        r: OpportunityRecord,
        stages: Mapping[UUID, StageView],
        names: Mapping[UUID, str],
    ) -> OpportunitySummary:
        return OpportunitySummary(
            id=r.id,
            name=r.name,
            customer=await self._link(ctx, RecordType.CUSTOMER, r.customer_id),
            primary_contact=await self._link(ctx, RecordType.CONTACT, r.primary_contact_id),
            value=r.value,
            stage=stages[r.stage_id],
            expected_close_date=r.expected_close_date,
            is_close_date_overdue=is_close_date_overdue(r, self._today(ctx)),
            owner=UserRef(id=r.owner_id, full_name=names.get(r.owner_id, "Unknown user")),
            closed_at=r.closed_at,
            created_at=r.created_at,
            updated_at=r.updated_at,
            archived=r.archived_at is not None,
        )

    async def _view(self, ctx: RequestContext, r: OpportunityRecord) -> OpportunityView:
        ids = {r.owner_id} | ({r.owner_at_close_id} if r.owner_at_close_id else set())
        names = await self._directory.names(ctx, frozenset(ids))
        summary = await self._summary(ctx, r, await self._stages(ctx), names)
        extra = (
            ["move_stage"]
            if "edit"
            in record_actions(ctx, owner_id=r.owner_id, archived=r.archived_at is not None)
            else []
        )
        return OpportunityView(
            **summary.model_dump(),
            associated_lead=await self._link(ctx, RecordType.LEAD, r.associated_lead_id),
            lost_reason=r.lost_reason,
            owner_at_close=(
                UserRef(id=r.owner_at_close_id, full_name=names[r.owner_at_close_id])
                if r.owner_at_close_id
                else None
            ),
            allowed_actions=record_actions(
                ctx, owner_id=r.owner_id, archived=r.archived_at is not None, extra=extra
            ),
            archived_at=r.archived_at,
        )

    async def _check_links(
        self,
        ctx: RequestContext,
        customer_id: UUID | None,
        contact_id: UUID | None,
        lead_id: UUID | None,
        *,
        changed: frozenset[str] = LINK_FIELDS,
    ) -> None:
        """FRD §3.8: a buyer is required; the contact belongs to the customer; linked
        records are visible and customers and contacts are not archived (CUST-06).

        Locks the linked records until commit, in the order of LLD 3.9.1: lead, customer,
        contact. The opportunity itself is locked after them."""
        if customer_id is None and contact_id is None:
            raise ValidationFailed(
                "A customer or a primary contact is required.",
                details=[
                    ErrorDetail(CUSTOMER_FIELD, "buyer_required", "Choose a customer or a contact.")
                ],
            )
        if lead_id is not None and "associated_lead_id" in changed and self._leads is not None:
            await self._leads.require_linkable_lead(ctx, lead_id, LEAD_FIELD)
        if customer_id is not None and "customer_id" in changed:
            await self._customers.require_linkable(ctx, customer_id, CUSTOMER_FIELD)
        if contact_id is not None:
            if "primary_contact_id" in changed:
                await self._contacts.require_linkable(ctx, contact_id, CONTACT_FIELD)
            # Also when only the customer changes: the contact stays locked, so it cannot move
            # to another customer before this commits.
            if (
                customer_id is not None
                and changed & {"customer_id", "primary_contact_id"}
                and not await self._contacts.belongs_to_customer(ctx, contact_id, customer_id)
            ):
                raise ValidationFailed(
                    "The contact does not belong to the customer.",
                    details=[
                        ErrorDetail(
                            CONTACT_FIELD,
                            "contact_not_of_customer",
                            "This contact does not belong to the selected customer.",
                        )
                    ],
                )

    async def _record_audit(
        self,
        ctx: RequestContext,
        record_id: UUID,
        action: AuditAction,
        before: Mapping[str, object] | None = None,
        after: Mapping[str, object] | None = None,
    ) -> None:
        changes = diff(before or {}, after or {})
        if before is not None and not changes:
            return
        await self._audit.record(
            ctx, AuditEntryCreate(RecordKey(RecordType.OPPORTUNITY, record_id), action, changes)
        )

    # ------------------------------------------------------------------ reads
    @read_only
    async def get(self, ctx: RequestContext, opportunity_id: UUID) -> OpportunityView:
        return await self._view(ctx, await self._visible(ctx, opportunity_id))

    @read_only
    async def get_ref(self, ctx: RequestContext, opportunity_id: UUID) -> RecordRef:
        record = await self._visible(ctx, opportunity_id)
        return RecordRef(record.id, record.owner_id, record.archived_at is not None)

    async def _filtered(self, ctx: RequestContext, f: OpportunityFilter) -> list[OpportunityRecord]:
        check_archived_filter(ctx, f.archived)
        if f.value_min is not None and f.value_max is not None and f.value_min > f.value_max:
            raise ValidationFailed(
                "The minimum value is above the maximum.",
                details=[ErrorDetail("query.value_min", "invalid_range", "Check the value range.")],
            )
        return [
            r
            for r in await self._repo.visible(self._policy.scope_for(ctx))
            if archived_matches(r.archived_at, f.archived)
            and (not f.stage_ids or r.stage_id in f.stage_ids)
            and (not f.statuses or r.stage_type in f.statuses)
            and (not f.owner_ids or r.owner_id in f.owner_ids)
            and (f.customer_id is None or r.customer_id == f.customer_id)
            and (f.contact_id is None or r.primary_contact_id == f.contact_id)
            and (f.lead_id is None or r.associated_lead_id == f.lead_id)
            and (not f.individual_only or r.customer_id is None)
            and (f.close_from is None or r.expected_close_date >= f.close_from)
            and (f.close_to is None or r.expected_close_date <= f.close_to)
            and (f.value_min is None or r.value >= f.value_min)
            and (f.value_max is None or r.value <= f.value_max)
            and (f.q is None or matches_words(f.q, r.name))
        ]

    @read_only
    async def list(
        self,
        ctx: RequestContext,
        filters: OpportunityFilter,
        page: PageRequest,
        sort: SortSpec,
    ) -> Page[OpportunitySummary]:
        rows = await self._filtered(ctx, filters)
        stages = await self._stages(ctx)
        names = await self._directory.names(ctx, frozenset(r.owner_id for r in rows))
        keys: dict[str, Any] = {
            "name": lambda r: r.name.lower(),
            "created_at": lambda r: r.created_at,
            "value": lambda r: r.value,
            "expected_close_date": lambda r: r.expected_close_date,
            "stage": lambda r: stages[r.stage_id].position,
            "owner": lambda r: names.get(r.owner_id, "").lower(),
        }
        items, total = sort_and_page(rows, sort, keys, page)
        summaries: Summaries = [await self._summary(ctx, r, stages, names) for r in items]
        return Page.of(summaries, page, total)

    @read_only
    async def pipeline_summary(
        self,
        ctx: RequestContext,
        owner_ids: frozenset[UUID] = frozenset(),
        customer_id: UUID | None = None,
    ) -> PipelineSummary:
        stages = await self._pipeline.list_stages(ctx)
        totals: dict[UUID, CountValue] = defaultdict(_zero)
        for r in await self._repo.visible(self._policy.scope_for(ctx)):
            if (
                r.archived_at is None
                and r.is_open
                and (not owner_ids or r.owner_id in owner_ids)
                and (customer_id is None or r.customer_id == customer_id)
            ):
                totals[r.stage_id] = _add(totals[r.stage_id], r.value)
        return PipelineSummary(
            columns=[
                PipelineColumn(stage=s, count=totals[s.id].count, total_value=totals[s.id].value)
                for s in stages
                if s.type is PipelineStageType.OPEN
            ]
        )

    @read_only
    async def metrics(
        self, ctx: RequestContext, period: DateRange, owner_ids: frozenset[UUID] = frozenset()
    ) -> SalesMetrics:
        """FRD §9.1. Active and pipeline: open now. Won and lost: closed within the period,
        credited to ``owner_at_close`` (FRD D2). Upcoming: open, closing in 30 days."""
        stages = await self._stages(ctx)
        today = self._today(ctx)
        horizon = today + timedelta(days=UPCOMING_DAYS)
        active, won, lost, upcoming = _zero(), _zero(), _zero(), _zero()
        by_stage: dict[UUID, CountValue] = defaultdict(_zero)
        by_owner: dict[UUID, OwnerSales] = {}
        upcoming_rows: list[OpportunityRecord] = []
        for r in await self._repo.visible(self._policy.scope_for(ctx)):
            if r.archived_at is not None:
                continue
            credited = r.owner_at_close_id or r.owner_id
            if r.is_open:
                if owner_ids and r.owner_id not in owner_ids:
                    continue
                active = _add(active, r.value)
                by_stage[r.stage_id] = _add(by_stage[r.stage_id], r.value)
                if today <= r.expected_close_date <= horizon:
                    upcoming = _add(upcoming, r.value)
                    upcoming_rows.append(r)
                continue
            if owner_ids and credited not in owner_ids:
                continue
            if r.closed_at is None or not period.contains(r.closed_at):
                continue
            sales = by_owner.get(credited, OwnerSales(_zero(), _zero()))
            if r.stage_type == PipelineStageType.WON:
                won = _add(won, r.value)
                sales = OwnerSales(_add(sales.won, r.value), sales.lost)
            else:
                lost = _add(lost, r.value)
                sales = OwnerSales(sales.won, _add(sales.lost, r.value))
            by_owner[credited] = sales
        upcoming_rows.sort(key=lambda r: (r.expected_close_date, r.id))
        top = upcoming_rows[:NEXT_CLOSES]
        names = await self._directory.names(ctx, frozenset(r.owner_id for r in top))
        return SalesMetrics(
            active=active,
            pipeline_by_stage=tuple(
                (s, by_stage[s.id])
                for s in sorted(stages.values(), key=lambda s: s.position)
                if s.type is PipelineStageType.OPEN
            ),
            won=won,
            lost=lost,
            upcoming_closes=upcoming,
            next_closes=tuple([await self._summary(ctx, r, stages, names) for r in top]),
            by_owner_at_close=by_owner,
        )

    @read_only
    async def history(self, ctx: RequestContext, opportunity_id: UUID) -> History:
        await self._visible(ctx, opportunity_id)
        return list(
            await self._audit.history(ctx, RecordKey(RecordType.OPPORTUNITY, opportunity_id))
        )

    @read_only
    async def link(self, ctx: RequestContext, opportunity_id: UUID) -> RecordLink:
        record = await self._repo.get(self._policy.scope_for(ctx), opportunity_id)
        if record is not None:
            return RecordLink(
                type=RecordType.OPPORTUNITY,
                id=record.id,
                label=record.name,
                visible=True,
                archived=record.archived_at is not None,
            )
        # VIS-09: a linked record the caller cannot see is still named, and nothing more.
        hidden = await self._repo.label_of(
            self._policy.org_scope(ctx, OrgScopePurpose.LINKED_RECORD_LABEL), opportunity_id
        )
        if hidden is None:
            raise NotFound(NOT_FOUND)
        return RecordLink(
            type=RecordType.OPPORTUNITY,
            id=hidden.id,
            label=hidden.label,
            visible=False,
            archived=hidden.archived,
        )

    async def require_linkable(
        self, ctx: RequestContext, opportunity_id: UUID, field: str
    ) -> RecordLink:
        # FOR SHARE (LLD 2.7.1): an archive waits for this link, or this reads its result.
        record = await self._repo.get(self._policy.scope_for(ctx), opportunity_id, for_share=True)
        if record is None:
            raise not_found_field(field, "opportunity")
        if record.archived_at is not None:
            raise linked_archived(field)
        return RecordLink(
            type=RecordType.OPPORTUNITY,
            id=record.id,
            label=record.name,
            visible=True,
            archived=False,
        )

    @read_only
    async def owner_of(self, ctx: RequestContext, opportunity_id: UUID) -> UUID | None:
        record = await self._repo.get(self._policy.scope_for(ctx), opportunity_id)
        if record is None:
            raise NotFound(NOT_FOUND)
        return record.owner_id

    def _integrity_scope(self, ctx: RequestContext) -> OrgScope:
        return self._policy.org_scope(ctx, OrgScopePurpose.LINKED_RECORD_INTEGRITY)

    @read_only
    async def has_open_for_customer(self, ctx: RequestContext, customer_id: UUID) -> bool:
        return await self._repo.has_open_for_customer(self._integrity_scope(ctx), customer_id)

    @read_only
    async def contact_used_with_other_customer(
        self, ctx: RequestContext, contact_id: UUID, customer_id: UUID | None
    ) -> bool:
        return await self._repo.contact_used_with_other_customer(
            self._integrity_scope(ctx), contact_id, customer_id
        )

    # ------------------------------------------------------------------ writes
    async def create(
        self, ctx: RequestContext, data: OpportunityCreate, *, owner_id: UUID | None = None
    ) -> OpportunityView:
        ctx.require(Permission.RECORD_CREATE)
        stage = await self._stage(ctx, data.stage_id)
        # Users are locked before records (LLD 3.9.1).
        owner = owner_id or await resolve_creation_owner(ctx, self._directory, data.owner_id)
        await self._check_links(
            ctx, data.customer_id, data.primary_contact_id, data.associated_lead_id
        )
        now = self._clock.now()
        draft = OpportunityRecord(
            organization_id=ctx.organization_id,
            id=new_id(),
            name=data.name,
            customer_id=data.customer_id,
            primary_contact_id=data.primary_contact_id,
            associated_lead_id=data.associated_lead_id,
            value=data.value,
            stage_id=stage.id,
            stage_type="open",
            expected_close_date=data.expected_close_date,
            owner_id=owner,
            lost_reason=None,
            closed_at=None,
            owner_at_close_id=None,
            created_by=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        record = enter_stage(
            draft,
            stage_id=stage.id,
            stage_type=stage.type.value,
            lost_reason=data.lost_reason,
            now=now,
        )
        # The owner may be outside the caller's scope (chosen by an Org Admin, or set by
        # conversion, LEAD-13): checked above. ``add`` checks the organization and the
        # read-only scope, never the owner.
        await self._repo.add(self._policy.scope_for(ctx), record)
        await self._record_audit(ctx, record.id, AuditAction.CREATED)
        return await self._view(ctx, record)

    async def _editable(
        self,
        ctx: RequestContext,
        opportunity_id: UUID,
        expected_updated_at: datetime,
        *,
        lock: bool = False,
    ) -> OpportunityRecord:
        record = await self._visible(ctx, opportunity_id, lock=lock)
        require_changeable(ctx, record.archived_at, NOT_FOUND)
        require_edit(ctx, record.owner_id)
        require_fresh(record.updated_at, expected_updated_at)
        return record

    async def update(
        self,
        ctx: RequestContext,
        opportunity_id: UUID,
        data: OpportunityUpdate,
        expected_updated_at: datetime,
    ) -> OpportunityView:
        changes = data.changes()
        if changes.keys() & LINK_FIELDS:
            # Linked records are locked before the opportunity (LLD 3.9.1): validate, lock the
            # links, then lock the opportunity and validate it again. ``expected_updated_at``
            # makes sure that both reads saw the same links.
            record = await self._editable(ctx, opportunity_id, expected_updated_at)
            linked = {k: changes.get(k, getattr(record, k)) for k in LINK_FIELDS}
            moved = frozenset(k for k, v in linked.items() if getattr(record, k) != v)
            await self._check_links(
                ctx,
                linked["customer_id"],
                linked["primary_contact_id"],
                linked["associated_lead_id"],
                changed=moved,
            )
        record = await self._editable(ctx, opportunity_id, expected_updated_at, lock=True)
        changed = dataclasses.replace(record, **changes, updated_at=self._clock.now())
        await self._repo.save(self._policy.scope_for(ctx), changed)
        before = {k: getattr(record, k) for k in changes}
        await self._record_audit(ctx, record.id, AuditAction.UPDATED, before, changes)
        return await self._view(ctx, changed)

    async def move_stage(
        self, ctx: RequestContext, opportunity_id: UUID, data: StageMove
    ) -> OpportunityView:
        record = await self._visible(ctx, opportunity_id, lock=True)
        require_changeable(ctx, record.archived_at, NOT_FOUND)
        require_edit(ctx, record.owner_id)
        require_fresh(record.updated_at, data.expected_updated_at)
        stages = await self._stages(ctx)
        stage = stages.get(data.stage_id)
        if stage is None:
            raise not_found_field(STAGE_FIELD, "stage")
        if stage.id == record.stage_id and data.lost_reason in (None, record.lost_reason):
            return await self._view(ctx, record)
        changed = enter_stage(
            record,
            stage_id=stage.id,
            stage_type=stage.type.value,
            lost_reason=data.lost_reason,
            now=self._clock.now(),
        )
        await self._repo.save(self._policy.scope_for(ctx), changed)
        before: dict[str, object] = {"stage": stages[record.stage_id].name}
        after: dict[str, object] = {"stage": stage.name}
        if changed.lost_reason != record.lost_reason:
            before["lost_reason"] = record.lost_reason
            after["lost_reason"] = changed.lost_reason
        await self._record_audit(ctx, record.id, AuditAction.STAGE_CHANGED, before, after)
        return await self._view(ctx, changed)

    async def assign(
        self, ctx: RequestContext, opportunity_id: UUID, data: OpportunityAssign
    ) -> OpportunityView:
        record = await self._visible(ctx, opportunity_id)
        require_changeable(ctx, record.archived_at, NOT_FOUND)
        ctx.require(Permission.RECORD_ASSIGN)
        _require_reassign_role(ctx)
        require_fresh(record.updated_at, data.expected_updated_at)
        await self._directory.assert_can_assign_to(ctx, data.owner_id)
        # Users are locked before records (LLD 3.9.1), so the record is validated again here.
        record = await self._visible(ctx, opportunity_id, lock=True)
        require_changeable(ctx, record.archived_at, NOT_FOUND)
        require_fresh(record.updated_at, data.expected_updated_at)
        if data.owner_id == record.owner_id:
            return await self._view(ctx, record)
        return await self._view(ctx, await self._set_owner(ctx, record, data.owner_id))

    async def _set_owner(
        self, ctx: RequestContext, record: OpportunityRecord, owner_id: UUID
    ) -> OpportunityRecord:
        # owner_at_close is not changed (FRD D2).
        changed = dataclasses.replace(record, owner_id=owner_id, updated_at=self._clock.now())
        await self._repo.save(self._policy.scope_for(ctx), changed)
        await self._owner_changed(ctx, record, owner_id, changed.updated_at)
        return changed

    async def _owner_changed(
        self, ctx: RequestContext, record: OpportunityRecord, owner_id: UUID, at: datetime
    ) -> None:
        """Audit and publish a change of owner that is already saved."""
        names = await self._directory.names(ctx, frozenset({record.owner_id, owner_id}))
        await self._record_audit(
            ctx,
            record.id,
            AuditAction.ASSIGNED,
            {"owner": names[record.owner_id]},
            {"owner": names[owner_id]},
        )
        await self._events.publish(
            ctx,
            OpportunityOwnerChanged(
                organization_id=ctx.organization_id,
                occurred_at=at,
                actor_user_id=ctx.user_id,
                opportunity_id=record.id,
                previous_owner_id=record.owner_id,
                new_owner_id=owner_id,
            ),
        )

    async def reassign_owned(
        self, ctx: RequestContext, from_user_id: UUID, to_user_id: UUID
    ) -> int:
        ctx.require(Permission.ORG_ADMINISTER)
        scope = self._policy.scope_for(ctx)
        owned = [
            r.id
            for r in await self._repo.visible(scope)
            if r.owner_id == from_user_id and r.is_open
        ]
        moved = 0
        for record in await self._repo.lock_many(scope, owned):
            if record.owner_id == from_user_id and record.is_open and record.archived_at is None:
                await self._set_owner(ctx, record, to_user_id)
                moved += 1
        return moved

    async def remove_stage(
        self, ctx: RequestContext, stage_id: UUID, move_to_stage_id: UUID | None = None
    ) -> None:
        # Permission, existence and "Open only" are checked here, and the organization row is
        # locked before any opportunity (LLD 3.9.1).
        stage = await self._pipeline.lock_removable_stage(ctx, stage_id)
        target: StageView | None = None
        if move_to_stage_id is not None:
            target = (await self._stages(ctx)).get(move_to_stage_id)
            if target is None:
                raise not_found_field(MOVE_TO_FIELD, "stage")
            if target.id == stage.id or target.type is not PipelineStageType.OPEN:
                raise _move_target("invalid_choice", "Choose a different open stage.")  # D3-19
        scope = self._policy.scope_for(ctx)  # an Org Admin: the whole organization
        held = [r.id for r in await self._repo.visible(scope) if r.stage_id == stage.id]
        if held and target is None:
            raise _move_target("move_target_required", "Choose a stage for its opportunities.")
        if target is not None:
            for record in await self._repo.lock_many(scope, held):
                if record.stage_id != stage.id:
                    continue  # moved by someone else before the lock
                moved = enter_stage(
                    record,
                    stage_id=target.id,
                    stage_type=target.type.value,
                    lost_reason=None,
                    now=self._clock.now(),
                )
                await self._repo.save(scope, moved)
                await self._record_audit(
                    ctx,
                    record.id,
                    AuditAction.STAGE_CHANGED,
                    {"stage": stage.name},
                    {"stage": target.name},
                )
        await self._pipeline.remove_stage(ctx, stage.id)

    async def _set_archived(
        self, ctx: RequestContext, opportunity_id: UUID, *, archive: bool
    ) -> OpportunityView:
        scope = self._policy.scope_for(ctx)
        record = await self._repo.get(scope, opportunity_id, for_update=True)
        if record is None:
            raise NotFound(NOT_FOUND)
        require_archive_change(ctx, record.archived_at, archive=archive)
        now = self._clock.now()
        changed = dataclasses.replace(
            record,
            archived_at=now if archive else None,
            archived_by=ctx.user_id if archive else None,
            updated_at=now,
        )
        await self._repo.save(scope, changed)
        await self._record_audit(
            ctx, record.id, AuditAction.ARCHIVED if archive else AuditAction.RESTORED
        )
        return await self._view(ctx, changed)

    async def archive(self, ctx: RequestContext, opportunity_id: UUID) -> OpportunityView:
        return await self._set_archived(ctx, opportunity_id, archive=True)

    async def restore(self, ctx: RequestContext, opportunity_id: UUID) -> OpportunityView:
        return await self._set_archived(ctx, opportunity_id, archive=False)

    async def reassign_open_for_customer(
        self,
        ctx: RequestContext,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
    ) -> int:
        ctx.require(Permission.RECORD_ASSIGN)
        _require_reassign_role(ctx)
        moved = 0
        now = self._clock.now()
        # Whoever may reassign the customer sees every record of its previous owner.
        for record in await self._repo.reassign_open_for_customer(
            self._policy.scope_for(ctx), customer_id, previous_owner_id, new_owner_id, now
        ):
            await self._owner_changed(ctx, record, new_owner_id, now)
            moved += 1
        return moved
