"""In-memory audit trail. **Demo only** (see ``g1crm.shared.inmemory``).

Entries are append-only: there is no update and no delete (AUD-01). The async methods
match ``port.AuditRepository``; ``insert``, ``rows``, ``snapshot`` and ``restore`` serve
demo seeding, the demo reset and test fixtures.
"""

from collections.abc import Iterator
from uuid import UUID

from g1crm.modules.audit.domain.entries import AuditEntryView, AuditQuery
from g1crm.shared.context import ActorKind
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey
from g1crm.shared.visibility import OrgScope, OrgScopePurpose


def require_audit_read(scope: OrgScope) -> None:
    if not isinstance(scope, OrgScope) or scope.purpose is not OrgScopePurpose.AUDIT_READ:
        raise ScopeViolation("Reading the audit trail needs OrgScopePurpose.AUDIT_READ.")


class AuditTable:
    def __init__(self) -> None:
        self._rows: list[tuple[UUID, AuditEntryView]] = []

    def insert(self, entry: AuditEntryView, *, organization_id: UUID) -> None:
        self._rows.append((organization_id, entry))

    def rows(self, organization_id: UUID) -> Iterator[AuditEntryView]:
        return (entry for org, entry in self._rows if org == organization_id)

    async def append(
        self, organization_id: UUID, entry: AuditEntryView, *, actor_kind: ActorKind
    ) -> None:
        self.insert(entry, organization_id=organization_id)

    async def history(self, scope: OrgScope, record: RecordKey) -> list[AuditEntryView]:
        require_audit_read(scope)
        entries = [
            (n, e) for n, e in enumerate(self.rows(scope.organization_id)) if e.record == record
        ]
        entries.sort(key=lambda pair: (pair[1].occurred_at, pair[0]), reverse=True)
        return [e for _, e in entries]

    async def search(
        self, scope: OrgScope, query: AuditQuery, page: PageRequest, *, newest_first: bool
    ) -> tuple[list[AuditEntryView], int]:
        require_audit_read(scope)
        found = sorted(
            (e for e in self.rows(scope.organization_id) if query.matches(e)),
            key=lambda e: (e.occurred_at, e.id),
            reverse=newest_first,
        )
        return found[page.offset : page.offset + page.limit], len(found)

    def snapshot(self) -> list[tuple[UUID, AuditEntryView]]:
        return list(self._rows)

    def restore(self, snapshot: list[tuple[UUID, AuditEntryView]]) -> None:
        self._rows = list(snapshot)
