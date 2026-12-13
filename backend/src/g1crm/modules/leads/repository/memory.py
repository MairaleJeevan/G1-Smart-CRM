"""In-memory lead repository. **Demo only**: process memory, no persistence, no database.

It applies the same visibility rules as the SQL repository will (LLD 1.6; FRD VIS-02 to
VIS-05): organization first, then the scope kind, owners and unassigned leads. Data is lost
when the process stops. It must never be wired outside demo mode.
"""

from collections.abc import Iterable, Iterator
from uuid import UUID

from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.inmemory import InMemoryTable
from g1crm.shared.visibility import ScopeKind, VisibilityScope


def is_visible(scope: VisibilityScope, record: LeadRecord) -> bool:
    if record.organization_id != scope.organization_id:
        return False
    match scope.kind:
        case ScopeKind.ORGANIZATION:
            return True
        case ScopeKind.OWNERS:
            if record.owner_id is None:
                return scope.include_unassigned_leads
            return record.owner_id in scope.owner_ids
        case ScopeKind.NONE:
            return False


class InMemoryLeadRepository:
    def __init__(self, records: Iterable[LeadRecord] = ()) -> None:
        self.table: InMemoryTable[LeadRecord] = InMemoryTable(records)

    def _writable(self, scope: VisibilityScope, record: LeadRecord) -> None:
        if scope.read_only:
            raise PermissionDenied("This scope is read-only.")
        if record.organization_id != scope.organization_id:
            raise ScopeViolation("The lead belongs to another organization.")

    def get(self, scope: VisibilityScope, lead_id: UUID) -> LeadRecord | None:
        record = self.table.get(scope.organization_id, lead_id)
        return record if record is not None and is_visible(scope, record) else None

    def visible(self, scope: VisibilityScope) -> Iterator[LeadRecord]:
        return (r for r in self.table.rows(scope.organization_id) if is_visible(scope, r))

    def peek(self, organization_id: UUID, lead_id: UUID) -> LeadRecord | None:
        return self.table.get(organization_id, lead_id)

    def all_rows(self, organization_id: UUID) -> Iterator[LeadRecord]:
        return self.table.rows(organization_id)

    def add(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        self._writable(scope, record)
        return self.table.insert(record)

    def save(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        """Replace a lead visible in ``scope``. A changed owner may leave the scope: the
        check is on the stored lead, so an assignment out of the caller's scope is saved."""
        self._writable(scope, record)
        if self.get(scope, record.id) is None:
            raise ScopeViolation("Only a visible, existing lead can be saved.")
        return self.table.replace(record)
