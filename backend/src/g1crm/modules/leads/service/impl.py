"""``LeadServiceImpl`` (imported only by composition roots, LLD 1.8.1).

Inside the class, ``list`` is the LLD method name, so annotations use ``Sequence``.

Business rules live here and in ``domain``; routers stay thin (LLD 3.1 A5). Every read and
write goes through the caller's ``VisibilityScope`` (LLD 1.6). Not visible means not found
(VIS-08): visibility is checked before any permission on the record (A3).

Not yet implemented (later phases): audit entries, domain events, duplicate warnings,
optimistic concurrency (``expected_updated_at``), conversion and AI scoring.
"""

import dataclasses
from collections.abc import Iterable, Sequence
from typing import Final
from uuid import UUID

from g1crm.modules.leads.domain.status import LeadStatus, check_status_change
from g1crm.modules.leads.repository.port import LeadRecord, LeadRepository
from g1crm.modules.leads.service.dtos import (
    LeadCreate,
    LeadFilter,
    LeadStatusCounts,
    LeadSummary,
    LeadView,
    UserRef,
)
from g1crm.modules.leads.service.interface import OwnerDirectory
from g1crm.shared.clock import Clock
from g1crm.shared.context import Permission, RequestContext, Role
from g1crm.shared.errors import (
    ErrorDetail,
    NotFound,
    PermissionDenied,
    RecordReadOnly,
    ValidationFailed,
)
from g1crm.shared.ids import new_id
from g1crm.shared.pagination import Page, PageRequest
from g1crm.shared.readonly import read_only
from g1crm.shared.visibility import VisibilityPolicy, VisibilityScope

OWNER_FIELD: Final = "body.owner_id"
_NOT_FOUND: Final = "Lead not found."


class LeadServiceImpl:
    def __init__(
        self,
        repository: LeadRepository,
        owners: OwnerDirectory,
        clock: Clock,
        policy: VisibilityPolicy | None = None,
    ) -> None:
        self._repository = repository
        self._owners = owners
        self._clock = clock
        self._policy = policy or VisibilityPolicy()

    # ------------------------------------------------------------------ reads

    @read_only
    async def get(self, ctx: RequestContext, lead_id: UUID) -> LeadView:
        record = await self._visible(self._policy.scope_for(ctx), lead_id)
        return (await self._views(ctx, [record]))[0]

    @read_only
    async def list(
        self, ctx: RequestContext, filters: LeadFilter, page: PageRequest
    ) -> Page[LeadSummary]:
        scope = self._policy.scope_for(ctx)
        records, total = await self._repository.find_page(scope, filters.statuses, page)
        names = await self._names(ctx, records)
        summaries = [
            LeadSummary(
                id=r.id,
                first_name=r.first_name,
                last_name=r.last_name,
                company_name=r.company_name,
                status=r.status,
                owner=_owner(r.owner_id, names),
                created_at=r.created_at,
            )
            for r in records
        ]
        return Page.of(summaries, page, total)

    @read_only
    async def status_counts(self, ctx: RequestContext) -> LeadStatusCounts:
        counts = await self._repository.count_by_status(self._policy.scope_for(ctx))
        return LeadStatusCounts(
            total=sum(counts.values()),
            **{status.value: counts.get(status, 0) for status in LeadStatus},
        )

    # ------------------------------------------------------------------ writes

    async def create(self, ctx: RequestContext, data: LeadCreate) -> LeadView:
        ctx.require(Permission.RECORD_CREATE)
        scope = self._policy.scope_for(ctx)
        if data.email is None and data.phone is None:
            raise ValidationFailed(
                "Email or phone is required.",
                details=[
                    ErrorDetail(
                        "body.email", "email_or_phone_required", "Enter an email or a phone."
                    )
                ],
            )
        if data.owner_id is not None:
            ctx.require(Permission.RECORD_ASSIGN)
            await self._check_owner(ctx, scope, current_owner=None, owner_id=data.owner_id)
        now = self._clock.now()
        record = LeadRecord(
            organization_id=ctx.organization_id,
            id=new_id(),
            first_name=data.first_name,
            last_name=data.last_name,
            email=data.email,
            phone=data.phone,
            company_name=data.company_name,
            source=data.source,
            status=LeadStatus.NEW,  # FRD 3.5: default New
            lost_reason=None,
            owner_id=data.owner_id,
            created_by=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        saved = await self._repository.add(scope, record)
        return (await self._views(ctx, [saved]))[0]

    async def assign(self, ctx: RequestContext, lead_id: UUID, owner_id: UUID | None) -> LeadView:
        scope = self._policy.scope_for(ctx)
        record = await self._visible(scope, lead_id)  # 404 before any permission check (A3)
        ctx.require(Permission.RECORD_ASSIGN)
        if record.status is LeadStatus.CONVERTED:
            raise RecordReadOnly("A converted lead is read-only.")  # LEAD-14
        await self._check_owner(ctx, scope, current_owner=record.owner_id, owner_id=owner_id)
        changed = dataclasses.replace(record, owner_id=owner_id, updated_at=self._clock.now())
        saved = await self._repository.save(scope, changed)
        return (await self._views(ctx, [saved]))[0]

    async def change_status(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        status: LeadStatus,
        lost_reason: str | None = None,
    ) -> LeadView:
        scope = self._policy.scope_for(ctx)
        record = await self._visible(scope, lead_id)
        ctx.require(Permission.RECORD_EDIT)
        if ctx.role is Role.SALES_EXECUTIVE and record.owner_id != ctx.user_id:
            raise PermissionDenied("Executives edit their own leads only.")  # FRD 4.1
        check_status_change(record.status, status, lost_reason)
        changed = dataclasses.replace(
            record,
            status=status,
            lost_reason=lost_reason if status is LeadStatus.LOST else None,
            updated_at=self._clock.now(),
        )
        saved = await self._repository.save(scope, changed)
        return (await self._views(ctx, [saved]))[0]

    # ------------------------------------------------------------------ helpers

    async def _visible(self, scope: VisibilityScope, lead_id: UUID) -> LeadRecord:
        record = await self._repository.get(scope, lead_id)
        if record is None:
            raise NotFound(_NOT_FOUND)
        return record

    async def _check_owner(
        self,
        ctx: RequestContext,
        scope: VisibilityScope,
        *,
        current_owner: UUID | None,
        owner_id: UUID | None,
    ) -> None:
        """LEAD-04: Org Admin: anyone active; Manager: within the team; Executive: claim."""
        if ctx.role is Role.SALES_EXECUTIVE:
            if not (current_owner is None and owner_id == ctx.user_id):
                raise PermissionDenied("Executives can only claim unassigned leads.")
        if owner_id is None:
            return
        assignable = {user.id for user in await self._owners.assignable(ctx)}
        in_scope = ctx.role is not Role.SALES_MANAGER or owner_id in scope.owner_ids
        if owner_id not in assignable or not in_scope:
            # A body ID outside the caller's scope is not found, naming the field (VIS-10).
            raise NotFound(
                "Owner not found.",
                details=[ErrorDetail(OWNER_FIELD, "not_found", "This user was not found.")],
            )

    async def _names(self, ctx: RequestContext, records: Iterable[LeadRecord]) -> dict[UUID, str]:
        owner_ids = frozenset(r.owner_id for r in records if r.owner_id is not None)
        return dict(await self._owners.names(ctx, owner_ids)) if owner_ids else {}

    async def _views(
        self, ctx: RequestContext, records: Sequence[LeadRecord]
    ) -> Sequence[LeadView]:
        names = await self._names(ctx, records)
        return [
            LeadView(
                id=r.id,
                first_name=r.first_name,
                last_name=r.last_name,
                email=r.email,
                phone=r.phone,
                company_name=r.company_name,
                source=r.source,
                status=r.status,
                lost_reason=r.lost_reason,
                owner=_owner(r.owner_id, names),
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in records
        ]


def _owner(owner_id: UUID | None, names: dict[UUID, str]) -> UserRef | None:
    if owner_id is None:
        return None
    return UserRef(id=owner_id, full_name=names.get(owner_id, "Unknown user"))
