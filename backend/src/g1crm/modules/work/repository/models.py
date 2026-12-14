"""ORM models of the work module (LLD Section 2.3.6). Private to the module.

Tables: ``tasks``, ``activities`` (schema ``public``), created by revision ``0007_work``
(LLD 2.8.2). Indexes: LLD 2.6.2.

Each row links to at most one (tasks) or exactly one (activities) record through four
nullable composite foreign keys (HLD 7.3). ``related_type`` is generated from them, so it
cannot drift. Unnamed checks are ``<column>_length``, ``<column>_range`` or ``<column>``
(decision B6).
"""

import uuid
from datetime import datetime
from typing import Final

from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Index,
    Integer,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.modules.work.domain.records import (
    ActivitySource,
    ActivityType,
    TaskPriority,
    TaskStatus,
)
from g1crm.shared.db.base import (
    ArchivableMixin,
    Base,
    TenantMixin,
    TimestampMixin,
    tenant_fk,
    value_set_check,
)

RELATED_COLUMNS: Final = ("lead_id", "contact_id", "customer_id", "opportunity_id")
_RELATED_TARGETS: Final = {
    "lead_id": "leads",
    "contact_id": "contacts",
    "customer_id": "customers",
    "opportunity_id": "opportunities",
}

# LLD 2.3.6: generated from the four foreign keys.
RELATED_TYPE_SQL: Final = (
    "CASE WHEN lead_id IS NOT NULL THEN 'lead' "
    "WHEN contact_id IS NOT NULL THEN 'contact' "
    "WHEN customer_id IS NOT NULL THEN 'customer' "
    "WHEN opportunity_id IS NOT NULL THEN 'opportunity' END"
)
_NUM_RELATED = f"num_nonnulls({', '.join(RELATED_COLUMNS)})"


def _related_fks(table: str) -> list[object]:
    return [
        tenant_fk(column, target, f"fk_{table}__{column}")
        for column, target in _RELATED_TARGETS.items()
    ]


def _short(column: str) -> str:
    return column.removesuffix("_id")


class Task(TenantMixin, TimestampMixin, ArchivableMixin, Base):
    """``public.tasks`` (LLD 2.3.6, FRD 3.10)."""

    __tablename__ = "tasks"

    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    priority: Mapped[str] = mapped_column(Text, server_default=TaskPriority.MEDIUM.value)
    status: Mapped[str] = mapped_column(Text, server_default=TaskStatus.PENDING.value)
    assignee_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    lead_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    related_type: Mapped[str | None] = mapped_column(
        Text, Computed(RELATED_TYPE_SQL, persisted=True)
    )
    related_owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    overdue_notified_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        tenant_fk("assignee_id", "users", "fk_tasks__assignee_id"),
        *_related_fks("tasks"),
        tenant_fk("related_owner_id", "users", "fk_tasks__related_owner_id"),
        tenant_fk("created_by", "users", "fk_tasks__created_by"),
        CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="title_length"),
        CheckConstraint("char_length(description) <= 2000", name="description_length"),
        CheckConstraint(value_set_check("priority", TaskPriority), name="priority"),
        CheckConstraint(value_set_check("status", TaskStatus), name="status"),
        CheckConstraint(f"{_NUM_RELATED} <= 1", name="one_related"),
        CheckConstraint(
            "related_type IS NOT NULL OR related_owner_id IS NULL", name="related_owner"
        ),
        CheckConstraint("(status = 'completed') = (completed_at IS NOT NULL)", name="completed_at"),
        Index("ix_tasks__org_assignee_due", "organization_id", "assignee_id", "due_at"),
        Index("ix_tasks__org_related_owner", "organization_id", "related_owner_id", "due_at"),
        Index(
            "ix_tasks__org_overdue_scan",
            "organization_id",
            "due_at",
            postgresql_where=text("status IN ('pending', 'in_progress') AND archived_at IS NULL"),
        ),
        *(
            Index(
                f"ix_tasks__org_{_short(column)}",
                "organization_id",
                column,
                "due_at",
                postgresql_where=text(f"{column} IS NOT NULL"),
            )
            for column in RELATED_COLUMNS
        ),
    )


class Activity(TenantMixin, TimestampMixin, ArchivableMixin, Base):
    """``public.activities`` (LLD 2.3.6, FRD 3.11)."""

    __tablename__ = "activities"

    type: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    lead_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    # Never empty: exactly one related record (ck_activities__one_related).
    related_type: Mapped[str] = mapped_column(Text, Computed(RELATED_TYPE_SQL, persisted=True))
    related_owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    source: Mapped[str] = mapped_column(Text, server_default=ActivitySource.MANUAL.value)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        *_related_fks("activities"),
        tenant_fk("related_owner_id", "users", "fk_activities__related_owner_id"),
        tenant_fk("created_by", "users", "fk_activities__created_by"),
        CheckConstraint(value_set_check("type", ActivityType), name="type"),
        CheckConstraint("char_length(subject) BETWEEN 1 AND 200", name="subject_length"),
        CheckConstraint("char_length(body) <= 10000", name="body_length"),
        CheckConstraint("duration_minutes BETWEEN 0 AND 1440", name="duration_minutes_range"),
        CheckConstraint(
            "duration_minutes IS NULL OR type IN ('call', 'meeting')", name="duration_type"
        ),
        CheckConstraint(value_set_check("source", ActivitySource), name="source"),
        CheckConstraint(f"{_NUM_RELATED} = 1", name="one_related"),
        CheckConstraint("source <> 'ai_followup_draft' OR type = 'note'", name="ai_draft_is_note"),
        *(
            Index(
                f"ix_activities__org_{_short(column)}_time",
                "organization_id",
                column,
                text("occurred_at DESC"),
                postgresql_where=text(f"{column} IS NOT NULL"),
            )
            for column in RELATED_COLUMNS
        ),
        Index(
            "ix_activities__org_related_owner_time",
            "organization_id",
            "related_owner_id",
            text("occurred_at DESC"),
        ),
    )
