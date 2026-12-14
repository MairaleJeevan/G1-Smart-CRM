"""ORM models of the audit module (LLD Section 2.3.9). Private to the module.

Tables: ``audit_entries``, ``security_events`` (schema ``public``), created by revision
``0009_audit`` (LLD 2.8.2). Append-only for every login role (AUD-02): the revision grants
``SELECT, INSERT`` only, with ``FOR SELECT`` and ``FOR INSERT`` policies.

``audit_entries.record_id`` has no foreign key by design (LLD 2.3.9): the log must keep
describing rows that are later deleted.

The value sets below are the database's (LLD 2.3.9). The in-memory demo's
``audit.domain.entries.AuditAction`` uses other spellings (``created`` for ``create``); the
persistent repository maps one to the other.
"""

import ipaddress
import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Index, Text, Uuid, func, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.shared.context import ActorKind
from g1crm.shared.db.base import Base, TenantMixin, tenant_fk, value_set_check


class AuditActionCode(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    STATUS_CHANGE = "status_change"
    STAGE_CHANGE = "stage_change"
    ASSIGN = "assign"
    ARCHIVE = "archive"
    RESTORE = "restore"
    CONVERT = "convert"
    ERASE = "erase"
    IMPORT = "import"
    EXPORT = "export"
    DELETE = "delete"
    SETTINGS_CHANGE = "settings_change"


class AuditRecordType(StrEnum):
    LEAD = "lead"
    CUSTOMER = "customer"
    CONTACT = "contact"
    OPPORTUNITY = "opportunity"
    TASK = "task"
    ACTIVITY = "activity"
    USER = "user"
    TEAM = "team"
    PIPELINE_STAGE = "pipeline_stage"
    ORGANIZATION = "organization"
    IMPORT = "import"
    EXPORT = "export"


class SecurityEventType(StrEnum):
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    LOCKOUT = "lockout"
    PASSWORD_RESET = "password_reset"  # noqa: S105 - an event name, not a secret
    PASSWORD_CHANGED = "password_changed"  # noqa: S105 - an event name
    ROLE_CHANGED = "role_changed"
    SESSION_REVOKED = "session_revoked"
    USER_DEACTIVATED = "user_deactivated"
    USER_REACTIVATED = "user_reactivated"
    EMAIL_CHANGED = "email_changed"


class AuditEntry(TenantMixin, Base):
    """``public.audit_entries`` (LLD 2.3.9; AUD-01 to AUD-03)."""

    __tablename__ = "audit_entries"

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actor_kind: Mapped[str] = mapped_column(Text)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(Text)
    record_type: Mapped[str] = mapped_column(Text)
    record_id: Mapped[uuid.UUID] = mapped_column(Uuid)  # no FK, by design
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, server_default="{}")
    request_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)

    __table_args__ = (
        tenant_fk("actor_user_id", "users", "fk_audit_entries__actor_user_id"),
        CheckConstraint(value_set_check("actor_kind", ActorKind), name="actor_kind"),
        CheckConstraint(
            "actor_kind <> 'user' OR actor_user_id IS NOT NULL", name="actor_user_required"
        ),
        CheckConstraint(value_set_check("action", AuditActionCode), name="action"),
        CheckConstraint(value_set_check("record_type", AuditRecordType), name="record_type"),
        CheckConstraint("jsonb_typeof(changes) = 'array'", name="changes_array"),
        Index(
            "ix_audit_entries__org_record_time",
            "organization_id",
            "record_type",
            "record_id",
            text("occurred_at DESC"),
        ),
        Index("ix_audit_entries__org_time", "organization_id", text("occurred_at DESC")),
        Index(
            "ix_audit_entries__org_actor_time",
            "organization_id",
            "actor_user_id",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_audit_entries__org_action_time",
            "organization_id",
            "action",
            text("occurred_at DESC"),
        ),
    )


class SecurityEvent(TenantMixin, Base):
    """``public.security_events`` (LLD 2.3.9; AUD-04)."""

    __tablename__ = "security_events"

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    event_type: Mapped[str] = mapped_column(Text)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    # Stored only if OQ-5 is approved; until then always empty (service rule).
    ip_address: Mapped[ipaddress.IPv4Address | ipaddress.IPv6Address | None] = mapped_column(INET)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")

    __table_args__ = (
        tenant_fk("user_id", "users", "fk_security_events__user_id"),
        tenant_fk("actor_user_id", "users", "fk_security_events__actor_user_id"),
        CheckConstraint(value_set_check("event_type", SecurityEventType), name="event_type"),
        Index("ix_security_events__org_time", "organization_id", "occurred_at"),
        Index(
            "ix_security_events__org_user_time",
            "organization_id",
            "user_id",
            text("occurred_at DESC"),
        ),
    )
