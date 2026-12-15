"""PostgreSQL audit trail (LLD 2.3.9; AUD-01 to AUD-03). Async; never commits.

Append-only: ``crm_tenant`` holds only SELECT and INSERT on ``audit_entries`` (revision
0009), so there is no save and no delete here. Domain values are translated to the LLD
codes by ``values.py`` (``created`` -> ``create``). ``changes`` is the LLD array of
``{"field", "old", "new"}``. Reads are organization-wide under
``OrgScopePurpose.AUDIT_READ``; row-level security filters them again in the database.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.audit.domain.entries import AuditEntryView, AuditQuery, FieldChange
from g1crm.modules.audit.repository.memory import require_audit_read
from g1crm.modules.audit.repository.models import AuditEntry
from g1crm.modules.audit.repository.values import (
    action_from_db,
    action_to_db,
    record_type_from_db,
    record_type_to_db,
)
from g1crm.shared.context import ActorKind
from g1crm.shared.db.scoped import OrgRepository, ScopeViolation
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey
from g1crm.shared.visibility import OrgScope


def changes_to_db(changes: tuple[FieldChange, ...]) -> list[dict[str, Any]]:
    return [{"field": c.field, "old": c.old, "new": c.new} for c in changes]


def changes_from_db(changes: list[dict[str, Any]]) -> tuple[FieldChange, ...]:
    return tuple(FieldChange(c["field"], c.get("old"), c.get("new")) for c in changes)


def audit_row(organization_id: UUID, entry: AuditEntryView, *, actor_kind: ActorKind) -> AuditEntry:
    if actor_kind is ActorKind.USER and entry.actor_id is None:
        raise ScopeViolation("A user entry names its user (ck_audit_entries__actor_user_required).")
    return AuditEntry(
        organization_id=organization_id,
        id=entry.id,
        occurred_at=entry.occurred_at,
        actor_kind=actor_kind.value,
        actor_user_id=entry.actor_id,
        action=action_to_db(entry.action),
        record_type=record_type_to_db(entry.record.type),
        record_id=entry.record.id,
        changes=changes_to_db(entry.changes),
    )


def audit_entry(row: AuditEntry) -> AuditEntryView:
    return AuditEntryView(
        id=row.id,
        record=RecordKey(record_type_from_db(row.record_type), row.record_id),
        action=action_from_db(row.action),
        changes=changes_from_db(row.changes),
        actor_id=row.actor_user_id,
        occurred_at=row.occurred_at,
    )


class _AuditRows(OrgRepository[AuditEntry]):
    model = AuditEntry


class SqlAuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._rows = _AuditRows(session)
        self._session = session

    async def append(
        self, organization_id: UUID, entry: AuditEntryView, *, actor_kind: ActorKind
    ) -> None:
        self._session.add(audit_row(organization_id, entry, actor_kind=actor_kind))

    async def history(self, scope: OrgScope, record: RecordKey) -> list[AuditEntryView]:
        require_audit_read(scope)
        statement = (
            self._rows._select(scope)
            .where(
                AuditEntry.record_type == record_type_to_db(record.type),
                AuditEntry.record_id == record.id,
            )
            .order_by(AuditEntry.occurred_at.desc(), AuditEntry.id.desc())
        )
        result = await self._session.execute(statement)
        return [audit_entry(row) for row in result.scalars().all()]

    async def search(
        self, scope: OrgScope, query: AuditQuery, page: PageRequest, *, newest_first: bool
    ) -> tuple[list[AuditEntryView], int]:
        require_audit_read(scope)
        statement = self._rows._select(scope)
        if query.actor_user_id is not None:
            statement = statement.where(AuditEntry.actor_user_id == query.actor_user_id)
        if query.record_types:
            codes = sorted(record_type_to_db(t) for t in query.record_types)
            statement = statement.where(AuditEntry.record_type.in_(codes))
        if query.record_id is not None:
            statement = statement.where(AuditEntry.record_id == query.record_id)
        if query.actions:
            statement = statement.where(
                AuditEntry.action.in_(sorted(action_to_db(a) for a in query.actions))
            )
        if query.since is not None:
            statement = statement.where(AuditEntry.occurred_at >= query.since)
        if query.before is not None:
            statement = statement.where(AuditEntry.occurred_at < query.before)
        total = await self._session.execute(select(func.count()).select_from(statement.subquery()))
        order = (
            (AuditEntry.occurred_at.desc(), AuditEntry.id.desc())
            if newest_first
            else (AuditEntry.occurred_at, AuditEntry.id)
        )
        result = await self._session.execute(
            statement.order_by(*order).offset(page.offset).limit(page.limit)
        )
        return [audit_entry(row) for row in result.scalars().all()], total.scalar_one()


__all__ = ["SqlAuditRepository", "audit_entry", "audit_row"]
