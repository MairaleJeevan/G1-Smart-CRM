"""ORM models of the dataio module (LLD Section 2.3.7). Private to the module.

Tables: ``imports``, ``exports`` (schema ``public``), created by revision
``0008_dataio_notifications`` (LLD 2.8.2). File contents are never stored here.
No index beyond the primary key: LLD 2.6.2 lists none for these tables.
Unnamed checks are ``<column>``, ``<column>_length`` or ``<column>_range`` (decision B6).
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any, Final

from sqlalchemy import CheckConstraint, DateTime, Integer, LargeBinary, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.shared.db.base import Base, TenantMixin, TimestampMixin, tenant_fk, value_set_check

MAX_IMPORT_ROWS: Final = 10_000
MAX_IMPORT_BYTES: Final = 10_485_760
MAX_EXPORT_ROWS: Final = 50_000

IMPORT_COUNT_COLUMNS: Final = (
    "total_rows",
    "valid_rows",
    "invalid_rows",
    "duplicate_rows",
    "imported_rows",
    "skipped_rows",
)


class ImportRecordType(StrEnum):
    LEAD = "lead"
    CUSTOMER = "customer"
    CONTACT = "contact"


class ImportStatus(StrEnum):
    UPLOADED = "uploaded"
    VALIDATING = "validating"
    VALIDATED = "validated"
    IMPORTING = "importing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DuplicatePolicy(StrEnum):
    SKIP = "skip"
    IMPORT = "import"


class ImportFailureCode(StrEnum):
    TOO_MANY_ROWS = "too_many_rows"
    NOT_UTF8 = "not_utf8"
    UNREADABLE_HEADER = "unreadable_header"
    NO_ROWS = "no_rows"
    INTERNAL_ERROR = "internal_error"


class ExportRecordType(StrEnum):
    LEAD = "lead"
    CUSTOMER = "customer"
    CONTACT = "contact"
    OPPORTUNITY = "opportunity"
    TASK = "task"  # only while the organization is closing (ORG-20; service rule)
    ACTIVITY = "activity"  # idem


class ExportStatus(StrEnum):
    QUEUED = "queued"
    BUILDING = "building"
    READY = "ready"
    FAILED = "failed"
    EXPIRED = "expired"


class Import(TenantMixin, TimestampMixin, Base):
    """``public.imports`` (LLD 2.3.7; IMP-01 to IMP-05)."""

    __tablename__ = "imports"

    record_type: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=ImportStatus.UPLOADED.value)
    file_name: Mapped[str] = mapped_column(Text)
    file_size_bytes: Mapped[int] = mapped_column(Integer)
    file_sha256: Mapped[bytes] = mapped_column(LargeBinary)
    storage_key: Mapped[str | None] = mapped_column(Text)
    skipped_report_key: Mapped[str | None] = mapped_column(Text)
    files_expire_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    column_mapping: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    duplicate_policy: Mapped[str | None] = mapped_column(Text)
    failure_code: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    total_rows: Mapped[int | None] = mapped_column(Integer)
    valid_rows: Mapped[int | None] = mapped_column(Integer)
    invalid_rows: Mapped[int | None] = mapped_column(Integer)
    duplicate_rows: Mapped[int | None] = mapped_column(Integer)
    imported_rows: Mapped[int | None] = mapped_column(Integer)
    skipped_rows: Mapped[int | None] = mapped_column(Integer)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        tenant_fk("owner_id", "users", "fk_imports__owner_id"),
        tenant_fk("created_by", "users", "fk_imports__created_by"),
        CheckConstraint(value_set_check("record_type", ImportRecordType), name="record_type"),
        CheckConstraint(value_set_check("status", ImportStatus), name="status"),
        CheckConstraint("char_length(file_name) <= 255", name="file_name_length"),
        CheckConstraint(
            f"file_size_bytes BETWEEN 1 AND {MAX_IMPORT_BYTES}", name="file_size_bytes_range"
        ),
        CheckConstraint(
            value_set_check("duplicate_policy", DuplicatePolicy), name="duplicate_policy"
        ),
        CheckConstraint(
            value_set_check("failure_code", ImportFailureCode), name="failure_code_value"
        ),
        CheckConstraint("(status = 'failed') = (failure_code IS NOT NULL)", name="failure_code"),
        *(
            CheckConstraint(f"{column} BETWEEN 0 AND {MAX_IMPORT_ROWS}", name=f"{column}_range")
            for column in IMPORT_COUNT_COLUMNS
        ),
    )


class Export(TenantMixin, TimestampMixin, Base):
    """``public.exports`` (LLD 2.3.7; IMP-06, IMP-07)."""

    __tablename__ = "exports"

    record_type: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=ExportStatus.QUEUED.value)
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    row_count: Mapped[int | None] = mapped_column(Integer)
    storage_key: Mapped[str | None] = mapped_column(Text)
    file_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, sort_order=101)

    __table_args__ = (
        tenant_fk("created_by", "users", "fk_exports__created_by"),
        CheckConstraint(value_set_check("record_type", ExportRecordType), name="record_type"),
        CheckConstraint(value_set_check("status", ExportStatus), name="status"),
        CheckConstraint(f"row_count BETWEEN 0 AND {MAX_EXPORT_ROWS}", name="row_count_range"),
    )
