"""In-memory customer and contact repositories. **Demo only** (``g1crm.shared.inmemory``).

Visibility follows LLD 1.6: organization first, then the scope. Customers and contacts are
always owned (VIS-07), so an owner-scoped user sees only records owned within the scope.
"""

from collections.abc import Iterable, Iterator
from uuid import UUID

from g1crm.modules.customers.domain.records import ContactRecord, CustomerRecord
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.inmemory import InMemoryTable
from g1crm.shared.records import RecordType
from g1crm.shared.visibility import VisibilityScope, related_visible

type OwnedRecord = CustomerRecord | ContactRecord


def owned_visible(scope: VisibilityScope, record: OwnedRecord) -> bool:
    if record.organization_id != scope.organization_id:
        return False
    return related_visible(scope, RecordType.CUSTOMER.value, record.owner_id)


class _ScopedTable[R: OwnedRecord]:
    def __init__(self, records: Iterable[R]) -> None:
        self.table: InMemoryTable[R] = InMemoryTable(records)

    def get(self, scope: VisibilityScope, record_id: UUID) -> R | None:
        record = self.table.get(scope.organization_id, record_id)
        return record if record is not None and owned_visible(scope, record) else None

    def peek(self, organization_id: UUID, record_id: UUID) -> R | None:
        """Without visibility: only to name a linked record (VIS-09) or count a duplicate (D9)."""
        return self.table.get(organization_id, record_id)

    def visible(self, scope: VisibilityScope) -> Iterator[R]:
        return (r for r in self.table.rows(scope.organization_id) if owned_visible(scope, r))

    def all_rows(self, organization_id: UUID) -> Iterator[R]:
        """Without visibility: duplicate checks only (OrgScopePurpose.DUPLICATE_CHECK, D9)."""
        return self.table.rows(organization_id)

    def _writable(self, scope: VisibilityScope, record: R) -> None:
        if scope.read_only:
            raise PermissionDenied("This scope is read-only.")
        if record.organization_id != scope.organization_id:
            raise ScopeViolation("The record belongs to another organization.")

    def add(self, scope: VisibilityScope, record: R) -> R:
        self._writable(scope, record)
        return self.table.insert(record)

    def save(self, scope: VisibilityScope, record: R) -> R:
        """Saves a record that is visible before the change (a reassignment may move it out)."""
        self._writable(scope, record)
        if self.get(scope, record.id) is None:
            raise ScopeViolation("Only a visible, existing record can be saved.")
        return self.table.replace(record)


class CustomerRepository(_ScopedTable[CustomerRecord]):
    pass


class ContactRepository(_ScopedTable[ContactRecord]):
    pass
