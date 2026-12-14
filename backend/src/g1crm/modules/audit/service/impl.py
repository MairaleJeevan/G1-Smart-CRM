"""``AuditServiceImpl`` (imported only by composition roots)."""

from g1crm.modules.audit.repository.port import AuditRepository
from g1crm.modules.audit.service.dtos import AuditEntryCreate, AuditEntryView
from g1crm.shared.clock import Clock
from g1crm.shared.context import RequestContext
from g1crm.shared.ids import new_id
from g1crm.shared.readonly import read_only
from g1crm.shared.records import RecordKey
from g1crm.shared.visibility import OrgScopePurpose, VisibilityPolicy


class AuditServiceImpl:
    def __init__(
        self, table: AuditRepository, clock: Clock, policy: VisibilityPolicy | None = None
    ) -> None:
        self._table = table
        self._clock = clock
        self._policy = policy or VisibilityPolicy()

    async def record(self, ctx: RequestContext, entry: AuditEntryCreate) -> None:
        await self._table.append(
            ctx.organization_id,
            AuditEntryView(
                id=new_id(),
                record=entry.record,
                action=entry.action,
                changes=entry.changes,
                actor_id=ctx.actor.user_id,
                occurred_at=self._clock.now(),
            ),
            actor_kind=ctx.actor.kind,
        )

    @read_only
    async def history(self, ctx: RequestContext, record: RecordKey) -> list[AuditEntryView]:
        """Newest first; entries of the same instant in reverse order of recording. The
        caller has checked that the record is visible (LEAD-08, OPP-14)."""
        scope = self._policy.org_scope(ctx, OrgScopePurpose.AUDIT_READ)
        return await self._table.history(scope, record)
