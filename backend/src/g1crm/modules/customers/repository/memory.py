"""In-memory customer and contact repositories. **Demo only** (``g1crm.shared.inmemory``).

They implement ``port.CustomerStore`` and ``port.ContactStore`` with the same
meaning as the PostgreSQL repositories (``sql.py``). Visibility follows LLD 1.6:
organization first, then the scope. Customers and contacts are always owned (VIS-07), so
an owner-scoped user sees only records owned within the scope.

``all_rows`` is synchronous and not part of the interface: it serves demo seeding and the
offline AI evaluation fixtures only.
"""

import dataclasses
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from uuid import UUID

from g1crm.modules.customers.domain.records import (
    ContactRecord,
    CustomerRecord,
    normalized_name,
)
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

type OwnedRecord = CustomerRecord | ContactRecord


def owned_visible(scope: VisibilityScope, record: OwnedRecord) -> bool:
    if record.organization_id != scope.organization_id:
        return False
    return related_visible(scope, RecordType.CUSTOMER.value, record.owner_id)


class _ScopedTable[R: OwnedRecord]:
    def __init__(self, records: Iterable[R]) -> None:
        self.table: InMemoryTable[R] = InMemoryTable(records)

    def _get(self, scope: VisibilityScope, record_id: UUID) -> R | None:
        record = self.table.get(scope.organization_id, record_id)
        return record if record is not None and owned_visible(scope, record) else None

    async def get(
        self,
        scope: VisibilityScope,
        record_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
    ) -> R | None:
        return self._get(scope, record_id)

    async def lock_many(self, scope: VisibilityScope, record_ids: Sequence[UUID]) -> list[R]:
        found = (self._get(scope, record_id) for record_id in sorted(set(record_ids)))
        return [record for record in found if record is not None]

    async def visible(self, scope: VisibilityScope, *, include_archived: bool = True) -> list[R]:
        return [
            r
            for r in self.table.rows(scope.organization_id)
            if owned_visible(scope, r) and (include_archived or r.archived_at is None)
        ]

    async def label_of(self, scope: OrgScope, record_id: UUID) -> LinkedLabel | None:
        require_purpose(scope, OrgScopePurpose.LINKED_RECORD_LABEL)
        record = self.table.get(scope.organization_id, record_id)
        if record is None:
            return None
        label = record.name if isinstance(record, CustomerRecord) else record.full_name
        return LinkedLabel(record.id, label, record.archived_at is not None)

    def all_rows(self, organization_id: UUID) -> Iterator[R]:
        """Demo seeding and offline evaluation fixtures only; not part of the interface."""
        return self.table.rows(organization_id)

    def _writable(self, scope: VisibilityScope, record: R) -> None:
        if scope.read_only:
            raise PermissionDenied("This scope is read-only.")
        if record.organization_id != scope.organization_id:
            raise ScopeViolation("The record belongs to another organization.")

    async def add(self, scope: VisibilityScope, record: R) -> R:
        self._writable(scope, record)
        return self.table.insert(record)

    async def save(self, scope: VisibilityScope, record: R) -> R:
        """Saves a record that is visible before the change (a reassignment may move it out)."""
        self._writable(scope, record)
        if self._get(scope, record.id) is None:
            raise ScopeViolation("Only a visible, existing record can be saved.")
        return self.table.replace(record)


class CustomerRepository(_ScopedTable[CustomerRecord]):
    async def find_duplicates(
        self,
        scope: OrgScope,
        *,
        name: str | None,
        domain: str | None,
        exclude_id: UUID | None = None,
    ) -> list[CustomerRecord]:
        require_purpose(scope, OrgScopePurpose.DUPLICATE_CHECK)
        if name is None and domain is None:
            return []
        wanted = normalized_name(name) if name is not None else None
        return [
            r
            for r in self.table.rows(scope.organization_id)
            if r.id != exclude_id
            and r.archived_at is None
            and (
                (wanted is not None and normalized_name(r.name) == wanted)
                or (domain is not None and r.website_domain == domain)
            )
        ]


class ContactRepository(_ScopedTable[ContactRecord]):
    async def find_duplicates(
        self,
        scope: OrgScope,
        *,
        email: str | None,
        phone_e164: str | None,
        exclude_id: UUID | None = None,
    ) -> list[ContactRecord]:
        require_purpose(scope, OrgScopePurpose.DUPLICATE_CHECK)
        if email is None and phone_e164 is None:
            return []
        wanted = email.strip().lower() if email is not None else None
        return [
            r
            for r in self.table.rows(scope.organization_id)
            if r.id != exclude_id
            and r.archived_at is None
            and (
                (wanted is not None and (r.email or "").strip().lower() == wanted)
                or (phone_e164 is not None and r.phone_e164 == phone_e164)
            )
        ]

    async def belongs_to_customer(
        self, scope: OrgScope, contact_id: UUID, customer_id: UUID
    ) -> bool:
        require_purpose(scope, OrgScopePurpose.LINKED_RECORD_INTEGRITY)
        record = self.table.get(scope.organization_id, contact_id)
        return record is not None and record.customer_id == customer_id

    async def reassign_owner(
        self,
        scope: VisibilityScope,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
        now: datetime,
    ) -> list[ContactRecord]:
        moved: list[ContactRecord] = []
        for record in await self.visible(scope):
            if record.customer_id == customer_id and record.owner_id == previous_owner_id:
                await self.save(
                    scope, dataclasses.replace(record, owner_id=new_owner_id, updated_at=now)
                )
                moved.append(record)
        return moved
