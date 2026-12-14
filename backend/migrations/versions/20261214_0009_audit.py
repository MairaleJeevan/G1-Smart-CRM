"""audit: audit_entries, security_events (LLD 2.8.2, revision 0009).

Tables: LLD 2.3.9, indexes 2.6.2, frozen as compiled from the audit models.

Append-only (AUD-02, 2.5.3): ``crm_tenant`` has a ``FOR SELECT`` and a ``FOR INSERT``
policy only, and the grants are ``SELECT, INSERT``. No UPDATE or DELETE policy *and* no
grant: two independent barriers. Erasure, purge and retention changes are made only by
``sec`` functions (revision 0012, RB-05).

Function-owner policies and grants arrive with the functions in ``0012_security_functions``
(RB-05, not approved). Not yet executed against a database.

Revision ID: 0009_audit
Revises: 0008_dataio_notifications
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

from g1crm.shared.db.migration_sql import (
    TENANT_PREDICATE,
    drop_table,
    enable_rls,
    grant,
    policy,
)

revision: str = "0009_audit"
down_revision: str | Sequence[str] | None = "0008_dataio_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_SQL = (
    r"""
CREATE TABLE public.audit_entries (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    actor_kind TEXT NOT NULL,
    actor_user_id UUID,
    action TEXT NOT NULL,
    record_type TEXT NOT NULL,
    record_id UUID NOT NULL,
    changes JSONB DEFAULT '[]' NOT NULL,
    metadata JSONB DEFAULT '{}' NOT NULL,
    request_id UUID,
    CONSTRAINT pk_audit_entries PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_audit_entries__actor_user_id FOREIGN KEY(organization_id, actor_user_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_audit_entries__actor_kind CHECK (actor_kind IN ('user', 'system')),
    CONSTRAINT ck_audit_entries__actor_user_required CHECK (actor_kind <> 'user' OR actor_user_id IS NOT NULL),
    CONSTRAINT ck_audit_entries__action CHECK (action IN ('create', 'update', 'status_change', 'stage_change', 'assign', 'archive', 'restore', 'convert', 'erase', 'import', 'export', 'delete', 'settings_change')),
    CONSTRAINT ck_audit_entries__record_type CHECK (record_type IN ('lead', 'customer', 'contact', 'opportunity', 'task', 'activity', 'user', 'team', 'pipeline_stage', 'organization', 'import', 'export')),
    CONSTRAINT ck_audit_entries__changes_array CHECK (jsonb_typeof(changes) = 'array'),
    CONSTRAINT fk_audit_entries__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.security_events (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    event_type TEXT NOT NULL,
    user_id UUID,
    actor_user_id UUID,
    ip_address INET,
    details JSONB DEFAULT '{}' NOT NULL,
    CONSTRAINT pk_security_events PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_security_events__user_id FOREIGN KEY(organization_id, user_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_security_events__actor_user_id FOREIGN KEY(organization_id, actor_user_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_security_events__event_type CHECK (event_type IN ('login', 'logout', 'login_failed', 'lockout', 'password_reset', 'password_changed', 'role_changed', 'session_revoked', 'user_deactivated', 'user_reactivated', 'email_changed')),
    CONSTRAINT fk_security_events__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE INDEX ix_audit_entries__org_action_time ON public.audit_entries (organization_id, action, occurred_at DESC)
""",
    r"""
CREATE INDEX ix_audit_entries__org_actor_time ON public.audit_entries (organization_id, actor_user_id, occurred_at DESC)
""",
    r"""
CREATE INDEX ix_audit_entries__org_record_time ON public.audit_entries (organization_id, record_type, record_id, occurred_at DESC)
""",
    r"""
CREATE INDEX ix_audit_entries__org_time ON public.audit_entries (organization_id, occurred_at DESC)
""",
    r"""
CREATE INDEX ix_security_events__org_time ON public.security_events (organization_id, occurred_at)
""",
    r"""
CREATE INDEX ix_security_events__org_user_time ON public.security_events (organization_id, user_id, occurred_at DESC)
""",
)


def security_statements() -> list[str]:
    """RLS, policies and grants, in order."""
    statements: list[str] = []
    statements += [
        *enable_rls("public.audit_entries"),
        policy("public.audit_entries", "crm_tenant", "read", "SELECT", using=TENANT_PREDICATE),
        policy(
            "public.audit_entries", "crm_tenant", "append", "INSERT", with_check=TENANT_PREDICATE
        ),
        grant("SELECT", "public.audit_entries", ["crm_tenant"]),
        grant("INSERT", "public.audit_entries", ["crm_tenant"]),
    ]
    statements += [
        *enable_rls("public.security_events"),
        policy("public.security_events", "crm_tenant", "read", "SELECT", using=TENANT_PREDICATE),
        policy(
            "public.security_events", "crm_tenant", "append", "INSERT", with_check=TENANT_PREDICATE
        ),
        grant("SELECT", "public.security_events", ["crm_tenant"]),
        grant("INSERT", "public.security_events", ["crm_tenant"]),
    ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies and grants go with the tables."""
    return [
        drop_table("public.security_events"),
        drop_table("public.audit_entries"),
    ]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
