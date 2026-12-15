"""ORM models of the organization module (LLD v0.9, Section 2.3.1). Private to the module.

Tables: ``organizations``, ``users``, ``teams``, ``pipeline_stages`` (schema ``public``).

- Columns, types, nullability, defaults, generated columns, keys, checks and indexes follow
  LLD Section 2.3.1, with the conventions of Sections 2.1.4 to 2.1.7 and the index
  catalogue of Section 2.6.2.
- Value-set and length checks that Section 2.3.1 describes without a name are named
  ``<column>``, ``<column>_length``, ``<column>_format`` or ``<column>_non_negative``
  (decision B6).
- No ``relationship()`` is declared. ``sql.py`` reads these models.

Not expressible here, created by the hand-written revision ``0002_organization``
(LLD Section 2.8.2): RLS, ``FORCE``, the policies of Section 2.5.3 and the column grants of
Section 2.5.5. The ``users``/``teams`` foreign keys form a cycle and use ``use_alter``;
LLD 2.8.2 adds them after both tables exist.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, synonym

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.repository import names
from g1crm.shared.context import OrganizationStatus, Role, UserStatus, ViewerScope
from g1crm.shared.db.base import (
    Base,
    TenantMixin,
    TimestampMixin,
    uuid_v7_default,
    value_set_check,
)

# LLD Section 2.1.6: email is text, at most 254 characters, light format check.
_EMAIL_PATTERN = r"'^[^@\s]+@[^@\s]+$'"


class Organization(TimestampMixin, Base):
    """``public.organizations`` (LLD 2.3.1). The row *is* the organization: no
    ``organization_id``; primary key ``id`` (exception in LLD 2.6.1)."""

    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    # Not a column: lets ``OrgRepository._select`` scope this table like every other one.
    organization_id: Mapped[uuid.UUID] = synonym("id")
    name: Mapped[str] = mapped_column(Text)
    business_email: Mapped[str] = mapped_column(Text)
    contact_number: Mapped[str] = mapped_column(Text)
    default_country: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(Text)
    default_timezone: Mapped[str] = mapped_column(Text)  # IANA; validated by the application
    viewer_scope: Mapped[str] = mapped_column(Text, server_default=ViewerScope.ORGANIZATION.value)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, server_default=true())
    ideal_customer_profile: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=OrganizationStatus.ACTIVE.value)
    status_reason: Mapped[str | None] = mapped_column(Text)
    # No foreign key: stored only for display (LLD 2.3.1).
    closure_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closure_requested_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    closure_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_monthly_token_limit: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 2 AND 100", name="name_length"),
        CheckConstraint("char_length(business_email) <= 254", name="business_email_length"),
        CheckConstraint(f"business_email ~ {_EMAIL_PATTERN}", name="business_email_format"),
        CheckConstraint(
            "char_length(contact_number) BETWEEN 7 AND 20", name="contact_number_length"
        ),
        CheckConstraint("default_country ~ '^[A-Z]{2}$'", name="default_country_format"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
        CheckConstraint(value_set_check("viewer_scope", ViewerScope), name="viewer_scope"),
        CheckConstraint(
            "char_length(ideal_customer_profile) <= 2000", name="ideal_customer_profile_length"
        ),
        CheckConstraint(value_set_check("status", OrganizationStatus), name="status"),
        CheckConstraint("char_length(status_reason) <= 500", name="status_reason_length"),
        CheckConstraint(
            "status <> 'suspended' OR status_reason IS NOT NULL", name="suspended_reason"
        ),
        CheckConstraint("(status = 'closing') = (closure_due_at IS NOT NULL)", name="closing_due"),
        CheckConstraint("ai_monthly_token_limit >= 0", name="ai_monthly_token_limit_non_negative"),
        Index(
            names.IX_ORGANIZATIONS__STATUS_DUE,
            "closure_due_at",
            postgresql_where=text("status = 'closing'"),
        ),
    )


class User(TenantMixin, TimestampMixin, Base):
    """``public.users`` (LLD 2.3.1)."""

    __tablename__ = "users"

    full_name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text)  # as entered
    email_normalized: Mapped[str] = mapped_column(
        Text, Computed("lower(btrim(email))", persisted=True)
    )
    role: Mapped[str] = mapped_column(Text)
    team_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    timezone: Mapped[str] = mapped_column(Text)  # IANA; validated by the application
    status: Mapped[str] = mapped_column(Text, server_default=UserStatus.INVITED.value)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "team_id"],
            ["teams.organization_id", "teams.id"],
            name=names.FK_USERS__TEAM_ID,
            deferrable=True,
            initially="DEFERRED",
            use_alter=True,
        ),
        ForeignKeyConstraint(
            ["organization_id", "invited_by"],
            ["users.organization_id", "users.id"],
            name=names.FK_USERS__INVITED_BY,
        ),
        UniqueConstraint("organization_id", "id", "team_id", name=names.UQ_USERS__ORG_ID_TEAM),
        CheckConstraint("char_length(full_name) BETWEEN 2 AND 100", name="full_name_length"),
        CheckConstraint("char_length(email) <= 254", name="email_length"),
        CheckConstraint(f"email ~ {_EMAIL_PATTERN}", name="email_format"),
        CheckConstraint(value_set_check("role", Role), name="role"),
        CheckConstraint(value_set_check("status", UserStatus), name="status"),
        CheckConstraint("role <> 'org_admin' OR team_id IS NULL", name="org_admin_no_team"),
        CheckConstraint(
            "(status = 'deactivated') = (deactivated_at IS NOT NULL)", name="deactivated_at"
        ),
        Index(names.IX_USERS__ORG_EMAIL, "organization_id", "email_normalized"),
        Index(
            names.IX_USERS__ORG_TEAM,
            "organization_id",
            "team_id",
            postgresql_where=text("team_id IS NOT NULL"),
        ),
        Index(names.IX_USERS__ORG_ROLE_STATUS, "organization_id", "role", "status"),
    )


class Team(TenantMixin, TimestampMixin, Base):
    """``public.teams`` (LLD 2.3.1). Deleted, not archived (ORG-05)."""

    __tablename__ = "teams"

    name: Mapped[str] = mapped_column(Text)
    name_normalized: Mapped[str] = mapped_column(
        Text, Computed("lower(btrim(name))", persisted=True)
    )
    manager_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    # NOT NULL: teams are always created by an Org Admin (LLD 2.1.5; Step 3C decision).
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        UniqueConstraint("organization_id", "name_normalized", name=names.UQ_TEAMS__ORG_NAME),
        UniqueConstraint("organization_id", "manager_id", name=names.UQ_TEAMS__ORG_MANAGER),
        # Manager is a member: the manager's users.team_id must equal this team at commit.
        ForeignKeyConstraint(
            ["organization_id", "manager_id", "id"],
            ["users.organization_id", "users.id", "users.team_id"],
            name=names.FK_TEAMS__MANAGER_MEMBERSHIP,
            deferrable=True,
            initially="DEFERRED",
            use_alter=True,
        ),
        ForeignKeyConstraint(
            ["organization_id", "created_by"],
            ["users.organization_id", "users.id"],
            name=names.FK_TEAMS__CREATED_BY,
        ),
        CheckConstraint("char_length(name) BETWEEN 2 AND 60", name="name_length"),
    )


class PipelineStage(TenantMixin, TimestampMixin, Base):
    """``public.pipeline_stages`` (LLD 2.3.1). Deleted when removed (ORG-06)."""

    __tablename__ = "pipeline_stages"

    name: Mapped[str] = mapped_column(Text)
    # Same expression as teams.name_normalized (Step 3C decision; LLD says "generated").
    name_normalized: Mapped[str] = mapped_column(
        Text, Computed("lower(btrim(name))", persisted=True)
    )
    position: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint(
            "organization_id", "name_normalized", name=names.UQ_PIPELINE_STAGES__ORG_NAME
        ),
        # Deferred, so a reorder can swap positions in one transaction.
        UniqueConstraint(
            "organization_id",
            "position",
            name=names.UQ_PIPELINE_STAGES__ORG_POSITION,
            deferrable=True,
            initially="DEFERRED",
        ),
        # Target of the opportunity stage foreign key (LLD 2.3.5).
        UniqueConstraint(
            "organization_id", "id", "type", name=names.UQ_PIPELINE_STAGES__ORG_ID_TYPE
        ),
        CheckConstraint("char_length(name) BETWEEN 1 AND 40", name="name_length"),
        CheckConstraint("position >= 0", name="position_non_negative"),
        CheckConstraint(value_set_check("type", PipelineStageType), name="type"),
        # At most one Won and one Lost stage per organization.
        Index(
            names.UQ_PIPELINE_STAGES__ORG_WON,
            "organization_id",
            unique=True,
            postgresql_where=text("type = 'won'"),
        ),
        Index(
            names.UQ_PIPELINE_STAGES__ORG_LOST,
            "organization_id",
            unique=True,
            postgresql_where=text("type = 'lost'"),
        ),
    )
