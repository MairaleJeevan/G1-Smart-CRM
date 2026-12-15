"""PostgreSQL customer and contact repositories (LLD 1.7, 2.3.4). Async; never commit.

They offer what the in-memory demo repositories offer (``memory.py``), with the same
meaning, as ``async`` methods over the ``customers`` and ``contacts`` tables:

- ``get`` / ``visible``: through ``ScopedRepository._select``: organization, then the
  caller's visibility (VIS-07: customers and contacts are always owned). Archived records
  are included, as in the demo; the service decides what to show.
- ``label_of`` (``LINKED_RECORD_LABEL``, VIS-09) and ``belongs_to_customer``
  (``LINKED_RECORD_INTEGRITY``): through ``OrgRepository``, which reads nothing but the
  display name, or a yes or no.
- ``find_duplicates``: CUST-04 and LEAD-07 matches as indexed queries (LLD 2.6.2
  ``*_dup`` and ``*_name_active`` indexes), under ``OrgScopePurpose.DUPLICATE_CHECK``.
- ``add`` / ``save``: refuse read-only scopes and other organizations. ``save`` loads the
  visible row first and copies only the columns that revision ``0005_customers`` grants
  for UPDATE (``CUSTOMER_UPDATE_COLUMNS``, ``CONTACT_UPDATE_COLUMNS``), so a change the
  database would refuse is never sent. ``erased_at``/``erased_by`` are never written here
  (``sec.erase_personal_data``, AUD-20).

Row-level security filters every statement again in the database (HLD 6.1).

The session does not autoflush, so every write flushes: later reads and event handlers of the
same transaction see it, and foreign keys are checked in the order of the writes.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any, ClassVar, Final
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.customers.domain.records import (
    CompanySize,
    ContactRecord,
    CustomerRecord,
    normalized_name,
)
from g1crm.modules.customers.repository.models import Contact, Customer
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

# Customers and contacts are always owned (VIS-07): the owner rule, no unassigned rows.
OWNED_RULE: Final = ScopeRule(
    owner_column="owner_id",
    unassigned_is_lead=False,
    related_owner_column=None,
    related_type_column=None,
    assignee_column=None,
)

# Exactly the UPDATE grants of revision 0005_customers (LLD 2.5.5).
CUSTOMER_UPDATE_COLUMNS: Final = (
    "name",
    "industry",
    "website",
    "website_domain",
    "business_email",
    "phone_raw",
    "phone_e164",
    "address",
    "company_size",
    "notes",
    "owner_id",
    "archived_at",
    "archived_by",
    "updated_at",
)
CONTACT_UPDATE_COLUMNS: Final = (
    "first_name",
    "last_name",
    "email",
    "phone_raw",
    "phone_e164",
    "designation",
    "notes",
    "customer_id",
    "owner_id",
    "archived_at",
    "archived_by",
    "updated_at",
)

_READ_ONLY: Final = "This action is not allowed."


# ---------------------------------------------------------------------- mapping


def customer_record(row: Customer) -> CustomerRecord:
    return CustomerRecord(
        organization_id=row.organization_id,
        id=row.id,
        name=row.name,
        industry=row.industry,
        website=row.website,
        business_email=row.business_email,
        phone_raw=row.phone_raw,
        phone_e164=row.phone_e164,
        address=row.address,
        company_size=CompanySize(row.company_size) if row.company_size else None,
        owner_id=row.owner_id,
        notes=row.notes,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        archived_at=row.archived_at,
        archived_by=row.archived_by,
    )


def _customer_values(record: CustomerRecord) -> dict[str, Any]:
    """Column values of a record; ``website_domain`` derived as LLD 2.3.4 says."""
    return {
        "name": record.name,
        "industry": record.industry,
        "website": record.website,
        "website_domain": record.website_domain,
        "business_email": record.business_email,
        "phone_raw": record.phone_raw,
        "phone_e164": record.phone_e164,
        "address": record.address,
        "company_size": record.company_size.value if record.company_size else None,
        "notes": record.notes,
        "owner_id": record.owner_id,
        "archived_at": record.archived_at,
        "archived_by": record.archived_by,
        "updated_at": record.updated_at,
    }


def customer_row(record: CustomerRecord) -> Customer:
    return Customer(
        organization_id=record.organization_id,
        id=record.id,
        created_by=record.created_by,
        created_at=record.created_at,
        **_customer_values(record),
    )


def contact_record(row: Contact) -> ContactRecord:
    return ContactRecord(
        organization_id=row.organization_id,
        id=row.id,
        first_name=row.first_name,
        last_name=row.last_name,
        email=row.email,
        phone_raw=row.phone_raw,
        phone_e164=row.phone_e164,
        designation=row.designation,
        customer_id=row.customer_id,
        owner_id=row.owner_id,
        notes=row.notes,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        archived_at=row.archived_at,
        archived_by=row.archived_by,
    )


def _contact_values(record: ContactRecord) -> dict[str, Any]:
    return {
        "first_name": record.first_name,
        "last_name": record.last_name,
        "email": record.email,
        "phone_raw": record.phone_raw,
        "phone_e164": record.phone_e164,
        "designation": record.designation,
        "notes": record.notes,
        "customer_id": record.customer_id,
        "owner_id": record.owner_id,
        "archived_at": record.archived_at,
        "archived_by": record.archived_by,
        "updated_at": record.updated_at,
    }


def contact_row(record: ContactRecord) -> Contact:
    return Contact(
        organization_id=record.organization_id,
        id=record.id,
        created_by=record.created_by,
        created_at=record.created_at,
        **_contact_values(record),
    )


# ---------------------------------------------------------------------- rows


class CustomerRows(ScopedRepository[Customer]):
    model = Customer
    rule = OWNED_RULE


class ContactRows(ScopedRepository[Contact]):
    model = Contact
    rule = OWNED_RULE


class _CustomerOrgRows(OrgRepository[Customer]):
    model = Customer
    label_columns = ("name",)


class _ContactOrgRows(OrgRepository[Contact]):
    model = Contact
    label_columns = ("first_name", "last_name")

    async def belongs_to_customer(
        self, scope: OrgScope, contact_id: UUID, customer_id: UUID
    ) -> bool:
        return await self._holds(
            scope, Contact.id == contact_id, Contact.customer_id == customer_id, for_share=True
        )


def _check_write(scope: VisibilityScope, organization_id: UUID) -> None:
    if not isinstance(scope, VisibilityScope):
        raise ScopeViolation("A record write needs a VisibilityScope.")
    if scope.read_only:
        raise PermissionDenied(_READ_ONLY)
    if organization_id != scope.organization_id:
        raise ScopeViolation("The record belongs to another organization.")


# ---------------------------------------------------------------------- repositories


class SqlCustomerRepository:
    """Customers in PostgreSQL. Methods mirror ``memory.CustomerRepository``, awaited."""

    update_columns: ClassVar[tuple[str, ...]] = CUSTOMER_UPDATE_COLUMNS

    def __init__(self, session: AsyncSession) -> None:
        self._rows = CustomerRows(session)
        self._org_rows = _CustomerOrgRows(session)
        self._session = session

    async def get(
        self,
        scope: VisibilityScope,
        customer_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
    ) -> CustomerRecord | None:
        row = await self._rows.get(
            scope,
            customer_id,
            include_archived=True,
            for_update=for_update,
            for_share=for_share,
        )
        return customer_record(row) if row is not None else None

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[CustomerRecord]:
        rows = await self._rows.lock_many(scope, record_ids, include_archived=True)
        return [customer_record(row) for row in rows]

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[CustomerRecord]:
        statement = self._rows._select(scope, include_archived=include_archived).order_by(
            Customer.name_normalized, Customer.id
        )
        result = await self._session.execute(statement)
        return [customer_record(row) for row in result.scalars().all()]

    async def find_duplicates(
        self,
        scope: OrgScope,
        *,
        name: str | None,
        domain: str | None,
        exclude_id: UUID | None = None,
    ) -> list[CustomerRecord]:
        """CUST-04: active customers with the same normalized name or website domain."""
        require_purpose(scope, OrgScopePurpose.DUPLICATE_CHECK)
        conditions: list[Any] = []
        if name is not None:
            conditions.append(Customer.name_normalized == normalized_name(name))
        if domain is not None:
            conditions.append(Customer.website_domain == domain)
        if not conditions:
            return []
        statement = (
            self._org_rows._select(scope)
            .where(Customer.archived_at.is_(None), or_(*conditions))
            .order_by(Customer.id)
        )
        if exclude_id is not None:
            statement = statement.where(Customer.id != exclude_id)
        result = await self._session.execute(statement)
        return [customer_record(row) for row in result.scalars().all()]

    async def label_of(self, scope: OrgScope, customer_id: UUID) -> LinkedLabel | None:
        return await self._org_rows.label_of(scope, customer_id)

    async def add(self, scope: VisibilityScope, record: CustomerRecord) -> CustomerRecord:
        _check_write(scope, record.organization_id)
        await self._rows.add(scope, customer_row(record))
        await self._session.flush()
        return record

    async def save(self, scope: VisibilityScope, record: CustomerRecord) -> CustomerRecord:
        """A record visible before the change (a reassignment may move it out)."""
        _check_write(scope, record.organization_id)
        row = await self._rows.get(scope, record.id, include_archived=True)
        if row is None:
            raise ScopeViolation("Only a visible, existing record can be saved.")
        values = _customer_values(record)
        for column in self.update_columns:
            setattr(row, column, values[column])
        write_updated_at(row)
        await self._session.flush()
        return record


class SqlContactRepository:
    """Contacts in PostgreSQL. Methods mirror ``memory.ContactRepository``, awaited."""

    update_columns: ClassVar[tuple[str, ...]] = CONTACT_UPDATE_COLUMNS

    def __init__(self, session: AsyncSession) -> None:
        self._rows = ContactRows(session)
        self._org_rows = _ContactOrgRows(session)
        self._session = session

    async def get(
        self,
        scope: VisibilityScope,
        contact_id: UUID,
        *,
        for_update: bool = False,
        for_share: bool = False,
    ) -> ContactRecord | None:
        row = await self._rows.get(
            scope,
            contact_id,
            include_archived=True,
            for_update=for_update,
            for_share=for_share,
        )
        return contact_record(row) if row is not None else None

    async def lock_many(
        self, scope: VisibilityScope, record_ids: Sequence[UUID]
    ) -> list[ContactRecord]:
        rows = await self._rows.lock_many(scope, record_ids, include_archived=True)
        return [contact_record(row) for row in rows]

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[ContactRecord]:
        statement = self._rows._select(scope, include_archived=include_archived).order_by(
            Contact.created_at.desc(), Contact.id
        )
        result = await self._session.execute(statement)
        return [contact_record(row) for row in result.scalars().all()]

    async def find_duplicates(
        self,
        scope: OrgScope,
        *,
        email: str | None,
        phone_e164: str | None,
        exclude_id: UUID | None = None,
    ) -> list[ContactRecord]:
        """LEAD-07 / CUST-04: active, not erased contacts with the same email or phone."""
        require_purpose(scope, OrgScopePurpose.DUPLICATE_CHECK)
        conditions: list[Any] = []
        if email is not None:
            conditions.append(Contact.email_normalized == email.strip().lower())
        if phone_e164 is not None:
            conditions.append(Contact.phone_e164 == phone_e164)
        if not conditions:
            return []
        statement = (
            self._org_rows._select(scope)
            .where(Contact.archived_at.is_(None), Contact.erased_at.is_(None), or_(*conditions))
            .order_by(Contact.id)
        )
        if exclude_id is not None:
            statement = statement.where(Contact.id != exclude_id)
        result = await self._session.execute(statement)
        return [contact_record(row) for row in result.scalars().all()]

    async def label_of(self, scope: OrgScope, contact_id: UUID) -> LinkedLabel | None:
        return await self._org_rows.label_of(scope, contact_id)

    async def belongs_to_customer(
        self, scope: OrgScope, contact_id: UUID, customer_id: UUID
    ) -> bool:
        return await self._org_rows.belongs_to_customer(scope, contact_id, customer_id)

    async def reassign_owner(
        self,
        scope: VisibilityScope,
        customer_id: UUID,
        previous_owner_id: UUID,
        new_owner_id: UUID,
        now: datetime,
    ) -> list[ContactRecord]:
        _check_write(scope, scope.organization_id)
        rows = await self._rows.lock_where(
            scope,
            Contact.customer_id == customer_id,
            Contact.owner_id == previous_owner_id,
            include_archived=True,
        )
        before = [contact_record(row) for row in rows]
        for row in rows:
            row.owner_id, row.updated_at = new_owner_id, now
            write_updated_at(row)
        await self._session.flush()
        return before

    async def add(self, scope: VisibilityScope, record: ContactRecord) -> ContactRecord:
        _check_write(scope, record.organization_id)
        await self._rows.add(scope, contact_row(record))
        await self._session.flush()
        return record

    async def save(self, scope: VisibilityScope, record: ContactRecord) -> ContactRecord:
        _check_write(scope, record.organization_id)
        row = await self._rows.get(scope, record.id, include_archived=True)
        if row is None:
            raise ScopeViolation("Only a visible, existing record can be saved.")
        values = _contact_values(record)
        for column in self.update_columns:
            setattr(row, column, values[column])
        write_updated_at(row)
        await self._session.flush()
        return record


__all__ = [
    "CONTACT_UPDATE_COLUMNS",
    "CUSTOMER_UPDATE_COLUMNS",
    "SqlContactRepository",
    "SqlCustomerRepository",
]
