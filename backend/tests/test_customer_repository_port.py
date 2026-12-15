"""The async customer/contact repository interfaces and their two implementations. Offline.

- The PostgreSQL and the demo repositories implement the same interfaces
  (``CustomerStore``, ``ContactStore``), checked by mypy through the annotated assignments
  below.
- The demo repository's duplicate checks and CUST-07 reassignment have the meaning the
  PostgreSQL queries have (archived excluded, ``exclude_id``, purpose required).
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from g1crm.modules.customers.domain.records import ContactRecord, CustomerRecord
from g1crm.modules.customers.repository import memory, port, sql
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.visibility import OrgScope, OrgScopePurpose, ScopeKind, VisibilityScope

ORG = UUID("0190a000-0000-7000-8000-000000000001")
OWNER = UUID("0190a000-0000-7000-8000-0000000000a1")
OTHER_OWNER = UUID("0190a000-0000-7000-8000-0000000000a3")
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
T1 = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
EVERYTHING = VisibilityScope(
    organization_id=ORG,
    kind=ScopeKind.ORGANIZATION,
    owner_ids=frozenset(),
    include_unassigned_leads=False,
    assignee_id=None,
    read_only=False,
)
DUPLICATES = OrgScope(organization_id=ORG, purpose=OrgScopePurpose.DUPLICATE_CHECK)


def customer(name: str, website: str | None = None, **changes: Any) -> CustomerRecord:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": uuid4(),
        "name": name,
        "industry": None,
        "website": website,
        "business_email": None,
        "phone_raw": None,
        "phone_e164": None,
        "address": None,
        "company_size": None,
        "owner_id": OWNER,
        "notes": None,
        "created_by": OWNER,
        "created_at": T0,
        "updated_at": T0,
    }
    values.update(changes)
    return CustomerRecord(**values)


def contact(email: str | None, phone: str | None = None, **changes: Any) -> ContactRecord:
    values: dict[str, Any] = {
        "organization_id": ORG,
        "id": uuid4(),
        "first_name": "Ada",
        "last_name": "Lovelace",
        "email": email,
        "phone_raw": phone,
        "phone_e164": phone,
        "designation": None,
        "customer_id": None,
        "owner_id": OWNER,
        "notes": None,
        "created_by": OWNER,
        "created_at": T0,
        "updated_at": T0,
    }
    values.update(changes)
    return ContactRecord(**values)


def test_both_implementations_fit_the_interfaces() -> None:
    """Checked by mypy (strict); the asserts only make the assignments used."""
    demo_customers: port.CustomerStore = memory.CustomerRepository([])
    demo_contacts: port.ContactStore = memory.ContactRepository([])
    sql_customers: port.CustomerStore = sql.SqlCustomerRepository(None)  # type: ignore[arg-type]
    sql_contacts: port.ContactStore = sql.SqlContactRepository(None)  # type: ignore[arg-type]

    assert all((demo_customers, demo_contacts, sql_customers, sql_contacts))


def test_no_repository_returns_a_whole_record_without_visibility() -> None:
    for module in (sql.SqlCustomerRepository, sql.SqlContactRepository):
        assert not hasattr(module, "peek")
    for demo in (memory.CustomerRepository, memory.ContactRepository):
        assert not hasattr(demo, "peek")


@pytest.mark.asyncio
async def test_demo_customer_duplicates_match_name_or_domain_of_active_rows() -> None:
    same_name = customer(" acme LTD ")
    same_domain = customer("Other", "https://www.acme.example/x")
    archived = customer("Acme Ltd", archived_at=T1, archived_by=OWNER)
    excluded = customer("Acme Ltd")
    repo = memory.CustomerRepository([same_name, same_domain, archived, excluded, customer("Z")])

    found = await repo.find_duplicates(
        DUPLICATES, name="Acme Ltd", domain="acme.example", exclude_id=excluded.id
    )

    assert {r.id for r in found} == {same_name.id, same_domain.id}


@pytest.mark.asyncio
async def test_demo_contact_duplicates_match_email_or_phone_of_active_rows() -> None:
    by_email = contact(" ADA@acme.example ")
    by_phone = contact(None, "+442079460000")
    archived = contact("ada@acme.example", archived_at=T1, archived_by=OWNER)
    repo = memory.ContactRepository([by_email, by_phone, archived, contact("x@y.example")])

    found = await repo.find_duplicates(
        DUPLICATES, email="ada@ACME.example", phone_e164="+442079460000"
    )

    assert {r.id for r in found} == {by_email.id, by_phone.id}


@pytest.mark.asyncio
async def test_demo_duplicate_checks_need_the_duplicate_check_purpose() -> None:
    wrong = OrgScope(organization_id=ORG, purpose=OrgScopePurpose.SYSTEM_JOB)

    with pytest.raises(ScopeViolation):
        await memory.CustomerRepository([]).find_duplicates(wrong, name="A", domain=None)
    with pytest.raises(ScopeViolation):
        await memory.ContactRepository([]).find_duplicates(wrong, email="a@b.c", phone_e164=None)


@pytest.mark.asyncio
async def test_demo_reassign_owner_moves_only_the_previous_owners_contacts() -> None:
    company = uuid4()
    moves = contact("a@x.example", customer_id=company)
    other_owner = contact("b@x.example", customer_id=company, owner_id=OTHER_OWNER)
    other_company = contact("c@x.example", customer_id=uuid4())
    repo = memory.ContactRepository([moves, other_owner, other_company])
    new_owner = uuid4()

    before = await repo.reassign_owner(EVERYTHING, company, OWNER, new_owner, T1)

    assert [r.id for r in before] == [moves.id]
    assert before[0].owner_id == OWNER  # returned as it was before the move
    rows = {r.id: r for r in repo.all_rows(ORG)}
    assert (rows[moves.id].owner_id, rows[moves.id].updated_at) == (new_owner, T1)
    assert rows[other_owner.id].owner_id == OTHER_OWNER
    assert rows[other_company.id].owner_id == OWNER
