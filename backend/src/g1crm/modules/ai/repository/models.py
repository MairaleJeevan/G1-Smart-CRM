"""ORM models of the ai module (LLD Section 2.3.10). Private to the module.

Tables (schema ``public``), created by revision ``0010_ai`` (LLD 2.8.2):
``ai_score_records``, ``ai_conversations``, ``ai_messages``, ``ai_logs``,
``ai_log_tool_calls``, ``ai_usage``.

- ``ai_usage`` has the primary key ``(organization_id, month)``, not ``TenantMixin``.
- ``ai_logs`` references score records and messages with
  ``ON DELETE SET NULL (<column>)`` (PostgreSQL 15+), which clears only the reference
  column, never ``organization_id``.
- The value sets are the database's (LLD 2.3.10). ``gateway.policy.AIFeature`` spells the
  scoring feature ``scoring``; the database value is ``lead_scoring``. The persistent
  repository maps one to the other.
- Unnamed checks are ``<column>``, ``<column>_length``, ``<column>_range`` or
  ``<column>_non_negative`` (decision B6). Tables are listed exactly as in 2.3.10: only
  ``ai_usage`` has ``updated_at``; ``ai_log_tool_calls`` has no time column.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Final

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.shared.db.base import Base, TenantMixin, not_sent_on_insert, tenant_fk, value_set_check

# Same rule as leads.ai_category (LLD 2.3.4, AI-05), on ``score``.
CATEGORY_SQL: Final = (
    "CASE WHEN score >= 70 THEN 'high' "
    "WHEN score >= 40 THEN 'medium' "
    "WHEN score IS NOT NULL THEN 'low' END"
)

UQ_AI_CONVERSATIONS__ORG_ID_USER: Final = "uq_ai_conversations__org_id_user"
UQ_AI_LOG_TOOL_CALLS__ORG_LOG_SEQ: Final = "uq_ai_log_tool_calls__org_log_seq"


class ScoreTrigger(StrEnum):
    LEAD_CREATED = "lead_created"
    REANALYSE = "reanalyse"


class RecommendedActionType(StrEnum):
    CALL = "call"
    EMAIL = "email"
    MEETING = "meeting"
    NURTURE = "nurture"
    DISQUALIFY = "disqualify"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class MessageFeedback(StrEnum):
    HELPFUL = "helpful"
    NOT_HELPFUL = "not_helpful"


class AILogFeature(StrEnum):
    LEAD_SCORING = "lead_scoring"
    FOLLOWUP = "followup"
    ASSISTANT = "assistant"


class AILogOutcome(StrEnum):
    SUCCESS = "success"
    INVALID_RESPONSE = "invalid_response"
    TIMEOUT = "timeout"
    ERROR = "error"
    LIMIT_REACHED = "limit_reached"
    AI_DISABLED = "ai_disabled"


class FollowupDecision(StrEnum):
    SAVED = "saved"
    COPIED = "copied"
    DISCARDED = "discarded"


class ToolDecision(StrEnum):
    ALLOWED = "allowed"
    REJECTED = "rejected"


class ToolRejectionReason(StrEnum):
    UNKNOWN_TOOL = "unknown_tool"
    ROLE_NOT_ALLOWED = "role_not_allowed"
    INVALID_PARAMETERS = "invalid_parameters"
    LIMIT_EXCEEDED = "limit_exceeded"


def _array_of_at_most(column: str, limit: int) -> CheckConstraint:
    return CheckConstraint(
        f"jsonb_typeof({column}) = 'array' AND jsonb_array_length({column}) <= {limit}",
        name=column,
    )


class AIScoreRecord(TenantMixin, Base):
    """``public.ai_score_records`` (LLD 2.3.10; AI-04 to AI-09). Never updated."""

    __tablename__ = "ai_score_records"

    lead_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    score: Mapped[int] = mapped_column(SmallInteger)
    category: Mapped[str] = mapped_column(Text, Computed(CATEGORY_SQL, persisted=True))
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    explanation: Mapped[str] = mapped_column(Text)
    positive_factors: Mapped[list[str]] = mapped_column(JSONB, server_default="[]")
    negative_factors: Mapped[list[str]] = mapped_column(JSONB, server_default="[]")
    missing_information: Mapped[list[str]] = mapped_column(JSONB, server_default="[]")
    recommended_action_type: Mapped[str] = mapped_column(Text)
    recommended_action_description: Mapped[str] = mapped_column(Text)
    rubric_version: Mapped[str] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    trigger: Mapped[str] = mapped_column(Text)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        tenant_fk("lead_id", "leads", "fk_ai_score_records__lead_id"),
        tenant_fk("requested_by", "users", "fk_ai_score_records__requested_by"),
        CheckConstraint("score BETWEEN 0 AND 100", name="score_range"),
        CheckConstraint(
            "jsonb_typeof(criteria) = 'array' AND jsonb_array_length(criteria) = 6",
            name="criteria",
        ),
        CheckConstraint("char_length(explanation) BETWEEN 1 AND 1000", name="explanation_length"),
        _array_of_at_most("positive_factors", 5),
        _array_of_at_most("negative_factors", 5),
        _array_of_at_most("missing_information", 5),
        CheckConstraint(
            value_set_check("recommended_action_type", RecommendedActionType),
            name="recommended_action_type",
        ),
        CheckConstraint(
            "char_length(recommended_action_description) BETWEEN 1 AND 300",
            name="recommended_action_description_length",
        ),
        CheckConstraint(value_set_check("trigger", ScoreTrigger), name="trigger"),
        Index(
            "ix_ai_score_records__org_lead_created",
            "organization_id",
            "lead_id",
            text("created_at DESC"),
        ),
    )


class AIConversation(TenantMixin, Base):
    """``public.ai_conversations`` (LLD 2.3.10; AI-30). Private to its user (RLS)."""

    __tablename__ = "ai_conversations"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    title: Mapped[str] = mapped_column(Text)
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        tenant_fk("user_id", "users", "fk_ai_conversations__user_id"),
        # Target of the message foreign key that pins a message to its conversation's user.
        UniqueConstraint("organization_id", "id", "user_id", name=UQ_AI_CONVERSATIONS__ORG_ID_USER),
        CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="title_length"),
        Index(
            "ix_ai_conversations__org_user_last",
            "organization_id",
            "user_id",
            text("last_message_at DESC"),
        ),
    )


class AIMessage(TenantMixin, Base):
    """``public.ai_messages`` (LLD 2.3.10; AI-30, AI-31, AI-35, AI-38)."""

    __tablename__ = "ai_messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    record_links: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    feedback: Mapped[str | None] = mapped_column(Text)
    feedback_comment: Mapped[str | None] = mapped_column(Text)
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        tenant_fk(
            "conversation_id",
            "ai_conversations",
            "fk_ai_messages__conversation_id",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "conversation_id", "user_id"],
            [
                "ai_conversations.organization_id",
                "ai_conversations.id",
                "ai_conversations.user_id",
            ],
            name="fk_ai_messages__conversation_user",
            ondelete="CASCADE",
        ),
        CheckConstraint(value_set_check("role", MessageRole), name="role"),
        CheckConstraint(
            "(role = 'user' AND char_length(content) BETWEEN 1 AND 1000) "
            "OR (role = 'assistant' AND char_length(content) <= 20000)",
            name="content_length",
        ),
        CheckConstraint("jsonb_typeof(record_links) = 'array'", name="record_links"),
        CheckConstraint(value_set_check("feedback", MessageFeedback), name="feedback"),
        CheckConstraint("feedback IS NULL OR role = 'assistant'", name="feedback_assistant_only"),
        CheckConstraint("char_length(feedback_comment) <= 1000", name="feedback_comment_length"),
        Index(
            "ix_ai_messages__org_conversation_created",
            "organization_id",
            "conversation_id",
            "created_at",
        ),
    )


class AILog(TenantMixin, Base):
    """``public.ai_logs`` (LLD 2.3.10; AI-40 to AI-44). One row per AI request."""

    __tablename__ = "ai_logs"

    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    feature: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    model: Mapped[str] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(Text)
    rubric_version: Mapped[str | None] = mapped_column(Text)
    input_records: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    input_fields: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    input_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    cache_read_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    reserved_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    outcome: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(Text)
    error_detail: Mapped[str | None] = mapped_column(Text)
    score_record_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    message_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    draft_activity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    followup_decision: Mapped[str | None] = mapped_column(Text)
    followup_edit_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    approval_status: Mapped[str | None] = mapped_column(Text, server_default=not_sent_on_insert())
    request_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)

    __table_args__ = (
        tenant_fk("user_id", "users", "fk_ai_logs__user_id"),
        tenant_fk(
            "score_record_id",
            "ai_score_records",
            "fk_ai_logs__score_record_id",
            ondelete="SET NULL (score_record_id)",
        ),
        tenant_fk(
            "message_id", "ai_messages", "fk_ai_logs__message_id", ondelete="SET NULL (message_id)"
        ),
        tenant_fk("draft_activity_id", "activities", "fk_ai_logs__draft_activity_id"),
        CheckConstraint(value_set_check("feature", AILogFeature), name="feature"),
        CheckConstraint("jsonb_typeof(input_records) = 'array'", name="input_records"),
        CheckConstraint(
            "input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 "
            "AND reserved_tokens >= 0",
            name="tokens_non_negative",
        ),
        CheckConstraint(value_set_check("outcome", AILogOutcome), name="outcome"),
        CheckConstraint("char_length(error_detail) <= 1000", name="error_detail_length"),
        CheckConstraint(
            value_set_check("followup_decision", FollowupDecision), name="followup_decision"
        ),
        CheckConstraint(
            "followup_edit_percent BETWEEN 0 AND 100", name="followup_edit_percent_range"
        ),
        CheckConstraint("approval_status IS NULL", name="approval_unused"),
        Index("ix_ai_logs__org_started", "organization_id", text("started_at DESC")),
        Index(
            "ix_ai_logs__org_feature_started",
            "organization_id",
            "feature",
            text("started_at DESC"),
        ),
        Index(
            "ix_ai_logs__started_outcome",
            "started_at",
            postgresql_include=["outcome", "organization_id"],
        ),
        Index(
            "ix_ai_logs__org_open",
            "organization_id",
            "started_at",
            postgresql_where=text("outcome IS NULL"),
        ),
    )


class AILogToolCall(TenantMixin, Base):
    """``public.ai_log_tool_calls`` (LLD 2.3.10; AI-31 to AI-33, AI-40)."""

    __tablename__ = "ai_log_tool_calls"

    ai_log_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    seq: Mapped[int] = mapped_column(SmallInteger)
    tool_name: Mapped[str] = mapped_column(Text)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB)
    decision: Mapped[str] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    row_count: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        tenant_fk("ai_log_id", "ai_logs", "fk_ai_log_tool_calls__ai_log_id", ondelete="CASCADE"),
        UniqueConstraint(
            "organization_id", "ai_log_id", "seq", name=UQ_AI_LOG_TOOL_CALLS__ORG_LOG_SEQ
        ),
        CheckConstraint("seq BETWEEN 1 AND 10", name="seq_range"),
        CheckConstraint("char_length(tool_name) <= 100", name="tool_name_length"),
        CheckConstraint(value_set_check("decision", ToolDecision), name="decision"),
        CheckConstraint(
            value_set_check("rejection_reason", ToolRejectionReason), name="rejection_reason"
        ),
        CheckConstraint("row_count BETWEEN 0 AND 50", name="row_count_range"),
    )


class AIUsage(Base):
    """``public.ai_usage`` (LLD 2.3.10; AI-50 to AI-52). Primary key (organization, month)."""

    __tablename__ = "ai_usage"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    month: Mapped[date] = mapped_column(Date, primary_key=True)
    tokens_used: Mapped[int] = mapped_column(BigInteger, server_default="0")
    tokens_reserved: Mapped[int] = mapped_column(BigInteger, server_default="0")
    requests: Mapped[int] = mapped_column(Integer, server_default="0")
    errors: Mapped[int] = mapped_column(Integer, server_default="0")
    notified_80_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=not_sent_on_insert()
    )
    notified_100_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=not_sent_on_insert()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("extract(day FROM month) = 1", name="month_first_day"),
        CheckConstraint("tokens_used >= 0", name="tokens_used_non_negative"),
        CheckConstraint("tokens_reserved >= 0", name="tokens_reserved_non_negative"),
    )
