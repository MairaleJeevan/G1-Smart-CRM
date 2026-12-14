"""organization: organizations, users, teams, pipeline_stages (LLD 2.8.2, revision 0002).

Tables, keys, checks and indexes: LLD 2.3.1 and 2.6.2, frozen here as the SQL compiled from
the organization models when this revision was written (T-DB-11 compares the two). The
``users.team_id`` and team-manager foreign keys are deferrable and added after both tables
exist (2.8.2).

RLS (2.5.3): every table ENABLEd and FORCEd with the ``crm_owner`` maintenance policy.
- ``organizations``: ``crm_tenant`` SELECT and UPDATE of its own row only (no INSERT, no
  DELETE: creation and status go through ``sec`` functions, revision 0012);
  ``crm_platform`` SELECT on its granted columns (``USING (true)``).
- ``users``: separate SELECT, INSERT, UPDATE tenant policies and a DELETE policy limited to
  ``status = 'invited'`` (AUTH-09).
- ``teams``, ``pipeline_stages``: the tenant template.
Grants (2.5.5): exactly the table; every UPDATE and INSERT is a column list. Function-owner
policies and grants arrive with the functions that need them (0004, 0012).

Not yet executed against a database.

Revision ID: 0002_organization
Revises: 0001_foundation
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

from g1crm.shared.db.migration_sql import (
    TENANT_PREDICATE,
    drop_table,
    enable_rls,
    enable_tenant_rls,
    grant,
    policy,
)

revision: str = "0002_organization"
down_revision: str | Sequence[str] | None = "0001_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen DDL (LLD 2.3.1, 2.6.2), compiled from the models; never regenerated.
TABLES_SQL = (
    r"""
CREATE TABLE public.organizations (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    name TEXT NOT NULL,
    business_email TEXT NOT NULL,
    contact_number TEXT NOT NULL,
    default_country TEXT NOT NULL,
    currency TEXT NOT NULL,
    default_timezone TEXT NOT NULL,
    viewer_scope TEXT DEFAULT 'organization' NOT NULL,
    ai_enabled BOOLEAN DEFAULT true NOT NULL,
    ideal_customer_profile TEXT,
    status TEXT DEFAULT 'active' NOT NULL,
    status_reason TEXT,
    closure_requested_at TIMESTAMP WITH TIME ZONE,
    closure_requested_by UUID,
    closure_due_at TIMESTAMP WITH TIME ZONE,
    ai_monthly_token_limit BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_organizations PRIMARY KEY (id),
    CONSTRAINT ck_organizations__name_length CHECK (char_length(name) BETWEEN 2 AND 100),
    CONSTRAINT ck_organizations__business_email_length CHECK (char_length(business_email) <= 254),
    CONSTRAINT ck_organizations__business_email_format CHECK (business_email ~ '^[^@\s]+@[^@\s]+$'),
    CONSTRAINT ck_organizations__contact_number_length CHECK (char_length(contact_number) BETWEEN 7 AND 20),
    CONSTRAINT ck_organizations__default_country_format CHECK (default_country ~ '^[A-Z]{2}$'),
    CONSTRAINT ck_organizations__currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_organizations__viewer_scope CHECK (viewer_scope IN ('organization', 'team')),
    CONSTRAINT ck_organizations__ideal_customer_profile_length CHECK (char_length(ideal_customer_profile) <= 2000),
    CONSTRAINT ck_organizations__status CHECK (status IN ('active', 'suspended', 'closing', 'closed')),
    CONSTRAINT ck_organizations__status_reason_length CHECK (char_length(status_reason) <= 500),
    CONSTRAINT ck_organizations__suspended_reason CHECK (status <> 'suspended' OR status_reason IS NOT NULL),
    CONSTRAINT ck_organizations__closing_due CHECK ((status = 'closing') = (closure_due_at IS NOT NULL)),
    CONSTRAINT ck_organizations__ai_monthly_token_limit_non_negative CHECK (ai_monthly_token_limit >= 0)
)
""",
    r"""
CREATE TABLE public.users (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL,
    email_normalized TEXT GENERATED ALWAYS AS (lower(btrim(email))) STORED NOT NULL,
    role TEXT NOT NULL,
    team_id UUID,
    timezone TEXT NOT NULL,
    status TEXT DEFAULT 'invited' NOT NULL,
    invited_by UUID,
    activated_at TIMESTAMP WITH TIME ZONE,
    deactivated_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_users PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_users__invited_by FOREIGN KEY(organization_id, invited_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT uq_users__org_id_team UNIQUE (organization_id, id, team_id),
    CONSTRAINT ck_users__full_name_length CHECK (char_length(full_name) BETWEEN 2 AND 100),
    CONSTRAINT ck_users__email_length CHECK (char_length(email) <= 254),
    CONSTRAINT ck_users__email_format CHECK (email ~ '^[^@\s]+@[^@\s]+$'),
    CONSTRAINT ck_users__role CHECK (role IN ('org_admin', 'sales_manager', 'sales_executive', 'viewer')),
    CONSTRAINT ck_users__status CHECK (status IN ('invited', 'active', 'deactivated')),
    CONSTRAINT ck_users__org_admin_no_team CHECK (role <> 'org_admin' OR team_id IS NULL),
    CONSTRAINT ck_users__deactivated_at CHECK ((status = 'deactivated') = (deactivated_at IS NOT NULL)),
    CONSTRAINT fk_users__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.teams (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    name TEXT NOT NULL,
    name_normalized TEXT GENERATED ALWAYS AS (lower(btrim(name))) STORED NOT NULL,
    manager_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    CONSTRAINT pk_teams PRIMARY KEY (organization_id, id),
    CONSTRAINT uq_teams__org_name UNIQUE (organization_id, name_normalized),
    CONSTRAINT uq_teams__org_manager UNIQUE (organization_id, manager_id),
    CONSTRAINT fk_teams__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_teams__name_length CHECK (char_length(name) BETWEEN 2 AND 60),
    CONSTRAINT fk_teams__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.pipeline_stages (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    name TEXT NOT NULL,
    name_normalized TEXT GENERATED ALWAYS AS (lower(btrim(name))) STORED NOT NULL,
    position INTEGER NOT NULL,
    type TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_pipeline_stages PRIMARY KEY (organization_id, id),
    CONSTRAINT uq_pipeline_stages__org_name UNIQUE (organization_id, name_normalized),
    CONSTRAINT uq_pipeline_stages__org_position UNIQUE (organization_id, position) DEFERRABLE INITIALLY DEFERRED,
    CONSTRAINT uq_pipeline_stages__org_id_type UNIQUE (organization_id, id, type),
    CONSTRAINT ck_pipeline_stages__name_length CHECK (char_length(name) BETWEEN 1 AND 40),
    CONSTRAINT ck_pipeline_stages__position_non_negative CHECK (position >= 0),
    CONSTRAINT ck_pipeline_stages__type CHECK (type IN ('open', 'won', 'lost')),
    CONSTRAINT fk_pipeline_stages__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
ALTER TABLE public.users ADD CONSTRAINT fk_users__team_id FOREIGN KEY(organization_id, team_id) REFERENCES public.teams (organization_id, id) DEFERRABLE INITIALLY DEFERRED
""",
    r"""
ALTER TABLE public.teams ADD CONSTRAINT fk_teams__manager_membership FOREIGN KEY(organization_id, manager_id, id) REFERENCES public.users (organization_id, id, team_id) DEFERRABLE INITIALLY DEFERRED
""",
    r"""
CREATE INDEX ix_organizations__status_due ON public.organizations (closure_due_at) WHERE status = 'closing'
""",
    r"""
CREATE INDEX ix_users__org_email ON public.users (organization_id, email_normalized)
""",
    r"""
CREATE INDEX ix_users__org_role_status ON public.users (organization_id, role, status)
""",
    r"""
CREATE INDEX ix_users__org_team ON public.users (organization_id, team_id) WHERE team_id IS NOT NULL
""",
    r"""
CREATE UNIQUE INDEX uq_pipeline_stages__org_lost ON public.pipeline_stages (organization_id) WHERE type = 'lost'
""",
    r"""
CREATE UNIQUE INDEX uq_pipeline_stages__org_won ON public.pipeline_stages (organization_id) WHERE type = 'won'
""",
)

ORG_OWN_ROW = "id = (SELECT util.current_org_id())"

# LLD 2.5.5, tenant table grants to crm_tenant.
ORGANIZATIONS_TENANT_UPDATE = (
    "name",
    "business_email",
    "contact_number",
    "default_country",
    "currency",
    "default_timezone",
    "viewer_scope",
    "ai_enabled",
    "ideal_customer_profile",
    "updated_at",
)
ORGANIZATIONS_PLATFORM_SELECT = (
    "id",
    "name",
    "status",
    "status_reason",
    "created_at",
    "ai_monthly_token_limit",
)
USERS_INSERT = (
    "organization_id",
    "id",
    "full_name",
    "email",
    "role",
    "team_id",
    "timezone",
    "status",
    "invited_by",
    "activated_at",
    "deactivated_at",
    "created_at",
    "updated_at",
)
USERS_UPDATE = (
    "full_name",
    "email",
    "role",
    "team_id",
    "timezone",
    "status",
    "activated_at",
    "deactivated_at",
    "updated_at",
)
TEAMS_INSERT = (
    "organization_id",
    "id",
    "name",
    "manager_id",
    "created_at",
    "updated_at",
    "created_by",
)
TEAMS_UPDATE = ("name", "manager_id", "updated_at")
STAGES_INSERT = ("organization_id", "id", "name", "position", "type", "created_at", "updated_at")
STAGES_UPDATE = ("name", "position", "updated_at")  # never type (OPP-02)


def security_statements() -> list[str]:
    """RLS, policies and grants, in order."""
    t = "public.organizations"
    statements = [
        *enable_rls(t),
        policy(t, "crm_tenant", "read", "SELECT", using=ORG_OWN_ROW),
        policy(t, "crm_tenant", "update", "UPDATE", using=ORG_OWN_ROW, with_check=ORG_OWN_ROW),
        policy(t, "crm_platform", "read", "SELECT", using="true"),
        grant("SELECT", t, ["crm_tenant"]),
        grant("UPDATE", t, ["crm_tenant"], ORGANIZATIONS_TENANT_UPDATE),
        grant("SELECT", t, ["crm_platform"], ORGANIZATIONS_PLATFORM_SELECT),
    ]
    t = "public.users"
    statements += [
        *enable_rls(t),
        policy(t, "crm_tenant", "read", "SELECT", using=TENANT_PREDICATE),
        policy(t, "crm_tenant", "insert", "INSERT", with_check=TENANT_PREDICATE),
        policy(
            t, "crm_tenant", "update", "UPDATE", using=TENANT_PREDICATE, with_check=TENANT_PREDICATE
        ),
        policy(
            t,
            "crm_tenant",
            "delete_invited",
            "DELETE",
            using=f"{TENANT_PREDICATE} AND status = 'invited'",
        ),
        grant("SELECT", t, ["crm_tenant"]),
        grant("INSERT", t, ["crm_tenant"], USERS_INSERT),
        grant("UPDATE", t, ["crm_tenant"], USERS_UPDATE),
        grant("DELETE", t, ["crm_tenant"]),
    ]
    for t, insert, update in (
        ("public.teams", TEAMS_INSERT, TEAMS_UPDATE),
        ("public.pipeline_stages", STAGES_INSERT, STAGES_UPDATE),
    ):
        statements += [
            *enable_tenant_rls(t),
            grant("SELECT", t, ["crm_tenant"]),
            grant("INSERT", t, ["crm_tenant"], insert),
            grant("UPDATE", t, ["crm_tenant"], update),
            grant("DELETE", t, ["crm_tenant"]),
        ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies and grants go with the tables."""
    return [
        "ALTER TABLE public.teams DROP CONSTRAINT fk_teams__manager_membership",
        "ALTER TABLE public.users DROP CONSTRAINT fk_users__team_id",
        drop_table("public.pipeline_stages"),
        drop_table("public.teams"),
        drop_table("public.users"),
        drop_table("public.organizations"),
    ]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
