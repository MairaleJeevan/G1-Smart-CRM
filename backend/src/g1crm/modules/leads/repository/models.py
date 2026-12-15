"""ORM model of the leads module (LLD Section 2.3.4). Private to the module.

Table: ``leads`` (schema ``public``), created by revision ``0006_leads_sales`` together with
``opportunities`` (LLD 2.8.2). ``converted_opportunity_id`` references ``opportunities``,
which references ``leads``: that foreign key uses ``use_alter`` and is added after both
tables exist. Indexes: LLD 2.6.2.

- Checks the LLD names keep its name; unnamed ones are ``<column>_length``,
  ``<column>_format``, ``<column>_non_negative``, ``<column>_range`` or ``<column>``
  (decision B6).
- Erasure (AUD-20): an erased lead holds the literal ``Erased``, so the email and phone
  checks start with ``erased_at IS NOT NULL OR``.
- ``ai_score`` and ``ai_scored_at`` are set only by ``sec.apply_ai_score``; ``erased_at`` and
  ``erased_by`` only by ``sec.erase_personal_data``. The column grants of the revision
  leave them out (LLD 2.5.5).
- ``converted_by``, ``archived_by``, ``erased_by``: no foreign key (LLD 2.3.4 states none;
  open point B4).
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Index,
    Numeric,
    SmallInteger,
    Text,
    Uuid,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.modules.customers.service import CompanySize
from g1crm.modules.leads.domain.status import (
    AIScoreStatus,
    DecisionMaker,
    LeadSource,
    LeadStatus,
    LeadTimeline,
)
from g1crm.shared.db.base import (
    E164_FORMAT_SQL,
    EMAIL_FORMAT_SQL,
    ArchivableMixin,
    Base,
    TenantMixin,
    TimestampMixin,
    not_sent_on_insert,
    tenant_fk,
    value_set_check,
)

# Composite foreign keys (2.1.2 rule).
FK_LEADS__CUSTOMER_ID: Final = "fk_leads__customer_id"
FK_LEADS__OWNER_ID: Final = "fk_leads__owner_id"
FK_LEADS__CONVERTED_CUSTOMER_ID: Final = "fk_leads__converted_customer_id"
FK_LEADS__CONVERTED_CONTACT_ID: Final = "fk_leads__converted_contact_id"
FK_LEADS__CONVERTED_OPPORTUNITY_ID: Final = "fk_leads__converted_opportunity_id"
FK_LEADS__CREATED_BY: Final = "fk_leads__created_by"

# Indexes (LLD 2.6.2).
IX_LEADS__ORG_CREATED_ACTIVE: Final = "ix_leads__org_created_active"
IX_LEADS__ORG_OWNER_CREATED_ACTIVE: Final = "ix_leads__org_owner_created_active"
IX_LEADS__ORG_UNASSIGNED_ACTIVE: Final = "ix_leads__org_unassigned_active"
IX_LEADS__ORG_STATUS_ACTIVE: Final = "ix_leads__org_status_active"
IX_LEADS__ORG_SCORE_ACTIVE: Final = "ix_leads__org_score_active"
IX_LEADS__ORG_SCORE_STATUS: Final = "ix_leads__org_score_status"
IX_LEADS__ORG_CUSTOMER: Final = "ix_leads__org_customer"
IX_LEADS__ORG_EMAIL_DUP: Final = "ix_leads__org_email_dup"
IX_LEADS__ORG_PHONE_DUP: Final = "ix_leads__org_phone_dup"
IX_LEADS__SEARCH_TRGM: Final = "ix_leads__search_trgm"

# LLD 2.3.4 (FRD AI-05); also used by ai_score_records.category (2.3.10).
AI_CATEGORY_SQL: Final = (
    "CASE WHEN ai_score >= 70 THEN 'high' "
    "WHEN ai_score >= 40 THEN 'medium' "
    "WHEN ai_score IS NOT NULL THEN 'low' END"
)

_ACTIVE = "archived_at IS NULL"


class Lead(TenantMixin, TimestampMixin, ArchivableMixin, Base):
    """``public.leads`` (LLD 2.3.4, FRD 3.5)."""

    __tablename__ = "leads"

    first_name: Mapped[str] = mapped_column(Text)
    last_name: Mapped[str] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    email_normalized: Mapped[str | None] = mapped_column(
        Text, Computed("lower(btrim(email))", persisted=True)
    )
    phone_raw: Mapped[str | None] = mapped_column(Text)
    phone_e164: Mapped[str | None] = mapped_column(Text)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    company_name: Mapped[str | None] = mapped_column(Text)
    job_title: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(Text)
    company_size: Mapped[str | None] = mapped_column(Text)
    estimated_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    requirements: Mapped[str | None] = mapped_column(Text)
    timeline: Mapped[str] = mapped_column(Text, server_default=LeadTimeline.UNKNOWN.value)
    decision_maker: Mapped[str] = mapped_column(Text, server_default=DecisionMaker.UNKNOWN.value)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=LeadStatus.NEW.value)
    lost_reason: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # empty: unassigned (VIS-07)
    ai_score: Mapped[int | None] = mapped_column(SmallInteger, server_default=not_sent_on_insert())
    ai_category: Mapped[str | None] = mapped_column(Text, Computed(AI_CATEGORY_SQL, persisted=True))
    ai_score_status: Mapped[str] = mapped_column(
        Text, server_default=AIScoreStatus.NOT_SCORED.value
    )
    ai_scoring_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_scored_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=not_sent_on_insert()
    )
    ai_score_stale: Mapped[bool] = mapped_column(Boolean, server_default=false())
    converted_customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    converted_contact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    converted_opportunity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    converted_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    erased_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=not_sent_on_insert()
    )
    erased_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, server_default=not_sent_on_insert())
    search_text: Mapped[str] = mapped_column(
        Text,
        Computed(
            "lower(first_name || ' ' || last_name || ' ' || coalesce(email, '') || ' ' "
            "|| coalesce(company_name, '') || ' ' || coalesce(phone_e164, ''))",
            persisted=True,
        ),
    )
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        tenant_fk("customer_id", "customers", FK_LEADS__CUSTOMER_ID),
        tenant_fk("owner_id", "users", FK_LEADS__OWNER_ID),
        tenant_fk("converted_customer_id", "customers", FK_LEADS__CONVERTED_CUSTOMER_ID),
        tenant_fk("converted_contact_id", "contacts", FK_LEADS__CONVERTED_CONTACT_ID),
        # Added after opportunities exists (LLD 2.8.2, revision 0006).
        tenant_fk(
            "converted_opportunity_id",
            "opportunities",
            FK_LEADS__CONVERTED_OPPORTUNITY_ID,
            use_alter=True,
        ),
        tenant_fk("created_by", "users", FK_LEADS__CREATED_BY),
        CheckConstraint("char_length(first_name) BETWEEN 1 AND 60", name="first_name_length"),
        CheckConstraint("char_length(last_name) BETWEEN 1 AND 60", name="last_name_length"),
        CheckConstraint(
            "erased_at IS NOT NULL OR email IS NOT NULL OR phone_raw IS NOT NULL",
            name="email_or_phone",
        ),
        CheckConstraint("char_length(email) <= 254", name="email_length"),
        CheckConstraint(
            f"erased_at IS NOT NULL OR email ~ {EMAIL_FORMAT_SQL}", name="email_format"
        ),
        CheckConstraint(
            "erased_at IS NOT NULL OR char_length(phone_raw) BETWEEN 7 AND 20",
            name="phone_raw_length",
        ),
        CheckConstraint(f"phone_e164 ~ {E164_FORMAT_SQL}", name="phone_e164_format"),
        CheckConstraint(
            "erased_at IS NOT NULL OR (phone_raw IS NULL) = (phone_e164 IS NULL)",
            name="phone_pair",
        ),
        CheckConstraint("char_length(company_name) <= 120", name="company_name_length"),
        CheckConstraint("char_length(job_title) <= 100", name="job_title_length"),
        CheckConstraint(value_set_check("source", LeadSource), name="source"),
        CheckConstraint("char_length(industry) <= 60", name="industry_length"),
        CheckConstraint(value_set_check("company_size", CompanySize), name="company_size"),
        CheckConstraint("estimated_budget >= 0", name="estimated_budget_non_negative"),
        CheckConstraint("char_length(requirements) <= 5000", name="requirements_length"),
        CheckConstraint(value_set_check("timeline", LeadTimeline), name="timeline"),
        CheckConstraint(value_set_check("decision_maker", DecisionMaker), name="decision_maker"),
        CheckConstraint("char_length(notes) <= 5000", name="notes_length"),
        CheckConstraint(value_set_check("status", LeadStatus), name="status"),
        CheckConstraint("char_length(lost_reason) <= 500", name="lost_reason_length"),
        CheckConstraint("status <> 'lost' OR lost_reason IS NOT NULL", name="lost_reason"),
        CheckConstraint("ai_score BETWEEN 0 AND 100", name="ai_score_range"),
        CheckConstraint(value_set_check("ai_score_status", AIScoreStatus), name="ai_score_status"),
        CheckConstraint(
            "ai_score_status <> 'scoring' OR ai_scoring_started_at IS NOT NULL",
            name="scoring_started",
        ),
        CheckConstraint(
            "(status = 'converted') = "
            "(converted_contact_id IS NOT NULL AND converted_at IS NOT NULL)",
            name="converted",
        ),
        CheckConstraint("ai_score_status <> 'scored' OR ai_score IS NOT NULL", name="scored"),
        CheckConstraint("(erased_at IS NULL) = (erased_by IS NULL)", name="erased_pair"),
        Index(
            IX_LEADS__ORG_CREATED_ACTIVE,
            "organization_id",
            text("created_at DESC"),
            postgresql_where=text(_ACTIVE),
        ),
        Index(
            IX_LEADS__ORG_OWNER_CREATED_ACTIVE,
            "organization_id",
            "owner_id",
            text("created_at DESC"),
            postgresql_where=text(_ACTIVE),
        ),
        Index(
            IX_LEADS__ORG_UNASSIGNED_ACTIVE,
            "organization_id",
            text("created_at DESC"),
            postgresql_where=text(f"owner_id IS NULL AND {_ACTIVE}"),
        ),
        Index(
            IX_LEADS__ORG_STATUS_ACTIVE,
            "organization_id",
            "status",
            text("created_at DESC"),
            postgresql_where=text(_ACTIVE),
        ),
        Index(
            IX_LEADS__ORG_SCORE_ACTIVE,
            "organization_id",
            text("ai_score DESC NULLS LAST"),
            postgresql_where=text(_ACTIVE),
        ),
        Index(
            IX_LEADS__ORG_SCORE_STATUS,
            "organization_id",
            "ai_score_status",
            postgresql_where=text("ai_score_status IN ('scoring', 'failed', 'limit_reached')"),
        ),
        Index(
            IX_LEADS__ORG_CUSTOMER,
            "organization_id",
            "customer_id",
            postgresql_where=text("customer_id IS NOT NULL"),
        ),
        Index(
            IX_LEADS__ORG_EMAIL_DUP,
            "organization_id",
            "email_normalized",
            postgresql_where=text(
                f"{_ACTIVE} AND erased_at IS NULL AND email_normalized IS NOT NULL"
            ),
        ),
        Index(
            IX_LEADS__ORG_PHONE_DUP,
            "organization_id",
            "phone_e164",
            postgresql_where=text(f"{_ACTIVE} AND erased_at IS NULL AND phone_e164 IS NOT NULL"),
        ),
        Index(
            IX_LEADS__SEARCH_TRGM,
            "organization_id",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
            postgresql_where=text(_ACTIVE),
        ),
    )
