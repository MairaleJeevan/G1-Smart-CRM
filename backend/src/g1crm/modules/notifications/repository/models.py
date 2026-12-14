"""ORM model of the notifications module (LLD Section 2.3.8). Private to the module.

Table: ``notifications`` (schema ``public``), created by revision
``0008_dataio_notifications`` (LLD 2.8.2). No text column: the UI builds the message from
``type`` and the target, read with the recipient's current visibility (NOTIF-03).
Append-style table: ``created_at`` only, no ``updated_at``.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Final

from sqlalchemy import CheckConstraint, DateTime, Index, Text, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.shared.db.base import Base, TenantMixin, tenant_fk, value_set_check

TARGET_COLUMNS: Final = {
    "lead_id": "leads",
    "customer_id": "customers",
    "contact_id": "contacts",
    "opportunity_id": "opportunities",
    "task_id": "tasks",
    "import_id": "imports",
    "export_id": "exports",
}


class NotificationType(StrEnum):
    RECORD_ASSIGNED = "record_assigned"
    TASK_ASSIGNED = "task_assigned"
    TASK_OVERDUE = "task_overdue"
    IMPORT_FINISHED = "import_finished"
    LARGE_EXPORT = "large_export"
    AI_LIMIT_80 = "ai_limit_80"
    AI_LIMIT_100 = "ai_limit_100"


class Notification(TenantMixin, Base):
    """``public.notifications`` (LLD 2.3.8; NOTIF-01 to NOTIF-03)."""

    __tablename__ = "notifications"

    recipient_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    type: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    lead_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    task_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    import_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    export_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        tenant_fk("recipient_id", "users", "fk_notifications__recipient_id"),
        tenant_fk("actor_id", "users", "fk_notifications__actor_id"),
        *(
            tenant_fk(column, target, f"fk_notifications__{column}")
            for column, target in TARGET_COLUMNS.items()
        ),
        CheckConstraint(value_set_check("type", NotificationType), name="type"),
        CheckConstraint(f"num_nonnulls({', '.join(TARGET_COLUMNS)}) <= 1", name="one_target"),
        Index(
            "ix_notifications__org_recipient_created",
            "organization_id",
            "recipient_id",
            text("created_at DESC"),
        ),
        Index(
            "ix_notifications__org_recipient_unread",
            "organization_id",
            "recipient_id",
            postgresql_where=text("read_at IS NULL"),
        ),
        Index("ix_notifications__org_created", "organization_id", "created_at"),
    )
