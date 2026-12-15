"""PostgreSQL customer and contact repositories, offline (no database, no network).

A fake ``AsyncSession`` records each statement and returns canned rows. The tests check:

- mapping between domain records and ORM rows, both ways;
- every read starts with the organization and the caller's visibility (LLD 1.7);
- writes refuse read-only scopes, other organizations and rows the caller cannot see;
- ``save`` writes exactly the columns revision 0005 grants for UPDATE, never others;
- duplicate checks need ``OrgScopePurpose.DUPLICATE_CHECK`` and use the indexed columns.

Behaviour against PostgreSQL (RLS, grants, the real indexes) is not proven here.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from types import ModuleType
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.dialects import postgresql

from g1crm.modules.customers.domain.records import CompanySize, ContactRecord, CustomerRecord
from g1crm.modules.customers.repository.models import Contact, Customer
from g1crm.modules.customers.repository.sql import (
    CONTACT_UPDATE_COLUMNS,
    CUSTOMER_UPDATE_COLUMNS,
    SqlContactRepository,
    SqlCustomerRepository,
    contact_record,
    contact_row,
    customer_record,
    customer_row,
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
    read_only: bool = False,
) -> VisibilityScope:
    return VisibilityScope(
        organization_id=organization_id,
        kind=kind,
        owner_ids=owners,
        include_unassigned_leads=False,
        assignee_id=OWNER,
        read_only=read_only,
    )


def customer(**changes: Any) -> CustomerRecord:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": uuid4(),
        "name": "Acme Ltd",
        "industry": "Manufacturing",
        "website": "https://www.Acme.example/about",
        "business_email": "sales@acme.example",
        "phone_raw": "+44 20 7946 0000",
        "phone_e164": "+442079460000",
        "address": "1 High Street",
        "company_size": CompanySize.S51_200,
        "owner_id": OWNER,
        "notes": None,
        "created_by": CREATOR,
        "created_at": T0,
        "updated_at": T0,
    }
    values.update(changes)
    return CustomerRecord(**values)


def contact(**changes: Any) -> ContactRecord:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": uuid4(),
        "first_name": "Ada",
        "last_name": "Lovelace",
        "email": "ada@acme.example",
        "phone_raw": None,
        "phone_e164": None,
        "designation": "CTO",
        "customer_id": None,
        "owner_id": OWNER,
        "notes": None,
        "created_by": CREATOR,
        "created_at": T0,
        "updated_at": T0,
    }
    values.update(changes)
    return ContactRecord(**values)


# --------------------------------------------------------------------------- mapping


def test_customer_record_and_row_map_both_ways() -> None:
    record = customer()
    row = customer_row(record)

    assert row.website_domain == "acme.example"  # derived (LLD 2.3.4)
    assert row.company_size == "51-200"
    assert customer_record(row) == record


def test_contact_record_and_row_map_both_ways() -> None:
    record = contact(customer_id=uuid4(), archived_at=T1, archived_by=CREATOR)

    assert contact_record(contact_row(record)) == record


def test_contact_rows_never_carry_erasure_columns() -> None:
    row = contact_row(contact())

    assert row.erased_at is None
    assert row.erased_by is None


# --------------------------------------------------------------------------- grants


def revision() -> ModuleType:
    return load("0005_customers")


def test_update_columns_are_exactly_the_revision_0005_grants() -> None:
    assert set(CUSTOMER_UPDATE_COLUMNS) == set(revision().CUSTOMERS_UPDATE)
    assert set(CONTACT_UPDATE_COLUMNS) == set(revision().CONTACTS_UPDATE)


def _set_columns(row: Any) -> set[str]:
    return {key for key in row.__dict__ if not key.startswith("_sa_")}


def test_inserted_columns_are_within_the_revision_0005_grants() -> None:
    assert _set_columns(customer_row(customer())) <= set(revision().CUSTOMERS_INSERT)
    assert _set_columns(contact_row(contact())) <= set(revision().CONTACTS_INSERT)


# --------------------------------------------------------------------------- reads


@pytest.mark.asyncio
async def test_get_filters_by_organization_and_owner_scope() -> None:
    record = customer()
    session = FakeSession([customer_row(record)])
    repo = SqlCustomerRepository(session)  # type: ignore[arg-type]

    found = await repo.get(scope(ScopeKind.OWNERS, owners=frozenset({OWNER})), record.id)

    assert found == record
    sql, params = session.statements[0], session.params[0]
    assert "customers.organization_id = " in sql
    assert "customers.owner_id IN" in sql
    assert "archived_at IS NULL" not in sql  # archived records are found, as in the demo
    assert ORG in params.values()


@pytest.mark.asyncio
async def test_none_scope_sees_no_customers() -> None:
    session = FakeSession()
    await SqlCustomerRepository(session).visible(scope(ScopeKind.NONE))  # type: ignore[arg-type]

    assert "false" in session.statements[0].lower()


@pytest.mark.asyncio
async def test_visible_can_leave_out_archived_records() -> None:
    session = FakeSession()
    repo = SqlContactRepository(session)  # type: ignore[arg-type]

    await repo.visible(scope(), include_archived=False)

    assert "contacts.archived_at IS NULL" in session.statements[0]


@pytest.mark.asyncio
async def test_reads_refuse_an_org_scope_instead_of_a_visibility_scope() -> None:
    repo = SqlCustomerRepository(FakeSession())  # type: ignore[arg-type]
    org_scope = OrgScope(organization_id=ORG, purpose=OrgScopePurpose.DUPLICATE_CHECK)

    with pytest.raises(ScopeViolation):
        await repo.get(org_scope, uuid4())  # type: ignore[arg-type]


# --------------------------------------------------------------------------- writes


@pytest.mark.asyncio
async def test_add_puts_the_row_in_the_session() -> None:
    session = FakeSession()
    record = customer()

    await SqlCustomerRepository(session).add(scope(), record)  # type: ignore[arg-type]

    assert len(session.added) == 1
    assert isinstance(session.added[0], Customer)
    assert session.added[0].id == record.id


@pytest.mark.parametrize("repo_type", [SqlCustomerRepository, SqlContactRepository])
@pytest.mark.asyncio
async def test_writes_refuse_read_only_scopes(repo_type: type[Any]) -> None:
    record = customer() if repo_type is SqlCustomerRepository else contact()
    repo = repo_type(FakeSession())

    with pytest.raises(PermissionDenied):
        await repo.add(scope(read_only=True), record)
    with pytest.raises(PermissionDenied):
        await repo.save(scope(read_only=True), record)


@pytest.mark.asyncio
async def test_writes_refuse_another_organization() -> None:
    session = FakeSession()
    repo = SqlCustomerRepository(session)  # type: ignore[arg-type]

    with pytest.raises(ScopeViolation):
        await repo.add(scope(organization_id=OTHER_ORG), customer())
    assert session.added == []


@pytest.mark.asyncio
async def test_save_refuses_a_row_the_caller_cannot_see() -> None:
    repo = SqlContactRepository(FakeSession(rows=[]))  # type: ignore[arg-type]

    with pytest.raises(ScopeViolation):
        await repo.save(scope(), contact())


@pytest.mark.asyncio
async def test_save_writes_only_the_granted_columns() -> None:
    original = customer()
    row = customer_row(original)
    session = FakeSession([row])
    changed = customer(
        id=original.id,
        name="Acme Group",
        website="https://acme-group.example",
        updated_at=T1,
        created_by=uuid4(),  # not granted: must not change
        created_at=T1,  # not granted: must not change
    )

    await SqlCustomerRepository(session).save(scope(), changed)  # type: ignore[arg-type]

    assert (row.name, row.website_domain, row.updated_at) == (
        "Acme Group",
        "acme-group.example",
        T1,
    )
    assert (row.created_by, row.created_at) == (CREATOR, T0)


@pytest.mark.asyncio
async def test_contact_save_never_writes_erasure_columns() -> None:
    row = contact_row(contact())
    row.erased_at, row.erased_by = T1, CREATOR  # erased by sec.erase_personal_data
    session = FakeSession([row])

    await SqlContactRepository(session).save(  # type: ignore[arg-type]
        scope(), contact(id=row.id, first_name="Augusta")
    )

    assert (row.first_name, row.erased_at, row.erased_by) == ("Augusta", T1, CREATOR)


# --------------------------------------------------------------------------- duplicates


def duplicate_scope(purpose: OrgScopePurpose = OrgScopePurpose.DUPLICATE_CHECK) -> OrgScope:
    return OrgScope(organization_id=ORG, purpose=purpose)


@pytest.mark.asyncio
async def test_customer_duplicates_match_normalized_name_or_domain() -> None:
    session = FakeSession()
    exclude = uuid4()

    await SqlCustomerRepository(session).find_duplicates(  # type: ignore[arg-type]
        duplicate_scope(), name="  ACME Ltd ", domain="acme.example", exclude_id=exclude
    )

    sql, params = session.statements[0], session.params[0]
    assert "customers.name_normalized = " in sql
    assert "customers.website_domain = " in sql
    assert "customers.archived_at IS NULL" in sql
    assert "customers.id != " in sql
    assert {"acme ltd", "acme.example", exclude, ORG} <= set(params.values())


@pytest.mark.asyncio
async def test_contact_duplicates_skip_archived_and_erased_contacts() -> None:
    session = FakeSession()

    await SqlContactRepository(session).find_duplicates(  # type: ignore[arg-type]
        duplicate_scope(), email=" Ada@Acme.Example ", phone_e164="+442079460000"
    )

    sql, params = session.statements[0], session.params[0]
    assert "contacts.archived_at IS NULL" in sql
    assert "contacts.erased_at IS NULL" in sql
    assert "ada@acme.example" in params.values()


@pytest.mark.asyncio
async def test_duplicates_without_criteria_run_no_query() -> None:
    session = FakeSession()

    found = await SqlCustomerRepository(session).find_duplicates(  # type: ignore[arg-type]
        duplicate_scope(), name=None, domain=None
    )

    assert found == []
    assert session.statements == []


@pytest.mark.parametrize(
    "purpose", [p for p in OrgScopePurpose if p is not OrgScopePurpose.DUPLICATE_CHECK]
)
@pytest.mark.asyncio
async def test_duplicate_checks_need_the_duplicate_check_purpose(
    purpose: OrgScopePurpose,
) -> None:
    repo = SqlContactRepository(FakeSession())  # type: ignore[arg-type]

    with pytest.raises(ScopeViolation):
        await repo.find_duplicates(duplicate_scope(purpose), email="a@b.example", phone_e164=None)


def test_models_are_the_customer_tables() -> None:
    assert Customer.__tablename__ == "customers"
    assert Contact.__tablename__ == "contacts"
