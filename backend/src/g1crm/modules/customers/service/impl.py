"""Customer and contact services (imported only by composition roots, LLD 1.8.1).

Inside the classes, ``list`` is the LLD method name, so annotations use ``Sequence``.
Every read goes through the caller's ``VisibilityScope``; not visible means not found and is
checked before any permission (VIS-08, A3). Writes are audited (AUD-01).
"""

import dataclasses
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
from g1crm.modules.customers.domain.records import (
    ContactRecord,
    CustomerRecord,
    normalized_name,
    website_domain,
)
from g1crm.modules.customers.repository.port import ContactStore, CustomerStore
from g1crm.modules.customers.service.dtos import (
    ContactAssign,
    ContactCreate,
    ContactFilter,
    ContactPoint,
    ContactSummary,
    ContactUpdate,
    ContactView,
    CustomerAssign,
    CustomerCreate,
    CustomerFilter,
    CustomerSummary,
    CustomerUpdate,
    CustomerView,
)
from g1crm.modules.customers.service.events import ContactOwnerChanged, CustomerOwnerChanged
from g1crm.modules.customers.service.interface import LeadDuplicatePort, OpenOpportunityPort
from g1crm.modules.organization.service import UserDirectory, resolve_creation_owner
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext, Role
from g1crm.shared.envelopes import DuplicateMatch, Warning, possible_duplicate
from g1crm.shared.errors import (
    ErrorDetail,
    NotFound,
    OpenOpportunities,
    PermissionDenied,
    ValidationFailed,
)
from g1crm.shared.events import EventPublisher
from g1crm.shared.ids import new_id
from g1crm.shared.inmemory import sort_and_page
from g1crm.shared.pagination import Page, PageRequest, SortSpec
from g1crm.shared.phone import to_e164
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
from g1crm.shared.records import RecordKey, RecordLink, RecordRef, RecordType, UserRef
from g1crm.shared.search import matches_words
from g1crm.shared.visibility import OrgScopePurpose, VisibilityPolicy, VisibilityScope

CUSTOMER_NOT_FOUND: Final = "Customer not found."
CONTACT_NOT_FOUND: Final = "Contact not found."
CUSTOMER_FIELD: Final = "body.customer_id"

# Module-level aliases: inside the classes ``list`` is the LLD method name.
type Warnings = list[Warning]
type Matches = list[DuplicateMatch]
type History = list[AuditEntryView]


def _refs(names: Mapping[UUID, str], *user_ids: UUID) -> dict[UUID, UserRef]:
    return {u: UserRef(id=u, full_name=names.get(u, "Unknown user")) for u in user_ids}


def _require_reassign(ctx: RequestContext) -> None:
    """CUST-05: Org Admin (anyone) and Manager (within team) reassign; others cannot."""
    ctx.require(Permission.RECORD_ASSIGN)
    if ctx.role not in (Role.ORG_ADMIN, Role.SALES_MANAGER):
        raise PermissionDenied("Only Org Admins and Managers reassign customers and contacts.")


def _email_or_phone(email: str | None, phone: str | None) -> None:
    if email is None and phone is None:
        raise ValidationFailed(
            "Email or phone is required.",
            details=[
                ErrorDetail("body.email", "email_or_phone_required", "Enter an email or a phone.")
            ],
        )


def _split(matches: Sequence[DuplicateMatch]) -> tuple[Matches, int]:
    visible = [m for m in matches if m.visible]
    return visible, len(matches) - len(visible)


class CustomerServiceImpl:
    def __init__(
        self,
        customers: CustomerStore,
        contacts: ContactStore,
        directory: UserDirectory,
        audit: AuditService,
        events: EventPublisher,
        opportunities: OpenOpportunityPort,
        clock: Clock,
        policy: VisibilityPolicy | None = None,
    ) -> None:
        self._customers = customers
        self._contacts = contacts
        self._directory = directory
        self._audit = audit
        self._events = events
        self._opportunities = opportunities
        self._clock = clock
        self._policy = policy or VisibilityPolicy()

    # ------------------------------------------------------------------ reads
    async def _visible(
        self, ctx: RequestContext, customer_id: UUID, *, lock: bool = False
    ) -> CustomerRecord:
        record = await self._customers.get(
            self._policy.scope_for(ctx), customer_id, for_update=lock
        )
        if record is None:
            raise NotFound(CUSTOMER_NOT_FOUND)
        require_readable(ctx, record.archived_at, CUSTOMER_NOT_FOUND)
        return record

    async def _contact_count(self, scope: VisibilityScope, customer_id: UUID) -> int:
        contacts = await self._contacts.visible(scope, include_archived=False)
        return sum(1 for c in contacts if c.customer_id == customer_id)

    async def _view(self, ctx: RequestContext, record: CustomerRecord) -> CustomerView:
        names = await self._directory.names(ctx, frozenset({record.owner_id}))
        return CustomerView(
            id=record.id,
            name=record.name,
            industry=record.industry,
            website=record.website,
            website_domain=record.website_domain,
            business_email=record.business_email,
            phone=record.phone_raw,
            phone_e164=record.phone_e164,
            address=record.address,
            company_size=record.company_size,
            owner=_refs(names, record.owner_id)[record.owner_id],
            notes=record.notes,
            contact_count=await self._contact_count(self._policy.scope_for(ctx), record.id),
            allowed_actions=record_actions(
                ctx, owner_id=record.owner_id, archived=record.archived_at is not None
            ),
            archived=record.archived_at is not None,
            archived_at=record.archived_at,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    @read_only
    async def get(self, ctx: RequestContext, customer_id: UUID) -> CustomerView:
        return await self._view(ctx, await self._visible(ctx, customer_id))

    @read_only
    async def get_ref(self, ctx: RequestContext, customer_id: UUID) -> RecordRef:
        record = await self._visible(ctx, customer_id)
        return RecordRef(record.id, record.owner_id, record.archived_at is not None)

    @read_only
    async def history(self, ctx: RequestContext, customer_id: UUID) -> History:
        await self._visible(ctx, customer_id)
        return list(await self._audit.history(ctx, RecordKey(RecordType.CUSTOMER, customer_id)))

    @read_only
    async def list(
        self, ctx: RequestContext, filters: CustomerFilter, page: PageRequest, sort: SortSpec
    ) -> Page[CustomerSummary]:
        check_archived_filter(ctx, filters.archived)
        scope = self._policy.scope_for(ctx)
        rows = [
            r
            for r in await self._customers.visible(scope)
            if archived_matches(r.archived_at, filters.archived)
            and (not filters.owner_ids or r.owner_id in filters.owner_ids)
            and (filters.industry is None or (r.industry or "").lower() == filters.industry.lower())
            and (not filters.company_sizes or r.company_size in filters.company_sizes)
            and (
                filters.q is None
                or matches_words(filters.q, r.name, r.business_email, r.phone_e164)
            )
        ]
        names = await self._directory.names(ctx, frozenset(r.owner_id for r in rows))
        keys: dict[str, Any] = {
            "name": lambda r: r.name.lower(),
            "created_at": lambda r: r.created_at,
            "owner": lambda r: names.get(r.owner_id, "").lower(),
        }
        items, total = sort_and_page(rows, sort, keys, page)
        summaries = [
            CustomerSummary(
                id=r.id,
                name=r.name,
                industry=r.industry,
                company_size=r.company_size,
                website=r.website,
                phone=r.phone_raw,
                owner=_refs(names, r.owner_id)[r.owner_id],
                contact_count=await self._contact_count(scope, r.id),
                created_at=r.created_at,
                archived=r.archived_at is not None,
            )
            for r in items
        ]
        return Page.of(summaries, page, total)

    @read_only
    async def link(self, ctx: RequestContext, customer_id: UUID) -> RecordLink:
        record = await self._customers.get(self._policy.scope_for(ctx), customer_id)
        if record is not None:
            return RecordLink(
                type=RecordType.CUSTOMER,
                id=record.id,
                label=record.name,
                visible=True,
                archived=record.archived_at is not None,
            )
        # VIS-09: a linked record the caller cannot see is still named, and nothing more.
        hidden = await self._customers.label_of(
            self._policy.org_scope(ctx, OrgScopePurpose.LINKED_RECORD_LABEL), customer_id
        )
        if hidden is None:
            raise NotFound(CUSTOMER_NOT_FOUND)
        return RecordLink(
            type=RecordType.CUSTOMER,
            id=hidden.id,
            label=hidden.label,
            visible=False,
            archived=hidden.archived,
        )

    async def require_linkable(
        self, ctx: RequestContext, customer_id: UUID, field: str
    ) -> RecordLink:
        # FOR SHARE (LLD 2.7.1): an archive waits for this link, or this reads its result.
        record = await self._customers.get(self._policy.scope_for(ctx), customer_id, for_share=True)
        if record is None:
            raise not_found_field(field, "customer")
        if record.archived_at is not None:
            raise linked_archived(field)
        return RecordLink(
            type=RecordType.CUSTOMER, id=record.id, label=record.name, visible=True, archived=False
        )

    @read_only
    async def owner_of(self, ctx: RequestContext, customer_id: UUID) -> UUID | None:
        record = await self._customers.get(self._policy.scope_for(ctx), customer_id)
        if record is None:
            raise NotFound(CUSTOMER_NOT_FOUND)
        return record.owner_id

    @read_only
    async def check_duplicates(
        self,
        ctx: RequestContext,
        name: str | None,
        website: str | None,
        exclude_id: UUID | None = None,
    ) -> Warnings:
        """CUST-04: same name (ignoring case and surrounding spaces) or same website domain."""
        if name is None and website is None:
            return []
        scope = self._policy.scope_for(ctx)
        domain = website_domain(website)
        matches: Matches = []
        candidates = await self._customers.find_duplicates(
            self._policy.org_scope(ctx, OrgScopePurpose.DUPLICATE_CHECK),
            name=name,
            domain=domain,
            exclude_id=exclude_id,
        )
        for r in candidates:
            on = []
            if name is not None and normalized_name(r.name) == normalized_name(name):
                on.append("name")
            if domain is not None and r.website_domain == domain:
                on.append("website")
            if on:
                visible = await self._customers.get(scope, r.id) is not None
                matches.append(
                    DuplicateMatch(
                        type=RecordType.CUSTOMER,
                        id=r.id,
                        label=r.name if visible else "",
                        visible=visible,
                        matched_on=on,
                    )
                )
        return possible_duplicate(*_split(matches))

    # ------------------------------------------------------------------ writes
    async def create(
        self, ctx: RequestContext, data: CustomerCreate, *, owner_id: UUID | None = None
    ) -> tuple[CustomerView, Warnings]:
        ctx.require(Permission.RECORD_CREATE)
        scope = self._policy.scope_for(ctx)
        owner = owner_id or await resolve_creation_owner(ctx, self._directory, data.owner_id)
        now = self._clock.now()
        record = CustomerRecord(
            organization_id=ctx.organization_id,
            id=new_id(),
            name=data.name,
            industry=data.industry,
            website=data.website,
            business_email=data.business_email,
            phone_raw=data.phone,
            phone_e164=to_e164(data.phone, ctx.org.default_country) if data.phone else None,
            address=data.address,
            company_size=data.company_size,
            owner_id=owner,
            notes=data.notes,
            created_by=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        warnings = await self.check_duplicates(ctx, record.name, record.website)
        # The owner is checked above: the creator, or one chosen by an Org Admin or set by
        # conversion (LEAD-13). add() refuses read-only scopes and other organizations.
        await self._customers.add(scope, record)
        await self._audit.record(
            ctx, AuditEntryCreate(RecordKey(RecordType.CUSTOMER, record.id), AuditAction.CREATED)
        )
        return await self._view(ctx, record), warnings

    async def update(
        self,
        ctx: RequestContext,
        customer_id: UUID,
        data: CustomerUpdate,
        expected_updated_at: datetime,
    ) -> tuple[CustomerView, Warnings]:
        scope = self._policy.scope_for(ctx)
        record = await self._visible(ctx, customer_id, lock=True)
        require_changeable(ctx, record.archived_at, CUSTOMER_NOT_FOUND)
        require_edit(ctx, record.owner_id)
        require_fresh(record.updated_at, expected_updated_at)
        changes = data.changes()
        if "phone" in changes:
            phone = changes.pop("phone")
            changes["phone_raw"] = phone
            changes["phone_e164"] = to_e164(phone, ctx.org.default_country) if phone else None
        before = {k: getattr(record, k) for k in changes}
        changed = dataclasses.replace(record, **changes, updated_at=self._clock.now())
        warnings = await self.check_duplicates(ctx, changed.name, changed.website, changed.id)
        await self._customers.save(scope, changed)
        field_changes = diff(before, changes)
        if field_changes:
            await self._audit.record(
                ctx,
                AuditEntryCreate(
                    RecordKey(RecordType.CUSTOMER, record.id), AuditAction.UPDATED, field_changes
                ),
            )
        return await self._view(ctx, changed), warnings

    async def assign(
        self, ctx: RequestContext, customer_id: UUID, data: CustomerAssign
    ) -> CustomerView:
        record = await self._visible(ctx, customer_id)
        require_changeable(ctx, record.archived_at, CUSTOMER_NOT_FOUND)
        _require_reassign(ctx)
        require_fresh(record.updated_at, data.expected_updated_at)
        await self._directory.assert_can_assign_to(ctx, data.owner_id)
        # Users are locked before records (LLD 3.9.1), so the record is validated again here.
        record = await self._visible(ctx, customer_id, lock=True)
        require_changeable(ctx, record.archived_at, CUSTOMER_NOT_FOUND)
        require_fresh(record.updated_at, data.expected_updated_at)
        if data.owner_id == record.owner_id:
            return await self._view(ctx, record)
        changed = await self._set_owner(ctx, record, data.owner_id, cascade=data.reassign_linked)
        return await self._view(ctx, changed)

    async def _set_owner(
        self, ctx: RequestContext, record: CustomerRecord, owner_id: UUID, *, cascade: bool
    ) -> CustomerRecord:
        changed = dataclasses.replace(record, owner_id=owner_id, updated_at=self._clock.now())
        await self._customers.save(self._policy.scope_for(ctx), changed)
        names = await self._directory.names(ctx, frozenset({record.owner_id, owner_id}))
        await self._audit.record(
            ctx,
            AuditEntryCreate(
                RecordKey(RecordType.CUSTOMER, record.id),
                AuditAction.ASSIGNED,
                diff({"owner": names[record.owner_id]}, {"owner": names[owner_id]}),
            ),
        )
        await self._events.publish(
            ctx,
            CustomerOwnerChanged(
                organization_id=ctx.organization_id,
                occurred_at=changed.updated_at,
                actor_user_id=ctx.user_id,
                customer_id=record.id,
                previous_owner_id=record.owner_id,
                new_owner_id=owner_id,
                cascade=cascade,
            ),
        )
        return changed

    async def reassign_owned(
        self, ctx: RequestContext, from_user_id: UUID, to_user_id: UUID
    ) -> int:
        """ORG-04 handler step. No cascade: contacts and opportunities move by themselves,
        when the Org Admin asked for them."""
        ctx.require(Permission.ORG_ADMINISTER)
        scope = self._policy.scope_for(ctx)
        owned = [r.id for r in await self._customers.visible(scope) if r.owner_id == from_user_id]
        moved = 0
        for record in await self._customers.lock_many(scope, owned):
            if record.owner_id == from_user_id and record.archived_at is None:
                await self._set_owner(ctx, record, to_user_id, cascade=False)
                moved += 1
        return moved

    async def _set_archived(
        self, ctx: RequestContext, customer_id: UUID, *, archive: bool
    ) -> CustomerView:
        scope = self._policy.scope_for(ctx)
        record = await self._customers.get(scope, customer_id, for_update=True)
        if record is None:
            raise NotFound(CUSTOMER_NOT_FOUND)
        require_archive_change(ctx, record.archived_at, archive=archive)
        if archive and await self._opportunities.has_open_for_customer(ctx, customer_id):
            raise OpenOpportunities("The customer has opportunities in an Open stage.")  # AUD-11
        now = self._clock.now()
        changed = dataclasses.replace(
            record,
            archived_at=now if archive else None,
            archived_by=ctx.user_id if archive else None,
            updated_at=now,
        )
        await self._customers.save(scope, changed)
        await self._audit.record(
            ctx,
            AuditEntryCreate(
                RecordKey(RecordType.CUSTOMER, record.id),
                AuditAction.ARCHIVED if archive else AuditAction.RESTORED,
            ),
        )
        return await self._view(ctx, changed)

    async def archive(self, ctx: RequestContext, customer_id: UUID) -> CustomerView:
        return await self._set_archived(ctx, customer_id, archive=True)

    async def restore(self, ctx: RequestContext, customer_id: UUID) -> CustomerView:
        return await self._set_archived(ctx, customer_id, archive=False)


class ContactServiceImpl:
    def __init__(
        self,
        contacts: ContactStore,
        customers: CustomerStore,
        customer_service: CustomerServiceImpl,
        directory: UserDirectory,
        audit: AuditService,
        leads: LeadDuplicatePort,
        opportunities: OpenOpportunityPort,
        events: EventPublisher,
        clock: Clock,
        policy: VisibilityPolicy | None = None,
    ) -> None:
        self._events = events
        self._contacts = contacts
        self._customers = customers
        self._customer_service = customer_service
        self._directory = directory
        self._audit = audit
        self._leads = leads
        self._opportunities = opportunities
        self._clock = clock
        self._policy = policy or VisibilityPolicy()

    # ------------------------------------------------------------------ reads
    async def _visible(
        self, ctx: RequestContext, contact_id: UUID, *, lock: bool = False
    ) -> ContactRecord:
        record = await self._contacts.get(self._policy.scope_for(ctx), contact_id, for_update=lock)
        if record is None:
            raise NotFound(CONTACT_NOT_FOUND)
        require_readable(ctx, record.archived_at, CONTACT_NOT_FOUND)
        return record

    async def _customer_link(
        self, ctx: RequestContext, customer_id: UUID | None
    ) -> RecordLink | None:
        return await self._customer_service.link(ctx, customer_id) if customer_id else None

    async def _view(self, ctx: RequestContext, record: ContactRecord) -> ContactView:
        names = await self._directory.names(ctx, frozenset({record.owner_id}))
        return ContactView(
            id=record.id,
            first_name=record.first_name,
            last_name=record.last_name,
            email=record.email,
            phone=record.phone_raw,
            phone_e164=record.phone_e164,
            designation=record.designation,
            customer=await self._customer_link(ctx, record.customer_id),
            owner=_refs(names, record.owner_id)[record.owner_id],
            notes=record.notes,
            allowed_actions=record_actions(
                ctx, owner_id=record.owner_id, archived=record.archived_at is not None
            ),
            archived=record.archived_at is not None,
            archived_at=record.archived_at,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    @read_only
    async def get(self, ctx: RequestContext, contact_id: UUID) -> ContactView:
        return await self._view(ctx, await self._visible(ctx, contact_id))

    @read_only
    async def get_ref(self, ctx: RequestContext, contact_id: UUID) -> RecordRef:
        record = await self._visible(ctx, contact_id)
        return RecordRef(record.id, record.owner_id, record.archived_at is not None)

    @read_only
    async def history(self, ctx: RequestContext, contact_id: UUID) -> History:
        await self._visible(ctx, contact_id)
        return list(await self._audit.history(ctx, RecordKey(RecordType.CONTACT, contact_id)))

    @read_only
    async def list(
        self, ctx: RequestContext, filters: ContactFilter, page: PageRequest, sort: SortSpec
    ) -> Page[ContactSummary]:
        check_archived_filter(ctx, filters.archived)
        scope = self._policy.scope_for(ctx)
        rows = [
            r
            for r in await self._contacts.visible(scope)
            if archived_matches(r.archived_at, filters.archived)
            and (not filters.owner_ids or r.owner_id in filters.owner_ids)
            and (filters.customer_id is None or r.customer_id == filters.customer_id)
            and (not filters.individual_only or r.customer_id is None)
            and (filters.q is None or matches_words(filters.q, r.full_name, r.email, r.phone_e164))
        ]
        names = await self._directory.names(ctx, frozenset(r.owner_id for r in rows))
        keys: dict[str, Any] = {
            "name": lambda r: (r.last_name.lower(), r.first_name.lower()),
            "created_at": lambda r: r.created_at,
            "owner": lambda r: names.get(r.owner_id, "").lower(),
        }
        items, total = sort_and_page(rows, sort, keys, page)
        summaries = [
            ContactSummary(
                id=r.id,
                first_name=r.first_name,
                last_name=r.last_name,
                email=r.email,
                phone=r.phone_raw,
                designation=r.designation,
                customer=await self._customer_link(ctx, r.customer_id),
                owner=_refs(names, r.owner_id)[r.owner_id],
                created_at=r.created_at,
                archived=r.archived_at is not None,
            )
            for r in items
        ]
        return Page.of(summaries, page, total)

    @read_only
    async def link(self, ctx: RequestContext, contact_id: UUID) -> RecordLink:
        record = await self._contacts.get(self._policy.scope_for(ctx), contact_id)
        if record is not None:
            return RecordLink(
                type=RecordType.CONTACT,
                id=record.id,
                label=record.full_name,
                visible=True,
                archived=record.archived_at is not None,
            )
        # VIS-09: a linked record the caller cannot see is still named, and nothing more.
        hidden = await self._contacts.label_of(
            self._policy.org_scope(ctx, OrgScopePurpose.LINKED_RECORD_LABEL), contact_id
        )
        if hidden is None:
            raise NotFound(CONTACT_NOT_FOUND)
        return RecordLink(
            type=RecordType.CONTACT,
            id=hidden.id,
            label=hidden.label,
            visible=False,
            archived=hidden.archived,
        )

    async def require_linkable(
        self, ctx: RequestContext, contact_id: UUID, field: str
    ) -> RecordLink:
        # FOR SHARE (LLD 2.7.1): an archive waits for this link, or this reads its result.
        record = await self._contacts.get(self._policy.scope_for(ctx), contact_id, for_share=True)
        if record is None:
            raise not_found_field(field, "contact")
        if record.archived_at is not None:
            raise linked_archived(field)
        return RecordLink(
            type=RecordType.CONTACT,
            id=record.id,
            label=record.full_name,
            visible=True,
            archived=False,
        )

    async def belongs_to_customer(
        self, ctx: RequestContext, contact_id: UUID, customer_id: UUID
    ) -> bool:
        return await self._contacts.belongs_to_customer(
            self._policy.org_scope(ctx, OrgScopePurpose.LINKED_RECORD_INTEGRITY),
            contact_id,
            customer_id,
        )

    @read_only
    async def owner_of(self, ctx: RequestContext, contact_id: UUID) -> UUID | None:
        record = await self._contacts.get(self._policy.scope_for(ctx), contact_id)
        if record is None:
            raise NotFound(CONTACT_NOT_FOUND)
        return record.owner_id

    @read_only
    async def duplicate_matches(
        self, ctx: RequestContext, point: ContactPoint, exclude_contact_id: UUID | None = None
    ) -> Matches:
        scope = self._policy.scope_for(ctx)
        email = point.email.lower() if point.email else None
        matches: Matches = []
        candidates = await self._contacts.find_duplicates(
            self._policy.org_scope(ctx, OrgScopePurpose.DUPLICATE_CHECK),
            email=email,
            phone_e164=point.phone_e164,
            exclude_id=exclude_contact_id,
        )
        for r in candidates:
            on = []
            if email is not None and (r.email or "").lower() == email:
                on.append("email")
            if point.phone_e164 is not None and r.phone_e164 == point.phone_e164:
                on.append("phone")
            if on:
                visible = await self._contacts.get(scope, r.id) is not None
                matches.append(
                    DuplicateMatch(
                        type=RecordType.CONTACT,
                        id=r.id,
                        label=r.full_name if visible else "",
                        visible=visible,
                        matched_on=on,
                    )
                )
        return matches

    @read_only
    async def check_duplicates(
        self, ctx: RequestContext, email: str | None, phone: str | None, exclude_id: UUID | None
    ) -> Warnings:
        point = ContactPoint(
            email=email, phone_e164=to_e164(phone, ctx.org.default_country) if phone else None
        )
        if point.email is None and point.phone_e164 is None:
            return []
        matches = await self.duplicate_matches(ctx, point, exclude_id)
        matches += await self._leads.duplicate_matches(ctx, point)
        return possible_duplicate(*_split(matches))

    # ------------------------------------------------------------------ writes
    async def _check_customer(self, ctx: RequestContext, customer_id: UUID | None) -> None:
        if customer_id is not None:
            await self._customer_service.require_linkable(ctx, customer_id, CUSTOMER_FIELD)

    async def create(
        self, ctx: RequestContext, data: ContactCreate, *, owner_id: UUID | None = None
    ) -> tuple[ContactView, Warnings]:
        ctx.require(Permission.RECORD_CREATE)
        _email_or_phone(data.email, data.phone)
        # Users are locked before records (LLD 3.9.1).
        owner = owner_id or await resolve_creation_owner(ctx, self._directory, data.owner_id)
        await self._check_customer(ctx, data.customer_id)
        now = self._clock.now()
        record = ContactRecord(
            organization_id=ctx.organization_id,
            id=new_id(),
            first_name=data.first_name,
            last_name=data.last_name,
            email=data.email,
            phone_raw=data.phone,
            phone_e164=to_e164(data.phone, ctx.org.default_country) if data.phone else None,
            designation=data.designation,
            customer_id=data.customer_id,
            owner_id=owner,
            notes=data.notes,
            created_by=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        warnings = await self.check_duplicates(ctx, record.email, record.phone_raw, None)
        # The owner is checked above: the creator, or one chosen by an Org Admin or set by
        # conversion (LEAD-13). add() refuses read-only scopes and other organizations.
        await self._contacts.add(self._policy.scope_for(ctx), record)
        await self._audit.record(
            ctx, AuditEntryCreate(RecordKey(RecordType.CONTACT, record.id), AuditAction.CREATED)
        )
        return await self._view(ctx, record), warnings

    async def _editable(
        self,
        ctx: RequestContext,
        contact_id: UUID,
        expected_updated_at: datetime,
        *,
        lock: bool = False,
    ) -> ContactRecord:
        record = await self._visible(ctx, contact_id, lock=lock)
        require_changeable(ctx, record.archived_at, CONTACT_NOT_FOUND)
        require_edit(ctx, record.owner_id)
        require_fresh(record.updated_at, expected_updated_at)
        return record

    async def update(
        self,
        ctx: RequestContext,
        contact_id: UUID,
        data: ContactUpdate,
        expected_updated_at: datetime,
    ) -> tuple[ContactView, Warnings]:
        scope = self._policy.scope_for(ctx)
        changes = data.changes()
        if changes.get("customer_id") is not None:
            # A customer is locked before its contacts (LLD 3.9.1): validate, lock the new
            # customer, then lock the contact and validate it again.
            record = await self._editable(ctx, contact_id, expected_updated_at)
            if changes["customer_id"] != record.customer_id:
                await self._check_customer(ctx, changes["customer_id"])
        record = await self._editable(ctx, contact_id, expected_updated_at, lock=True)
        if "customer_id" in changes and changes["customer_id"] != record.customer_id:
            if await self._opportunities.contact_used_with_other_customer(
                ctx, record.id, changes["customer_id"]
            ):
                raise ValidationFailed(
                    "The contact is the primary contact of an opportunity of another customer.",
                    details=[
                        ErrorDetail(
                            CUSTOMER_FIELD,
                            "contact_in_use_by_opportunity",
                            "This contact is the primary contact of an opportunity of "
                            "another customer.",
                        )
                    ],
                )
        if "phone" in changes:
            phone = changes.pop("phone")
            changes["phone_raw"] = phone
            changes["phone_e164"] = to_e164(phone, ctx.org.default_country) if phone else None
        before = {k: getattr(record, k) for k in changes}
        changed = dataclasses.replace(record, **changes, updated_at=self._clock.now())
        _email_or_phone(changed.email, changed.phone_raw)
        warnings = await self.check_duplicates(ctx, changed.email, changed.phone_raw, changed.id)
        await self._contacts.save(scope, changed)
        field_changes = diff(before, changes)
        if field_changes:
            await self._audit.record(
                ctx,
                AuditEntryCreate(
                    RecordKey(RecordType.CONTACT, record.id), AuditAction.UPDATED, field_changes
                ),
            )
        return await self._view(ctx, changed), warnings

    async def assign(
        self, ctx: RequestContext, contact_id: UUID, data: ContactAssign
    ) -> ContactView:
        record = await self._visible(ctx, contact_id)
        require_changeable(ctx, record.archived_at, CONTACT_NOT_FOUND)
        _require_reassign(ctx)
        require_fresh(record.updated_at, data.expected_updated_at)
        await self._directory.assert_can_assign_to(ctx, data.owner_id)
        # Users are locked before records (LLD 3.9.1), so the record is validated again here.
        record = await self._visible(ctx, contact_id, lock=True)
        require_changeable(ctx, record.archived_at, CONTACT_NOT_FOUND)
        require_fresh(record.updated_at, data.expected_updated_at)
        if data.owner_id == record.owner_id:
            return await self._view(ctx, record)
        changed = await self._set_owner(ctx, record, data.owner_id)
        return await self._view(ctx, changed)

    async def _owner_changed(
        self, ctx: RequestContext, record: ContactRecord, owner_id: UUID, at: datetime
    ) -> None:
        """Audit and publish a change of owner that is already saved."""
        names = await self._directory.names(ctx, frozenset({record.owner_id, owner_id}))
        await self._audit.record(
            ctx,
            AuditEntryCreate(
                RecordKey(RecordType.CONTACT, record.id),
                AuditAction.ASSIGNED,
                diff({"owner": names[record.owner_id]}, {"owner": names[owner_id]}),
            ),
        )
        await self._events.publish(
            ctx,
            ContactOwnerChanged(
                organization_id=ctx.organization_id,
                occurred_at=at,
                actor_user_id=ctx.user_id,
                contact_id=record.id,
                previous_owner_id=record.owner_id,
                new_owner_id=owner_id,
            ),
        )

    async def _set_owner(
        self, ctx: RequestContext, record: ContactRecord, owner_id: UUID
    ) -> ContactRecord:
        changed = dataclasses.replace(record, owner_id=owner_id, updated_at=self._clock.now())
        await self._contacts.save(self._policy.scope_for(ctx), changed)
        await self._owner_changed(ctx, record, owner_id, changed.updated_at)
        return changed

    async def reassign_owned(
        self, ctx: RequestContext, from_user_id: UUID, to_user_id: UUID
    ) -> int:
        """ORG-04 handler step: the user's contacts that are not archived."""
        ctx.require(Permission.ORG_ADMINISTER)
        scope = self._policy.scope_for(ctx)
        owned = [r.id for r in await self._contacts.visible(scope) if r.owner_id == from_user_id]
        moved = 0
        for record in await self._contacts.lock_many(scope, owned):
            if record.owner_id == from_user_id and record.archived_at is None:
                await self._set_owner(ctx, record, to_user_id)
                moved += 1
        return moved

    async def _set_archived(
        self, ctx: RequestContext, contact_id: UUID, *, archive: bool
    ) -> ContactView:
        scope = self._policy.scope_for(ctx)
        record = await self._contacts.get(scope, contact_id, for_update=True)
        if record is None:
            raise NotFound(CONTACT_NOT_FOUND)
        require_archive_change(ctx, record.archived_at, archive=archive)
        now = self._clock.now()
        changed = dataclasses.replace(
            record,
            archived_at=now if archive else None,
            archived_by=ctx.user_id if archive else None,
            updated_at=now,
        )
        await self._contacts.save(scope, changed)
        await self._audit.record(
            ctx,
            AuditEntryCreate(
                RecordKey(RecordType.CONTACT, record.id),
                AuditAction.ARCHIVED if archive else AuditAction.RESTORED,
            ),
        )
        return await self._view(ctx, changed)

    async def archive(self, ctx: RequestContext, contact_id: UUID) -> ContactView:
        return await self._set_archived(ctx, contact_id, archive=True)

    async def restore(self, ctx: RequestContext, contact_id: UUID) -> ContactView:
        return await self._set_archived(ctx, contact_id, archive=False)

    async def reassign_for_customer(
        self,
        ctx: RequestContext,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
    ) -> int:
        """CUST-07 handler step: only contacts that had the previous owner move. Whoever may
        reassign the customer sees every record of that owner, so their own scope is enough."""
        _require_reassign(ctx)
        moved = 0
        now = self._clock.now()
        for record in await self._contacts.reassign_owner(
            self._policy.scope_for(ctx), customer_id, previous_owner_id, new_owner_id, now
        ):
            await self._owner_changed(ctx, record, new_owner_id, now)
            moved += 1
        return moved
