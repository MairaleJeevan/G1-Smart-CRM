"""ORM models of the platform module (LLD Section 2.3.3), schema ``platform``.

Tables: ``platform_users``, ``platform_audit``, ``platform_settings``, ``health_metrics``,
``organization_closures``. None is organization-owned, so no ``TenantMixin``.

- Value-set and length checks that Section 2.3.3 describes without a name are named
  ``<column>``, ``<column>_length`` or ``<column>_non_negative`` (decision B6).
- ``platform_settings`` has one row only: ``id boolean DEFAULT true`` with ``CHECK (id)``.

Not expressible here, created by the hand-written revision ``0003_platform``
(LLD Section 2.8.2): RLS, ``FORCE``, the ``USING (true)`` policies of Section 2.5.3, the
``crm_platform`` grants of Section 2.5.5 and the seed row of ``platform_settings``.
The function-owner policies and grants (``crm_fn_platform``, ``crm_fn_purge``,
``crm_fn_maint``, ``crm_fn_org``) belong to ``0012_security_functions`` (RB-05).
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any, Final

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    Uuid,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.shared.db.base import Base, TimestampMixin, uuid_v7_default, value_set_check

SCHEMA: Final = "platform"

# Index names written out in LLD 2.3.3.
IX_PLATFORM_AUDIT__OCCURRED: Final = "ix_platform_audit__occurred"
IX_PLATFORM_AUDIT__TARGET: Final = "ix_platform_audit__target"


class PlatformUserStatus(StrEnum):
    ACTIVE = "active"
    DEACTIVATED = "deactivated"


class PlatformActorKind(StrEnum):
    PLATFORM_USER = "platform_user"
    SYSTEM = "system"


class PlatformAuditAction(StrEnum):
    LOGIN = "login"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    ORGANIZATION_CREATED = "organization_created"
    ORGANIZATION_SUSPENDED = "organization_suspended"
    ORGANIZATION_REACTIVATED = "organization_reactivated"
    AI_LIMIT_CHANGED = "ai_limit_changed"
    SETTING_CHANGED = "setting_changed"
    ORGANIZATION_PURGED = "organization_purged"


class PlatformAuditTargetType(StrEnum):
    ORGANIZATION = "organization"
    PLATFORM_SETTING = "platform_setting"
    PLATFORM_USER = "platform_user"


class PlatformUser(TimestampMixin, Base):
    """``platform.platform_users``. Created only by the CLI (PLAT-01)."""

    __tablename__ = "platform_users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    full_name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text)  # uniqueness via auth.credentials (RB-04)
    status: Mapped[str] = mapped_column(Text, server_default=PlatformUserStatus.ACTIVE.value)

    __table_args__ = (
        CheckConstraint("char_length(full_name) BETWEEN 2 AND 100", name="full_name_length"),
        CheckConstraint(value_set_check("status", PlatformUserStatus), name="status"),
        {"schema": SCHEMA},
    )


class PlatformAudit(Base):
    """``platform.platform_audit``. Append-only for ``crm_platform``."""

    __tablename__ = "platform_audit"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actor_kind: Mapped[str] = mapped_column(Text)
    platform_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("platform.platform_users.id")
    )
    action: Mapped[str] = mapped_column(Text)
    target_type: Mapped[str | None] = mapped_column(Text)
    target_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # no FK: may be purged
    reason: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")

    __table_args__ = (
        CheckConstraint(value_set_check("actor_kind", PlatformActorKind), name="actor_kind"),
        CheckConstraint(
            "actor_kind <> 'platform_user' OR platform_user_id IS NOT NULL",
            name="platform_user_required",
        ),
        CheckConstraint(value_set_check("action", PlatformAuditAction), name="action"),
        CheckConstraint(
            value_set_check("target_type", PlatformAuditTargetType), name="target_type"
        ),
        CheckConstraint("char_length(reason) <= 500", name="reason_length"),
        Index(IX_PLATFORM_AUDIT__OCCURRED, text("occurred_at DESC")),
        Index(IX_PLATFORM_AUDIT__TARGET, "target_type", "target_id", text("occurred_at DESC")),
        {"schema": SCHEMA},
    )


class PlatformSettings(Base):
    """``platform.platform_settings``. One row; seeded by ``0003_platform``."""

    __tablename__ = "platform_settings"

    id: Mapped[bool] = mapped_column(Boolean, primary_key=True, server_default=true())
    trial_ai_monthly_token_limit: Mapped[int] = mapped_column(BigInteger)
    default_ai_monthly_token_limit: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("platform.platform_users.id")
    )

    __table_args__ = (
        CheckConstraint("id", name="single_row"),
        # Rule names shortened from ``<column>_non_negative``: the full default-limit name
        # would exceed PostgreSQL's 63-byte identifier limit.
        CheckConstraint("trial_ai_monthly_token_limit >= 0", name="trial_limit_non_negative"),
        CheckConstraint("default_ai_monthly_token_limit >= 0", name="default_limit_non_negative"),
        {"schema": SCHEMA},
    )


class HealthMetric(Base):
    """``platform.health_metrics``: 5-minute aggregates (PLAT-08)."""

    __tablename__ = "health_metrics"

    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    ai_requests: Mapped[int] = mapped_column(Integer, server_default="0")
    ai_errors: Mapped[int] = mapped_column(Integer, server_default="0")
    ai_timeouts: Mapped[int] = mapped_column(Integer, server_default="0")
    jobs_failed: Mapped[int] = mapped_column(Integer, server_default="0")
    jobs_dead: Mapped[int] = mapped_column(Integer, server_default="0")
    active_organizations: Mapped[int] = mapped_column(Integer, server_default="0")
    active_users: Mapped[int] = mapped_column(Integer, server_default="0")

    __table_args__ = ({"schema": SCHEMA},)


class OrganizationClosure(Base):
    """``platform.organization_closures``: what ORG-22 keeps after a purge."""

    __tablename__ = "organization_closures"

    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)  # no FK
    organization_name: Mapped[str] = mapped_column(Text)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = ({"schema": SCHEMA},)
