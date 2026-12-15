"""ORM models of the customers module (LLD Section 2.3.4). Private to the module.

Tables: ``customers``, ``contacts`` (schema ``public``), created by revision
``0005_customers`` (LLD 2.8.2). Indexes: LLD 2.6.2.

- Unnamed length, format and value-set checks are named ``<column>_length``,
  ``<column>_format`` or ``<column>`` (decision B6). Checks the LLD names keep its name.
- Contacts follow the lead erasure exemptions (AUD-20): an erased row holds the literal
  ``Erased``, so the email and phone checks start with ``erased_at IS NOT NULL OR``.
- ``created_by`` is NOT NULL: every customer and contact is created by a user (form,
  conversion or import; LLD 2.1.5 "where a user always creates the row").
- ``archived_by``, ``erased_by``: no foreign key, as for every table (open point B4).

Not expressible here, created by the revision: RLS, ``FORCE``, policies (2.5.3) and the
column grants (2.5.5).
"""

import uuid
from datetime import datetime
from typing import Final

from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Index,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.modules.customers.domain.records import CompanySize
from g1crm.shared.db.base import (
    E164_FORMAT_SQL,
    EMAIL_FORMAT_SQL,
    ArchivableMixin,
    Base,
    TenantMixin,
    TimestampMixin,
    not_sent_on_insert,
    tenant_fk,
    value_set_check,
)

# Composite foreign keys (2.1.2 rule) and the unique key LLD 2.3.4 names.
FK_CUSTOMERS__OWNER_ID: Final = "fk_customers__owner_id"
FK_CUSTOMERS__CREATED_BY: Final = "fk_customers__created_by"
FK_CONTACTS__CUSTOMER_ID: Final = "fk_contacts__customer_id"
FK_CONTACTS__OWNER_ID: Final = "fk_contacts__owner_id"
FK_CONTACTS__CREATED_BY: Final = "fk_contacts__created_by"
UQ_CONTACTS__ORG_CUSTOMER_ID: Final = "uq_contacts__org_customer_id"

# Indexes (LLD 2.6.2).
IX_CUSTOMERS__ORG_OWNER_NAME_ACTIVE: Final = "ix_customers__org_owner_name_active"
IX_CUSTOMERS__ORG_NAME_ACTIVE: Final = "ix_customers__org_name_active"
IX_CUSTOMERS__ORG_DOMAIN_DUP: Final = "ix_customers__org_domain_dup"
IX_CUSTOMERS__SEARCH_TRGM: Final = "ix_customers__search_trgm"
IX_CONTACTS__ORG_OWNER_CREATED_ACTIVE: Final = "ix_contacts__org_owner_created_active"
IX_CONTACTS__ORG_CUSTOMER: Final = "ix_contacts__org_customer"
IX_CONTACTS__ORG_EMAIL_DUP: Final = "ix_contacts__org_email_dup"
IX_CONTACTS__ORG_PHONE_DUP: Final = "ix_contacts__org_phone_dup"
IX_CONTACTS__SEARCH_TRGM: Final = "ix_contacts__search_trgm"

_ACTIVE = "archived_at IS NULL"
_TRGM = {"search_text": "gin_trgm_ops"}


class Customer(TenantMixin, TimestampMixin, ArchivableMixin, Base):
    """``public.customers`` (LLD 2.3.4, FRD 3.6)."""

    __tablename__ = "customers"

    name: Mapped[str] = mapped_column(Text)
    name_normalized: Mapped[str] = mapped_column(
        Text, Computed("lower(btrim(name))", persisted=True)
    )
    industry: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    website_domain: Mapped[str | None] = mapped_column(Text)  # set by the application
    business_email: Mapped[str | None] = mapped_column(Text)
    phone_raw: Mapped[str | None] = mapped_column(Text)
    phone_e164: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    company_size: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    notes: Mapped[str | None] = mapped_column(Text)
    search_text: Mapped[str] = mapped_column(
        Text,
        Computed(
            "lower(name || ' ' || coalesce(business_email, '') || ' ' || coalesce(phone_e164, ''))",
            persisted=True,
        ),
    )
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        tenant_fk("owner_id", "users", FK_CUSTOMERS__OWNER_ID),
        tenant_fk("created_by", "users", FK_CUSTOMERS__CREATED_BY),
        CheckConstraint("char_length(name) BETWEEN 1 AND 120", name="name_length"),
        CheckConstraint("char_length(industry) <= 60", name="industry_length"),
        CheckConstraint("char_length(website) <= 2048", name="website_length"),
        CheckConstraint("website ~ '^https?://'", name="website_format"),
        CheckConstraint("char_length(business_email) <= 254", name="business_email_length"),
        CheckConstraint(f"business_email ~ {EMAIL_FORMAT_SQL}", name="business_email_format"),
        CheckConstraint("char_length(phone_raw) BETWEEN 7 AND 20", name="phone_raw_length"),
        CheckConstraint(f"phone_e164 ~ {E164_FORMAT_SQL}", name="phone_e164_format"),
        CheckConstraint("(phone_raw IS NULL) = (phone_e164 IS NULL)", name="phone_pair"),
        CheckConstraint("char_length(address) <= 300", name="address_length"),
        CheckConstraint(value_set_check("company_size", CompanySize), name="company_size"),
        CheckConstraint("char_length(notes) <= 5000", name="notes_length"),
        Index(
            IX_CUSTOMERS__ORG_OWNER_NAME_ACTIVE,
            "organization_id",
            "owner_id",
            "name_normalized",
            postgresql_where=text(_ACTIVE),
        ),
        Index(
            IX_CUSTOMERS__ORG_NAME_ACTIVE,
            "organization_id",
            "name_normalized",
            postgresql_where=text(_ACTIVE),
        ),
        Index(
            IX_CUSTOMERS__ORG_DOMAIN_DUP,
            "organization_id",
            "website_domain",
            postgresql_where=text(f"{_ACTIVE} AND website_domain IS NOT NULL"),
        ),
        Index(
            IX_CUSTOMERS__SEARCH_TRGM,
            "organization_id",
            "search_text",
            postgresql_using="gin",
            postgresql_ops=_TRGM,
            postgresql_where=text(_ACTIVE),
        ),
    )


class Contact(TenantMixin, TimestampMixin, ArchivableMixin, Base):
    """``public.contacts`` (LLD 2.3.4, FRD 3.7)."""

    __tablename__ = "contacts"

    first_name: Mapped[str] = mapped_column(Text)
    last_name: Mapped[str] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    email_normalized: Mapped[str | None] = mapped_column(
        Text, Computed("lower(btrim(email))", persisted=True)
    )
    phone_raw: Mapped[str | None] = mapped_column(Text)
    phone_e164: Mapped[str | None] = mapped_column(Text)
    designation: Mapped[str | None] = mapped_column(Text)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # empty: individual buyer
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    notes: Mapped[str | None] = mapped_column(Text)
    erased_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=not_sent_on_insert()
    )
    erased_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, server_default=not_sent_on_insert())
    search_text: Mapped[str] = mapped_column(
        Text,
        Computed(
            "lower(first_name || ' ' || last_name || ' ' || coalesce(email, '') || ' ' "
            "|| coalesce(phone_e164, ''))",
            persisted=True,
        ),
    )
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        tenant_fk("customer_id", "customers", FK_CONTACTS__CUSTOMER_ID),
        tenant_fk("owner_id", "users", FK_CONTACTS__OWNER_ID),
        tenant_fk("created_by", "users", FK_CONTACTS__CREATED_BY),
        # Target of fk_opportunities__contact_of_customer (LLD 2.3.5).
        UniqueConstraint("organization_id", "customer_id", "id", name=UQ_CONTACTS__ORG_CUSTOMER_ID),
        CheckConstraint("char_length(first_name) BETWEEN 1 AND 60", name="first_name_length"),
        CheckConstraint("char_length(last_name) BETWEEN 1 AND 60", name="last_name_length"),
        CheckConstraint(
            "erased_at IS NOT NULL OR email IS NOT NULL OR phone_raw IS NOT NULL",
            name="email_or_phone",
        ),
        CheckConstraint("char_length(email) <= 254", name="email_length"),
        CheckConstraint(
            f"erased_at IS NOT NULL OR email ~ {EMAIL_FORMAT_SQL}", name="email_format"
        ),
        CheckConstraint(
            "erased_at IS NOT NULL OR char_length(phone_raw) BETWEEN 7 AND 20",
            name="phone_raw_length",
        ),
        CheckConstraint(f"phone_e164 ~ {E164_FORMAT_SQL}", name="phone_e164_format"),
        CheckConstraint(
            "erased_at IS NOT NULL OR (phone_raw IS NULL) = (phone_e164 IS NULL)",
            name="phone_pair",
        ),
        CheckConstraint("char_length(designation) <= 100", name="designation_length"),
        CheckConstraint("char_length(notes) <= 5000", name="notes_length"),
        CheckConstraint("(erased_at IS NULL) = (erased_by IS NULL)", name="erased_pair"),
        Index(
            IX_CONTACTS__ORG_OWNER_CREATED_ACTIVE,
            "organization_id",
            "owner_id",
            text("created_at DESC"),
            postgresql_where=text(_ACTIVE),
        ),
        Index(IX_CONTACTS__ORG_CUSTOMER, "organization_id", "customer_id"),
        Index(
            IX_CONTACTS__ORG_EMAIL_DUP,
            "organization_id",
            "email_normalized",
            postgresql_where=text(
                f"{_ACTIVE} AND erased_at IS NULL AND email_normalized IS NOT NULL"
            ),
        ),
        Index(
            IX_CONTACTS__ORG_PHONE_DUP,
            "organization_id",
            "phone_e164",
            postgresql_where=text(f"{_ACTIVE} AND erased_at IS NULL AND phone_e164 IS NOT NULL"),
        ),
        Index(
            IX_CONTACTS__SEARCH_TRGM,
            "organization_id",
            "search_text",
            postgresql_using="gin",
            postgresql_ops=_TRGM,
            postgresql_where=text(_ACTIVE),
        ),
    )
