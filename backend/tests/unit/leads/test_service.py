"""LeadServiceImpl rules per role (FRD 4.1, LEAD-01/04/06/14, VIS-08, VIS-10). No database."""

from collections.abc import Mapping
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from g1crm.modules.leads.domain.status import LeadSource, LeadStatus
from g1crm.modules.leads.repository.memory import InMemoryLeadRepository
from g1crm.modules.leads.repository.port import LeadRecord
from g1crm.modules.leads.service.dtos import LeadCreate, LeadFilter, UserRef
from g1crm.modules.leads.service.impl import LeadServiceImpl
from g1crm.shared.context import RequestContext, Role, ViewerScope
from g1crm.shared.errors import (
    InvalidTransition,
    NotFound,
    PermissionDenied,
    RecordReadOnly,
    ValidationFailed,
)
from g1crm.shared.pagination import PageRequest
from tests.factories import user_context

ORG = uuid4()
ADMIN, MANAGER, EXEC_A, EXEC_B, OUTSIDER = (uuid4() for _ in range(5))
NAMES = {ADMIN: "Admin", MANAGER: "Manager", EXEC_A: "Exec A", EXEC_B: "Exec B", OUTSIDER: "Out"}
NOW = datetime(2026, 12, 12, 10, tzinfo=UTC)


class FixedClock:
    def now(self) -> datetime:
        return NOW


class Directory:
    def __init__(self, assignable: set[UUID]) -> None:
        self._assignable = assignable

    async def assignable(self, ctx: RequestContext) -> tuple[UserRef, ...]:
        return tuple(UserRef(id=u, full_name=NAMES[u]) for u in self._assignable)

    async def names(self, ctx: RequestContext, user_ids: frozenset[UUID]) -> Mapping[UUID, str]:
        return {u: NAMES[u] for u in user_ids if u in NAMES}


def record(owner: UUID | None, status: LeadStatus = LeadStatus.NEW) -> LeadRecord:
    return LeadRecord(
        organization_id=ORG,
        id=uuid4(),
        first_name="Jane",
        last_name="Doe",
        email="jane@example.com",
        phone=None,
        company_name="Acme",
        source=LeadSource.WEBSITE,
        status=status,
        lost_reason=None,
        owner_id=owner,
        created_by=ADMIN,
        created_at=NOW,
        updated_at=NOW,
    )


def service(*records: LeadRecord) -> LeadServiceImpl:
    return LeadServiceImpl(
        InMemoryLeadRepository(records), Directory({ADMIN, MANAGER, EXEC_A, EXEC_B}), FixedClock()
    )


def ctx(role: Role, user: UUID, **kwargs: object) -> RequestContext:
    return user_context(role, user_id=user, organization_id=ORG, **kwargs)  # type: ignore[arg-type]


ADMIN_CTX = ctx(Role.ORG_ADMIN, ADMIN)
MANAGER_CTX = ctx(Role.SALES_MANAGER, MANAGER, team_id=uuid4(), team_member_ids=frozenset({EXEC_A}))
EXEC_A_CTX = ctx(Role.SALES_EXECUTIVE, EXEC_A)
VIEWER_CTX = ctx(Role.VIEWER, uuid4(), viewer_scope=ViewerScope.ORGANIZATION)

CREATE = LeadCreate(
    first_name="Asha", last_name="Rao", email="asha@example.com", source=LeadSource.EVENT
)


@pytest.mark.asyncio
async def test_create_sets_new_creator_and_timestamps() -> None:
    view = await service().create(ADMIN_CTX, CREATE)
    assert view.status is LeadStatus.NEW and view.owner is None
    assert view.created_at == NOW == view.updated_at


@pytest.mark.asyncio
async def test_create_needs_email_or_phone_and_permission() -> None:
    no_contact = LeadCreate(first_name="A", last_name="B", source=LeadSource.OTHER)
    with pytest.raises(ValidationFailed) as raised:
        await service().create(ADMIN_CTX, no_contact)
    assert raised.value.details[0].code == "email_or_phone_required"
    with pytest.raises(PermissionDenied):
        await service().create(VIEWER_CTX, CREATE)


@pytest.mark.asyncio
async def test_create_with_owner_checks_the_owner() -> None:
    view = await service().create(ADMIN_CTX, CREATE.model_copy(update={"owner_id": EXEC_B}))
    assert view.owner == UserRef(id=EXEC_B, full_name="Exec B")
    with pytest.raises(NotFound) as raised:
        await service().create(ADMIN_CTX, CREATE.model_copy(update={"owner_id": OUTSIDER}))
    assert raised.value.details[0].field == "body.owner_id"


@pytest.mark.asyncio
async def test_invisible_is_not_found_before_any_permission_check() -> None:
    others = record(EXEC_B)
    svc = service(others)
    for call in (
        svc.get(EXEC_A_CTX, others.id),
        svc.change_status(EXEC_A_CTX, others.id, LeadStatus.CONTACTED),
        svc.assign(EXEC_A_CTX, others.id, EXEC_A),
    ):
        with pytest.raises(NotFound):
            await call


@pytest.mark.asyncio
async def test_list_filters_by_status_within_visibility() -> None:
    mine_new, mine_lost = record(EXEC_A), record(EXEC_A, LeadStatus.LOST)
    others = record(EXEC_B)
    svc = service(mine_new, mine_lost, others, record(None))
    page = await svc.list(
        EXEC_A_CTX, LeadFilter(statuses=frozenset({LeadStatus.NEW})), PageRequest()
    )
    assert {s.id for s in page.items} >= {mine_new.id}
    assert others.id not in {s.id for s in page.items}
    assert all(s.status is LeadStatus.NEW for s in page.items)
    assert page.total_items == 2  # own new lead + the unassigned one


@pytest.mark.asyncio
async def test_status_change_rules() -> None:
    lead = record(EXEC_A)
    svc = service(lead)
    view = await svc.change_status(EXEC_A_CTX, lead.id, LeadStatus.CONTACTED)
    assert view.status is LeadStatus.CONTACTED and view.updated_at == NOW
    with pytest.raises(InvalidTransition):
        await svc.change_status(EXEC_A_CTX, lead.id, LeadStatus.CONVERTED)
    lost = await svc.change_status(ADMIN_CTX, lead.id, LeadStatus.LOST, "Budget cut")
    assert lost.lost_reason == "Budget cut"
    reopened = await svc.change_status(ADMIN_CTX, lead.id, LeadStatus.CONTACTED, "ignored")
    assert reopened.lost_reason is None


@pytest.mark.asyncio
async def test_executives_edit_only_their_own_leads_and_viewers_never() -> None:
    unassigned = record(None)
    svc = service(unassigned)
    with pytest.raises(PermissionDenied):
        await svc.change_status(EXEC_A_CTX, unassigned.id, LeadStatus.CONTACTED)
    with pytest.raises(PermissionDenied):
        await svc.change_status(VIEWER_CTX, unassigned.id, LeadStatus.CONTACTED)


@pytest.mark.asyncio
async def test_assignment_scopes_lead_04() -> None:
    unassigned, teams = record(None), record(EXEC_A)
    svc = service(unassigned, teams)
    # Executive: claim an unassigned lead only.
    with pytest.raises(PermissionDenied):
        await svc.assign(EXEC_A_CTX, unassigned.id, EXEC_B)
    claimed = await svc.assign(EXEC_A_CTX, unassigned.id, EXEC_A)
    assert claimed.owner is not None and claimed.owner.id == EXEC_A
    # Manager: within the team only; outside the team is not found on body.owner_id.
    with pytest.raises(NotFound):
        await svc.assign(MANAGER_CTX, teams.id, EXEC_B)
    moved = await svc.assign(MANAGER_CTX, teams.id, MANAGER)
    assert moved.owner is not None and moved.owner.id == MANAGER
    # Org Admin: anyone assignable; unassign with null.
    assert (await svc.assign(ADMIN_CTX, teams.id, None)).owner is None


@pytest.mark.asyncio
async def test_a_converted_lead_is_read_only() -> None:
    converted = record(EXEC_A, LeadStatus.CONVERTED)
    svc = service(converted)
    with pytest.raises(RecordReadOnly):
        await svc.assign(ADMIN_CTX, converted.id, EXEC_B)
    with pytest.raises(RecordReadOnly):
        await svc.change_status(ADMIN_CTX, converted.id, LeadStatus.CONTACTED)


@pytest.mark.asyncio
async def test_status_counts_follow_visibility() -> None:
    svc = service(
        record(EXEC_A), record(EXEC_A, LeadStatus.QUALIFIED), record(EXEC_B, LeadStatus.CONVERTED)
    )
    admin = await svc.status_counts(ADMIN_CTX)
    assert (admin.total, admin.new, admin.qualified, admin.converted) == (3, 1, 1, 1)
    executive = await svc.status_counts(EXEC_A_CTX)
    assert (executive.total, executive.converted) == (2, 0)
