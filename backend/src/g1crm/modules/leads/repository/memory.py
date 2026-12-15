"""In-memory lead repository. **Demo only**: process memory, no persistence, no database.

It applies the same visibility rules as the SQL repository (LLD 1.6; FRD VIS-02 to VIS-05):
organization first, then the scope kind, owners and unassigned leads. Data is lost when the
process stops. It must never be wired outside demo mode.

The methods match ``port.LeadStore`` (async). ``all_rows`` stays synchronous: it serves
demo seeding and test fixtures only, never a service.
"""

from collections.abc import Iterable, Iterator, Sequence
from uuid import UUID

from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.shared.db.scoped import ScopeViolation, require_purpose
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.inmemory import InMemoryTable
from g1crm.shared.records import LinkedLabel
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, ScopeKind, VisibilityScope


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


def _normalized_email(email: str | None) -> str | None:
    """As the ``email_normalized`` column: ``lower(btrim(email))``."""
    return email.strip().lower() if email is not None else None


class InMemoryLeadRepository:
    def __init__(self, records: Iterable[LeadRecord] = ()) -> None:
        self.table: InMemoryTable[LeadRecord] = InMemoryTable(records)

    def _writable(self, scope: VisibilityScope, record: LeadRecord) -> None:
        if scope.read_only:
            raise PermissionDenied("This scope is read-only.")
        if record.organization_id != scope.organization_id:
            raise ScopeViolation("The lead belongs to another organization.")

    def _get(self, scope: VisibilityScope, lead_id: UUID) -> LeadRecord | None:
        record = self.table.get(scope.organization_id, lead_id)
        return record if record is not None and is_visible(scope, record) else None

    async def get(
        self,
        scope: VisibilityScope,
        lead_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
    ) -> LeadRecord | None:
        return self._get(scope, lead_id)

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[LeadRecord]:
        found = (self._get(scope, record_id) for record_id in sorted(set(record_ids)))
        return [record for record in found if record is not None]

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[LeadRecord]:
        return [
            r
            for r in self.table.rows(scope.organization_id)
            if is_visible(scope, r) and (include_archived or r.archived_at is None)
        ]

    async def find_duplicates(
        self,
        scope: OrgScope,
        *,
        email: str | None,
        phone_e164: str | None,
        exclude_id: UUID | None = None,
    ) -> list[LeadRecord]:
        require_purpose(scope, OrgScopePurpose.DUPLICATE_CHECK)
        wanted = _normalized_email(email)
        if wanted is None and phone_e164 is None:
            return []
        return [
            r
            for r in self.table.rows(scope.organization_id)
            if r.id != exclude_id
            and r.archived_at is None
            and (
                (wanted is not None and _normalized_email(r.email) == wanted)
                or (phone_e164 is not None and r.phone_e164 == phone_e164)
            )
        ]

    async def label_of(self, scope: OrgScope, lead_id: UUID) -> LinkedLabel | None:
        require_purpose(scope, OrgScopePurpose.LINKED_RECORD_LABEL)
        record = self.table.get(scope.organization_id, lead_id)
        if record is None:
            return None
        return LinkedLabel(record.id, record.full_name, record.archived_at is not None)

    def all_rows(self, organization_id: UUID) -> Iterator[LeadRecord]:
        """Every lead of the organization. Demo seeding and test fixtures only."""
        return self.table.rows(organization_id)

    async def add(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        self._writable(scope, record)
        return self.table.insert(record)

    async def save(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        """Replace a lead visible in ``scope``. A changed owner may leave the scope: the
        check is on the stored lead, so an assignment out of the caller's scope is saved."""
        self._writable(scope, record)
        if self._get(scope, record.id) is None:
            raise ScopeViolation("Only a visible, existing lead can be saved.")
        return self.table.replace(record)
