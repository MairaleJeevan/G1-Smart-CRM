"""The lead repository interface and the stored lead record.

``LeadRepository`` is what the lead service depends on. Today it is implemented only by the
in-memory demo repository (``memory.py``). The PostgreSQL implementation (a
``ScopedRepository`` over the ``leads`` table of LLD 2.3.4, F3/F6) will implement the same
methods. Every method takes the caller's ``VisibilityScope`` first, as LLD 1.7 requires.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from g1crm.modules.leads.domain.status import LeadSource, LeadStatus
from g1crm.shared.pagination import PageRequest
from g1crm.shared.visibility import VisibilityScope


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadRecord:
    """The stored fields this demo uses (a subset of LLD 2.3.4)."""

    organization_id: UUID
    id: UUID
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    source: LeadSource
    status: LeadStatus
    lost_reason: str | None
    owner_id: UUID | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class LeadRepository(Protocol):
    async def get(self, scope: VisibilityScope, lead_id: UUID) -> LeadRecord | None:
        """The lead if it exists and is visible in ``scope``; otherwise ``None``."""
        ...

    async def find_page(
        self, scope: VisibilityScope, statuses: frozenset[LeadStatus], page: PageRequest
    ) -> tuple[Sequence[LeadRecord], int]:
        """Visible leads, newest first, filtered by status (empty set: all). With the total."""
        ...

    async def add(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord: ...

    async def save(self, scope: VisibilityScope, record: LeadRecord) -> LeadRecord:
        """Replace a visible lead with a changed copy."""
        ...

    async def count_by_status(self, scope: VisibilityScope) -> Mapping[LeadStatus, int]: ...
