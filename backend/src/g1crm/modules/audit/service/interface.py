"""Public audit service (LLD 1.8.3). The first parameter is always ``ctx``.

The audit module cannot check the visibility of the records it describes (it sits below
every CRM module, LLD 1.13). Each record module checks visibility first and then reads the
history (LLD 3.8.7 LEAD-API-13, K4, K6).
"""

from typing import Protocol

from g1crm.modules.audit.service.dtos import AuditEntryCreate, AuditEntryView
from g1crm.shared.context import RequestContext
from g1crm.shared.readonly import read_only
from g1crm.shared.records import RecordKey


class AuditService(Protocol):
    async def record(self, ctx: RequestContext, entry: AuditEntryCreate) -> None:
        """Same transaction as the change it describes."""
        ...

    @read_only
    async def history(self, ctx: RequestContext, record: RecordKey) -> list[AuditEntryView]:
        """Newest first. The caller has already checked that the record is visible."""
        ...
