"""dataio_notifications: imports, exports, notifications (LLD 2.8.2, revision 0008).

Tables: LLD 2.3.7 and 2.3.8, indexes 2.6.2, frozen as compiled from the models.

RLS (2.5.3): the tenant template on all three. Grants (2.5.5):
- imports: INSERT of all non-generated columns; UPDATE of status, counts, keys, expiry and
  completion columns, ``column_mapping``, ``duplicate_policy``, ``owner_id``,
  ``failure_code`` and ``updated_at``. No DELETE (metadata retention is OQ-4).
- exports: INSERT of all; UPDATE of status, ``row_count``, ``storage_key``,
  ``file_expires_at``, ``completed_at``, ``updated_at``. No DELETE.
- notifications: SELECT, INSERT, UPDATE (``read_at``) and DELETE (90-day retention).

Function-owner policies and grants arrive with the functions in ``0012_security_functions``
(RB-05, not approved). Not yet executed against a database.

Revision ID: 0008_dataio_notifications
Revises: 0007_work
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

from g1crm.shared.db.migration_sql import (
    drop_table,
    enable_tenant_rls,
    grant,
)

revision: str = "0008_dataio_notifications"
down_revision: str | Sequence[str] | None = "0007_work"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_SQL = (
    r"""
CREATE TABLE public.imports (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    record_type TEXT NOT NULL,
    status TEXT DEFAULT 'uploaded' NOT NULL,
    file_name TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    file_sha256 BYTEA NOT NULL,
    storage_key TEXT,
    skipped_report_key TEXT,
    files_expire_at TIMESTAMP WITH TIME ZONE NOT NULL,
    column_mapping JSONB,
    duplicate_policy TEXT,
    failure_code TEXT,
    owner_id UUID,
    total_rows INTEGER,
    valid_rows INTEGER,
    invalid_rows INTEGER,
    duplicate_rows INTEGER,
    imported_rows INTEGER,
    skipped_rows INTEGER,
    completed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    CONSTRAINT pk_imports PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_imports__owner_id FOREIGN KEY(organization_id, owner_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_imports__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_imports__record_type CHECK (record_type IN ('lead', 'customer', 'contact')),
    CONSTRAINT ck_imports__status CHECK (status IN ('uploaded', 'validating', 'validated', 'importing', 'completed', 'failed', 'cancelled')),
    CONSTRAINT ck_imports__file_name_length CHECK (char_length(file_name) <= 255),
    CONSTRAINT ck_imports__file_size_bytes_range CHECK (file_size_bytes BETWEEN 1 AND 10485760),
    CONSTRAINT ck_imports__duplicate_policy CHECK (duplicate_policy IN ('skip', 'import')),
    CONSTRAINT ck_imports__failure_code_value CHECK (failure_code IN ('too_many_rows', 'not_utf8', 'unreadable_header', 'no_rows', 'internal_error')),
    CONSTRAINT ck_imports__failure_code CHECK ((status = 'failed') = (failure_code IS NOT NULL)),
    CONSTRAINT ck_imports__total_rows_range CHECK (total_rows BETWEEN 0 AND 10000),
    CONSTRAINT ck_imports__valid_rows_range CHECK (valid_rows BETWEEN 0 AND 10000),
    CONSTRAINT ck_imports__invalid_rows_range CHECK (invalid_rows BETWEEN 0 AND 10000),
    CONSTRAINT ck_imports__duplicate_rows_range CHECK (duplicate_rows BETWEEN 0 AND 10000),
    CONSTRAINT ck_imports__imported_rows_range CHECK (imported_rows BETWEEN 0 AND 10000),
    CONSTRAINT ck_imports__skipped_rows_range CHECK (skipped_rows BETWEEN 0 AND 10000),
    CONSTRAINT fk_imports__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.exports (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    record_type TEXT NOT NULL,
    status TEXT DEFAULT 'queued' NOT NULL,
    filters JSONB DEFAULT '{}' NOT NULL,
    row_count INTEGER,
    storage_key TEXT,
    file_expires_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    CONSTRAINT pk_exports PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_exports__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_exports__record_type CHECK (record_type IN ('lead', 'customer', 'contact', 'opportunity', 'task', 'activity')),
    CONSTRAINT ck_exports__status CHECK (status IN ('queued', 'building', 'ready', 'failed', 'expired')),
    CONSTRAINT ck_exports__row_count_range CHECK (row_count BETWEEN 0 AND 50000),
    CONSTRAINT fk_exports__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.notifications (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    recipient_id UUID NOT NULL,
    type TEXT NOT NULL,
    actor_id UUID,
    lead_id UUID,
    customer_id UUID,
    contact_id UUID,
    opportunity_id UUID,
    task_id UUID,
    import_id UUID,
    export_id UUID,
    read_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_notifications PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_notifications__recipient_id FOREIGN KEY(organization_id, recipient_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_notifications__actor_id FOREIGN KEY(organization_id, actor_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_notifications__lead_id FOREIGN KEY(organization_id, lead_id) REFERENCES public.leads (organization_id, id),
    CONSTRAINT fk_notifications__customer_id FOREIGN KEY(organization_id, customer_id) REFERENCES public.customers (organization_id, id),
    CONSTRAINT fk_notifications__contact_id FOREIGN KEY(organization_id, contact_id) REFERENCES public.contacts (organization_id, id),
    CONSTRAINT fk_notifications__opportunity_id FOREIGN KEY(organization_id, opportunity_id) REFERENCES public.opportunities (organization_id, id),
    CONSTRAINT fk_notifications__task_id FOREIGN KEY(organization_id, task_id) REFERENCES public.tasks (organization_id, id),
    CONSTRAINT fk_notifications__import_id FOREIGN KEY(organization_id, import_id) REFERENCES public.imports (organization_id, id),
    CONSTRAINT fk_notifications__export_id FOREIGN KEY(organization_id, export_id) REFERENCES public.exports (organization_id, id),
    CONSTRAINT ck_notifications__type CHECK (type IN ('record_assigned', 'task_assigned', 'task_overdue', 'import_finished', 'large_export', 'ai_limit_80', 'ai_limit_100')),
    CONSTRAINT ck_notifications__one_target CHECK (num_nonnulls(lead_id, customer_id, contact_id, opportunity_id, task_id, import_id, export_id) <= 1),
    CONSTRAINT fk_notifications__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE INDEX ix_notifications__org_created ON public.notifications (organization_id, created_at)
""",
    r"""
CREATE INDEX ix_notifications__org_recipient_created ON public.notifications (organization_id, recipient_id, created_at DESC)
""",
    r"""
CREATE INDEX ix_notifications__org_recipient_unread ON public.notifications (organization_id, recipient_id) WHERE read_at IS NULL
""",
)

IMPORTS_INSERT = (
    "organization_id",
    "id",
    "record_type",
    "status",
    "file_name",
    "file_size_bytes",
    "file_sha256",
    "storage_key",
    "skipped_report_key",
    "files_expire_at",
    "column_mapping",
    "duplicate_policy",
    "failure_code",
    "owner_id",
    "total_rows",
    "valid_rows",
    "invalid_rows",
    "duplicate_rows",
    "imported_rows",
    "skipped_rows",
    "completed_at",
    "created_at",
    "updated_at",
    "created_by",
)

IMPORTS_UPDATE = (
    "status",
    "total_rows",
    "valid_rows",
    "invalid_rows",
    "duplicate_rows",
    "imported_rows",
    "skipped_rows",
    "storage_key",
    "skipped_report_key",
    "files_expire_at",
    "completed_at",
    "column_mapping",
    "duplicate_policy",
    "owner_id",
    "failure_code",
    "updated_at",
)

EXPORTS_INSERT = (
    "organization_id",
    "id",
    "record_type",
    "status",
    "filters",
    "row_count",
    "storage_key",
    "file_expires_at",
    "completed_at",
    "created_at",
    "updated_at",
    "created_by",
)

EXPORTS_UPDATE = (
    "status",
    "row_count",
    "storage_key",
    "file_expires_at",
    "completed_at",
    "updated_at",
)

NOTIFICATIONS_UPDATE = ("read_at",)


def security_statements() -> list[str]:
    """RLS, policies and grants, in order."""
    statements: list[str] = []
    statements += [
        *enable_tenant_rls("public.imports"),
        grant("SELECT", "public.imports", ["crm_tenant"]),
        grant("INSERT", "public.imports", ["crm_tenant"], IMPORTS_INSERT),
        grant("UPDATE", "public.imports", ["crm_tenant"], IMPORTS_UPDATE),
    ]
    statements += [
        *enable_tenant_rls("public.exports"),
        grant("SELECT", "public.exports", ["crm_tenant"]),
        grant("INSERT", "public.exports", ["crm_tenant"], EXPORTS_INSERT),
        grant("UPDATE", "public.exports", ["crm_tenant"], EXPORTS_UPDATE),
    ]
    statements += [
        *enable_tenant_rls("public.notifications"),
        grant("SELECT", "public.notifications", ["crm_tenant"]),
        grant("INSERT", "public.notifications", ["crm_tenant"]),
        grant("UPDATE", "public.notifications", ["crm_tenant"], NOTIFICATIONS_UPDATE),
        grant("DELETE", "public.notifications", ["crm_tenant"]),
    ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies and grants go with the tables."""
    return [
        drop_table("public.notifications"),
        drop_table("public.exports"),
        drop_table("public.imports"),
    ]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
