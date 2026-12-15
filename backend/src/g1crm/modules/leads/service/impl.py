"""``LeadServiceImpl`` (imported only by composition roots, LLD 1.8.1).

Inside the class, ``list`` is the LLD method name, so annotations use module-level aliases.

Business rules live here and in ``domain``; routers stay thin (LLD 3.1 A5). Every read and
write goes through the caller's ``VisibilityScope`` (LLD 1.6). Not visible means not found
(VIS-08): visibility is checked before any permission on the record (A3). Writes are audited
(AUD-01). Conversion (LEAD-10 to 14) calls the customers and sales services; the request's
unit of work makes it all-or-nothing (LEAD-12).

Records are validated under their row lock (LLD 3.9.1): user rows are locked before leads.

Not implemented: AI scoring writes (``set_scoring_state``, ``record_ai_score``: revision 0012,
RB-05; leads read "not scored") and erasure (AUD-20, RB-05).
"""

import dataclasses
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Final
from uuid import UUID

from g1crm.modules.audit.service import (
    AuditAction,
    AuditEntryCreate,
    AuditEntryView,
    AuditService,
    diff,
)
from g1crm.modules.customers.service import (
    ContactCreate,
    ContactPoint,
    ContactService,
    CustomerService,
)
from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.modules.leads.domain.status import LeadSource, LeadStatus, check_status_change
from g1crm.modules.leads.repository.port import LeadStore
from g1crm.modules.leads.service.dtos import (
    MAX_BULK_LEADS,
    BulkLeadAction,
    BulkLeadChange,
    BulkLeadResult,
    BulkOutcome,
    BulkResult,
    ContactAction,
    ConversionRequest,
    ConversionResult,
    CustomerAction,
    LeadAI,
    LeadConversion,
    LeadCreate,
    LeadFilter,
    LeadFollowUpInput,
    LeadMetrics,
    LeadScoringInput,
    LeadStatusCounts,
    LeadSummary,
    LeadUpdate,
    LeadView,
    LinkedCustomerInput,
    SourceRow,
)
from g1crm.modules.leads.service.events import LeadCreated, LeadOwnerChanged
from g1crm.modules.organization.service import UserDirectory
from g1crm.modules.sales.service import OpportunityCreate, OpportunityService
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext, Role
from g1crm.shared.envelopes import DuplicateMatch, Warning, possible_duplicate
from g1crm.shared.errors import (
    Conflict,
    ErrorDetail,
    G1Error,
    InvalidTransition,
    NotFound,
    PermissionDenied,
    RecordReadOnly,
    ValidationFailed,
)
from g1crm.shared.events import EventPublisher
from g1crm.shared.ids import new_id
from g1crm.shared.inmemory import sort_and_page
from g1crm.shared.pagination import Page, PageRequest, SortDirection, SortSpec
from g1crm.shared.phone import to_e164
from g1crm.shared.readonly import read_only
from g1crm.shared.record_rules import (
    archived_matches,
    can_edit,
    check_archived_filter,
    linked_archived,
    not_found_field,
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
from g1crm.shared.visibility import OrgScopePurpose, VisibilityPolicy

OWNER_FIELD: Final = "body.owner_id"
CUSTOMER_FIELD: Final = "body.customer_id"
NOT_FOUND: Final = "Lead not found."
UNKNOWN_USER: Final = "Unknown user"

type Warnings = list[Warning]
type Matches = list[DuplicateMatch]
type History = list[AuditEntryView]
type LeadSummaries = list[LeadSummary]
type LeadRefs = list[RecordRef]


def _email_or_phone(email: str | None, phone: str | None) -> None:
    if email is None and phone is None:
        raise ValidationFailed(
            "Email or phone is required.",
            details=[
                ErrorDetail("body.email", "email_or_phone_required", "Enter an email or a phone.")
            ],
        )


def _ref(names: Mapping[UUID, str], user_id: UUID | None) -> UserRef | None:
    if user_id is None:
        return None
    return UserRef(id=user_id, full_name=names.get(user_id, UNKNOWN_USER))


def _given[T](value: T | None) -> T:
    """A value the input model's validator already required (ConversionRequest)."""
    if value is None:
        raise ValidationFailed("A required conversion field is missing.")
    return value


def _bulk_ids(ids: Sequence[UUID]) -> None:
    if not 1 <= len(ids) <= MAX_BULK_LEADS or len(set(ids)) != len(ids):
        message = f"Choose 1 to {MAX_BULK_LEADS} different leads."
        raise ValidationFailed(
            message, details=[ErrorDetail("body.lead_ids", "invalid_selection", message)]
        )


def _bulk_code(error: G1Error) -> str:
    """The reason of one failed lead: ``lost_reason_required`` rather than the general
    ``validation_failed``."""
    details = error.details if isinstance(error, ValidationFailed) else ()
    return details[0].code if details else error.code


def _audit_value(value: object) -> object:
    return value.value if isinstance(value, LeadStatus | LeadSource) else value


class LeadServiceImpl:
    def __init__(
        self,
        repository: LeadStore,
        directory: UserDirectory,
        customers: CustomerService,
        contacts: ContactService,
        opportunities: OpportunityService,
        audit: AuditService,
        events: EventPublisher,
        clock: Clock,
        policy: VisibilityPolicy | None = None,
    ) -> None:
        self._repo = repository
        self._directory = directory
        self._customers = customers
        self._contacts = contacts
        self._opportunities = opportunities
        self._audit = audit
        self._events = events
        self._clock = clock
        self._policy = policy or VisibilityPolicy()

    # ------------------------------------------------------------------ helpers
    async def _visible(
        self, ctx: RequestContext, lead_id: UUID, *, lock: bool = False
    ) -> LeadRecord:
        record = await self._repo.get(self._policy.scope_for(ctx), lead_id, for_update=lock)
        if record is None:
            raise NotFound(NOT_FOUND)
        require_readable(ctx, record.archived_at, NOT_FOUND)
        return record

    def _changeable(self, ctx: RequestContext, record: LeadRecord) -> None:
        require_changeable(ctx, record.archived_at, NOT_FOUND)
        if record.status is LeadStatus.CONVERTED:
            raise RecordReadOnly("A converted lead is read-only.")  # LEAD-14

    def _phone(self, ctx: RequestContext, phone: str | None) -> str | None:
        return to_e164(phone, ctx.org.default_country) if phone else None

    def _actions(self, ctx: RequestContext, r: LeadRecord) -> list[str]:
        if r.archived_at is not None:
            return ["restore"] if ctx.has(Permission.RECORD_ARCHIVE) else []
        if r.status is LeadStatus.CONVERTED:
            return ["archive"] if ctx.has(Permission.RECORD_ARCHIVE) else []
        actions: list[str] = []
        editable = can_edit(ctx, r.owner_id)
        if editable:
            actions += ["edit", "change_status"]
        if ctx.has(Permission.RECORD_ASSIGN):
            if ctx.role is not Role.SALES_EXECUTIVE:
                actions.append("assign")
            elif r.owner_id is None:
                actions.append("claim")
        if editable and ctx.has(Permission.LEAD_CONVERT) and r.status is LeadStatus.QUALIFIED:
            actions.append("convert")
        if ctx.has(Permission.RECORD_ARCHIVE):
            actions.append("archive")
        return actions

    async def _link(
        self, ctx: RequestContext, kind: RecordType, record_id: UUID | None
    ) -> RecordLink | None:
        if record_id is None:
            return None
        if kind is RecordType.CUSTOMER:
            return await self._customers.link(ctx, record_id)
        if kind is RecordType.CONTACT:
            return await self._contacts.link(ctx, record_id)
        return await self._opportunities.link(ctx, record_id)

    async def _view(self, ctx: RequestContext, r: LeadRecord) -> LeadView:
        ids = {r.created_by} | {u for u in (r.owner_id, r.converted_by) if u is not None}
        names = await self._directory.names(ctx, frozenset(ids))
        created_by = UserRef(id=r.created_by, full_name=names.get(r.created_by, UNKNOWN_USER))
        return LeadView(
            id=r.id,
            first_name=r.first_name,
            last_name=r.last_name,
            email=r.email,
            phone=r.phone_raw,
            phone_e164=r.phone_e164,
            customer=await self._link(ctx, RecordType.CUSTOMER, r.customer_id),
            company_name=r.company_name,
            job_title=r.job_title,
            source=r.source,
            industry=r.industry,
            company_size=r.company_size,
            estimated_budget=r.estimated_budget,
            requirements=r.requirements,
            timeline=r.timeline,
            decision_maker=r.decision_maker,
            notes=r.notes,
            status=r.status,
            lost_reason=r.lost_reason,
            owner=_ref(names, r.owner_id),
            ai=LeadAI(),
            conversion=LeadConversion(
                customer=await self._link(ctx, RecordType.CUSTOMER, r.converted_customer_id),
                contact=await self._link(ctx, RecordType.CONTACT, r.converted_contact_id),
                opportunity=await self._link(
                    ctx, RecordType.OPPORTUNITY, r.converted_opportunity_id
                ),
                converted_at=r.converted_at,
                converted_by=_ref(names, r.converted_by),
            ),
            allowed_actions=self._actions(ctx, r),
            archived=r.archived_at is not None,
            archived_at=r.archived_at,
            created_at=r.created_at,
            created_by=created_by,
            updated_at=r.updated_at,
        )

    async def _check_customer(self, ctx: RequestContext, customer_id: UUID | None) -> None:
        if customer_id is not None:
            await self._customers.require_linkable(ctx, customer_id, CUSTOMER_FIELD)

    async def _audit_change(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        action: AuditAction,
        before: Mapping[str, object] | None = None,
        after: Mapping[str, object] | None = None,
    ) -> None:
        changes = diff(
            {k: _audit_value(v) for k, v in (before or {}).items()},
            {k: _audit_value(v) for k, v in (after or {}).items()},
        )
        if before is not None and not changes:
            return
        await self._audit.record(
            ctx, AuditEntryCreate(RecordKey(RecordType.LEAD, lead_id), action, changes)
        )

    # ------------------------------------------------------------------ reads
    @read_only
    async def get(self, ctx: RequestContext, lead_id: UUID) -> LeadView:
        return await self._view(ctx, await self._visible(ctx, lead_id))

    @read_only
    async def list(
        self, ctx: RequestContext, filters: LeadFilter, page: PageRequest, sort: SortSpec
    ) -> Page[LeadSummary]:
        check_archived_filter(ctx, filters.archived)
        f = filters
        tz = ctx.timezone
        rows = [
            r
            for r in await self._repo.visible(self._policy.scope_for(ctx))
            if archived_matches(r.archived_at, f.archived)
            and (not f.statuses or r.status in f.statuses)
            and (
                (not f.owner_ids and not f.unassigned)
                or r.owner_id in f.owner_ids
                or (f.unassigned and r.owner_id is None)
            )
            and (not f.sources or r.source in f.sources)
            and (f.customer_id is None or r.customer_id == f.customer_id)
            and (f.converted_contact_id is None or r.converted_contact_id == f.converted_contact_id)
            and (f.created_from is None or local_date(r.created_at, tz) >= f.created_from)
            and (f.created_to is None or local_date(r.created_at, tz) <= f.created_to)
            and (
                f.q is None
                or matches_words(f.q, r.full_name, r.email, r.phone_e164, r.company_name)
            )
        ]
        names = await self._directory.names(
            ctx, frozenset(r.owner_id for r in rows if r.owner_id is not None)
        )
        keys: dict[str, Any] = {
            "name": lambda r: (r.last_name.lower(), r.first_name.lower()),
            "created_at": lambda r: r.created_at,
            "status": lambda r: r.status.value,
            "owner": lambda r: names.get(r.owner_id, "").lower() if r.owner_id else None,
        }
        items, total = sort_and_page(rows, sort, keys, page)
        summaries = [
            LeadSummary(
                id=r.id,
                first_name=r.first_name,
                last_name=r.last_name,
                email=r.email,
                phone=r.phone_raw,
                company_name=r.company_name,
                status=r.status,
                source=r.source,
                owner=_ref(names, r.owner_id),
                created_at=r.created_at,
                archived=r.archived_at is not None,
            )
            for r in items
        ]
        return Page.of(summaries, page, total)

    @read_only
    async def search(self, ctx: RequestContext, text: str, limit: int = 20) -> LeadSummaries:
        if not text.strip():
            return []
        page = await self.list(
            ctx,
            LeadFilter(q=text),
            PageRequest(page_size=limit),
            SortSpec("created_at", SortDirection.DESC),
        )
        return [*page.items]

    @read_only
    async def get_ref(self, ctx: RequestContext, lead_id: UUID) -> RecordRef:
        record = await self._visible(ctx, lead_id)
        return RecordRef(record.id, record.owner_id, record.archived_at is not None)

    @read_only
    async def find_by_converted_contact(self, ctx: RequestContext, contact_id: UUID) -> LeadRefs:
        return [
            RecordRef(r.id, r.owner_id, r.archived_at is not None)
            for r in await self._repo.visible(self._policy.scope_for(ctx))
            if r.converted_contact_id == contact_id
            and (r.archived_at is None or ctx.has(Permission.RECORD_ARCHIVE))
        ]

    @read_only
    async def get_scoring_input(self, ctx: RequestContext, lead_id: UUID) -> LeadScoringInput:
        record = await self._visible(ctx, lead_id)  # not found before any permission (A3)
        ctx.require(Permission.AI_SCORE)
        customer: LinkedCustomerInput | None = None
        if record.customer_id is not None:
            try:
                linked = await self._customers.get(ctx, record.customer_id)
            except NotFound:
                pass  # a customer the caller cannot see is never sent to the model (VIS-09)
            else:
                customer = LinkedCustomerInput(
                    industry=linked.industry, company_size=linked.company_size
                )
        return LeadScoringInput(
            company_name=record.company_name,
            job_title=record.job_title,
            industry=record.industry,
            company_size=record.company_size,
            source=record.source,
            estimated_budget=record.estimated_budget,
            requirements=record.requirements,
            timeline=record.timeline,
            decision_maker=record.decision_maker,
            status=record.status,
            notes=record.notes,
            linked_customer=customer,
            lead_age_days=max(0, (self._clock.now() - record.created_at).days),
        )

    @read_only
    async def get_followup_input(self, ctx: RequestContext, lead_id: UUID) -> LeadFollowUpInput:
        record = await self._visible(ctx, lead_id)
        ctx.require(Permission.AI_FOLLOWUP)
        return LeadFollowUpInput(
            first_name=record.first_name,
            job_title=record.job_title,
            company_name=record.company_name,
            industry=record.industry,
            requirements=record.requirements,
            status=record.status,
        )

    def _counts(self, rows: Sequence[LeadRecord]) -> LeadStatusCounts:
        counts = Counter(r.status for r in rows)
        return LeadStatusCounts(total=len(rows), **{s.value: counts.get(s, 0) for s in LeadStatus})

    @read_only
    async def status_counts(self, ctx: RequestContext) -> LeadStatusCounts:
        rows = [
            r
            for r in await self._repo.visible(self._policy.scope_for(ctx))
            if r.archived_at is None
        ]
        return self._counts(rows)

    @read_only
    async def metrics(
        self, ctx: RequestContext, period: DateRange, owner_ids: frozenset[UUID] = frozenset()
    ) -> LeadMetrics:
        """FRD §9.1: leads created in the period, by their current status. Archived leads
        are excluded (DASH-03)."""
        rows = [
            r
            for r in await self._repo.visible(self._policy.scope_for(ctx))
            if r.archived_at is None
            and period.contains(r.created_at)
            and (not owner_ids or r.owner_id in owner_ids)
        ]
        converted = [r for r in rows if r.status is LeadStatus.CONVERTED]
        created_by_source = Counter(r.source for r in rows)
        converted_by_source = Counter(r.source for r in converted)
        return LeadMetrics(
            total=len(rows),
            qualified=sum(
                1 for r in rows if r.status in (LeadStatus.QUALIFIED, LeadStatus.CONVERTED)
            ),
            converted=len(converted),
            status_counts=self._counts(rows),
            by_source=tuple(
                SourceRow(s, created_by_source.get(s, 0), converted_by_source.get(s, 0))
                for s in LeadSource
            ),
            owned_by=dict(Counter(r.owner_id for r in rows)),
            converted_by=dict(Counter(r.owner_id for r in converted)),
        )

    @read_only
    async def history(self, ctx: RequestContext, lead_id: UUID) -> History:
        await self._visible(ctx, lead_id)
        return list(await self._audit.history(ctx, RecordKey(RecordType.LEAD, lead_id)))

    async def _lead_matches(
        self, ctx: RequestContext, point: ContactPoint, exclude_lead_id: UUID | None
    ) -> Matches:
        scope = self._policy.scope_for(ctx)
        email = point.email.strip().lower() if point.email else None
        found = await self._repo.find_duplicates(
            self._policy.org_scope(ctx, OrgScopePurpose.DUPLICATE_CHECK),
            email=email,
            phone_e164=point.phone_e164,
            exclude_id=exclude_lead_id,
        )
        matches: Matches = []
        for r in found:
            on = []
            if email is not None and (r.email or "").strip().lower() == email:
                on.append("email")
            if point.phone_e164 is not None and r.phone_e164 == point.phone_e164:
                on.append("phone")
            if on:
                visible = await self._repo.get(scope, r.id) is not None
                matches.append(
                    DuplicateMatch(
                        type=RecordType.LEAD,
                        id=r.id,
                        label=r.full_name if visible else "",
                        visible=visible,
                        matched_on=on,
                    )
                )
        return matches

    @read_only
    async def duplicate_matches(
        self, ctx: RequestContext, point: ContactPoint, exclude_lead_id: UUID | None = None
    ) -> Matches:
        """``LeadDuplicatePort`` of customers (LEAD-07 for contacts)."""
        return await self._lead_matches(ctx, point, exclude_lead_id)

    @read_only
    async def check_duplicates(
        self,
        ctx: RequestContext,
        email: str | None,
        phone: str | None,
        exclude_lead_id: UUID | None = None,
    ) -> Warnings:
        """LEAD-07: another non-archived lead or contact with the same email (ignoring
        case) or normalized phone. Hidden matches are only counted (D9)."""
        point = ContactPoint(email=email, phone_e164=self._phone(ctx, phone))
        if point.email is None and point.phone_e164 is None:
            return []
        matches = await self._lead_matches(ctx, point, exclude_lead_id)
        matches += await self._contacts.duplicate_matches(ctx, point)
        visible = [m for m in matches if m.visible]
        return possible_duplicate(visible, len(matches) - len(visible))

    @read_only
    async def link(self, ctx: RequestContext, lead_id: UUID) -> RecordLink:
        record = await self._repo.get(self._policy.scope_for(ctx), lead_id)
        if record is not None:
            return RecordLink(
                type=RecordType.LEAD,
                id=record.id,
                label=record.full_name,
                visible=True,
                archived=record.archived_at is not None,
            )
        # VIS-09: a linked record the caller cannot see is still named, and nothing more.
        hidden = await self._repo.label_of(
            self._policy.org_scope(ctx, OrgScopePurpose.LINKED_RECORD_LABEL), lead_id
        )
        if hidden is None:
            raise NotFound(NOT_FOUND)
        return RecordLink(
            type=RecordType.LEAD,
            id=hidden.id,
            label=hidden.label,
            visible=False,
            archived=hidden.archived,
        )

    @read_only
    async def lead_link(self, ctx: RequestContext, lead_id: UUID) -> RecordLink:
        """``LeadReferencePort`` of sales."""
        return await self.link(ctx, lead_id)

    async def require_linkable_lead(
        self, ctx: RequestContext, lead_id: UUID, field: str
    ) -> RecordLink:
        # FOR SHARE (LLD 2.7.1): an archive waits for this link, or this reads its result.
        record = await self._repo.get(self._policy.scope_for(ctx), lead_id, for_share=True)
        if record is None:
            raise not_found_field(field, "lead")
        if record.archived_at is not None:
            raise linked_archived(field)
        return RecordLink(
            type=RecordType.LEAD, id=record.id, label=record.full_name, visible=True, archived=False
        )

    @read_only
    async def owner_of(self, ctx: RequestContext, lead_id: UUID) -> UUID | None:
        record = await self._repo.get(self._policy.scope_for(ctx), lead_id)
        if record is None:
            raise NotFound(NOT_FOUND)
        return record.owner_id

    # ------------------------------------------------------------------ writes
    async def _creation_owner(self, ctx: RequestContext, data: LeadCreate) -> UUID | None:
        """LEAD-01: the creator; an Org Admin may choose another active user or leave the
        lead unassigned (``owner_id: null`` sent explicitly)."""
        if "owner_id" not in data.model_fields_set or data.owner_id == ctx.user_id:
            return ctx.user_id
        if ctx.role is not Role.ORG_ADMIN:
            raise PermissionDenied("Only an Org Admin may choose another owner.")
        if data.owner_id is not None:
            await self._directory.assert_can_assign_to(ctx, data.owner_id, field=OWNER_FIELD)
        return data.owner_id

    async def create(self, ctx: RequestContext, data: LeadCreate) -> tuple[LeadView, Warnings]:
        ctx.require(Permission.RECORD_CREATE)
        _email_or_phone(data.email, data.phone)
        owner = await self._creation_owner(ctx, data)  # users before records (LLD 3.9.1)
        await self._check_customer(ctx, data.customer_id)
        now = self._clock.now()
        record = LeadRecord(
            organization_id=ctx.organization_id,
            id=new_id(),
            first_name=data.first_name,
            last_name=data.last_name,
            email=data.email,
            phone_raw=data.phone,
            phone_e164=self._phone(ctx, data.phone),
            customer_id=data.customer_id,
            company_name=data.company_name,
            job_title=data.job_title,
            source=data.source,
            industry=data.industry,
            company_size=data.company_size,
            estimated_budget=data.estimated_budget,
            requirements=data.requirements,
            timeline=data.timeline,
            decision_maker=data.decision_maker,
            notes=data.notes,
            status=LeadStatus.NEW,  # FRD 3.5: default New
            lost_reason=None,
            owner_id=owner,
            created_by=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        warnings = await self.check_duplicates(ctx, record.email, record.phone_raw)
        await self._repo.add(self._policy.scope_for(ctx), record)
        await self._audit_change(ctx, record.id, AuditAction.CREATED)
        await self._events.publish(
            ctx,
            LeadCreated(
                organization_id=ctx.organization_id,
                occurred_at=now,
                actor_user_id=ctx.user_id,
                lead_id=record.id,
            ),
        )
        return await self._view(ctx, record), warnings

    async def update(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        data: LeadUpdate,
        expected_updated_at: datetime,
    ) -> tuple[LeadView, Warnings]:
        record = await self._visible(ctx, lead_id, lock=True)
        self._changeable(ctx, record)
        require_edit(ctx, record.owner_id)
        require_fresh(record.updated_at, expected_updated_at)
        changes = data.changes()
        if "customer_id" in changes and changes["customer_id"] != record.customer_id:
            await self._check_customer(ctx, changes["customer_id"])
        if "phone" in changes:
            phone = changes.pop("phone")
            changes["phone_raw"] = phone
            changes["phone_e164"] = self._phone(ctx, phone)
        before = {k: getattr(record, k) for k in changes}
        changed = dataclasses.replace(record, **changes, updated_at=self._clock.now())
        _email_or_phone(changed.email, changed.phone_raw)
        warnings = await self.check_duplicates(ctx, changed.email, changed.phone_raw, changed.id)
        await self._repo.save(self._policy.scope_for(ctx), changed)
        await self._audit_change(ctx, record.id, AuditAction.UPDATED, before, changes)
        return await self._view(ctx, changed), warnings

    async def assign(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        owner_id: UUID | None,
        expected_updated_at: datetime,
    ) -> LeadView:
        record = await self._visible(ctx, lead_id)  # 404 before any permission check (A3)
        ctx.require(Permission.RECORD_ASSIGN)
        self._check_assign(ctx, record, owner_id, expected_updated_at)
        if owner_id is not None:
            await self._directory.assert_can_assign_to(ctx, owner_id, field=OWNER_FIELD)
        # Users are locked before records (LLD 3.9.1), so the lead is validated again here:
        # two executives claiming the same lead cannot both succeed.
        record = await self._visible(ctx, lead_id, lock=True)
        self._check_assign(ctx, record, owner_id, expected_updated_at)
        return await self._view(ctx, await self._set_owner(ctx, record, owner_id))

    def _check_assign(
        self, ctx: RequestContext, record: LeadRecord, owner_id: UUID | None, expected: datetime
    ) -> None:
        """LEAD-04: Org Admin anyone or null (D3-21); Manager self or team; Executive claims."""
        self._changeable(ctx, record)
        require_fresh(record.updated_at, expected)
        if ctx.role is Role.SALES_EXECUTIVE and not (
            record.owner_id is None and owner_id == ctx.user_id
        ):
            raise PermissionDenied("Executives can only claim unassigned leads.")
        self._check_unassign(ctx, owner_id)

    def _check_unassign(self, ctx: RequestContext, owner_id: UUID | None) -> None:
        if owner_id is None and ctx.role is not Role.ORG_ADMIN:
            raise PermissionDenied("Only an Org Admin may unassign a lead.")

    async def _set_owner(
        self, ctx: RequestContext, record: LeadRecord, owner_id: UUID | None
    ) -> LeadRecord:
        """Save, audit and publish. The lead and the new owner are already checked."""
        if owner_id == record.owner_id:
            return record
        changed = dataclasses.replace(record, owner_id=owner_id, updated_at=self._clock.now())
        await self._repo.save(self._policy.scope_for(ctx), changed)
        ids = frozenset(u for u in (record.owner_id, owner_id) if u is not None)
        names = await self._directory.names(ctx, ids)
        await self._audit_change(
            ctx,
            record.id,
            AuditAction.ASSIGNED,
            {"owner": names.get(record.owner_id) if record.owner_id else None},
            {"owner": names.get(owner_id) if owner_id else None},
        )
        await self._events.publish(
            ctx,
            LeadOwnerChanged(
                organization_id=ctx.organization_id,
                occurred_at=changed.updated_at,
                actor_user_id=ctx.user_id,
                lead_id=record.id,
                previous_owner_id=record.owner_id,
                new_owner_id=owner_id,
            ),
        )
        return changed

    async def change_status(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        status: LeadStatus,
        lost_reason: str | None,
        expected_updated_at: datetime,
    ) -> LeadView:
        record = await self._visible(ctx, lead_id, lock=True)
        self._changeable(ctx, record)
        require_edit(ctx, record.owner_id)
        require_fresh(record.updated_at, expected_updated_at)
        return await self._view(ctx, await self._set_status(ctx, record, status, lost_reason))

    async def _set_status(
        self, ctx: RequestContext, record: LeadRecord, status: LeadStatus, lost_reason: str | None
    ) -> LeadRecord:
        check_status_change(record.status, status, lost_reason)
        # OQ-10: a lead leaving Lost keeps its lost reason (history is in the audit trail).
        changed = dataclasses.replace(
            record,
            status=status,
            lost_reason=lost_reason if status is LeadStatus.LOST else record.lost_reason,
            updated_at=self._clock.now(),
        )
        await self._repo.save(self._policy.scope_for(ctx), changed)
        before: dict[str, object] = {"status": record.status}
        after: dict[str, object] = {"status": status}
        if changed.lost_reason != record.lost_reason:
            before["lost_reason"] = record.lost_reason
            after["lost_reason"] = changed.lost_reason
        await self._audit_change(ctx, record.id, AuditAction.STATUS_CHANGED, before, after)
        return changed

    async def bulk_update(
        self, ctx: RequestContext, ids: Sequence[UUID], change: BulkLeadChange
    ) -> BulkResult:
        """LEAD-API-09, in the order of LLD 3.8.7: caller (D3-43), target, leads, validation
        under the locks, writes. Every check of a lead runs before its first write, so a
        skipped lead leaves nothing behind (D3-38: there are no savepoints)."""
        assigning = change.action is BulkLeadAction.ASSIGN
        ctx.require(Permission.RECORD_ASSIGN if assigning else Permission.RECORD_EDIT)
        if ctx.role not in (Role.ORG_ADMIN, Role.SALES_MANAGER):
            raise PermissionDenied("Only Org Admins and Managers change leads in bulk.")
        _bulk_ids(ids)
        if assigning:
            self._check_unassign(ctx, change.owner_id)
        target = change.owner_id
        await self._directory.assert_context_current(
            ctx, frozenset({target}) if target is not None else frozenset()
        )
        if target is not None:
            await self._directory.assert_can_assign_to(ctx, target, field=OWNER_FIELD)
        locked = {r.id: r for r in await self._repo.lock_many(self._policy.scope_for(ctx), ids)}
        errors: dict[UUID, str] = {}
        for lead_id in ids:
            try:
                await self._bulk_one(ctx, locked.get(lead_id), change)
            except (Conflict, NotFound, PermissionDenied, ValidationFailed) as error:
                errors[lead_id] = _bulk_code(error)
        return BulkResult(
            results=[
                BulkLeadResult(
                    lead_id=lead_id,
                    outcome=BulkOutcome.FAILED if lead_id in errors else BulkOutcome.UPDATED,
                    error_code=errors.get(lead_id),
                )
                for lead_id in ids
            ],
            updated=len(ids) - len(errors),
            failed=len(errors),
        )

    async def _bulk_one(
        self, ctx: RequestContext, record: LeadRecord | None, change: BulkLeadChange
    ) -> None:
        if record is None:
            raise NotFound(NOT_FOUND)
        self._changeable(ctx, record)
        if change.status is None:
            await self._set_owner(ctx, record, change.owner_id)
        else:
            require_edit(ctx, record.owner_id)
            await self._set_status(ctx, record, change.status, change.lost_reason)

    async def reassign_owned(
        self, ctx: RequestContext, from_user_id: UUID, to_user_id: UUID
    ) -> int:
        ctx.require(Permission.ORG_ADMINISTER)
        scope = self._policy.scope_for(ctx)
        owned = [r.id for r in await self._repo.visible(scope) if r.owner_id == from_user_id]
        moved = 0
        for record in await self._repo.lock_many(scope, owned):
            if (
                record.owner_id == from_user_id
                and record.archived_at is None
                and record.status is not LeadStatus.CONVERTED
            ):
                await self._set_owner(ctx, record, to_user_id)
                moved += 1
        return moved

    async def convert(
        self, ctx: RequestContext, lead_id: UUID, data: ConversionRequest
    ) -> ConversionResult:
        record = await self._visible(ctx, lead_id, lock=True)
        ctx.require(Permission.LEAD_CONVERT)
        self._changeable(ctx, record)
        require_edit(ctx, record.owner_id)
        require_fresh(record.updated_at, data.expected_updated_at)
        if record.status is not LeadStatus.QUALIFIED:
            raise InvalidTransition("Only a Qualified lead can be converted.")  # LEAD-10
        owner = record.owner_id or ctx.user_id  # LEAD-13
        warnings: Warnings = []

        # 1. Customer.
        customer_id: UUID | None
        match data.customer.action:
            case CustomerAction.USE_LEAD_CUSTOMER:
                if record.customer_id is None:
                    raise ValidationFailed(
                        "The lead has no customer.",
                        details=[
                            ErrorDetail(
                                "body.customer.action",
                                "invalid_choice",
                                "This lead has no linked customer.",
                            )
                        ],
                    )
                customer_id = record.customer_id
                await self._customers.require_linkable(ctx, customer_id, "body.customer.action")
            case CustomerAction.LINK:
                customer_id = _given(data.customer.customer_id)
                await self._customers.require_linkable(
                    ctx, customer_id, "body.customer.customer_id"
                )
            case CustomerAction.CREATE:
                new_customer, found = await self._customers.create(
                    ctx, _given(data.customer.new), owner_id=owner
                )
                customer_id = new_customer.id
                warnings += found
            case CustomerAction.NONE:
                customer_id = None

        # 2. Contact (required).
        if data.contact.action is ContactAction.LINK:
            contact_id = _given(data.contact.contact_id)
            await self._contacts.require_linkable(ctx, contact_id, "body.contact.contact_id")
        else:
            new_data: ContactCreate = _given(data.contact.new).model_copy(
                update={"customer_id": customer_id}
            )
            new_contact, found = await self._contacts.create(ctx, new_data, owner_id=owner)
            contact_id = new_contact.id
            warnings += found

        # 3. Optional opportunity, with the lead as its associated lead.
        opportunity_id: UUID | None = None
        o = data.opportunity
        if o.create:
            opportunity = await self._opportunities.create(
                ctx,
                OpportunityCreate(
                    name=_given(o.name),
                    customer_id=customer_id,
                    primary_contact_id=contact_id,
                    associated_lead_id=record.id,
                    value=_given(o.value),
                    stage_id=_given(o.stage_id),
                    expected_close_date=_given(o.expected_close_date),
                    lost_reason=o.lost_reason,
                ),
                owner_id=owner,
            )
            opportunity_id = opportunity.id

        # 4. The lead becomes Converted and read-only (LEAD-14).
        now = self._clock.now()
        changed = dataclasses.replace(
            record,
            status=LeadStatus.CONVERTED,
            converted_customer_id=customer_id,
            converted_contact_id=contact_id,
            converted_opportunity_id=opportunity_id,
            converted_at=now,
            converted_by=ctx.user_id,
            updated_at=now,
        )
        await self._repo.save(self._policy.scope_for(ctx), changed)
        await self._audit_change(
            ctx,
            record.id,
            AuditAction.CONVERTED,
            {"status": record.status},
            {"status": LeadStatus.CONVERTED},
        )
        customer_link = await self._link(ctx, RecordType.CUSTOMER, customer_id)
        contact_link = await self._contacts.link(ctx, contact_id)
        return ConversionResult(
            lead=await self._view(ctx, changed),
            customer=customer_link,
            contact=contact_link,
            opportunity=await self._link(ctx, RecordType.OPPORTUNITY, opportunity_id),
            warnings=warnings,
        )

    async def _set_archived(self, ctx: RequestContext, lead_id: UUID, *, archive: bool) -> LeadView:
        scope = self._policy.scope_for(ctx)
        record = await self._repo.get(scope, lead_id, for_update=True)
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
        await self._audit_change(
            ctx, record.id, AuditAction.ARCHIVED if archive else AuditAction.RESTORED
        )
        return await self._view(ctx, changed)

    async def archive(self, ctx: RequestContext, lead_id: UUID) -> LeadView:
        return await self._set_archived(ctx, lead_id, archive=True)

    async def restore(self, ctx: RequestContext, lead_id: UUID) -> LeadView:
        return await self._set_archived(ctx, lead_id, archive=False)
