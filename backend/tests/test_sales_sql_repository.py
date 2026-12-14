"""PostgreSQL opportunity repository and the async interface, offline (no database).

Checks mapping, organization and owner visibility, the revision 0006 grants, write refusals,
the demo repository's organization-wide lookups, and that both repositories fit the
interface the opportunity service depends on (checked by mypy). Behaviour against
PostgreSQL (RLS, grants, indexes) is not proven here.
"""

import dataclasses
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from g1crm.modules.sales.domain.records import OpportunityRecord
from g1crm.modules.sales.repository.memory import OpportunityRepository as DemoRepository
from g1crm.modules.sales.repository.port import OpportunityRepository, OpportunityStore
from g1crm.modules.sales.repository.sql import (
    OPPORTUNITY_UPDATE_COLUMNS,
    SqlOpportunityRepository,
    opportunity_record,
    opportunity_row,
)
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.visibility import ScopeKind, VisibilityScope
from tests.support.fake_session import FakeSession, set_columns
from tests.test_migration_revisions import load

ORG = UUID("0190a000-0000-7000-8000-000000000001")
OTHER_ORG = UUID("0190a000-0000-7000-8000-000000000002")
OWNER = UUID("0190a000-0000-7000-8000-0000000000a1")
NEW_OWNER = UUID("0190a000-0000-7000-8000-0000000000a3")
CREATOR = UUID("0190a000-0000-7000-8000-0000000000a2")
CUSTOMER = UUID("0190a000-0000-7000-8000-0000000000c1")
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
T1 = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


def scope(
    kind: ScopeKind = ScopeKind.ORGANIZATION,
    *,
    owners: frozenset[UUID] = frozenset(),
    read_only: bool = False,
) -> VisibilityScope:
    return VisibilityScope(
        organization_id=ORG,
        kind=kind,
        owner_ids=owners,
        include_unassigned_leads=False,
        assignee_id=OWNER,
        read_only=read_only,
    )


def deal(**changes: Any) -> OpportunityRecord:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": uuid4(),
        "name": "Uniforms",
        "customer_id": CUSTOMER,
        "primary_contact_id": None,
        "associated_lead_id": None,
        "value": Decimal("250000.00"),
        "stage_id": uuid4(),
        "stage_type": "open",
        "expected_close_date": date(2027, 1, 31),
        "owner_id": OWNER,
        "lost_reason": None,
        "closed_at": None,
        "owner_at_close_id": None,
        "created_by": CREATOR,
        "created_at": T0,
        "updated_at": T0,
    }
    values.update(changes)
    return OpportunityRecord(**values)


def sql_repo(session: FakeSession) -> SqlOpportunityRepository:
    return SqlOpportunityRepository(session)  # type: ignore[arg-type]


def test_both_repositories_fit_the_interface() -> None:
    demo: OpportunityRepository = DemoRepository()
    sql: OpportunityStore = sql_repo(FakeSession())
    assert demo is not None and sql is not None


def test_the_sql_repository_has_no_organization_wide_lookup() -> None:
    for name in (
        "peek",
        "all_rows",
        "has_open_for_customer",
        "contact_used_with_other_customer",
        "reassign_open_for_customer",
    ):
        assert not hasattr(SqlOpportunityRepository, name), name


def test_record_and_row_map_both_ways() -> None:
    record = deal(
        stage_type="lost",
        lost_reason="Budget cut",
        closed_at=T1,
        owner_at_close_id=OWNER,
        associated_lead_id=uuid4(),
        archived_at=T1,
        archived_by=CREATOR,
    )
    assert opportunity_record(opportunity_row(record)) == record


def test_update_columns_are_exactly_the_revision_0006_grants() -> None:
    assert set(OPPORTUNITY_UPDATE_COLUMNS) == set(load("0006_leads_sales").OPPORTUNITIES_UPDATE)


def test_the_associated_lead_is_editable_as_opp_api_05_says() -> None:
    assert "associated_lead_id" in load("0006_leads_sales").OPPORTUNITIES_UPDATE


def test_inserted_columns_are_within_the_revision_0006_grants() -> None:
    assert set_columns(opportunity_row(deal())) <= set(
        load("0006_leads_sales").OPPORTUNITIES_INSERT
    )


@pytest.mark.asyncio
async def test_get_filters_by_organization_and_owner_scope() -> None:
    record = deal()
    session = FakeSession([opportunity_row(record)])

    found = await sql_repo(session).get(
        scope(ScopeKind.OWNERS, owners=frozenset({OWNER})), record.id
    )

    assert found == record
    sql, params = session.statements[0], session.params[0]
    assert "opportunities.organization_id = " in sql
    assert "opportunities.owner_id IN" in sql
    assert "opportunities.owner_id IS NULL" not in sql  # always owned (VIS-07)
    assert ORG in params.values()


@pytest.mark.asyncio
async def test_none_scope_sees_nothing_and_archived_can_be_left_out() -> None:
    none, active = FakeSession(), FakeSession()

    await sql_repo(none).visible(scope(ScopeKind.NONE, read_only=True))
    await sql_repo(active).visible(scope(), include_archived=False)

    assert "false" in none.statements[0].lower()
    assert "opportunities.archived_at IS NULL" in active.statements[0]


@pytest.mark.asyncio
async def test_add_puts_the_row_in_the_session_whoever_owns_it() -> None:
    session = FakeSession()
    record = deal(owner_id=NEW_OWNER)  # owner chosen by an Org Admin (D3-24)

    await sql_repo(session).add(scope(ScopeKind.OWNERS, owners=frozenset({OWNER})), record)

    assert [opportunity_record(row) for row in session.added] == [record]


@pytest.mark.asyncio
async def test_writes_refuse_read_only_scopes_other_orgs_and_invisible_rows() -> None:
    repo = sql_repo(FakeSession([opportunity_row(deal())]))
    with pytest.raises(PermissionDenied):
        await repo.add(scope(read_only=True), deal())
    with pytest.raises(PermissionDenied):
        await repo.save(scope(read_only=True), deal())
    with pytest.raises(ScopeViolation):
        await repo.add(scope(), deal(organization_id=OTHER_ORG))
    with pytest.raises(ScopeViolation):
        await sql_repo(FakeSession()).save(scope(), deal())


@pytest.mark.asyncio
async def test_save_writes_only_the_granted_columns() -> None:
    original = deal()
    row = opportunity_row(original)
    changed = dataclasses.replace(
        original, stage_type="won", closed_at=T1, owner_at_close_id=OWNER, created_by=uuid4()
    )

    await sql_repo(FakeSession([row])).save(scope(), changed)

    assert (row.stage_type, row.closed_at, row.owner_at_close_id) == ("won", T1, OWNER)
    assert row.created_by == CREATOR


# ------------------------------------------------------------------ demo lookups


@pytest.mark.asyncio
async def test_demo_lookups_and_cust_07_reassignment() -> None:
    contact = uuid4()
    open_mine = deal(primary_contact_id=contact)
    won_mine = deal(stage_type="won", closed_at=T1, owner_at_close_id=OWNER)
    open_other_owner = deal(owner_id=NEW_OWNER)
    archived_open = deal(customer_id=uuid4(), archived_at=T1, archived_by=CREATOR)
    repo = DemoRepository([open_mine, won_mine, open_other_owner, archived_open])

    assert await repo.has_open_for_customer(ORG, CUSTOMER)
    assert not await repo.has_open_for_customer(ORG, archived_open.customer_id or uuid4())
    assert await repo.contact_used_with_other_customer(ORG, contact, uuid4())
    assert not await repo.contact_used_with_other_customer(ORG, contact, CUSTOMER)

    moved = await repo.reassign_open_for_customer(ORG, CUSTOMER, OWNER, NEW_OWNER, T1)

    assert [r.id for r in moved] == [open_mine.id]  # open, same customer and owner only
    assert moved[0].owner_id == OWNER  # as it was before the move
    after = await repo.peek(ORG, open_mine.id)
    assert after is not None and (after.owner_id, after.updated_at) == (NEW_OWNER, T1)
    still_won = await repo.peek(ORG, won_mine.id)
    assert still_won is not None and still_won.owner_id == OWNER
