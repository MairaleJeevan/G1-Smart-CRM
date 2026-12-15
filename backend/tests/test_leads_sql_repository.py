"""PostgreSQL lead repository, offline (no database, no network), and the async interface.

A fake ``AsyncSession`` records each statement and returns canned rows. The tests check:

- mapping between the domain record and the ORM row, both ways;
- every read starts with the organization and the caller's visibility, including
  unassigned leads only when the scope allows them (LLD 1.7, VIS-07);
- writes refuse read-only scopes, other organizations and leads the caller cannot see;
- ``save`` writes exactly the revision 0006 UPDATE grants the record carries, and never the
  AI scoring or erasure columns;
- duplicate checks need ``OrgScopePurpose.DUPLICATE_CHECK``, skip archived and erased leads
  and use the indexed columns; the demo repository gives the same matches;
- both repositories fit the interface the lead service depends on (checked by mypy).

Behaviour against PostgreSQL (RLS, grants, the real indexes) is not proven here.
"""

import dataclasses
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.dialects import postgresql

from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.modules.leads.domain.status import DecisionMaker, LeadSource, LeadStatus, LeadTimeline
from g1crm.modules.leads.repository.memory import InMemoryLeadRepository
from g1crm.modules.leads.repository.models import Lead
from g1crm.modules.leads.repository.port import LeadStore
from g1crm.modules.leads.repository.sql import (
    LEAD_UPDATE_COLUMNS,
    SCORING_STATE_COLUMNS,
    SqlLeadRepository,
    lead_record,
    lead_row,
)
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, ScopeKind, VisibilityScope
from tests.test_migration_revisions import load

ORG = UUID("0190a000-0000-7000-8000-000000000001")
OTHER_ORG = UUID("0190a000-0000-7000-8000-000000000002")
OWNER = UUID("0190a000-0000-7000-8000-0000000000a1")
CREATOR = UUID("0190a000-0000-7000-8000-0000000000a2")
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
T1 = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]


class FakeResult:
    def __init__(self, rows: Sequence[Any]) -> None:
        self._rows = list(rows)

    def scalar_one_or_none(self) -> Any:
        assert len(self._rows) <= 1
        return self._rows[0] if self._rows else None

    def scalars(self) -> "FakeResult":
        return self

    def all(self) -> list[Any]:
        return self._rows


class FakeSession:
    """Records statements; returns ``rows`` for every query. Never touches a database."""

    def __init__(self, rows: Sequence[Any] = ()) -> None:
        self.rows = list(rows)
        self.statements: list[str] = []
        self.params: list[dict[str, Any]] = []
        self.added: list[Any] = []
        self.flushes = 0

    async def execute(self, statement: Any) -> FakeResult:
        compiled = statement.compile(dialect=DIALECT)
        self.statements.append(str(compiled))
        self.params.append(dict(compiled.params))
        return FakeResult(self.rows)

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        self.flushes += 1


def scope(
    kind: ScopeKind = ScopeKind.ORGANIZATION,
    *,
    organization_id: UUID = ORG,
    owners: frozenset[UUID] = frozenset(),
    unassigned: bool = False,
    read_only: bool = False,
) -> VisibilityScope:
    return VisibilityScope(
        organization_id=organization_id,
        kind=kind,
        owner_ids=owners,
        include_unassigned_leads=unassigned,
        assignee_id=OWNER,
        read_only=read_only,
    )


def lead(**changes: Any) -> LeadRecord:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": uuid4(),
        "first_name": "Asha",
        "last_name": "Rao",
        "email": "asha@acme.example",
        "phone_raw": "+91 98765 43210",
        "phone_e164": "+919876543210",
        "customer_id": None,
        "company_name": "Acme",
        "job_title": "CEO",
        "source": LeadSource.REFERRAL,
        "industry": "Retail",
        "company_size": "11-50",
        "estimated_budget": Decimal("150000.00"),
        "requirements": "Pipeline reports",
        "timeline": LeadTimeline.ONE_TO_3_MONTHS,
        "decision_maker": DecisionMaker.YES,
        "notes": None,
        "status": LeadStatus.NEW,
        "lost_reason": None,
        "owner_id": OWNER,
        "created_by": CREATOR,
        "created_at": T0,
        "updated_at": T0,
    }
    values.update(changes)
    return LeadRecord(**values)


def sql_repo(session: FakeSession) -> SqlLeadRepository:
    return SqlLeadRepository(session)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- interface


def test_both_repositories_fit_the_interface() -> None:
    demo: LeadStore = InMemoryLeadRepository()
    sql: LeadStore = sql_repo(FakeSession())
    assert demo is not None
    assert sql is not None


def test_the_repositories_have_no_organization_wide_peek() -> None:
    """VIS-09 is served by ``label_of``, which never returns a lead."""
    assert not hasattr(SqlLeadRepository, "peek")
    assert not hasattr(InMemoryLeadRepository, "peek")
    assert not hasattr(SqlLeadRepository, "all_rows")


# --------------------------------------------------------------------------- mapping


def test_record_and_row_map_both_ways() -> None:
    record = lead(
        status=LeadStatus.CONVERTED,
        converted_contact_id=uuid4(),
        converted_customer_id=uuid4(),
        converted_at=T1,
        converted_by=CREATOR,
        archived_at=T1,
        archived_by=CREATOR,
    )
    row = lead_row(record)

    assert (row.source, row.timeline, row.decision_maker, row.status) == (
        "referral",
        "1_3_months",
        "yes",
        "converted",
    )
    assert lead_record(row) == record


def test_new_rows_leave_scoring_and_erasure_columns_to_the_database() -> None:
    row = lead_row(lead())
    for column in ("ai_score", "ai_scored_at", "erased_at", "erased_by", *SCORING_STATE_COLUMNS):
        assert column not in row.__dict__, column


# --------------------------------------------------------------------------- grants


def test_update_columns_are_the_revision_0006_grants_without_scoring_state() -> None:
    granted = set(load("0006_leads_sales").LEADS_UPDATE)
    assert set(LEAD_UPDATE_COLUMNS) == granted - set(SCORING_STATE_COLUMNS)
    assert not {"ai_score", "ai_scored_at", "erased_at", "erased_by"} & set(LEAD_UPDATE_COLUMNS)


def test_inserted_columns_are_within_the_revision_0006_grants() -> None:
    row = lead_row(lead())
    set_columns = {key for key in row.__dict__ if not key.startswith("_sa_")}
    assert set_columns <= set(load("0006_leads_sales").LEADS_INSERT)


# --------------------------------------------------------------------------- reads


@pytest.mark.asyncio
async def test_get_filters_by_organization_and_owner_scope() -> None:
    record = lead()
    session = FakeSession([lead_row(record)])

    found = await sql_repo(session).get(
        scope(ScopeKind.OWNERS, owners=frozenset({OWNER})), record.id
    )

    assert found == record
    sql, params = session.statements[0], session.params[0]
    assert "leads.organization_id = " in sql
    assert "leads.owner_id IN" in sql
    assert "leads.owner_id IS NULL" not in sql  # unassigned leads not in this scope
    assert ORG in params.values()


@pytest.mark.asyncio
async def test_a_scope_with_unassigned_leads_includes_them() -> None:
    session = FakeSession()

    await sql_repo(session).visible(
        scope(ScopeKind.OWNERS, owners=frozenset({OWNER}), unassigned=True)
    )

    assert "leads.owner_id IS NULL" in session.statements[0]


@pytest.mark.asyncio
async def test_none_scope_sees_no_leads() -> None:
    session = FakeSession()

    await sql_repo(session).visible(scope(ScopeKind.NONE, read_only=True))

    assert "false" in session.statements[0].lower()


@pytest.mark.asyncio
async def test_visible_can_leave_out_archived_leads() -> None:
    with_archived, without = FakeSession(), FakeSession()

    await sql_repo(with_archived).visible(scope())
    await sql_repo(without).visible(scope(), include_archived=False)

    assert "leads.archived_at IS NULL" not in with_archived.statements[0]
    assert "leads.archived_at IS NULL" in without.statements[0]
    assert "ORDER BY leads.created_at DESC" in without.statements[0]


@pytest.mark.asyncio
async def test_reads_refuse_an_org_scope_instead_of_a_visibility_scope() -> None:
    org_scope = OrgScope(organization_id=ORG, purpose=OrgScopePurpose.DUPLICATE_CHECK)

    with pytest.raises(ScopeViolation):
        await sql_repo(FakeSession()).get(org_scope, uuid4())  # type: ignore[arg-type]


# --------------------------------------------------------------------------- writes


@pytest.mark.asyncio
async def test_add_puts_the_row_in_the_session() -> None:
    session = FakeSession()
    record = lead(owner_id=None)  # unassigned (VIS-07)

    assert await sql_repo(session).add(scope(), record) == record
    assert [lead_record(row) for row in session.added] == [record]


@pytest.mark.asyncio
async def test_writes_refuse_read_only_scopes_and_other_organizations() -> None:
    repo = sql_repo(FakeSession([lead_row(lead())]))

    with pytest.raises(PermissionDenied):
        await repo.add(scope(read_only=True), lead())
    with pytest.raises(PermissionDenied):
        await repo.save(scope(read_only=True), lead())
    with pytest.raises(ScopeViolation):
        await repo.add(scope(), lead(organization_id=OTHER_ORG))


@pytest.mark.asyncio
async def test_save_refuses_a_lead_the_caller_cannot_see() -> None:
    with pytest.raises(ScopeViolation):
        await sql_repo(FakeSession(rows=[])).save(scope(), lead())


@pytest.mark.asyncio
async def test_save_writes_only_the_granted_columns() -> None:
    original = lead()
    row = lead_row(original)
    row.ai_score, row.ai_score_status, row.ai_score_stale = 82, "scored", False
    row.erased_at, row.erased_by = None, None
    changed = dataclasses.replace(
        original,
        status=LeadStatus.CONTACTED,
        owner_id=None,
        updated_at=T1,
        created_by=uuid4(),  # not granted: must not change
        created_at=T1,  # not granted: must not change
    )

    await sql_repo(FakeSession([row])).save(scope(), changed)

    assert (row.status, row.owner_id, row.updated_at) == ("contacted", None, T1)
    assert (row.created_by, row.created_at) == (CREATOR, T0)
    assert (row.ai_score, row.ai_score_status, row.ai_score_stale) == (82, "scored", False)


# --------------------------------------------------------------------------- duplicates


def duplicate_scope(purpose: OrgScopePurpose = OrgScopePurpose.DUPLICATE_CHECK) -> OrgScope:
    return OrgScope(organization_id=ORG, purpose=purpose)


@pytest.mark.asyncio
async def test_duplicates_use_the_indexed_columns_and_skip_archived_and_erased() -> None:
    session = FakeSession()
    exclude = uuid4()

    await sql_repo(session).find_duplicates(
        duplicate_scope(),
        email=" Asha@Acme.Example ",
        phone_e164="+919876543210",
        exclude_id=exclude,
    )

    sql, params = session.statements[0], session.params[0]
    assert "leads.email_normalized = " in sql
    assert "leads.phone_e164 = " in sql
    assert "leads.archived_at IS NULL" in sql
    assert "leads.erased_at IS NULL" in sql
    assert "leads.id != " in sql
    assert {"asha@acme.example", "+919876543210", exclude, ORG} <= set(params.values())


@pytest.mark.asyncio
async def test_duplicates_without_criteria_run_no_query() -> None:
    session = FakeSession()

    assert (
        await sql_repo(session).find_duplicates(duplicate_scope(), email=None, phone_e164=None)
        == []
    )
    assert session.statements == []


@pytest.mark.parametrize(
    "purpose", [p for p in OrgScopePurpose if p is not OrgScopePurpose.DUPLICATE_CHECK]
)
@pytest.mark.asyncio
async def test_duplicate_checks_need_the_duplicate_check_purpose(purpose: OrgScopePurpose) -> None:
    for repo in (sql_repo(FakeSession()), InMemoryLeadRepository()):
        with pytest.raises(ScopeViolation):
            await repo.find_duplicates(
                duplicate_scope(purpose), email="a@b.example", phone_e164=None
            )


@pytest.mark.asyncio
async def test_demo_duplicates_match_like_the_sql_query() -> None:
    target = lead(email="Asha@Acme.example ", phone_e164=None, phone_raw=None)
    by_phone = lead(email=None)
    archived = lead(archived_at=T1, archived_by=CREATOR)
    other_org = lead(organization_id=OTHER_ORG)
    unrelated = lead(email="someone@else.example", phone_e164="+441234567890", phone_raw="x")
    repo = InMemoryLeadRepository([target, by_phone, archived, other_org, unrelated])

    found = await repo.find_duplicates(
        duplicate_scope(), email="asha@acme.example", phone_e164="+919876543210"
    )
    assert {r.id for r in found} == {target.id, by_phone.id}

    excluded = await repo.find_duplicates(
        duplicate_scope(), email="asha@acme.example", phone_e164=None, exclude_id=target.id
    )
    assert excluded == []


def test_models_are_the_leads_table() -> None:
    assert Lead.__tablename__ == "leads"
