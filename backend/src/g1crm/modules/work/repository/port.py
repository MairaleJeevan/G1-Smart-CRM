"""The task and activity repository interfaces (LLD 1.7). Async.

``TaskServiceImpl`` and ``ActivityServiceImpl`` depend on ``TaskStore`` and
``ActivityStore``. Two implementations of each:

- ``memory.py``: the in-memory demo repository (``g1crm.shared.inmemory``);
- ``sql.py``: PostgreSQL over the ``tasks`` and ``activities`` tables (LLD 2.3.6,
  revision 0007).

Visibility (R-3) is applied by the repository from the stored ``related_owner_id``, the
denormalized owner of the related record (L1-2): tasks through path 1 (related record) or
path 2 (assignee), activities through path 3 only. A scope of kind ``NONE`` meets the
RB-03 / PD-7 case: a task query raises ``UndecidedVisibilityRule`` (fail-closed); the work
service reads that as "no task visible" (RB-03 decided 2026-12-16: option (a), the
narrower reading of R-3 bullet 3).

Every write passes ``related_owner_id``: the work service resolves it through the owning
module's public service, and the ``…OwnerChanged`` handlers keep it current under the acting
user's own scope (Project Owner decision 2026-12-16, option A). A task saved by a caller
who cannot see its related record passes ``KEEP_RELATED_OWNER``: the stored value stays.
"""

from enum import Enum
from typing import Final, Protocol
from uuid import UUID

from g1crm.modules.work.domain.records import ActivityRecord, TaskRecord
from g1crm.shared.visibility import VisibilityScope


class KeepRelatedOwner(Enum):
    """Marks a save that leaves the stored ``related_owner_id`` as it is."""

    KEEP = "keep"


KEEP_RELATED_OWNER: Final = KeepRelatedOwner.KEEP

type RelatedOwnerWrite = UUID | KeepRelatedOwner | None


class TaskStore(Protocol):
    async def get(self, scope: VisibilityScope, task_id: UUID) -> TaskRecord | None:
        """The task if it exists and is visible (archived included); otherwise None."""
        ...

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[TaskRecord]: ...

    async def add(
        self, scope: VisibilityScope, record: TaskRecord, *, related_owner_id: UUID | None
    ) -> TaskRecord: ...

    async def save(
        self, scope: VisibilityScope, record: TaskRecord, *, related_owner_id: RelatedOwnerWrite
    ) -> TaskRecord:
        """Replace a task visible before the change. ``KEEP_RELATED_OWNER`` only when the
        related record does not change."""
        ...


class ActivityStore(Protocol):
    async def get(self, scope: VisibilityScope, activity_id: UUID) -> ActivityRecord | None:
        """The activity if it exists and is visible (archived included); otherwise None."""
        ...

    async def visible(
        self, scope: VisibilityScope, *, include_archived: bool = True
    ) -> list[ActivityRecord]: ...

    async def add(
        self, scope: VisibilityScope, record: ActivityRecord, *, related_owner_id: UUID | None
    ) -> ActivityRecord: ...

    async def save(
        self, scope: VisibilityScope, record: ActivityRecord, *, related_owner_id: UUID | None
    ) -> ActivityRecord:
        """Replace a visible activity. Its related record never changes."""
        ...


__all__ = [
    "KEEP_RELATED_OWNER",
    "ActivityStore",
    "KeepRelatedOwner",
    "RelatedOwnerWrite",
    "TaskStore",
]
