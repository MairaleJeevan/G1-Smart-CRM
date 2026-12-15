"""PostgreSQL opportunity repository (LLD 1.7, 2.3.5). Async; never commits.

It offers what the in-memory demo repository offers (``memory.py``), with the same meaning,
over the ``opportunities`` table:

- ``get`` / ``visible``: through ``ScopedRepository._select``: organization, then the
  caller's visibility. Opportunities are always owned (VIS-07). Archived records are
  included unless asked otherwise; the service decides what to show.
- No ``OpportunityLookup``: the organization-wide reads (VIS-09 labels, the AUD-11 / OQ-3
  checks) and the CUST-07 write have no approved ``OrgScopePurpose`` (T-ARCH-08). They wait
  for a Project Owner decision.
- ``add`` / ``save``: refuse read-only scopes and other organizations. ``save`` loads the
  visible row first and copies only the columns that revision ``0006_leads_sales`` grants
  for UPDATE (``OPPORTUNITY_UPDATE_COLUMNS``), so a change the database would refuse is
  never sent.

Row-level security filters every statement again in the database (HLD 6.1).
"""

from collections.abc import Sequence
from typing import Any, ClassVar, Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.sales.domain.records import OpportunityRecord
from g1crm.modules.sales.repository.models import Opportunity
from g1crm.shared.db.scoped import ScopedRepository, ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.visibility import ScopeRule, VisibilityScope

# Opportunities are always owned (VIS-07).
OWNED_RULE: Final = ScopeRule(
    owner_column="owner_id",
    unassigned_is_lead=False,
    related_owner_column=None,
    related_type_column=None,
    assignee_column=None,
)

# Exactly the UPDATE grants of revision 0006_leads_sales (LLD 2.5.5).
OPPORTUNITY_UPDATE_COLUMNS: Final = (
    "name",
    "customer_id",
    "primary_contact_id",
    "associated_lead_id",
    "value",
    "expected_close_date",
    "stage_id",
    "stage_type",
    "owner_id",
    "lost_reason",
    "closed_at",
    "owner_at_close_id",
    "archived_at",
    "archived_by",
    "updated_at",
)

_READ_ONLY: Final = "This action is not allowed."


def opportunity_record(row: Opportunity) -> OpportunityRecord:
    return OpportunityRecord(
        organization_id=row.organization_id,
        id=row.id,
        name=row.name,
        customer_id=row.customer_id,
        primary_contact_id=row.primary_contact_id,
        associated_lead_id=row.associated_lead_id,
        value=row.value,
        stage_id=row.stage_id,
        stage_type=row.stage_type,
        expected_close_date=row.expected_close_date,
        owner_id=row.owner_id,
        lost_reason=row.lost_reason,
        closed_at=row.closed_at,
        owner_at_close_id=row.owner_at_close_id,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        archived_at=row.archived_at,
        archived_by=row.archived_by,
    )


def _opportunity_values(record: OpportunityRecord) -> dict[str, Any]:
    return {column: getattr(record, column) for column in OPPORTUNITY_UPDATE_COLUMNS}


def opportunity_row(record: OpportunityRecord) -> Opportunity:
    return Opportunity(
        organization_id=record.organization_id,
        id=record.id,
        created_by=record.created_by,
        created_at=record.created_at,
        **_opportunity_values(record),
    )


class OpportunityRows(ScopedRepository[Opportunity]):
    model = Opportunity
    rule = OWNED_RULE


def _check_write(scope: VisibilityScope, organization_id: UUID) -> None:
    if not isinstance(scope, VisibilityScope):
        raise ScopeViolation("A record write needs a VisibilityScope.")
    if scope.read_only:
        raise PermissionDenied(_READ_ONLY)
    if organization_id != scope.organization_id:
        raise ScopeViolation("The record belongs to another organization.")


class SqlOpportunityRepository:
    """Opportunities in PostgreSQL. Methods mirror ``memory.OpportunityRepository``, awaited."""

    update_columns: ClassVar[tuple[str, ...]] = OPPORTUNITY_UPDATE_COLUMNS

    def __init__(self, session: AsyncSession) -> None:
        self._rows = OpportunityRows(session)
        self._session = session

    async def get(
        self, scope: VisibilityScope, record_id: UUID, *, for_update: bool = False
    ) -> OpportunityRecord | None:
        row = await self._rows.get(scope, record_id, include_archived=True, for_update=for_update)
        return opportunity_record(row) if row is not None else None

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[OpportunityRecord]:
        rows = await self._rows.lock_many(scope, record_ids, include_archived=True)
        return [opportunity_record(row) for row in rows]

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[OpportunityRecord]:
        statement = self._rows._select(scope, include_archived=include_archived).order_by(
            Opportunity.created_at.desc(), Opportunity.id
        )
        result = await self._session.execute(statement)
        return [opportunity_record(row) for row in result.scalars().all()]

    async def add(self, scope: VisibilityScope, record: OpportunityRecord) -> OpportunityRecord:
        _check_write(scope, record.organization_id)
        await self._rows.add(scope, opportunity_row(record))
        return record

    async def save(self, scope: VisibilityScope, record: OpportunityRecord) -> OpportunityRecord:
        """A record visible before the change (a reassignment may move it out)."""
        _check_write(scope, record.organization_id)
        row = await self._rows.get(scope, record.id, include_archived=True)
        if row is None:
            raise ScopeViolation("Only a visible, existing record can be saved.")
        values = _opportunity_values(record)
        for column in self.update_columns:
            setattr(row, column, values[column])
        return record


__all__ = [
    "OPPORTUNITY_UPDATE_COLUMNS",
    "SqlOpportunityRepository",
    "opportunity_record",
    "opportunity_row",
]
