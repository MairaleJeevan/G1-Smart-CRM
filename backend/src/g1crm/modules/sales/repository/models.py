"""ORM model of the sales module (LLD Section 2.3.5). Private to the module.

Table: ``opportunities`` (schema ``public``), created by revision ``0006_leads_sales``
after ``leads`` (LLD 2.8.2). Indexes: LLD 2.6.2.

- ``fk_opportunities__stage`` references ``pipeline_stages (organization_id, id, type)``,
  so ``stage_type`` is always the stage's type and the checks below can use it without a
  trigger.
- ``fk_opportunities__contact_of_customer`` (``MATCH SIMPLE``, the PostgreSQL default):
  when both a customer and a primary contact are set, the contact belongs to the customer.
- Unnamed length and range checks are ``<column>_length`` or ``<column>_non_negative``
  (decision B6). ``created_by`` is NOT NULL: a user always creates an opportunity.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.modules.organization.service import PipelineStageType
from g1crm.shared.db.base import (
    ArchivableMixin,
    Base,
    TenantMixin,
    TimestampMixin,
    tenant_fk,
    value_set_check,
)

# Foreign keys: purpose names from LLD 2.3.5, the others by the 2.1.2 rule.
FK_OPPORTUNITIES__STAGE: Final = "fk_opportunities__stage"
FK_OPPORTUNITIES__CONTACT: Final = "fk_opportunities__contact"
FK_OPPORTUNITIES__CONTACT_OF_CUSTOMER: Final = "fk_opportunities__contact_of_customer"
FK_OPPORTUNITIES__CUSTOMER_ID: Final = "fk_opportunities__customer_id"
FK_OPPORTUNITIES__ASSOCIATED_LEAD_ID: Final = "fk_opportunities__associated_lead_id"
FK_OPPORTUNITIES__OWNER_ID: Final = "fk_opportunities__owner_id"
FK_OPPORTUNITIES__OWNER_AT_CLOSE_ID: Final = "fk_opportunities__owner_at_close_id"
FK_OPPORTUNITIES__CREATED_BY: Final = "fk_opportunities__created_by"

# Indexes (LLD 2.6.2).
IX_OPPORTUNITIES__ORG_STAGE_ACTIVE: Final = "ix_opportunities__org_stage_active"
IX_OPPORTUNITIES__ORG_OWNER_STAGE_ACTIVE: Final = "ix_opportunities__org_owner_stage_active"
IX_OPPORTUNITIES__ORG_CLOSE_DATE_OPEN: Final = "ix_opportunities__org_close_date_open"
IX_OPPORTUNITIES__ORG_CLOSED: Final = "ix_opportunities__org_closed"
IX_OPPORTUNITIES__ORG_CUSTOMER: Final = "ix_opportunities__org_customer"
IX_OPPORTUNITIES__ORG_CONTACT: Final = "ix_opportunities__org_contact"
IX_OPPORTUNITIES__ORG_LEAD: Final = "ix_opportunities__org_lead"
IX_OPPORTUNITIES__SEARCH_TRGM: Final = "ix_opportunities__search_trgm"

_ACTIVE = "archived_at IS NULL"


class Opportunity(TenantMixin, TimestampMixin, ArchivableMixin, Base):
    """``public.opportunities`` (LLD 2.3.5, FRD 3.8)."""

    __tablename__ = "opportunities"

    name: Mapped[str] = mapped_column(Text)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    primary_contact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    associated_lead_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    stage_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    stage_type: Mapped[str] = mapped_column(Text)
    expected_close_date: Mapped[date] = mapped_column(Date)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    lost_reason: Mapped[str | None] = mapped_column(Text)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    owner_at_close_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    search_text: Mapped[str] = mapped_column(Text, Computed("lower(name)", persisted=True))
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "stage_id", "stage_type"],
            [
                "pipeline_stages.organization_id",
                "pipeline_stages.id",
                "pipeline_stages.type",
            ],
            name=FK_OPPORTUNITIES__STAGE,
        ),
        tenant_fk("customer_id", "customers", FK_OPPORTUNITIES__CUSTOMER_ID),
        tenant_fk("primary_contact_id", "contacts", FK_OPPORTUNITIES__CONTACT),
        ForeignKeyConstraint(
            ["organization_id", "customer_id", "primary_contact_id"],
            ["contacts.organization_id", "contacts.customer_id", "contacts.id"],
            name=FK_OPPORTUNITIES__CONTACT_OF_CUSTOMER,
        ),
        tenant_fk("associated_lead_id", "leads", FK_OPPORTUNITIES__ASSOCIATED_LEAD_ID),
        tenant_fk("owner_id", "users", FK_OPPORTUNITIES__OWNER_ID),
        tenant_fk("owner_at_close_id", "users", FK_OPPORTUNITIES__OWNER_AT_CLOSE_ID),
        tenant_fk("created_by", "users", FK_OPPORTUNITIES__CREATED_BY),
        CheckConstraint("char_length(name) BETWEEN 1 AND 120", name="name_length"),
        CheckConstraint("value >= 0", name="value_non_negative"),
        CheckConstraint(value_set_check("stage_type", PipelineStageType), name="stage_type"),
        CheckConstraint("char_length(lost_reason) <= 500", name="lost_reason_length"),
        CheckConstraint("num_nonnulls(customer_id, primary_contact_id) >= 1", name="buyer"),
        CheckConstraint("stage_type <> 'lost' OR lost_reason IS NOT NULL", name="lost_reason"),
        CheckConstraint(
            "(stage_type = 'open') = (closed_at IS NULL AND owner_at_close_id IS NULL)",
            name="closed",
        ),
        CheckConstraint("stage_type <> 'open' OR lost_reason IS NULL", name="open_no_reason"),
        Index(
            IX_OPPORTUNITIES__ORG_STAGE_ACTIVE,
            "organization_id",
            "stage_id",
            postgresql_include=["value"],
            postgresql_where=text(f"{_ACTIVE} AND stage_type = 'open'"),
        ),
        Index(
            IX_OPPORTUNITIES__ORG_OWNER_STAGE_ACTIVE,
            "organization_id",
            "owner_id",
            "stage_id",
            postgresql_include=["value"],
            postgresql_where=text(_ACTIVE),
        ),
        Index(
            IX_OPPORTUNITIES__ORG_CLOSE_DATE_OPEN,
            "organization_id",
            "expected_close_date",
            postgresql_where=text(f"{_ACTIVE} AND stage_type = 'open'"),
        ),
        Index(
            IX_OPPORTUNITIES__ORG_CLOSED,
            "organization_id",
            "closed_at",
            "owner_at_close_id",
            postgresql_include=["value", "stage_type"],
            postgresql_where=text(f"stage_type IN ('won', 'lost') AND {_ACTIVE}"),
        ),
        Index(
            IX_OPPORTUNITIES__ORG_CUSTOMER,
            "organization_id",
            "customer_id",
            postgresql_where=text("customer_id IS NOT NULL"),
        ),
        Index(
            IX_OPPORTUNITIES__ORG_CONTACT,
            "organization_id",
            "primary_contact_id",
            postgresql_where=text("primary_contact_id IS NOT NULL"),
        ),
        Index(
            IX_OPPORTUNITIES__ORG_LEAD,
            "organization_id",
            "associated_lead_id",
            postgresql_where=text("associated_lead_id IS NOT NULL"),
        ),
        Index(
            IX_OPPORTUNITIES__SEARCH_TRGM,
            "organization_id",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
            postgresql_where=text(_ACTIVE),
        ),
    )
