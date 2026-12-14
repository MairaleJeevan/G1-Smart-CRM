"""work: tasks, activities (LLD 2.8.2, revision 0007).

Tables: LLD 2.3.6, indexes 2.6.2, frozen as compiled from the work models.

RLS (2.5.3): the tenant template. Grants (2.5.5): SELECT; INSERT of all non-generated
columns; UPDATE exactly as 2.5.5 lists. For activities that is never ``source`` and never
the related-record foreign keys (BR-009: an AI draft note cannot be relabelled; an activity
cannot be moved). No DELETE.

Function-owner policies and grants arrive with the functions in ``0012_security_functions``
(RB-05, not approved). Not yet executed against a database.

Revision ID: 0007_work
Revises: 0006_leads_sales
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

from g1crm.shared.db.migration_sql import (
    drop_table,
    enable_tenant_rls,
    grant,
)

revision: str = "0007_work"
down_revision: str | Sequence[str] | None = "0006_leads_sales"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_SQL = (
    r"""
CREATE TABLE public.tasks (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    due_at TIMESTAMP WITH TIME ZONE NOT NULL,
    priority TEXT DEFAULT 'medium' NOT NULL,
    status TEXT DEFAULT 'pending' NOT NULL,
    assignee_id UUID NOT NULL,
    lead_id UUID,
    contact_id UUID,
    customer_id UUID,
    opportunity_id UUID,
    related_type TEXT GENERATED ALWAYS AS (CASE WHEN lead_id IS NOT NULL THEN 'lead' WHEN contact_id IS NOT NULL THEN 'contact' WHEN customer_id IS NOT NULL THEN 'customer' WHEN opportunity_id IS NOT NULL THEN 'opportunity' END) STORED,
    related_owner_id UUID,
    completed_at TIMESTAMP WITH TIME ZONE,
    overdue_notified_for TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    archived_at TIMESTAMP WITH TIME ZONE,
    archived_by UUID,
    CONSTRAINT pk_tasks PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_tasks__assignee_id FOREIGN KEY(organization_id, assignee_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_tasks__lead_id FOREIGN KEY(organization_id, lead_id) REFERENCES public.leads (organization_id, id),
    CONSTRAINT fk_tasks__contact_id FOREIGN KEY(organization_id, contact_id) REFERENCES public.contacts (organization_id, id),
    CONSTRAINT fk_tasks__customer_id FOREIGN KEY(organization_id, customer_id) REFERENCES public.customers (organization_id, id),
    CONSTRAINT fk_tasks__opportunity_id FOREIGN KEY(organization_id, opportunity_id) REFERENCES public.opportunities (organization_id, id),
    CONSTRAINT fk_tasks__related_owner_id FOREIGN KEY(organization_id, related_owner_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_tasks__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_tasks__title_length CHECK (char_length(title) BETWEEN 1 AND 200),
    CONSTRAINT ck_tasks__description_length CHECK (char_length(description) <= 2000),
    CONSTRAINT ck_tasks__priority CHECK (priority IN ('low', 'medium', 'high', 'urgent')),
    CONSTRAINT ck_tasks__status CHECK (status IN ('pending', 'in_progress', 'completed', 'cancelled')),
    CONSTRAINT ck_tasks__one_related CHECK (num_nonnulls(lead_id, contact_id, customer_id, opportunity_id) <= 1),
    CONSTRAINT ck_tasks__related_owner CHECK (related_type IS NOT NULL OR related_owner_id IS NULL),
    CONSTRAINT ck_tasks__completed_at CHECK ((status = 'completed') = (completed_at IS NOT NULL)),
    CONSTRAINT fk_tasks__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE,
    CONSTRAINT ck_tasks__archived_pair CHECK ((archived_at IS NULL) = (archived_by IS NULL))
)
""",
    r"""
CREATE TABLE public.activities (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    type TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT,
    occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    duration_minutes INTEGER,
    lead_id UUID,
    contact_id UUID,
    customer_id UUID,
    opportunity_id UUID,
    related_type TEXT GENERATED ALWAYS AS (CASE WHEN lead_id IS NOT NULL THEN 'lead' WHEN contact_id IS NOT NULL THEN 'contact' WHEN customer_id IS NOT NULL THEN 'customer' WHEN opportunity_id IS NOT NULL THEN 'opportunity' END) STORED NOT NULL,
    related_owner_id UUID,
    source TEXT DEFAULT 'manual' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by UUID NOT NULL,
    archived_at TIMESTAMP WITH TIME ZONE,
    archived_by UUID,
    CONSTRAINT pk_activities PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_activities__lead_id FOREIGN KEY(organization_id, lead_id) REFERENCES public.leads (organization_id, id),
    CONSTRAINT fk_activities__contact_id FOREIGN KEY(organization_id, contact_id) REFERENCES public.contacts (organization_id, id),
    CONSTRAINT fk_activities__customer_id FOREIGN KEY(organization_id, customer_id) REFERENCES public.customers (organization_id, id),
    CONSTRAINT fk_activities__opportunity_id FOREIGN KEY(organization_id, opportunity_id) REFERENCES public.opportunities (organization_id, id),
    CONSTRAINT fk_activities__related_owner_id FOREIGN KEY(organization_id, related_owner_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_activities__created_by FOREIGN KEY(organization_id, created_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_activities__type CHECK (type IN ('call', 'meeting', 'email', 'note', 'other')),
    CONSTRAINT ck_activities__subject_length CHECK (char_length(subject) BETWEEN 1 AND 200),
    CONSTRAINT ck_activities__body_length CHECK (char_length(body) <= 10000),
    CONSTRAINT ck_activities__duration_minutes_range CHECK (duration_minutes BETWEEN 0 AND 1440),
    CONSTRAINT ck_activities__duration_type CHECK (duration_minutes IS NULL OR type IN ('call', 'meeting')),
    CONSTRAINT ck_activities__source CHECK (source IN ('manual', 'ai_followup_draft')),
    CONSTRAINT ck_activities__one_related CHECK (num_nonnulls(lead_id, contact_id, customer_id, opportunity_id) = 1),
    CONSTRAINT ck_activities__ai_draft_is_note CHECK (source <> 'ai_followup_draft' OR type = 'note'),
    CONSTRAINT fk_activities__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE,
    CONSTRAINT ck_activities__archived_pair CHECK ((archived_at IS NULL) = (archived_by IS NULL))
)
""",
    r"""
CREATE INDEX ix_tasks__org_assignee_due ON public.tasks (organization_id, assignee_id, due_at)
""",
    r"""
CREATE INDEX ix_tasks__org_contact ON public.tasks (organization_id, contact_id, due_at) WHERE contact_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_tasks__org_customer ON public.tasks (organization_id, customer_id, due_at) WHERE customer_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_tasks__org_lead ON public.tasks (organization_id, lead_id, due_at) WHERE lead_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_tasks__org_opportunity ON public.tasks (organization_id, opportunity_id, due_at) WHERE opportunity_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_tasks__org_overdue_scan ON public.tasks (organization_id, due_at) WHERE status IN ('pending', 'in_progress') AND archived_at IS NULL
""",
    r"""
CREATE INDEX ix_tasks__org_related_owner ON public.tasks (organization_id, related_owner_id, due_at)
""",
    r"""
CREATE INDEX ix_activities__org_contact_time ON public.activities (organization_id, contact_id, occurred_at DESC) WHERE contact_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_activities__org_customer_time ON public.activities (organization_id, customer_id, occurred_at DESC) WHERE customer_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_activities__org_lead_time ON public.activities (organization_id, lead_id, occurred_at DESC) WHERE lead_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_activities__org_opportunity_time ON public.activities (organization_id, opportunity_id, occurred_at DESC) WHERE opportunity_id IS NOT NULL
""",
    r"""
CREATE INDEX ix_activities__org_related_owner_time ON public.activities (organization_id, related_owner_id, occurred_at DESC)
""",
)

TASKS_INSERT = (
    "organization_id",
    "id",
    "title",
    "description",
    "due_at",
    "priority",
    "status",
    "assignee_id",
    "lead_id",
    "contact_id",
    "customer_id",
    "opportunity_id",
    "related_owner_id",
    "completed_at",
    "overdue_notified_for",
    "created_at",
    "updated_at",
    "created_by",
    "archived_at",
    "archived_by",
)

TASKS_UPDATE = (
    "title",
    "description",
    "due_at",
    "priority",
    "status",
    "assignee_id",
    "lead_id",
    "contact_id",
    "customer_id",
    "opportunity_id",
    "related_owner_id",
    "completed_at",
    "overdue_notified_for",
    "archived_at",
    "archived_by",
    "updated_at",
)

ACTIVITIES_INSERT = (
    "organization_id",
    "id",
    "type",
    "subject",
    "body",
    "occurred_at",
    "duration_minutes",
    "lead_id",
    "contact_id",
    "customer_id",
    "opportunity_id",
    "related_owner_id",
    "source",
    "created_at",
    "updated_at",
    "created_by",
    "archived_at",
    "archived_by",
)

ACTIVITIES_UPDATE = (
    "type",
    "subject",
    "body",
    "occurred_at",
    "duration_minutes",
    "related_owner_id",
    "archived_at",
    "archived_by",
    "updated_at",
)


def security_statements() -> list[str]:
    """RLS, policies and grants, in order."""
    statements: list[str] = []
    statements += [
        *enable_tenant_rls("public.tasks"),
        grant("SELECT", "public.tasks", ["crm_tenant"]),
        grant("INSERT", "public.tasks", ["crm_tenant"], TASKS_INSERT),
        grant("UPDATE", "public.tasks", ["crm_tenant"], TASKS_UPDATE),
    ]
    statements += [
        *enable_tenant_rls("public.activities"),
        grant("SELECT", "public.activities", ["crm_tenant"]),
        grant("INSERT", "public.activities", ["crm_tenant"], ACTIVITIES_INSERT),
        grant("UPDATE", "public.activities", ["crm_tenant"], ACTIVITIES_UPDATE),
    ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies and grants go with the tables."""
    return [
        drop_table("public.activities"),
        drop_table("public.tasks"),
    ]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
