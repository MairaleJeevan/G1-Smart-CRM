"""``AuditServiceImpl`` (imported only by composition roots)."""

from g1crm.modules.audit.repository.memory import AuditTable
from g1crm.modules.audit.service.dtos import AuditEntryCreate, AuditEntryView
from g1crm.shared.clock import Clock
from g1crm.shared.context import RequestContext
from g1crm.shared.ids import new_id
from g1crm.shared.readonly import read_only
from g1crm.shared.records import RecordKey


class AuditServiceImpl:
    def __init__(self, table: AuditTable, clock: Clock) -> None:
        self._table = table
        self._clock = clock

    async def record(self, ctx: RequestContext, entry: AuditEntryCreate) -> None:
        self._table.insert(
            AuditEntryView(
                id=new_id(),
                record=entry.record,
                action=entry.action,
                changes=entry.changes,
                actor_id=ctx.actor.user_id,
                occurred_at=self._clock.now(),
            ),
            organization_id=ctx.organization_id,
        )

    @read_only
    async def history(self, ctx: RequestContext, record: RecordKey) -> list[AuditEntryView]:
        """Newest first; entries of the same instant in reverse order of recording."""
        entries = [
            (n, e)
            for n, e in enumerate(self._table.rows(ctx.organization_id))
            if e.record == record
        ]
        entries.sort(key=lambda pair: (pair[1].occurred_at, pair[0]), reverse=True)
        return [e for _, e in entries]
