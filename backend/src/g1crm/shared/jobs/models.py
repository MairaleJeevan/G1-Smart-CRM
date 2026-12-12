"""The ``public.jobs`` table (LLD 2.3.11; indexes 2.6.2; exceptions 2.6.1).

ORM metadata only: the table is created by an F3 migration. The module is listed in
``migrations/env.py`` ``MODEL_MODULES`` (LLD 1.2: env.py imports every models module).
``jobs`` is not a tenant table in the ``TenantMixin`` sense: its key is ``id`` alone and
``organization_id`` is empty for platform-wide jobs (2.6.1 exception).

``created_at`` follows LLD 2.1.5 (``NOT NULL DEFAULT now()``).

OPEN PROJECT OWNER DECISION — ``finished_at``. The 2.3.11 table lists it NOT NULL with no
default, and this model follows the table exactly. The rest of the LLD treats it as empty
until a job finishes: ``ix_jobs__finished`` (2.6.2) filters on finished statuses, the 5.6.2
transitions set it only on ``succeeded``/``dead``/``cancelled`` and set it back to NULL on
requeue, and the RLS insert (5.6.2 row 1) supplies no value. As written, an enqueue cannot
satisfy the table. No rule is invented here; the column changes only on a PO decision.

No ``text(``: this package is outside the places T-ARCH-13 allows it. Defaults are plain
values, and the partial-index conditions are column expressions rendered as literals.
"""

import uuid
from datetime import datetime
from typing import Any, Final

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    SmallInteger,
    Text,
    Uuid,
    and_,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from g1crm.shared.db.base import Base, uuid_v7_default, value_set_check
from g1crm.shared.jobs.types import JobStatus

# Names written out in LLD 2.3.11 / 2.6.2, or derived by the 2.1.2 rule.
FK_JOBS__ACTING_USER_ID: Final = "fk_jobs__acting_user_id"  # rule-derived (2.1.2)
UQ_JOBS__TYPE_DEDUPE: Final = "uq_jobs__type_dedupe"
IX_JOBS__CLAIMABLE: Final = "ix_jobs__claimable"
IX_JOBS__LEASE: Final = "ix_jobs__lease"
IX_JOBS__ORG_RUNNING_AI: Final = "ix_jobs__org_running_ai"
IX_JOBS__FINISHED: Final = "ix_jobs__finished"

MAX_PAYLOAD_BYTES: Final = 8192
MAX_LAST_ERROR_CHARS: Final = 2000
TYPE_PATTERN: Final = r"^[a-z_]+\.[a-z_]+$"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=uuid_v7_default())
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE")
    )
    acting_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    type: Mapped[str] = mapped_column(Text)
    is_ai: Mapped[bool] = mapped_column(Boolean, server_default=false())
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    status: Mapped[str] = mapped_column(Text, server_default=JobStatus.QUEUED.value)
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    max_attempts: Mapped[int] = mapped_column(SmallInteger, server_default="5")
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_by: Mapped[str | None] = mapped_column(Text)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    dedupe_key: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # NOT NULL per the 2.3.11 table; see the open decision in the module docstring.
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "acting_user_id"],
            ["users.organization_id", "users.id"],
            name=FK_JOBS__ACTING_USER_ID,
        ),
        CheckConstraint(f"type ~ '{TYPE_PATTERN}'", name="type_format"),
        CheckConstraint(value_set_check("status", JobStatus), name="status"),
        CheckConstraint(f"pg_column_size(payload) <= {MAX_PAYLOAD_BYTES}", name="payload_size"),
        CheckConstraint(
            f"char_length(last_error) <= {MAX_LAST_ERROR_CHARS}", name="last_error_length"
        ),
        CheckConstraint(
            "dedupe_key IS NULL OR organization_id IS NULL"
            " OR starts_with(dedupe_key, organization_id::text || ':')",
            name="dedupe_scoped",
        ),
        CheckConstraint(
            "(organization_id IS NULL) = starts_with(type, 'platform.')", name="platform_type"
        ),
    )


# Partial indexes (LLD 2.6.2).
Index(
    UQ_JOBS__TYPE_DEDUPE,
    Job.type,
    Job.dedupe_key,
    unique=True,
    postgresql_where=Job.dedupe_key.is_not(None),
)
Index(IX_JOBS__CLAIMABLE, Job.run_after, postgresql_where=Job.status == JobStatus.QUEUED.value)
Index(IX_JOBS__LEASE, Job.lease_expires_at, postgresql_where=Job.status == JobStatus.RUNNING.value)
Index(
    IX_JOBS__ORG_RUNNING_AI,
    Job.organization_id,
    postgresql_where=and_(Job.status == JobStatus.RUNNING.value, Job.is_ai),
)
Index(
    IX_JOBS__FINISHED,
    Job.finished_at,
    postgresql_where=Job.status.in_(
        [JobStatus.SUCCEEDED.value, JobStatus.DEAD.value, JobStatus.CANCELLED.value]
    ),
)
