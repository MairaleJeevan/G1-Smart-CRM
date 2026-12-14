"""platform: platform tables in the ``platform`` schema (LLD 2.8.2, revision 0003).

Tables, keys, checks and indexes: LLD 2.3.3, frozen here as the SQL compiled from the
platform models when this revision was written (T-DB-11 compares the two).

Chain: LLD 2.8.2 says 0003 "depends on 0001". The revisions form one linear chain in the
2.8.2 order (0001, 0002, 0003, then 0005 ...), so ``down_revision`` is ``0002_organization``
and there is a single head. Nothing in 0003 uses 0002's tables.

RLS (2.5.3, "RLS coverage"): every table ENABLEd and FORCEd with the ``crm_owner``
maintenance policy, and a ``USING (true)`` policy for ``crm_platform`` covering each command
it is granted. ``crm_platform`` locks ``platform_users`` rows (``FOR UPDATE``), which its
UPDATE policy covers. No tenant role has any privilege or policy here.

Grants (2.5.5, platform tables): ``platform_users`` SELECT and UPDATE (full_name, status,
updated_at); ``platform_audit`` SELECT, INSERT (append-only: no UPDATE or DELETE grant or
policy); ``platform_settings``, ``health_metrics``, ``organization_closures`` SELECT.

The function-owner policies and grants (``crm_fn_platform``, ``crm_fn_purge``,
``crm_fn_maint``, ``crm_fn_org``) arrive with the functions in ``0012_security_functions``
(RB-05, not approved).

Seed: one ``platform_settings`` row with placeholder limits (2.3.3). The values are the
LLD 6.12.7 proposal (trial 5,000,000, default 50,000,000 tokens per month). They are not
decided: OQ6-6 and FRD open question 4 are open, and the Super Admin changes them through
``sec.platform_update_settings`` once that function exists.

Not yet executed against a database.

Revision ID: 0003_platform
Revises: 0002_organization
Create Date: 2026-12-14
"""

from collections.abc import Sequence
from typing import Final

from alembic import op

from g1crm.shared.db.migration_sql import drop_table, enable_rls, grant, policy

revision: str = "0003_platform"
down_revision: str | Sequence[str] | None = "0002_organization"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_SQL = (
    r"""
CREATE TABLE platform.platform_users (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL,
    status TEXT DEFAULT 'active' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_platform_users PRIMARY KEY (id),
    CONSTRAINT ck_platform_users__full_name_length CHECK (char_length(full_name) BETWEEN 2 AND 100),
    CONSTRAINT ck_platform_users__status CHECK (status IN ('active', 'deactivated'))
)
""",
    r"""
CREATE TABLE platform.platform_audit (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    actor_kind TEXT NOT NULL,
    platform_user_id UUID,
    action TEXT NOT NULL,
    target_type TEXT,
    target_id UUID,
    reason TEXT,
    details JSONB DEFAULT '{}' NOT NULL,
    CONSTRAINT pk_platform_audit PRIMARY KEY (id),
    CONSTRAINT ck_platform_audit__actor_kind CHECK (actor_kind IN ('platform_user', 'system')),
    CONSTRAINT ck_platform_audit__platform_user_required CHECK (actor_kind <> 'platform_user' OR platform_user_id IS NOT NULL),
    CONSTRAINT ck_platform_audit__action CHECK (action IN ('login', 'login_failed', 'logout', 'organization_created', 'organization_suspended', 'organization_reactivated', 'ai_limit_changed', 'setting_changed', 'organization_purged')),
    CONSTRAINT ck_platform_audit__target_type CHECK (target_type IN ('organization', 'platform_setting', 'platform_user')),
    CONSTRAINT ck_platform_audit__reason_length CHECK (char_length(reason) <= 500),
    CONSTRAINT fk_platform_audit__platform_user_id FOREIGN KEY(platform_user_id) REFERENCES platform.platform_users (id)
)
""",
    r"""
CREATE TABLE platform.platform_settings (
    id BOOLEAN DEFAULT true NOT NULL,
    trial_ai_monthly_token_limit BIGINT NOT NULL,
    default_ai_monthly_token_limit BIGINT NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_by UUID,
    CONSTRAINT pk_platform_settings PRIMARY KEY (id),
    CONSTRAINT ck_platform_settings__single_row CHECK (id),
    CONSTRAINT ck_platform_settings__trial_limit_non_negative CHECK (trial_ai_monthly_token_limit >= 0),
    CONSTRAINT ck_platform_settings__default_limit_non_negative CHECK (default_ai_monthly_token_limit >= 0),
    CONSTRAINT fk_platform_settings__updated_by FOREIGN KEY(updated_by) REFERENCES platform.platform_users (id)
)
""",
    r"""
CREATE TABLE platform.health_metrics (
    bucket_start TIMESTAMP WITH TIME ZONE NOT NULL,
    ai_requests INTEGER DEFAULT '0' NOT NULL,
    ai_errors INTEGER DEFAULT '0' NOT NULL,
    ai_timeouts INTEGER DEFAULT '0' NOT NULL,
    jobs_failed INTEGER DEFAULT '0' NOT NULL,
    jobs_dead INTEGER DEFAULT '0' NOT NULL,
    active_organizations INTEGER DEFAULT '0' NOT NULL,
    active_users INTEGER DEFAULT '0' NOT NULL,
    CONSTRAINT pk_health_metrics PRIMARY KEY (bucket_start)
)
""",
    r"""
CREATE TABLE platform.organization_closures (
    organization_id UUID NOT NULL,
    organization_name TEXT NOT NULL,
    closed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT pk_organization_closures PRIMARY KEY (organization_id)
)
""",
    r"""
CREATE INDEX ix_platform_audit__occurred ON platform.platform_audit (occurred_at DESC)
""",
    r"""
CREATE INDEX ix_platform_audit__target ON platform.platform_audit (target_type, target_id, occurred_at DESC)
""",
)

# Placeholders (OQ6-6 open): the LLD 6.12.7 proposal, trial 5,000,000 and default
# 50,000,000 tokens per month. A literal: no value is interpolated into SQL.
SEED_SQL: Final = (
    "INSERT INTO platform.platform_settings "
    "(id, trial_ai_monthly_token_limit, default_ai_monthly_token_limit) "
    "VALUES (true, 5000000, 50000000)"
)

PLATFORM_USERS_UPDATE = ("full_name", "status", "updated_at")

# Creation order; dropped in reverse.
TABLES = (
    "platform.platform_users",
    "platform.platform_audit",
    "platform.platform_settings",
    "platform.health_metrics",
    "platform.organization_closures",
)


def security_statements() -> list[str]:
    """RLS, ``crm_platform`` policies and grants, in order."""
    t = "platform.platform_users"
    statements = [
        *enable_rls(t),
        policy(t, "crm_platform", "read", "SELECT", using="true"),
        policy(t, "crm_platform", "update", "UPDATE", using="true", with_check="true"),
        grant("SELECT", t, ["crm_platform"]),
        grant("UPDATE", t, ["crm_platform"], PLATFORM_USERS_UPDATE),
    ]
    t = "platform.platform_audit"
    statements += [
        *enable_rls(t),
        policy(t, "crm_platform", "read", "SELECT", using="true"),
        policy(t, "crm_platform", "append", "INSERT", with_check="true"),
        grant("SELECT", t, ["crm_platform"]),
        grant("INSERT", t, ["crm_platform"]),
    ]
    for t in (
        "platform.platform_settings",
        "platform.health_metrics",
        "platform.organization_closures",
    ):
        statements += [
            *enable_rls(t),
            policy(t, "crm_platform", "read", "SELECT", using="true"),
            grant("SELECT", t, ["crm_platform"]),
        ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements() + [SEED_SQL]


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies, grants and the seed go too."""
    return [drop_table(t) for t in reversed(TABLES)]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
