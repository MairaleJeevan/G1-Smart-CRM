"""ORM models of the identity module (LLD Section 2.3.2), schema ``auth``.

Tables: ``credentials``, ``sessions``, ``refresh_tokens``, ``one_time_tokens``,
``mfa_secrets``, ``login_attempts``. None is organization-owned, so no ``TenantMixin``.

The models exist for metadata only (DDL, T-DB-11). No login role has a privilege on these
tables: the application reaches them only through the ``auth.*`` functions of
Section 2.5.4, owned by ``crm_fn_auth``. Not expressible here, created by the hand-written
revision ``0004_identity``: RLS, ``FORCE``, the ``crm_fn_auth`` and ``crm_owner`` policies,
the ``crm_fn_auth`` grants and the functions.

- Value-set checks that Section 2.3.2 describes without a name are named ``<column>``
  (decision B6).
- Email rule (2.1.7) on ``pending_email_normalized``, which 2.3.2 gives it: at most 254
  characters and the light format check, named ``<column>_length`` and ``<column>_format``.
- Only the indexes and checks that 2.3.2 names. The login attempt's ``ip_hash`` is always an
  HMAC-SHA-256 (32 bytes) by construction in the application.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Final

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.shared.db.base import Base, TimestampMixin, uuid_v7_default, value_set_check

SCHEMA: Final = "auth"

EMAIL_FORMAT: Final = r"^[^@\s]+@[^@\s]+$"


class PrincipalKind(StrEnum):
    USER = "user"
    PLATFORM_USER = "platform_user"


class RevokeReason(StrEnum):
    LOGOUT = "logout"
    PASSWORD_CHANGE = "password_change"  # noqa: S105 - a reason code, not a secret
    PASSWORD_RESET = "password_reset"  # noqa: S105 - a reason code, not a secret
    ADMIN_REVOKE = "admin_revoke"
    TOKEN_REUSE = "token_reuse"  # noqa: S105 - a reason code, not a secret
    USER_DEACTIVATED = "user_deactivated"
    ORG_CLOSED = "org_closed"


class OneTimeTokenPurpose(StrEnum):
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"  # noqa: S105 - a reason code, not a secret
    INVITATION = "invitation"
    EMAIL_CHANGE = "email_change"


class Credential(TimestampMixin, Base):
    """``auth.credentials``: one per user or platform user."""

    __tablename__ = "credentials"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    principal_kind: Mapped[str] = mapped_column(Text)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    platform_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("platform.platform_users.id", ondelete="CASCADE")
    )
    email_normalized: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pending_email_normalized: Mapped[str | None] = mapped_column(Text)
    pending_email_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["users.organization_id", "users.id"],
            name="fk_credentials__user_id",
            ondelete="CASCADE",
        ),
        UniqueConstraint("email_normalized", name="uq_credentials__email"),
        UniqueConstraint("organization_id", "user_id", name="uq_credentials__org_user"),
        UniqueConstraint("platform_user_id", name="uq_credentials__platform_user"),
        CheckConstraint(value_set_check("principal_kind", PrincipalKind), name="principal_kind"),
        CheckConstraint(
            "(principal_kind = 'user' AND user_id IS NOT NULL AND organization_id IS NOT NULL"
            " AND platform_user_id IS NULL) OR (principal_kind = 'platform_user'"
            " AND platform_user_id IS NOT NULL AND user_id IS NULL AND organization_id IS NULL)",
            name="principal",
        ),
        CheckConstraint(
            "password_hash IS NULL OR starts_with(password_hash, '$argon2id$')", name="argon2id"
        ),
        CheckConstraint(
            "char_length(pending_email_normalized) <= 254", name="pending_email_normalized_length"
        ),
        CheckConstraint(
            f"pending_email_normalized ~ '{EMAIL_FORMAT}'", name="pending_email_normalized_format"
        ),
        CheckConstraint(
            "(pending_email_normalized IS NULL) = (pending_email_requested_at IS NULL)",
            name="pending_email",
        ),
        {"schema": SCHEMA},
    )


class Session(Base):
    """``auth.sessions``: one login on one device (the token family of HLD 10.1)."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    credential_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("auth.credentials.id", ondelete="CASCADE")
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    principal_kind: Mapped[str] = mapped_column(Text)
    mfa_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoke_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        # principal_kind is copied from the credential, which checks it (2.3.2).
        CheckConstraint(value_set_check("revoke_reason", RevokeReason), name="revoke_reason"),
        CheckConstraint(
            "principal_kind <> 'platform_user' OR mfa_verified_at IS NOT NULL",
            name="platform_mfa",
        ),
        Index(
            "ix_sessions__credential_active",
            "credential_id",
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_sessions__expires", "expires_at"),
        {"schema": SCHEMA},
    )


class RefreshToken(Base):
    """``auth.refresh_tokens``: the hashes of a session's refresh tokens (AUTH-06)."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("auth.sessions.id", ondelete="CASCADE")
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_tokens__hash"),
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash_length"),
        {"schema": SCHEMA},
    )


class OneTimeToken(Base):
    """``auth.one_time_tokens``: verification, reset, invitation and email-change tokens."""

    __tablename__ = "one_time_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    purpose: Mapped[str] = mapped_column(Text)
    credential_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("auth.credentials.id", ondelete="CASCADE")
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary)
    new_email_normalized: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_one_time_tokens__hash"),
        CheckConstraint(value_set_check("purpose", OneTimeTokenPurpose), name="purpose"),
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash_length"),
        CheckConstraint(
            "(purpose = 'email_change') = (new_email_normalized IS NOT NULL)", name="new_email"
        ),
        {"schema": SCHEMA},
    )


class MfaSecret(TimestampMixin, Base):
    """``auth.mfa_secrets``: encrypted TOTP secrets of Super Admins (AUTH-12)."""

    __tablename__ = "mfa_secrets"

    platform_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("platform.platform_users.id", ondelete="CASCADE"), primary_key=True
    )
    secret_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(SmallInteger)
    last_used_step: Mapped[int | None] = mapped_column(BigInteger)

    __table_args__ = ({"schema": SCHEMA},)


class LoginAttempt(Base):
    """``auth.login_attempts``: retention 24 hours; the last 15 minutes count (AUTH-05)."""

    __tablename__ = "login_attempts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    credential_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("auth.credentials.id", ondelete="CASCADE")
    )
    ip_hash: Mapped[bytes] = mapped_column(LargeBinary)
    succeeded: Mapped[bool] = mapped_column(Boolean)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        Index(
            "ix_login_attempts__credential_time",
            "credential_id",
            "attempted_at",
            postgresql_where=text("NOT succeeded"),
        ),
        Index("ix_login_attempts__ip_time", "ip_hash", "attempted_at"),
        {"schema": SCHEMA},
    )
