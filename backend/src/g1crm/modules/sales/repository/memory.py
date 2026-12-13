"""In-memory opportunity repository. **Demo only** (``g1crm.shared.inmemory``).

Opportunities are always owned (VIS-07): an owner-scoped user sees those owned within the
scope (LLD 1.6).
"""

from collections.abc import Iterable, Iterator
from uuid import UUID

from g1crm.modules.sales.domain.records import OpportunityRecord
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.inmemory import InMemoryTable
from g1crm.shared.records import RecordType
from g1crm.shared.visibility import VisibilityScope, related_visible


def opportunity_visible(scope: VisibilityScope, record: OpportunityRecord) -> bool:
    if record.organization_id != scope.organization_id:
        return False
    return related_visible(scope, RecordType.OPPORTUNITY.value, record.owner_id)


class OpportunityRepository:
    def __init__(self, records: Iterable[OpportunityRecord] = ()) -> None:
        self.table: InMemoryTable[OpportunityRecord] = InMemoryTable(records)

    def get(self, scope: VisibilityScope, record_id: UUID) -> OpportunityRecord | None:
        record = self.table.get(scope.organization_id, record_id)
        return record if record is not None and opportunity_visible(scope, record) else None

    def peek(self, organization_id: UUID, record_id: UUID) -> OpportunityRecord | None:
        """Without visibility: only to name a linked record (VIS-09)."""
        return self.table.get(organization_id, record_id)

    def visible(self, scope: VisibilityScope) -> Iterator[OpportunityRecord]:
        return (r for r in self.table.rows(scope.organization_id) if opportunity_visible(scope, r))

    def all_rows(self, organization_id: UUID) -> Iterator[OpportunityRecord]:
        """Without visibility: integrity checks (AUD-11, OQ-3) and the CUST-07 handler."""
        return self.table.rows(organization_id)

    def add(self, scope: VisibilityScope, record: OpportunityRecord) -> OpportunityRecord:
        if scope.read_only:
            raise PermissionDenied("This scope is read-only.")
        if record.organization_id != scope.organization_id:
            raise ScopeViolation("The record belongs to another organization.")
        return self.table.insert(record)

    def save(self, scope: VisibilityScope, record: OpportunityRecord) -> OpportunityRecord:
        if scope.read_only:
            raise PermissionDenied("This scope is read-only.")
        if self.get(scope, record.id) is None:
            raise ScopeViolation("Only a visible, existing record can be saved.")
        return self.table.replace(record)
