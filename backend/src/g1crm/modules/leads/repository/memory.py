"""In-memory lead repository. **Demo only**: process memory, no persistence, no database.

It applies the same visibility rules as the SQL repository will (LLD 1.6; FRD VIS-02 to
VIS-05): organization first, then the scope kind, owners and unassigned leads. Data is lost
when the process stops. It must never be wired outside demo mode.
"""

from collections.abc import Iterable, Mapping, Sequence
from uuid import UUID

from g1crm.modules.leads.domain.status import LeadStatus
from g1crm.modules.leads.repository.port import LeadRecord
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.pagination import PageRequest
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
        self._records: dict[tuple[UUID, UUID], LeadRecord] = {}
        for record in records:
            self._records[(record.organization_id, record.id)] = record

    def _writable(self, scope: VisibilityScope, record: LeadRecord) -> None:
        if scope.read_only:
            raise PermissionDenied("This scope is read-only.")
        if record.organization_id != scope.organization_id:
            raise ScopeViolation("The lead belongs to another organization.")

    async def get(self, scope: VisibilityScope, lead_id: UUID) -> LeadRecord | None:
        record = self._records.get((scope.organization_id, lead_id))
        return record if record is not None and is_visible(scope, record) else None

    async def find_page(
        self, scope: VisibilityScope, statuses: frozenset[LeadStatus], page: PageRequest
    ) -> tuple[Sequence[LeadRecord], int]:
        matching = [
            record
            for record in self._records.values()
            if is_visible(scope, record) and (not statuses or record.status in statuses)
        ]
        matching.sort(key=lambda r: (r.created_at, r.id), reverse=True)
        return matching[page.offset : page.offset + page.limit], len(matching)

    async def add(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        self._writable(scope, record)
        key = (record.organization_id, record.id)
        if key in self._records:
            raise ScopeViolation("A lead with this ID already exists.")
        self._records[key] = record
        return record

    async def save(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        self._writable(scope, record)
        key = (record.organization_id, record.id)
        current = self._records.get(key)
        if current is None or not is_visible(scope, current):
            raise ScopeViolation("Only a visible, existing lead can be saved.")
        self._records[key] = record
        return record

    async def count_by_status(self, scope: VisibilityScope) -> Mapping[LeadStatus, int]:
        counts = dict.fromkeys(LeadStatus, 0)
        for record in self._records.values():
            if is_visible(scope, record):
                counts[record.status] += 1
        return counts
