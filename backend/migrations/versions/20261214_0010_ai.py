"""ai: score records, conversations, messages, logs, tool calls, usage (LLD 2.8.2, revision 0010).

Tables: LLD 2.3.10, indexes 2.6.2, frozen as compiled from the ai models.

RLS (2.5.3):
- ``ai_score_records``, ``ai_usage``: the tenant template.
- ``ai_conversations``, ``ai_messages``: the tenant template plus the RESTRICTIVE
  ``crm_tenant`` owner policy ``user_id = (SELECT util.current_user_id())`` (AI-30).
- ``ai_logs``: ``FOR SELECT``, ``FOR INSERT`` and ``FOR UPDATE`` (the column grant limits
  what changes). ``ai_log_tool_calls``: ``FOR SELECT`` and ``FOR INSERT`` only.
Grants (2.5.5): score records SELECT and INSERT (never UPDATE); conversations UPDATE
(``title``, ``last_message_at``); messages UPDATE (feedback columns); logs INSERT of all
columns except ``approval_status`` and UPDATE of the completion columns; tool calls
SELECT, INSERT; usage INSERT (``organization_id``, ``month``) and UPDATE of the counters.
No DELETE anywhere (retention runs through ``sec`` functions, 0012).

Function-owner policies and grants arrive with the functions in ``0012_security_functions``
(RB-05, not approved). Not yet executed against a database.

Revision ID: 0010_ai
Revises: 0009_audit
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

from g1crm.shared.db.migration_sql import (
    CURRENT_USER_PREDICATE,
    TENANT_PREDICATE,
    drop_table,
    enable_rls,
    enable_tenant_rls,
    grant,
    policy,
)

revision: str = "0010_ai"
down_revision: str | Sequence[str] | None = "0009_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_SQL = (
    r"""
CREATE TABLE public.ai_score_records (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    lead_id UUID NOT NULL,
    score SMALLINT NOT NULL,
    category TEXT GENERATED ALWAYS AS (CASE WHEN score >= 70 THEN 'high' WHEN score >= 40 THEN 'medium' WHEN score IS NOT NULL THEN 'low' END) STORED NOT NULL,
    criteria JSONB NOT NULL,
    explanation TEXT NOT NULL,
    positive_factors JSONB DEFAULT '[]' NOT NULL,
    negative_factors JSONB DEFAULT '[]' NOT NULL,
    missing_information JSONB DEFAULT '[]' NOT NULL,
    recommended_action_type TEXT NOT NULL,
    recommended_action_description TEXT NOT NULL,
    rubric_version TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    model TEXT NOT NULL,
    trigger TEXT NOT NULL,
    requested_by UUID,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_ai_score_records PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_ai_score_records__lead_id FOREIGN KEY(organization_id, lead_id) REFERENCES public.leads (organization_id, id),
    CONSTRAINT fk_ai_score_records__requested_by FOREIGN KEY(organization_id, requested_by) REFERENCES public.users (organization_id, id),
    CONSTRAINT ck_ai_score_records__score_range CHECK (score BETWEEN 0 AND 100),
    CONSTRAINT ck_ai_score_records__criteria CHECK (jsonb_typeof(criteria) = 'array' AND jsonb_array_length(criteria) = 6),
    CONSTRAINT ck_ai_score_records__explanation_length CHECK (char_length(explanation) BETWEEN 1 AND 1000),
    CONSTRAINT ck_ai_score_records__positive_factors CHECK (jsonb_typeof(positive_factors) = 'array' AND jsonb_array_length(positive_factors) <= 5),
    CONSTRAINT ck_ai_score_records__negative_factors CHECK (jsonb_typeof(negative_factors) = 'array' AND jsonb_array_length(negative_factors) <= 5),
    CONSTRAINT ck_ai_score_records__missing_information CHECK (jsonb_typeof(missing_information) = 'array' AND jsonb_array_length(missing_information) <= 5),
    CONSTRAINT ck_ai_score_records__recommended_action_type CHECK (recommended_action_type IN ('call', 'email', 'meeting', 'nurture', 'disqualify')),
    CONSTRAINT ck_ai_score_records__recommended_action_description_length CHECK (char_length(recommended_action_description) BETWEEN 1 AND 300),
    CONSTRAINT ck_ai_score_records__trigger CHECK (trigger IN ('lead_created', 'reanalyse')),
    CONSTRAINT fk_ai_score_records__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.ai_conversations (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    user_id UUID NOT NULL,
    title TEXT NOT NULL,
    last_message_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_ai_conversations PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_ai_conversations__user_id FOREIGN KEY(organization_id, user_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT uq_ai_conversations__org_id_user UNIQUE (organization_id, id, user_id),
    CONSTRAINT ck_ai_conversations__title_length CHECK (char_length(title) BETWEEN 1 AND 200),
    CONSTRAINT fk_ai_conversations__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.ai_messages (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    conversation_id UUID NOT NULL,
    user_id UUID NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    record_links JSONB DEFAULT '[]' NOT NULL,
    feedback TEXT,
    feedback_comment TEXT,
    feedback_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_ai_messages PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_ai_messages__conversation_id FOREIGN KEY(organization_id, conversation_id) REFERENCES public.ai_conversations (organization_id, id) ON DELETE CASCADE,
    CONSTRAINT fk_ai_messages__conversation_user FOREIGN KEY(organization_id, conversation_id, user_id) REFERENCES public.ai_conversations (organization_id, id, user_id) ON DELETE CASCADE,
    CONSTRAINT ck_ai_messages__role CHECK (role IN ('user', 'assistant')),
    CONSTRAINT ck_ai_messages__content_length CHECK ((role = 'user' AND char_length(content) BETWEEN 1 AND 1000) OR (role = 'assistant' AND char_length(content) <= 20000)),
    CONSTRAINT ck_ai_messages__record_links CHECK (jsonb_typeof(record_links) = 'array'),
    CONSTRAINT ck_ai_messages__feedback CHECK (feedback IN ('helpful', 'not_helpful')),
    CONSTRAINT ck_ai_messages__feedback_assistant_only CHECK (feedback IS NULL OR role = 'assistant'),
    CONSTRAINT ck_ai_messages__feedback_comment_length CHECK (char_length(feedback_comment) <= 1000),
    CONSTRAINT fk_ai_messages__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.ai_logs (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    user_id UUID,
    feature TEXT NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    duration_ms INTEGER,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    rubric_version TEXT,
    input_records JSONB DEFAULT '[]' NOT NULL,
    input_fields TEXT[] DEFAULT '{}' NOT NULL,
    input_tokens INTEGER DEFAULT '0' NOT NULL,
    output_tokens INTEGER DEFAULT '0' NOT NULL,
    cache_read_tokens INTEGER DEFAULT '0' NOT NULL,
    attempts SMALLINT DEFAULT '1' NOT NULL,
    reserved_tokens INTEGER DEFAULT '0' NOT NULL,
    outcome TEXT,
    error_code TEXT,
    error_detail TEXT,
    score_record_id UUID,
    message_id UUID,
    draft_activity_id UUID,
    followup_decision TEXT,
    followup_edit_percent NUMERIC(5, 2),
    approval_status TEXT,
    request_id UUID,
    CONSTRAINT pk_ai_logs PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_ai_logs__user_id FOREIGN KEY(organization_id, user_id) REFERENCES public.users (organization_id, id),
    CONSTRAINT fk_ai_logs__score_record_id FOREIGN KEY(organization_id, score_record_id) REFERENCES public.ai_score_records (organization_id, id) ON DELETE SET NULL (score_record_id),
    CONSTRAINT fk_ai_logs__message_id FOREIGN KEY(organization_id, message_id) REFERENCES public.ai_messages (organization_id, id) ON DELETE SET NULL (message_id),
    CONSTRAINT fk_ai_logs__draft_activity_id FOREIGN KEY(organization_id, draft_activity_id) REFERENCES public.activities (organization_id, id),
    CONSTRAINT ck_ai_logs__feature CHECK (feature IN ('lead_scoring', 'followup', 'assistant')),
    CONSTRAINT ck_ai_logs__input_records CHECK (jsonb_typeof(input_records) = 'array'),
    CONSTRAINT ck_ai_logs__tokens_non_negative CHECK (input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 AND reserved_tokens >= 0),
    CONSTRAINT ck_ai_logs__outcome CHECK (outcome IN ('success', 'invalid_response', 'timeout', 'error', 'limit_reached', 'ai_disabled')),
    CONSTRAINT ck_ai_logs__error_detail_length CHECK (char_length(error_detail) <= 1000),
    CONSTRAINT ck_ai_logs__followup_decision CHECK (followup_decision IN ('saved', 'copied', 'discarded')),
    CONSTRAINT ck_ai_logs__followup_edit_percent_range CHECK (followup_edit_percent BETWEEN 0 AND 100),
    CONSTRAINT ck_ai_logs__approval_unused CHECK (approval_status IS NULL),
    CONSTRAINT fk_ai_logs__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.ai_log_tool_calls (
    organization_id UUID NOT NULL,
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    ai_log_id UUID NOT NULL,
    seq SMALLINT NOT NULL,
    tool_name TEXT NOT NULL,
    parameters JSONB NOT NULL,
    decision TEXT NOT NULL,
    rejection_reason TEXT,
    row_count INTEGER,
    duration_ms INTEGER,
    CONSTRAINT pk_ai_log_tool_calls PRIMARY KEY (organization_id, id),
    CONSTRAINT fk_ai_log_tool_calls__ai_log_id FOREIGN KEY(organization_id, ai_log_id) REFERENCES public.ai_logs (organization_id, id) ON DELETE CASCADE,
    CONSTRAINT uq_ai_log_tool_calls__org_log_seq UNIQUE (organization_id, ai_log_id, seq),
    CONSTRAINT ck_ai_log_tool_calls__seq_range CHECK (seq BETWEEN 1 AND 10),
    CONSTRAINT ck_ai_log_tool_calls__tool_name_length CHECK (char_length(tool_name) <= 100),
    CONSTRAINT ck_ai_log_tool_calls__decision CHECK (decision IN ('allowed', 'rejected')),
    CONSTRAINT ck_ai_log_tool_calls__rejection_reason CHECK (rejection_reason IN ('unknown_tool', 'role_not_allowed', 'invalid_parameters', 'limit_exceeded')),
    CONSTRAINT ck_ai_log_tool_calls__row_count_range CHECK (row_count BETWEEN 0 AND 50),
    CONSTRAINT fk_ai_log_tool_calls__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE public.ai_usage (
    organization_id UUID NOT NULL,
    month DATE NOT NULL,
    tokens_used BIGINT DEFAULT '0' NOT NULL,
    tokens_reserved BIGINT DEFAULT '0' NOT NULL,
    requests INTEGER DEFAULT '0' NOT NULL,
    errors INTEGER DEFAULT '0' NOT NULL,
    notified_80_at TIMESTAMP WITH TIME ZONE,
    notified_100_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_ai_usage PRIMARY KEY (organization_id, month),
    CONSTRAINT ck_ai_usage__month_first_day CHECK (extract(day FROM month) = 1),
    CONSTRAINT ck_ai_usage__tokens_used_non_negative CHECK (tokens_used >= 0),
    CONSTRAINT ck_ai_usage__tokens_reserved_non_negative CHECK (tokens_reserved >= 0),
    CONSTRAINT fk_ai_usage__organization_id FOREIGN KEY(organization_id) REFERENCES public.organizations (id) ON DELETE CASCADE
)
""",
    r"""
CREATE INDEX ix_ai_score_records__org_lead_created ON public.ai_score_records (organization_id, lead_id, created_at DESC)
""",
    r"""
CREATE INDEX ix_ai_conversations__org_user_last ON public.ai_conversations (organization_id, user_id, last_message_at DESC)
""",
    r"""
CREATE INDEX ix_ai_messages__org_conversation_created ON public.ai_messages (organization_id, conversation_id, created_at)
""",
    r"""
CREATE INDEX ix_ai_logs__org_feature_started ON public.ai_logs (organization_id, feature, started_at DESC)
""",
    r"""
CREATE INDEX ix_ai_logs__org_open ON public.ai_logs (organization_id, started_at) WHERE outcome IS NULL
""",
    r"""
CREATE INDEX ix_ai_logs__org_started ON public.ai_logs (organization_id, started_at DESC)
""",
    r"""
CREATE INDEX ix_ai_logs__started_outcome ON public.ai_logs (started_at) INCLUDE (outcome, organization_id)
""",
)

AI_SCORE_RECORDS_INSERT = (
    "organization_id",
    "id",
    "lead_id",
    "score",
    "criteria",
    "explanation",
    "positive_factors",
    "negative_factors",
    "missing_information",
    "recommended_action_type",
    "recommended_action_description",
    "rubric_version",
    "prompt_version",
    "model",
    "trigger",
    "requested_by",
    "created_at",
)

AI_CONVERSATIONS_UPDATE = (
    "title",
    "last_message_at",
)

AI_MESSAGES_UPDATE = (
    "feedback",
    "feedback_comment",
    "feedback_at",
)

AI_LOGS_INSERT = (
    "organization_id",
    "id",
    "user_id",
    "feature",
    "started_at",
    "duration_ms",
    "model",
    "prompt_version",
    "rubric_version",
    "input_records",
    "input_fields",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "attempts",
    "reserved_tokens",
    "outcome",
    "error_code",
    "error_detail",
    "score_record_id",
    "message_id",
    "draft_activity_id",
    "followup_decision",
    "followup_edit_percent",
    "request_id",
)

AI_LOGS_UPDATE = (
    "duration_ms",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "attempts",
    "reserved_tokens",
    "outcome",
    "error_code",
    "error_detail",
    "score_record_id",
    "message_id",
    "draft_activity_id",
    "followup_decision",
    "followup_edit_percent",
)

AI_USAGE_INSERT = (
    "organization_id",
    "month",
)

AI_USAGE_UPDATE = (
    "tokens_used",
    "tokens_reserved",
    "requests",
    "errors",
    "notified_80_at",
    "notified_100_at",
    "updated_at",
)


def security_statements() -> list[str]:
    """RLS, policies and grants, in order."""
    statements: list[str] = []
    statements += [
        *enable_tenant_rls("public.ai_score_records"),
        grant("SELECT", "public.ai_score_records", ["crm_tenant"]),
        grant("INSERT", "public.ai_score_records", ["crm_tenant"], AI_SCORE_RECORDS_INSERT),
    ]
    statements += [
        *enable_tenant_rls("public.ai_conversations"),
        policy(
            "public.ai_conversations",
            "crm_tenant",
            "owner",
            "ALL",
            using=CURRENT_USER_PREDICATE,
            with_check=CURRENT_USER_PREDICATE,
            restrictive=True,
        ),
        grant("SELECT", "public.ai_conversations", ["crm_tenant"]),
        grant("INSERT", "public.ai_conversations", ["crm_tenant"]),
        grant("UPDATE", "public.ai_conversations", ["crm_tenant"], AI_CONVERSATIONS_UPDATE),
    ]
    statements += [
        *enable_tenant_rls("public.ai_messages"),
        policy(
            "public.ai_messages",
            "crm_tenant",
            "owner",
            "ALL",
            using=CURRENT_USER_PREDICATE,
            with_check=CURRENT_USER_PREDICATE,
            restrictive=True,
        ),
        grant("SELECT", "public.ai_messages", ["crm_tenant"]),
        grant("INSERT", "public.ai_messages", ["crm_tenant"]),
        grant("UPDATE", "public.ai_messages", ["crm_tenant"], AI_MESSAGES_UPDATE),
    ]
    statements += [
        *enable_rls("public.ai_logs"),
        policy("public.ai_logs", "crm_tenant", "read", "SELECT", using=TENANT_PREDICATE),
        policy("public.ai_logs", "crm_tenant", "append", "INSERT", with_check=TENANT_PREDICATE),
        policy(
            "public.ai_logs",
            "crm_tenant",
            "complete",
            "UPDATE",
            using=TENANT_PREDICATE,
            with_check=TENANT_PREDICATE,
        ),
        grant("SELECT", "public.ai_logs", ["crm_tenant"]),
        grant("INSERT", "public.ai_logs", ["crm_tenant"], AI_LOGS_INSERT),
        grant("UPDATE", "public.ai_logs", ["crm_tenant"], AI_LOGS_UPDATE),
    ]
    statements += [
        *enable_rls("public.ai_log_tool_calls"),
        policy("public.ai_log_tool_calls", "crm_tenant", "read", "SELECT", using=TENANT_PREDICATE),
        policy(
            "public.ai_log_tool_calls",
            "crm_tenant",
            "append",
            "INSERT",
            with_check=TENANT_PREDICATE,
        ),
        grant("SELECT", "public.ai_log_tool_calls", ["crm_tenant"]),
        grant("INSERT", "public.ai_log_tool_calls", ["crm_tenant"]),
    ]
    statements += [
        *enable_tenant_rls("public.ai_usage"),
        grant("SELECT", "public.ai_usage", ["crm_tenant"]),
        grant("INSERT", "public.ai_usage", ["crm_tenant"], AI_USAGE_INSERT),
        grant("UPDATE", "public.ai_usage", ["crm_tenant"], AI_USAGE_UPDATE),
    ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). Policies and grants go with the tables."""
    return [
        drop_table("public.ai_usage"),
        drop_table("public.ai_log_tool_calls"),
        drop_table("public.ai_logs"),
        drop_table("public.ai_messages"),
        drop_table("public.ai_conversations"),
        drop_table("public.ai_score_records"),
    ]


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
