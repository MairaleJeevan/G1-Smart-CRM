"""customers: customers, contacts (LLD 2.8.2, revision 0005).

Tables, keys, checks and indexes: LLD 2.3.4 and 2.6.2, frozen as compiled from the customers
models (T-DB-11 compares the two). LLD 2.8.2 says 0005 depends on 0002; the revisions form
one linear chain in the 2.8.2 order, and 0004 (identity, RB-04) is not written, so
``down_revision`` is ``0003_platform``. When 0004 is approved it is inserted between 0003
and 0005 before any database is migrated past 0003.

RLS (2.5.3): the tenant template on both tables. Grants (2.5.5): SELECT; INSERT of all
non-generated columns (contacts: not ``erased_at``, ``erased_by``, set only by
``sec.erase_personal_data``); UPDATE of the business fields, ``customer_id`` (contacts),
``owner_id``, the archive columns and ``updated_at``. No DELETE (BR-010).

Function-owner policies and grants arrive with the functions in ``0012_security_functions``
(RB-05, not approved). Not yet executed against a database.

Revision ID: 0005_customers
Revises: 0003_platform
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

from g1crm.shared.db.migration_sql import (
    drop_table,
    enable_tenant_rls,
    grant,
)

revision: str = "0005_customers"
down_revision: str | Sequence[str] | None = "0003_platform"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_SQL = (
    r"""
CREATE TABLE public.customers (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    name TEXT NOT NULL,
    name_normalized TEXT GENERATED ALWAYS AS (lower(btrim(name))) STORED NOT NULL,
    industry TEXT,
    website TEXT,
    website_domain TEXT,
    business_email TEXT,
    phone_raw TEXT,
    phone_e164 TEXT,
    address TEXT,
    company_size TEXT,
    owner_id UUID NOT NULL,
    notes TEXT,
    search_text TEXT GENERATED ALWAYS AS (lower(name || ' ' || coalesce(business_email, '') || ' ' || coalesce(phone_e164, ''))) STORED NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    archived_at TIMESTAMP WITH TIME ZONE,
    archived_by UUID,
    CONSTRAINT pk_customers PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_customers__owner_id FOREIGN KEY(organization_id, owner_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_customers__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_customers__name_length CHECK (char_length(name) BETWEEN 1 AND 120),
    CONSTRAINT ck_customers__industry_length CHECK (char_length(industry) <= 60),
    CONSTRAINT ck_customers__website_length CHECK (char_length(website) <= 2048),
    CONSTRAINT ck_customers__website_format CHECK (website ~ '^https?://'),
    CONSTRAINT ck_customers__business_email_length CHECK (char_length(business_email) <= 254),
    CONSTRAINT ck_customers__business_email_format CHECK (business_email ~ '^[^@\s]+@[^@\s]+$'),
    CONSTRAINT ck_customers__phone_raw_length CHECK (char_length(phone_raw) BETWEEN 7 AND 20),
    CONSTRAINT ck_customers__phone_e164_format CHECK (phone_e164 ~ '^\+[1-9][0-9]{6,14}$'),
    CONSTRAINT ck_customers__phone_pair CHECK ((phone_raw IS NULL) = (phone_e164 IS NULL)),
    CONSTRAINT ck_customers__address_length CHECK (char_length(address) <= 300),
    CONSTRAINT ck_customers__company_size CHECK (company_size IN ('1-10', '11-50', '51-200', '201-1000', '1000+')),
    CONSTRAINT ck_customers__notes_length CHECK (char_length(notes) <= 5000),
    CONSTRAINT fk_customers__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE,
    CONSTRAINT ck_customers__archived_pair CHECK ((archived_at IS NULL) = (archived_by IS NULL))
)
""",
    r"""
CREATE TABLE public.contacts (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT,
    email_normalized TEXT GENERATED ALWAYS AS (lower(btrim(email))) STORED,
    phone_raw TEXT,
    phone_e164 TEXT,
    designation TEXT,
    customer_id UUID,
    owner_id UUID NOT NULL,
    notes TEXT,
    erased_at TIMESTAMP WITH TIME ZONE,
    erased_by UUID,
    search_text TEXT GENERATED ALWAYS AS (lower(first_name || ' ' || last_name || ' ' || coalesce(email, '') || ' ' || coalesce(phone_e164, ''))) STORED NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    archived_at TIMESTAMP WITH TIME ZONE,
    archived_by UUID,
    CONSTRAINT pk_contacts PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_contacts__customer_id FOREIGN KEY(organization_id, customer_id) REFERENCES public.customers (organization_id, id),
    CONSTRAINT fk_contacts__owner_id FOREIGN KEY(organization_id, owner_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_contacts__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT uq_contacts__org_customer_id UNIQUE (organization_id, customer_id, id),
    CONSTRAINT ck_contacts__first_name_length CHECK (char_length(first_name) BETWEEN 1 AND 60),
    CONSTRAINT ck_contacts__last_name_length CHECK (char_length(last_name) BETWEEN 1 AND 60),
    CONSTRAINT ck_contacts__email_or_phone CHECK (erased_at IS NOT NULL OR email IS NOT NULL OR phone_raw IS NOT NULL),
    CONSTRAINT ck_contacts__email_length CHECK (char_length(email) <= 254),
    CONSTRAINT ck_contacts__email_format CHECK (erased_at IS NOT NULL OR email ~ '^[^@\s]+@[^@\s]+$'),
    CONSTRAINT ck_contacts__phone_raw_length CHECK (erased_at IS NOT NULL OR char_length(phone_raw) BETWEEN 7 AND 20),
    CONSTRAINT ck_contacts__phone_e164_format CHECK (phone_e164 ~ '^\+[1-9][0-9]{6,14}$'),
    CONSTRAINT ck_contacts__phone_pair CHECK (erased_at IS NOT NULL OR (phone_raw IS NULL) = (phone_e164 IS NULL)),
    CONSTRAINT ck_contacts__designation_length CHECK (char_length(designation) <= 100),
    CONSTRAINT ck_contacts__notes_length CHECK (char_length(notes) <= 5000),
    CONSTRAINT ck_contacts__erased_pair CHECK ((erased_at IS NULL) = (erased_by IS NULL)),
    CONSTRAINT fk_contacts__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE,
    CONSTRAINT ck_contacts__archived_pair CHECK ((archived_at IS NULL) = (archived_by IS NULL))
)
""",
    r"""
CREATE INDEX ix_customers__org_domain_dup ON public.customers (organization_id, website_domain) WHERE archived_at IS NULL AND website_domain IS NOT NULL
""",
    r"""
CREATE INDEX ix_customers__org_name_active ON public.customers (organization_id, name_normalized) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_customers__org_owner_name_active ON public.customers (organization_id, owner_id, name_normalized) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_customers__search_trgm ON public.customers USING gin (organization_id, search_text gin_trgm_ops) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_contacts__org_customer ON public.contacts (organization_id, customer_id)
""",
    r"""
CREATE INDEX ix_contacts__org_email_dup ON public.contacts (organization_id, email_normalized) WHERE archived_at IS NULL AND erased_at IS NULL AND email_normalized IS NOT NULL
""",
    r"""
CREATE INDEX ix_contacts__org_owner_created_active ON public.contacts (organization_id, owner_id, created_at DESC) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_contacts__org_phone_dup ON public.contacts (organization_id, phone_e164) WHERE archived_at IS NULL AND erased_at IS NULL AND phone_e164 IS NOT NULL
""",
    r"""
CREATE INDEX ix_contacts__search_trgm ON public.contacts USING gin (organization_id, search_text gin_trgm_ops) WHERE archived_at IS NULL
""",
)

CUSTOMERS_INSERT = (
    "organization_id",
    "id",
    "name",
    "industry",
    "website",
    "website_domain",
    "business_email",
    "phone_raw",
    "phone_e164",
    "address",
    "company_size",
    "owner_id",
    "notes",
    "created_at",
    "updated_at",
    "created_by",
    "archived_at",
    "archived_by",
)

CUSTOMERS_UPDATE = (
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

CONTACTS_INSERT = (
    "organization_id",
    "id",
    "first_name",
    "last_name",
    "email",
    "phone_raw",
    "phone_e164",
    "designation",
    "customer_id",
    "owner_id",
    "notes",
    "created_at",
    "updated_at",
    "created_by",
    "archived_at",
    "archived_by",
)

CONTACTS_UPDATE = (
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


def security_statements() -> list[str]:
    """RLS, policies and grants, in order."""
    statements: list[str] = []
    statements += [
        *enable_tenant_rls("public.customers"),
        grant("SELECT", "public.customers", ["crm_tenant"]),
        grant("INSERT", "public.customers", ["crm_tenant"], CUSTOMERS_INSERT),
        grant("UPDATE", "public.customers", ["crm_tenant"], CUSTOMERS_UPDATE),
    ]
    statements += [
        *enable_tenant_rls("public.contacts"),
        grant("SELECT", "public.contacts", ["crm_tenant"]),
        grant("INSERT", "public.contacts", ["crm_tenant"], CONTACTS_INSERT),
        grant("UPDATE", "public.contacts", ["crm_tenant"], CONTACTS_UPDATE),
    ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies and grants go with the tables."""
    return [
        drop_table("public.contacts"),
        drop_table("public.customers"),
    ]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
