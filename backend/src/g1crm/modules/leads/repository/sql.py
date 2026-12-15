"""PostgreSQL lead repository (LLD 1.7, 2.3.4). Async; never commits.

It offers what the in-memory demo repository offers (``memory.py``), with the same meaning,
over the ``leads`` table:

- ``get`` / ``visible``: through ``ScopedRepository._select``: organization, then the
  caller's visibility. Leads may be unassigned (VIS-07): an owner-scoped caller sees them
  only when the scope includes unassigned leads. Archived leads are included unless asked
  otherwise; the service decides what to show.
- ``label_of`` (``LINKED_RECORD_LABEL``, VIS-09): through ``OrgRepository``, which reads
  nothing but the display name.
- ``find_duplicates``: LEAD-07 matches as indexed queries (LLD 2.6.2
  ``ix_leads__org_email_dup`` and ``ix_leads__org_phone_dup``), under
  ``OrgScopePurpose.DUPLICATE_CHECK``; archived and erased leads never match.
- ``add`` / ``save``: refuse read-only scopes and other organizations. ``save`` loads the
  visible row first and copies only the columns that revision ``0006_leads_sales`` grants
  for UPDATE and the domain record carries (``LEAD_UPDATE_COLUMNS``). The AI scoring
  columns (``ai_score``, ``ai_scored_at``, ``ai_score_status`` …) belong to the scoring
  service (``sec.record_lead_score``, RB-05) and ``erased_*`` to ``sec.erase_personal_data``;
  they are never written here. Every write flushes (the session does not autoflush), so later
  reads and event handlers of the same transaction see it.

Row-level security filters every statement again in the database (HLD 6.1).
"""

from collections.abc import Sequence
from typing import Any, ClassVar, Final
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.modules.leads.domain.status import DecisionMaker, LeadSource, LeadStatus, LeadTimeline
from g1crm.modules.leads.repository.models import Lead
from g1crm.shared.db.scoped import (
    OrgRepository,
    ScopedRepository,
    ScopeViolation,
    require_purpose,
    write_updated_at,
)
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.records import LinkedLabel
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, ScopeRule, VisibilityScope

# Leads may be unassigned (VIS-07); the scope decides whether those are visible.
LEAD_RULE: Final = ScopeRule(
    owner_column="owner_id",
    unassigned_is_lead=True,
    related_owner_column=None,
    related_type_column=None,
    assignee_column=None,
)

# The revision 0006 UPDATE grants (LLD 2.5.5) that the lead record carries. The granted
# scoring-state columns (ai_score_status, ai_scoring_started_at, ai_score_stale) are left
# to the scoring service.
LEAD_UPDATE_COLUMNS: Final = (
    "first_name",
    "last_name",
    "email",
    "phone_raw",
    "phone_e164",
    "customer_id",
    "company_name",
    "job_title",
    "source",
    "industry",
    "company_size",
    "estimated_budget",
    "requirements",
    "timeline",
    "decision_maker",
    "notes",
    "owner_id",
    "status",
    "lost_reason",
    "converted_customer_id",
    "converted_contact_id",
    "converted_opportunity_id",
    "converted_at",
    "converted_by",
    "archived_at",
    "archived_by",
    "updated_at",
)
SCORING_STATE_COLUMNS: Final = ("ai_score_status", "ai_scoring_started_at", "ai_score_stale")

_READ_ONLY: Final = "This action is not allowed."


# ---------------------------------------------------------------------- mapping


def lead_record(row: Lead) -> LeadRecord:
    return LeadRecord(
        organization_id=row.organization_id,
        id=row.id,
        first_name=row.first_name,
        last_name=row.last_name,
        email=row.email,
        phone_raw=row.phone_raw,
        phone_e164=row.phone_e164,
        customer_id=row.customer_id,
        company_name=row.company_name,
        job_title=row.job_title,
        source=LeadSource(row.source),
        industry=row.industry,
        company_size=row.company_size,
        estimated_budget=row.estimated_budget,
        requirements=row.requirements,
        timeline=LeadTimeline(row.timeline),
        decision_maker=DecisionMaker(row.decision_maker),
        notes=row.notes,
        status=LeadStatus(row.status),
        lost_reason=row.lost_reason,
        owner_id=row.owner_id,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        converted_customer_id=row.converted_customer_id,
        converted_contact_id=row.converted_contact_id,
        converted_opportunity_id=row.converted_opportunity_id,
        converted_at=row.converted_at,
        converted_by=row.converted_by,
        archived_at=row.archived_at,
        archived_by=row.archived_by,
    )


def _lead_values(record: LeadRecord) -> dict[str, Any]:
    return {
        "first_name": record.first_name,
        "last_name": record.last_name,
        "email": record.email,
        "phone_raw": record.phone_raw,
        "phone_e164": record.phone_e164,
        "customer_id": record.customer_id,
        "company_name": record.company_name,
        "job_title": record.job_title,
        "source": record.source.value,
        "industry": record.industry,
        "company_size": record.company_size,
        "estimated_budget": record.estimated_budget,
        "requirements": record.requirements,
        "timeline": record.timeline.value,
        "decision_maker": record.decision_maker.value,
        "notes": record.notes,
        "owner_id": record.owner_id,
        "status": record.status.value,
        "lost_reason": record.lost_reason,
        "converted_customer_id": record.converted_customer_id,
        "converted_contact_id": record.converted_contact_id,
        "converted_opportunity_id": record.converted_opportunity_id,
        "converted_at": record.converted_at,
        "converted_by": record.converted_by,
        "archived_at": record.archived_at,
        "archived_by": record.archived_by,
        "updated_at": record.updated_at,
    }


def lead_row(record: LeadRecord) -> Lead:
    """A new row. Scoring state and erasure columns take their database defaults."""
    return Lead(
        organization_id=record.organization_id,
        id=record.id,
        created_by=record.created_by,
        created_at=record.created_at,
        **_lead_values(record),
    )


# ---------------------------------------------------------------------- rows


class LeadRows(ScopedRepository[Lead]):
    model = Lead
    rule = LEAD_RULE


class _LeadOrgRows(OrgRepository[Lead]):
    model = Lead
    label_columns = ("first_name", "last_name")


def _check_write(scope: VisibilityScope, organization_id: UUID) -> None:
    if not isinstance(scope, VisibilityScope):
        raise ScopeViolation("A record write needs a VisibilityScope.")
    if scope.read_only:
        raise PermissionDenied(_READ_ONLY)
    if organization_id != scope.organization_id:
        raise ScopeViolation("The record belongs to another organization.")


# ---------------------------------------------------------------------- repository


class SqlLeadRepository:
    """Leads in PostgreSQL. Methods mirror ``memory.InMemoryLeadRepository``, awaited."""

    update_columns: ClassVar[tuple[str, ...]] = LEAD_UPDATE_COLUMNS

    def __init__(self, session: AsyncSession) -> None:
        self._rows = LeadRows(session)
        self._org_rows = _LeadOrgRows(session)
        self._session = session

    async def get(
        self,
        scope: VisibilityScope,
        lead_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
    ) -> LeadRecord | None:
        row = await self._rows.get(
            scope,
            lead_id,
            include_archived=True,
            for_update=for_update,
            for_share=for_share,
        )
        return lead_record(row) if row is not None else None

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[LeadRecord]:
        rows = await self._rows.lock_many(scope, record_ids, include_archived=True)
        return [lead_record(row) for row in rows]

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[LeadRecord]:
        statement = self._rows._select(scope, include_archived=include_archived).order_by(
            Lead.created_at.desc(), Lead.id
        )
        result = await self._session.execute(statement)
        return [lead_record(row) for row in result.scalars().all()]

    async def find_duplicates(
        self,
        scope: OrgScope,
        *,
        email: str | None,
        phone_e164: str | None,
        exclude_id: UUID | None = None,
    ) -> list[LeadRecord]:
        """LEAD-07: active, not erased leads with the same email or normalized phone."""
        require_purpose(scope, OrgScopePurpose.DUPLICATE_CHECK)
        conditions: list[Any] = []
        if email is not None:
            conditions.append(Lead.email_normalized == email.strip().lower())
        if phone_e164 is not None:
            conditions.append(Lead.phone_e164 == phone_e164)
        if not conditions:
            return []
        statement = (
            self._org_rows._select(scope)
            .where(Lead.archived_at.is_(None), Lead.erased_at.is_(None), or_(*conditions))
            .order_by(Lead.id)
        )
        if exclude_id is not None:
            statement = statement.where(Lead.id != exclude_id)
        result = await self._session.execute(statement)
        return [lead_record(row) for row in result.scalars().all()]

    async def label_of(self, scope: OrgScope, lead_id: UUID) -> LinkedLabel | None:
        return await self._org_rows.label_of(scope, lead_id)

    async def add(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        _check_write(scope, record.organization_id)
        await self._rows.add(scope, lead_row(record))
        await self._session.flush()
        return record

    async def save(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        """A lead visible before the change (an assignment may move it out of scope)."""
        _check_write(scope, record.organization_id)
        row = await self._rows.get(scope, record.id, include_archived=True)
        if row is None:
            raise ScopeViolation("Only a visible, existing lead can be saved.")
        values = _lead_values(record)
        for column in self.update_columns:
            setattr(row, column, values[column])
        write_updated_at(row)
        await self._session.flush()
        return record


__all__ = ["LEAD_RULE", "LEAD_UPDATE_COLUMNS", "SqlLeadRepository", "lead_record", "lead_row"]
