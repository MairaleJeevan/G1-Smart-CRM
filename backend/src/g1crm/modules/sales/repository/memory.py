"""In-memory opportunity repository. **Demo only** (``g1crm.shared.inmemory``).

Opportunities are always owned (VIS-07): an owner-scoped user sees those owned within the
scope (LLD 1.6). The methods match ``port.OpportunityStore`` (async). ``all_rows``
stays synchronous: it serves demo seeding and test fixtures only, never a service.
"""

import dataclasses
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from uuid import UUID

from g1crm.modules.sales.domain.records import OpportunityRecord
from g1crm.shared.db.scoped import ScopeViolation, require_purpose
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.inmemory import InMemoryTable
from g1crm.shared.records import LinkedLabel, RecordType
from g1crm.shared.visibility import (
    OrgScope,
    OrgScopePurpose,
    VisibilityScope,
    related_visible,
)


def opportunity_visible(scope: VisibilityScope, record: OpportunityRecord) -> bool:
    if record.organization_id != scope.organization_id:
        return False
    return related_visible(scope, RecordType.OPPORTUNITY.value, record.owner_id)


class OpportunityRepository:
    def __init__(self, records: Iterable[OpportunityRecord] = ()) -> None:
        self.table: InMemoryTable[OpportunityRecord] = InMemoryTable(records)

    def _get(self, scope: VisibilityScope, record_id: UUID) -> OpportunityRecord | None:
        record = self.table.get(scope.organization_id, record_id)
        return record if record is not None and opportunity_visible(scope, record) else None

    def _writable(self, scope: VisibilityScope, record: OpportunityRecord) -> None:
        if scope.read_only:
            raise PermissionDenied("This scope is read-only.")
        if record.organization_id != scope.organization_id:
            raise ScopeViolation("The record belongs to another organization.")

    async def get(
        self,
        scope: VisibilityScope,
        record_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
    ) -> OpportunityRecord | None:
        return self._get(scope, record_id)

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[OpportunityRecord]:
        found = (self._get(scope, record_id) for record_id in sorted(set(record_ids)))
        return [record for record in found if record is not None]

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[OpportunityRecord]:
        return [
            r
            for r in self.table.rows(scope.organization_id)
            if opportunity_visible(scope, r) and (include_archived or r.archived_at is None)
        ]

    async def label_of(self, scope: OrgScope, record_id: UUID) -> LinkedLabel | None:
        require_purpose(scope, OrgScopePurpose.LINKED_RECORD_LABEL)
        record = self.table.get(scope.organization_id, record_id)
        if record is None:
            return None
        return LinkedLabel(record.id, record.name, record.archived_at is not None)

    async def has_open_for_customer(self, scope: OrgScope, customer_id: UUID) -> bool:
        require_purpose(scope, OrgScopePurpose.LINKED_RECORD_INTEGRITY)
        return any(
            r.customer_id == customer_id and r.is_open and r.archived_at is None
            for r in self.table.rows(scope.organization_id)
        )

    async def contact_used_with_other_customer(
        self, scope: OrgScope, contact_id: UUID, customer_id: UUID | None
    ) -> bool:
        require_purpose(scope, OrgScopePurpose.LINKED_RECORD_INTEGRITY)
        return any(
            r.primary_contact_id == contact_id and r.customer_id not in (None, customer_id)
            for r in self.table.rows(scope.organization_id)
        )

    async def reassign_open_for_customer(
        self,
        scope: VisibilityScope,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
        now: datetime,
    ) -> list[OpportunityRecord]:
        moved = [
            r
            for r in await self.visible(scope)
            if r.customer_id == customer_id and r.is_open and r.owner_id == previous_owner_id
        ]
        for record in moved:
            await self.save(
                scope, dataclasses.replace(record, owner_id=new_owner_id, updated_at=now)
            )
        return moved

    def all_rows(self, organization_id: UUID) -> Iterator[OpportunityRecord]:
        """Every opportunity of the organization. Demo seeding and test fixtures only."""
        return self.table.rows(organization_id)

    async def add(self, scope: VisibilityScope, record: OpportunityRecord) -> OpportunityRecord:
        self._writable(scope, record)
        return self.table.insert(record)

    async def save(self, scope: VisibilityScope, record: OpportunityRecord) -> OpportunityRecord:
        self._writable(scope, record)
        if self._get(scope, record.id) is None:
            raise ScopeViolation("Only a visible, existing record can be saved.")
        return self.table.replace(record)
