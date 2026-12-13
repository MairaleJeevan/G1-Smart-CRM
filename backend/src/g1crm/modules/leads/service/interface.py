"""Public lead service interfaces (LLD 1.8.3). The first parameter is always ``ctx``.

``LeadService`` is the subset of the LLD 1.8.3 Protocol that the demo needs, with the same
names and signatures, plus ``status_counts`` for the dashboard counts (the LLD dashboard is
``ReportingService.dashboard``, which does not exist yet).

``OwnerDirectory`` is what the lead service needs to know about possible owners. In the
full design it is the organization module's ``UserDirectory``; the demo provides a fixed
in-memory directory from the composition root.
"""

from collections.abc import Mapping
from typing import Protocol
from uuid import UUID

from g1crm.modules.leads.domain.status import LeadStatus
from g1crm.modules.leads.service.dtos import (
    LeadCreate,
    LeadFilter,
    LeadStatusCounts,
    LeadSummary,
    LeadView,
    UserRef,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.pagination import Page, PageRequest
from g1crm.shared.readonly import read_only


class OwnerDirectory(Protocol):
    @read_only
    async def assignable(self, ctx: RequestContext) -> tuple[UserRef, ...]:
        """Active users of the caller's organization who may own records."""
        ...

    @read_only
    async def names(self, ctx: RequestContext, user_ids: frozenset[UUID]) -> Mapping[UUID, str]:
        """Display names of users of the caller's organization."""
        ...


class LeadService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, lead_id: UUID) -> LeadView:
        """``NotFound`` if the lead does not exist or is not visible."""
        ...

    @read_only
    async def list(
        self, ctx: RequestContext, filters: LeadFilter, page: PageRequest
    ) -> Page[LeadSummary]: ...

    @read_only
    async def status_counts(self, ctx: RequestContext) -> LeadStatusCounts: ...

    async def create(self, ctx: RequestContext, data: LeadCreate) -> LeadView: ...

    async def assign(
        self, ctx: RequestContext, lead_id: UUID, owner_id: UUID | None
    ) -> LeadView: ...

    async def change_status(
        self,
        ctx: RequestContext,
        lead_id: UUID,
        status: LeadStatus,
        lost_reason: str | None = None,
    ) -> LeadView: ...
