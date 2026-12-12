"""Job types, job statuses and the payload base (LLD 1.10, 2.3.11; HLD 8.2; R-7).

Every type below is named in approved text:

- R-7 (LLD 2.15): ``leads.score``, ``maintenance.stuck_scoring``,
  ``maintenance.overdue_tasks``, ``maintenance.retention``, ``maintenance.expired_files``,
  ``maintenance.abandoned_ai_reservations``, ``dataio.import``, ``dataio.export``,
  ``email.send``;
- LLD 2.5.6: ``platform.closure_purge``, ``platform.health_rollup``.

Together they cover the HLD 8.2 list. Types starting ``maintenance.`` and ``platform.`` are
reserved for the scheduler's ``sec`` queue functions (LLD 2.3.11): tenant code may never
enqueue them (``JobType.tenant_may_enqueue``).
"""

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict

RESERVED_PREFIXES: Final = ("maintenance.", "platform.")


class JobType(StrEnum):
    LEADS_SCORE = "leads.score"
    DATAIO_IMPORT = "dataio.import"
    DATAIO_EXPORT = "dataio.export"
    EMAIL_SEND = "email.send"
    MAINTENANCE_STUCK_SCORING = "maintenance.stuck_scoring"
    MAINTENANCE_OVERDUE_TASKS = "maintenance.overdue_tasks"
    MAINTENANCE_RETENTION = "maintenance.retention"
    MAINTENANCE_EXPIRED_FILES = "maintenance.expired_files"
    MAINTENANCE_ABANDONED_AI_RESERVATIONS = "maintenance.abandoned_ai_reservations"
    PLATFORM_CLOSURE_PURGE = "platform.closure_purge"
    PLATFORM_HEALTH_ROLLUP = "platform.health_rollup"

    @property
    def tenant_may_enqueue(self) -> bool:
        """False for ``maintenance.*`` and ``platform.*`` (LLD 2.3.11, T-DB-26)."""
        return not self.value.startswith(RESERVED_PREFIXES)

    @property
    def is_ai(self) -> bool:
        """Counts towards the per-organization AI concurrency limit (HLD 8.1)."""
        return self is JobType.LEADS_SCORE


class JobStatus(StrEnum):
    """``jobs.status`` (LLD 2.3.11)."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    DEAD = "dead"
    CANCELLED = "cancelled"


class JobPayload(BaseModel):
    """Base of every job payload: IDs and options only.

    Never personal data, secrets or tokens (LLD 2.3.11). Email jobs carry no address and no
    token: the handler looks them up when it runs.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
