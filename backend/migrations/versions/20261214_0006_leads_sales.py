"""leads_sales: leads, opportunities (LLD 2.8.2, revision 0006).

Tables: LLD 2.3.4 (leads) and 2.3.5 (opportunities), indexes 2.6.2, frozen as compiled from
the models. ``leads`` is created without ``fk_leads__converted_opportunity_id``, then
``opportunities``, then the foreign key is added (2.8.2: the circular reference is resolved
inside one revision).

RLS (2.5.3): the tenant template on both tables. Grants (2.5.5):
- leads: INSERT of all non-generated columns except ``erased_at``, ``erased_by``,
  ``ai_score``, ``ai_scored_at`` (set only by ``sec.erase_personal_data`` and
  ``sec.apply_ai_score``); UPDATE of the business fields, ``owner_id``, ``status``,
  ``lost_reason``, ``ai_score_status``, ``ai_scoring_started_at``, ``ai_score_stale``,
  ``converted_*``, the archive columns and ``updated_at``. Never ``ai_score``,
  ``ai_scored_at``, ``erased_*`` or a generated column.
- opportunities: INSERT of all non-generated columns; UPDATE of the business fields,
  ``stage_id``, ``stage_type``, ``owner_id``, ``lost_reason``, ``closed_at``,
  ``owner_at_close_id``, the archive columns and ``updated_at``. ``associated_lead_id`` is
  not in the UPDATE list: it is set when the opportunity is created (conversion) and the
  FRD has no edit of it. Derived reading of "business fields"; flagged for PO review.
No DELETE.

Function-owner policies and grants arrive with the functions in ``0012_security_functions``
(RB-05, not approved). Not yet executed against a database.

Revision ID: 0006_leads_sales
Revises: 0005_customers
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

from g1crm.shared.db.migration_sql import (
    drop_table,
    enable_tenant_rls,
    grant,
)

revision: str = "0006_leads_sales"
down_revision: str | Sequence[str] | None = "0005_customers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_SQL = (
    r"""
CREATE TABLE public.leads (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT,
    email_normalized TEXT GENERATED ALWAYS AS (lower(btrim(email))) STORED,
    phone_raw TEXT,
    phone_e164 TEXT,
    customer_id UUID,
    company_name TEXT,
    job_title TEXT,
    source TEXT NOT NULL,
    industry TEXT,
    company_size TEXT,
    estimated_budget NUMERIC(14, 2),
    requirements TEXT,
    timeline TEXT DEFAULT 'unknown' NOT NULL,
    decision_maker TEXT DEFAULT 'unknown' NOT NULL,
    notes TEXT,
    status TEXT DEFAULT 'new' NOT NULL,
    lost_reason TEXT,
    owner_id UUID,
    ai_score SMALLINT,
    ai_category TEXT GENERATED ALWAYS AS (CASE WHEN ai_score >= 70 THEN 'high' WHEN ai_score >= 40 THEN 'medium' WHEN ai_score IS NOT NULL THEN 'low' END) STORED,
    ai_score_status TEXT DEFAULT 'not_scored' NOT NULL,
    ai_scoring_started_at TIMESTAMP WITH TIME ZONE,
    ai_scored_at TIMESTAMP WITH TIME ZONE,
    ai_score_stale BOOLEAN DEFAULT false NOT NULL,
    converted_customer_id UUID,
    converted_contact_id UUID,
    converted_opportunity_id UUID,
    converted_at TIMESTAMP WITH TIME ZONE,
    converted_by UUID,
    erased_at TIMESTAMP WITH TIME ZONE,
    erased_by UUID,
    search_text TEXT GENERATED ALWAYS AS (lower(first_name || ' ' || last_name || ' ' || coalesce(email, '') || ' ' || coalesce(company_name, '') || ' ' || coalesce(phone_e164, ''))) STORED NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    archived_at TIMESTAMP WITH TIME ZONE,
    archived_by UUID,
    CONSTRAINT pk_leads PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_leads__customer_id FOREIGN KEY(organization_id, customer_id) REFERENCES public.customers (organization_id, id),
    CONSTRAINT fk_leads__owner_id FOREIGN KEY(organization_id, owner_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_leads__converted_customer_id FOREIGN KEY(organization_id, converted_customer_id) REFERENCES public.customers (organization_id, id),
    CONSTRAINT fk_leads__converted_contact_id FOREIGN KEY(organization_id, converted_contact_id) REFERENCES public.contacts (organization_id, id),
    CONSTRAINT fk_leads__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_leads__first_name_length CHECK (char_length(first_name) BETWEEN 1 AND 60),
    CONSTRAINT ck_leads__last_name_length CHECK (char_length(last_name) BETWEEN 1 AND 60),
    CONSTRAINT ck_leads__email_or_phone CHECK (erased_at IS NOT NULL OR email IS NOT NULL OR phone_raw IS NOT NULL),
    CONSTRAINT ck_leads__email_length CHECK (char_length(email) <= 254),
    CONSTRAINT ck_leads__email_format CHECK (erased_at IS NOT NULL OR email ~ '^[^@\s]+@[^@\s]+$'),
    CONSTRAINT ck_leads__phone_raw_length CHECK (erased_at IS NOT NULL OR char_length(phone_raw) BETWEEN 7 AND 20),
    CONSTRAINT ck_leads__phone_e164_format CHECK (phone_e164 ~ '^\+[1-9][0-9]{6,14}$'),
    CONSTRAINT ck_leads__phone_pair CHECK (erased_at IS NOT NULL OR (phone_raw IS NULL) = (phone_e164 IS NULL)),
    CONSTRAINT ck_leads__company_name_length CHECK (char_length(company_name) <= 120),
    CONSTRAINT ck_leads__job_title_length CHECK (char_length(job_title) <= 100),
    CONSTRAINT ck_leads__source CHECK (source IN ('website', 'referral', 'event', 'cold_call', 'social_media', 'advertisement', 'import', 'other')),
    CONSTRAINT ck_leads__industry_length CHECK (char_length(industry) <= 60),
    CONSTRAINT ck_leads__company_size CHECK (company_size IN ('1-10', '11-50', '51-200', '201-1000', '1000+')),
    CONSTRAINT ck_leads__estimated_budget_non_negative CHECK (estimated_budget >= 0),
    CONSTRAINT ck_leads__requirements_length CHECK (char_length(requirements) <= 5000),
    CONSTRAINT ck_leads__timeline CHECK (timeline IN ('within_1_month', '1_3_months', '3_6_months', '6_plus_months', 'unknown')),
    CONSTRAINT ck_leads__decision_maker CHECK (decision_maker IN ('yes', 'no', 'unknown')),
    CONSTRAINT ck_leads__notes_length CHECK (char_length(notes) <= 5000),
    CONSTRAINT ck_leads__status CHECK (status IN ('new', 'contacted', 'qualified', 'unqualified', 'lost', 'converted')),
    CONSTRAINT ck_leads__lost_reason_length CHECK (char_length(lost_reason) <= 500),
    CONSTRAINT ck_leads__lost_reason CHECK (status <> 'lost' OR lost_reason IS NOT NULL),
    CONSTRAINT ck_leads__ai_score_range CHECK (ai_score BETWEEN 0 AND 100),
    CONSTRAINT ck_leads__ai_score_status CHECK (ai_score_status IN ('not_scored', 'scoring', 'scored', 'failed', 'limit_reached', 'ai_disabled')),
    CONSTRAINT ck_leads__scoring_started CHECK (ai_score_status <> 'scoring' OR ai_scoring_started_at IS NOT NULL),
    CONSTRAINT ck_leads__converted CHECK ((status = 'converted') = (converted_contact_id IS NOT NULL AND converted_at IS NOT NULL)),
    CONSTRAINT ck_leads__scored CHECK (ai_score_status <> 'scored' OR ai_score IS NOT NULL),
    CONSTRAINT ck_leads__erased_pair CHECK ((erased_at IS NULL) = (erased_by IS NULL)),
    CONSTRAINT fk_leads__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE,
    CONSTRAINT ck_leads__archived_pair CHECK ((archived_at IS NULL) = (archived_by IS NULL))
)
""",
    r"""
CREATE TABLE public.opportunities (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    name TEXT NOT NULL,
    customer_id UUID,
    primary_contact_id UUID,
    associated_lead_id UUID,
    value NUMERIC(14, 2) NOT NULL,
    stage_id UUID NOT NULL,
    stage_type TEXT NOT NULL,
    expected_close_date DATE NOT NULL,
    owner_id UUID NOT NULL,
    lost_reason TEXT,
    closed_at TIMESTAMP WITH TIME ZONE,
    owner_at_close_id UUID,
    search_text TEXT GENERATED ALWAYS AS (lower(name)) STORED NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    archived_at TIMESTAMP WITH TIME ZONE,
    archived_by UUID,
    CONSTRAINT pk_opportunities PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_opportunities__stage FOREIGN KEY(organization_id, stage_id, stage_type) REFERENCES public.pipeline_stages (organization_id, id, type),
    CONSTRAINT fk_opportunities__customer_id FOREIGN KEY(organization_id, customer_id) REFERENCES public.customers (organization_id, id),
    CONSTRAINT fk_opportunities__contact FOREIGN KEY(organization_id, primary_contact_id) REFERENCES public.contacts (organization_id, id),
    CONSTRAINT fk_opportunities__contact_of_customer FOREIGN KEY(organization_id, customer_id, primary_contact_id) REFERENCES public.contacts (organization_id, customer_id, id),
    CONSTRAINT fk_opportunities__associated_lead_id FOREIGN KEY(organization_id, associated_lead_id) REFERENCES public.leads (organization_id, id),
    CONSTRAINT fk_opportunities__owner_id FOREIGN KEY(organization_id, owner_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_opportunities__owner_at_close_id FOREIGN KEY(organization_id, owner_at_close_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_opportunities__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_opportunities__name_length CHECK (char_length(name) BETWEEN 1 AND 120),
    CONSTRAINT ck_opportunities__value_non_negative CHECK (value >= 0),
    CONSTRAINT ck_opportunities__stage_type CHECK (stage_type IN ('open', 'won', 'lost')),
    CONSTRAINT ck_opportunities__lost_reason_length CHECK (char_length(lost_reason) <= 500),
    CONSTRAINT ck_opportunities__buyer CHECK (num_nonnulls(customer_id, primary_contact_id) >= 1),
    CONSTRAINT ck_opportunities__lost_reason CHECK (stage_type <> 'lost' OR lost_reason IS NOT NULL),
    CONSTRAINT ck_opportunities__closed CHECK ((stage_type = 'open') = (closed_at IS NULL AND owner_at_close_id IS NULL)),
    CONSTRAINT ck_opportunities__open_no_reason CHECK (stage_type <> 'open' OR lost_reason IS NULL),
    CONSTRAINT fk_opportunities__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE,
    CONSTRAINT ck_opportunities__archived_pair CHECK ((archived_at IS NULL) = (archived_by IS NULL))
)
""",
    r"""
ALTER TABLE public.leads ADD CONSTRAINT fk_leads__converted_opportunity_id FOREIGN KEY(organization_id, converted_opportunity_id) REFERENCES public.opportunities (organization_id, id)
""",
    r"""
CREATE INDEX ix_leads__org_created_active ON public.leads (organization_id, created_at DESC) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_leads__org_customer ON public.leads (organization_id, customer_id) WHERE customer_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_leads__org_email_dup ON public.leads (organization_id, email_normalized) WHERE archived_at IS NULL AND erased_at IS NULL AND email_normalized IS NOT NULL
""",
    r"""
CREATE INDEX ix_leads__org_owner_created_active ON public.leads (organization_id, owner_id, created_at DESC) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_leads__org_phone_dup ON public.leads (organization_id, phone_e164) WHERE archived_at IS NULL AND erased_at IS NULL AND phone_e164 IS NOT NULL
""",
    r"""
CREATE INDEX ix_leads__org_score_active ON public.leads (organization_id, ai_score DESC NULLS LAST) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_leads__org_score_status ON public.leads (organization_id, ai_score_status) WHERE ai_score_status IN ('scoring', 'failed', 'limit_reached')
""",
    r"""
CREATE INDEX ix_leads__org_status_active ON public.leads (organization_id, status, created_at DESC) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_leads__org_unassigned_active ON public.leads (organization_id, created_at DESC) WHERE owner_id IS NULL AND archived_at IS NULL
""",
    r"""
CREATE INDEX ix_leads__search_trgm ON public.leads USING gin (organization_id, search_text gin_trgm_ops) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_opportunities__org_close_date_open ON public.opportunities (organization_id, expected_close_date) WHERE archived_at IS NULL AND stage_type = 'open'
""",
    r"""
CREATE INDEX ix_opportunities__org_closed ON public.opportunities (organization_id, closed_at, owner_at_close_id) INCLUDE (value, stage_type) WHERE stage_type IN ('won', 'lost') AND archived_at IS NULL
""",
    r"""
CREATE INDEX ix_opportunities__org_contact ON public.opportunities (organization_id, primary_contact_id) WHERE primary_contact_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_opportunities__org_customer ON public.opportunities (organization_id, customer_id) WHERE customer_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_opportunities__org_lead ON public.opportunities (organization_id, associated_lead_id) WHERE associated_lead_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_opportunities__org_owner_stage_active ON public.opportunities (organization_id, owner_id, stage_id) INCLUDE (value) WHERE archived_at IS NULL
""",
    r"""
CREATE INDEX ix_opportunities__org_stage_active ON public.opportunities (organization_id, stage_id) INCLUDE (value) WHERE archived_at IS NULL AND stage_type = 'open'
""",
    r"""
CREATE INDEX ix_opportunities__search_trgm ON public.opportunities USING gin (organization_id, search_text gin_trgm_ops) WHERE archived_at IS NULL
""",
)

LEADS_INSERT = (
    "organization_id",
    "id",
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
    "status",
    "lost_reason",
    "owner_id",
    "ai_score_status",
    "ai_scoring_started_at",
    "ai_score_stale",
    "converted_customer_id",
    "converted_contact_id",
    "converted_opportunity_id",
    "converted_at",
    "converted_by",
    "created_at",
    "updated_at",
    "created_by",
    "archived_at",
    "archived_by",
)

LEADS_UPDATE = (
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
    "ai_score_status",
    "ai_scoring_started_at",
    "ai_score_stale",
    "converted_customer_id",
    "converted_contact_id",
    "converted_opportunity_id",
    "converted_at",
    "converted_by",
    "archived_at",
    "archived_by",
    "updated_at",
)

OPPORTUNITIES_INSERT = (
    "organization_id",
    "id",
    "name",
    "customer_id",
    "primary_contact_id",
    "associated_lead_id",
    "value",
    "stage_id",
    "stage_type",
    "expected_close_date",
    "owner_id",
    "lost_reason",
    "closed_at",
    "owner_at_close_id",
    "created_at",
    "updated_at",
    "created_by",
    "archived_at",
    "archived_by",
)

OPPORTUNITIES_UPDATE = (
    "name",
    "customer_id",
    "primary_contact_id",
    "associated_lead_id",  # a business field; editable through OPP-API-05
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


def security_statements() -> list[str]:
    """RLS, policies and grants, in order."""
    statements: list[str] = []
    statements += [
        *enable_tenant_rls("public.leads"),
        grant("SELECT", "public.leads", ["crm_tenant"]),
        grant("INSERT", "public.leads", ["crm_tenant"], LEADS_INSERT),
        grant("UPDATE", "public.leads", ["crm_tenant"], LEADS_UPDATE),
    ]
    statements += [
        *enable_tenant_rls("public.opportunities"),
        grant("SELECT", "public.opportunities", ["crm_tenant"]),
        grant("INSERT", "public.opportunities", ["crm_tenant"], OPPORTUNITIES_INSERT),
        grant("UPDATE", "public.opportunities", ["crm_tenant"], OPPORTUNITIES_UPDATE),
    ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies and grants go with the tables."""
    return [
        "ALTER TABLE public.leads DROP CONSTRAINT fk_leads__converted_opportunity_id",
        drop_table("public.opportunities"),
        drop_table("public.leads"),
    ]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
