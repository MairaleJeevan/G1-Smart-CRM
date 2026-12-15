"""``LINKED_RECORD_LABEL`` and ``LINKED_RECORD_INTEGRITY`` (Project Owner decision, F6 Part 2).

Repository level, offline: the in-memory repositories run; the PostgreSQL ones compile each
statement against a fake session. What the database adds (row-level security) is in
``tests/integration/shared/db/test_crm_services_postgres.py``.
"""

from collections.abc import Awaitable, Callable
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.customers.repository import memory as customers_memory
from g1crm.modules.customers.repository.sql import (
    SqlContactRepository,
    SqlCustomerRepository,
    contact_row,
)
from g1crm.modules.leads.repository.memory import InMemoryLeadRepository
from g1crm.modules.leads.repository.sql import SqlLeadRepository
from g1crm.modules.sales.repository.memory import OpportunityRepository
from g1crm.modules.sales.repository.sql import SqlOpportunityRepository, opportunity_row
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.records import LinkedLabel
from g1crm.shared.visibility import OrgScope, OrgScopePurpose
from tests.support.fake_session import FakeSession
from tests.test_customers_sql_repository import contact, customer
from tests.test_leads_sql_repository import ORG, OTHER_ORG, OWNER, T1, lead, scope
from tests.test_sales_sql_repository import deal

LABEL = OrgScope(ORG, OrgScopePurpose.LINKED_RECORD_LABEL)
CHECK = OrgScope(ORG, OrgScopePurpose.LINKED_RECORD_INTEGRITY)

type Make = Callable[..., Any]
KINDS: dict[str, tuple[Make, Make, Make, str, str]] = {
    # record, in-memory repository, SQL repository, label, the SELECT list
    "customer": (
        customer,
        customers_memory.CustomerRepository,
        SqlCustomerRepository,
        "name",
        "customers.name",
    ),
    "contact": (
        contact,
        customers_memory.ContactRepository,
        SqlContactRepository,
        "full_name",
        "contacts.first_name, contacts.last_name",
    ),
    "lead": (
        lead,
        InMemoryLeadRepository,
        SqlLeadRepository,
        "full_name",
        "leads.first_name, leads.last_name",
    ),
    "opportunity": (
        deal,
        OpportunityRepository,
        SqlOpportunityRepository,
        "name",
        "opportunities.name",
    ),
}


def fake(*rows: Any) -> tuple[FakeSession, AsyncSession]:
    session = FakeSession(rows)
    return session, cast(AsyncSession, session)


# ---------------------------------------------------------------- labels


@pytest.mark.parametrize("kind", sorted(KINDS))
@pytest.mark.asyncio
async def test_a_label_is_the_name_of_one_record_of_the_organization(kind: str) -> None:
    make, memory, _, attribute, _ = KINDS[kind]
    record, archived = make(), make(archived_at=T1, archived_by=OWNER)
    repo = memory([record, archived])

    assert await repo.label_of(LABEL, record.id) == LinkedLabel(
        record.id, getattr(record, attribute), False
    )
    assert (await repo.label_of(LABEL, archived.id)).archived is True
    assert await repo.label_of(LABEL, uuid4()) is None
    other = OrgScope(OTHER_ORG, OrgScopePurpose.LINKED_RECORD_LABEL)
    assert await repo.label_of(other, record.id) is None


@pytest.mark.parametrize("kind", sorted(KINDS))
@pytest.mark.asyncio
async def test_the_label_query_reads_the_display_name_only(kind: str) -> None:
    _, _, make_sql, _, columns = KINDS[kind]
    record_id = uuid4()
    session, db = fake((record_id, False, "Asha", "Rao"))

    assert await make_sql(db).label_of(LABEL, record_id) == LinkedLabel(
        record_id, "Asha Rao", False
    )

    (statement,), (params,) = session.statements, session.params
    table = columns.split(".")[0]
    selected = " ".join(statement.split(" \nFROM ")[0].split())
    assert selected == (f"SELECT {table}.id, {table}.archived_at IS NOT NULL AS anon_1, {columns}")
    assert f"{table}.organization_id = " in statement and f"{table}.id = " in statement
    assert set(params.values()) == {ORG, record_id}


# ---------------------------------------------------------------- integrity


@pytest.mark.asyncio
async def test_integrity_checks_answer_yes_or_no() -> None:
    company = uuid4()
    person = contact(customer_id=company)
    contacts = customers_memory.ContactRepository([person])

    assert await contacts.belongs_to_customer(CHECK, person.id, company) is True
    assert await contacts.belongs_to_customer(CHECK, person.id, uuid4()) is False
    assert await contacts.belongs_to_customer(CHECK, uuid4(), company) is False
    other = OrgScope(OTHER_ORG, OrgScopePurpose.LINKED_RECORD_INTEGRITY)
    assert await contacts.belongs_to_customer(other, person.id, company) is False


CHECKS: dict[str, tuple[Make, Callable[[Any, OrgScope], Awaitable[bool]], tuple[str, ...]]] = {
    "belongs_to_customer": (
        SqlContactRepository,
        lambda r, s: r.belongs_to_customer(s, uuid4(), uuid4()),
        ("contacts.id = ", "contacts.customer_id = "),
    ),
    "has_open_for_customer": (
        SqlOpportunityRepository,
        lambda r, s: r.has_open_for_customer(s, uuid4()),
        (
            "opportunities.customer_id = ",
            "opportunities.stage_type = ",
            "opportunities.archived_at IS NULL",
        ),
    ),
    "contact_used_with_other_customer": (
        SqlOpportunityRepository,
        lambda r, s: r.contact_used_with_other_customer(s, uuid4(), uuid4()),
        (
            "opportunities.primary_contact_id = ",
            "opportunities.customer_id IS NOT NULL",
            "opportunities.customer_id != ",
        ),
    ),
}


@pytest.mark.parametrize("check", sorted(CHECKS))
@pytest.mark.parametrize("answer", [True, False])
@pytest.mark.asyncio
async def test_an_integrity_query_is_an_exists_and_returns_no_column(
    check: str, answer: bool
) -> None:
    make_sql, run, conditions = CHECKS[check]
    session, db = fake(answer)

    assert await run(make_sql(db), CHECK) is answer

    (statement,), (params,) = session.statements, session.params
    assert statement.startswith("SELECT EXISTS (SELECT ")
    assert "organization_id = " in statement and ORG in params.values()
    for condition in conditions:
        assert condition in statement
    # LLD 3.9.1: the linked contact is held, and still only a yes or no comes back.
    holds = check == "belongs_to_customer"
    assert (statement.count("FOR SHARE"), session.flushes) == ((1, 1) if holds else (0, 0))


@pytest.mark.asyncio
async def test_a_contact_without_a_new_customer_is_compared_with_every_customer() -> None:
    session, db = fake(False)
    await SqlOpportunityRepository(db).contact_used_with_other_customer(CHECK, uuid4(), None)

    assert "customer_id IS NOT NULL" in session.statements[0]
    assert "customer_id != " not in session.statements[0]


# ---------------------------------------------------------------- nothing else is possible

USES: dict[str, tuple[OrgScopePurpose, Callable[[Any, Any], Awaitable[Any]], list[Make]]] = {
    **{
        f"label_of {kind}": (
            OrgScopePurpose.LINKED_RECORD_LABEL,
            lambda r, s: r.label_of(s, uuid4()),
            [memory, make_sql],
        )
        for kind, (_, memory, make_sql, _, _) in KINDS.items()
    },
    "belongs_to_customer": (
        OrgScopePurpose.LINKED_RECORD_INTEGRITY,
        CHECKS["belongs_to_customer"][1],
        [customers_memory.ContactRepository, SqlContactRepository],
    ),
    "has_open_for_customer": (
        OrgScopePurpose.LINKED_RECORD_INTEGRITY,
        CHECKS["has_open_for_customer"][1],
        [OpportunityRepository, SqlOpportunityRepository],
    ),
    "contact_used_with_other_customer": (
        OrgScopePurpose.LINKED_RECORD_INTEGRITY,
        CHECKS["contact_used_with_other_customer"][1],
        [OpportunityRepository, SqlOpportunityRepository],
    ),
}


def build(make: Make, session: AsyncSession) -> Any:
    return make(session) if make.__name__.startswith("Sql") else make([])


@pytest.mark.parametrize("use", sorted(USES))
@pytest.mark.asyncio
async def test_each_lookup_accepts_its_own_purpose_only(use: str) -> None:
    allowed, run, makes = USES[use]
    for make in makes:
        session, db = fake()
        refused: list[Any] = [OrgScope(ORG, p) for p in OrgScopePurpose if p is not allowed]
        for wrong in [*refused, scope(), None]:
            with pytest.raises(ScopeViolation):
                await run(build(make, db), wrong)
        assert session.statements == []
        await run(build(make, db), OrgScope(ORG, allowed))


@pytest.mark.parametrize("kind", sorted(KINDS))
@pytest.mark.parametrize("purpose_scope", [LABEL, CHECK], ids=["label", "integrity"])
@pytest.mark.asyncio
async def test_no_record_is_read_locked_or_written_with_a_linked_purpose(
    kind: str, purpose_scope: Any
) -> None:
    """The SQL repositories refuse the scope before any statement is sent."""
    make, _, make_sql, _, _ = KINDS[kind]
    session, db = fake()
    repo = make_sql(db)
    for attempt in (
        lambda: repo.get(purpose_scope, uuid4()),
        lambda: repo.visible(purpose_scope),
        lambda: repo.lock_many(purpose_scope, [uuid4()]),
        lambda: repo.add(purpose_scope, make()),
        lambda: repo.save(purpose_scope, make()),
    ):
        with pytest.raises(ScopeViolation):
            await attempt()
    assert session.statements == [] == session.added


# ---------------------------------------------------------------- flush and CUST-07


@pytest.mark.parametrize("kind", sorted(KINDS))
@pytest.mark.asyncio
async def test_every_write_is_flushed(kind: str) -> None:
    make, _, make_sql, _, _ = KINDS[kind]
    session, db = fake()
    await make_sql(db).add(scope(), make())
    assert session.flushes == 1 and len(session.added) == 1

    stored, saving = fake(session.added[0])
    await make_sql(saving).save(scope(), make(id=session.added[0].id))
    assert stored.flushes == 1


MOVES: dict[str, tuple[Make, Callable[[Any, Any, UUID], Awaitable[Any]], Make, str]] = {
    "contacts": (
        SqlContactRepository,
        lambda r, s, to: r.reassign_owner(s, uuid4(), OWNER, to, T1),
        lambda: contact_row(contact()),
        "contacts",
    ),
    "opportunities": (
        SqlOpportunityRepository,
        lambda r, s, to: r.reassign_open_for_customer(s, uuid4(), OWNER, to, T1),
        lambda: opportunity_row(deal()),
        "opportunities",
    ),
}


@pytest.mark.parametrize("kind", sorted(MOVES))
@pytest.mark.asyncio
async def test_cust_07_moves_rows_locked_in_the_callers_scope(kind: str) -> None:
    make_sql, move, make_row, table = MOVES[kind]
    row, new_owner = make_row(), uuid4()
    session, db = fake(row)
    mine = scope(kind=cast(Any, "owners"), owners=frozenset({OWNER}))

    (before,) = await move(make_sql(db), mine, new_owner)

    assert before.owner_id == OWNER  # as it was before the move
    assert (row.owner_id, row.updated_at) == (new_owner, T1)
    statement = session.statements[0]
    assert statement.endswith("FOR UPDATE") and f"ORDER BY {table}.id" in statement
    assert f"{table}.owner_id IN" in statement  # the caller's visibility
    assert f"{table}.owner_id = " in statement and f"{table}.customer_id = " in statement
    assert (f"{table}.stage_type = " in statement) is (kind == "opportunities")
    assert session.flushes == 2  # before the lock, and after the move


@pytest.mark.parametrize("kind", sorted(MOVES))
@pytest.mark.asyncio
async def test_cust_07_refuses_a_viewer_and_an_org_wide_scope(kind: str) -> None:
    make_sql, move, _, _ = MOVES[kind]
    session, db = fake()
    with pytest.raises(PermissionDenied):
        await move(make_sql(db), scope(read_only=True), uuid4())
    for wrong in (LABEL, CHECK):
        with pytest.raises(ScopeViolation):
            await move(make_sql(db), wrong, uuid4())
    assert session.statements == []
