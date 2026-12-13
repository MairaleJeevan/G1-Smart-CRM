"""In-memory task and activity tables. **Demo only** (``g1crm.shared.inmemory``).

Visibility (R-3) needs the current owner of each related record, which belongs to other
modules; the work service resolves it and applies ``task_visible`` / ``activity_visible``.
"""

from collections.abc import Iterable

from g1crm.modules.work.domain.records import ActivityRecord, TaskRecord
from g1crm.shared.inmemory import InMemoryTable


class WorkTables:
    def __init__(
        self, tasks: Iterable[TaskRecord] = (), activities: Iterable[ActivityRecord] = ()
    ) -> None:
        self.tasks: InMemoryTable[TaskRecord] = InMemoryTable(tasks)
        self.activities: InMemoryTable[ActivityRecord] = InMemoryTable(activities)
