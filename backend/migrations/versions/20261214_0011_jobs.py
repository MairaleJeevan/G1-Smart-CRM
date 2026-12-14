"""jobs: the background job queue (LLD 2.8.2, revision 0011).

Table: LLD 2.3.11, indexes 2.6.2 (with the C7 cross-organization exceptions of 2.6.1),
frozen as compiled from ``g1crm.shared.jobs.models``; includes ``ck_jobs__platform_type``
and ``ck_jobs__dedupe_scoped``.

RLS (2.3.11, 2.5.3): ``crm_tenant`` may SELECT its own organization's jobs and INSERT its
own organization's ordinary jobs (never ``platform.`` jobs, whose organization is empty,
and never ``maintenance.`` jobs). No UPDATE or DELETE: status changes go through the queue
functions (0012, RB-05). INSERT grant (2.5.5 rule 2): the columns a caller sets; the
controlled columns (``status``, ``attempts``, ``max_attempts``, ``locked_by``,
``lease_expires_at``, ``last_error``, ``created_at``, ``finished_at``) keep their defaults.

Function-owner policies and grants arrive with the functions in ``0012_security_functions``
(RB-05, not approved). Not yet executed against a database.

Revision ID: 0011_jobs
Revises: 0010_ai
Create Date: 2026-12-14
"""

from collections.abc import Sequence
from typing import Final

from alembic import op

from g1crm.shared.db.migration_sql import (
    TENANT_PREDICATE,
    drop_table,
    enable_rls,
    grant,
    policy,
)

revision: str = "0011_jobs"
down_revision: str | Sequence[str] | None = "0010_ai"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOBS_ENQUEUE_CHECK: Final = f"{TENANT_PREDICATE} AND NOT starts_with(type, 'maintenance.')"

TABLES_SQL = (
    r"""
CREATE TABLE public.jobs (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    organization_id UUID,
    acting_user_id UUID,
    type TEXT NOT NULL,
    is_ai BOOLEAN DEFAULT false NOT NULL,
    payload JSONB DEFAULT '{}' NOT NULL,
    status TEXT DEFAULT 'queued' NOT NULL,
    attempts SMALLINT DEFAULT '0' NOT NULL,
    max_attempts SMALLINT DEFAULT '5' NOT NULL,
    run_after TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    locked_by TEXT,
    lease_expires_at TIMESTAMP WITH TIME ZONE,
    last_error TEXT,
    dedupe_key TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    finished_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_jobs PRIMARY KEY (id),
    CONSTRAINT fk_jobs__acting_user_id FOREIGN KEY(organization_id, acting_user_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_jobs__type_format CHECK (type ~ '^[a-z_]+\.[a-z_]+$'),
    CONSTRAINT ck_jobs__status CHECK (status IN ('queued', 'running', 'succeeded', 'dead', 'cancelled')),
    CONSTRAINT ck_jobs__payload_size CHECK (pg_column_size(payload) <= 8192),
    CONSTRAINT ck_jobs__last_error_length CHECK (char_length(last_error) <= 2000),
    CONSTRAINT ck_jobs__dedupe_scoped CHECK (dedupe_key IS NULL OR organization_id IS NULL OR starts_with(dedupe_key, organization_id::text || ':')),
    CONSTRAINT ck_jobs__platform_type CHECK ((organization_id IS NULL) = starts_with(type, 'platform.')),
    CONSTRAINT fk_jobs__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE INDEX ix_jobs__claimable ON public.jobs (run_after) WHERE status = 'queued'
""",
    r"""
CREATE INDEX ix_jobs__finished ON public.jobs (finished_at) WHERE status IN ('succeeded', 'dead', 'cancelled')
""",
    r"""
CREATE INDEX ix_jobs__lease ON public.jobs (lease_expires_at) WHERE status = 'running'
""",
    r"""
CREATE INDEX ix_jobs__org_running_ai ON public.jobs (organization_id) WHERE status = 'running' AND is_ai
""",
    r"""
CREATE UNIQUE INDEX uq_jobs__type_dedupe ON public.jobs (type, dedupe_key) WHERE dedupe_key IS NOT NULL
""",
)

JOBS_INSERT = (
    "id",
    "organization_id",
    "acting_user_id",
    "type",
    "is_ai",
    "payload",
    "run_after",
    "dedupe_key",
)


def security_statements() -> list[str]:
    """RLS, policies and grants, in order."""
    statements: list[str] = []
    statements += [
        *enable_rls("public.jobs"),
        policy("public.jobs", "crm_tenant", "read", "SELECT", using=TENANT_PREDICATE),
        policy("public.jobs", "crm_tenant", "enqueue", "INSERT", with_check=JOBS_ENQUEUE_CHECK),
        grant("SELECT", "public.jobs", ["crm_tenant"]),
        grant("INSERT", "public.jobs", ["crm_tenant"], JOBS_INSERT),
    ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies and grants go with the tables."""
    return [
        drop_table("public.jobs"),
    ]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
