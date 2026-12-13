"""In-memory lead repository: the LLD 1.6 visibility rules, applied like the SQL one will."""

import dataclasses
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from g1crm.modules.leads.domain.status import LeadSource, LeadStatus
from g1crm.modules.leads.repository.memory import InMemoryLeadRepository
from g1crm.modules.leads.repository.port import LeadRecord
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.pagination import PageRequest
from g1crm.shared.visibility import ScopeKind, VisibilityScope

ORG, OTHER_ORG = uuid4(), uuid4()
ME, TEAMMATE, STRANGER = uuid4(), uuid4(), uuid4()


def lead(
    owner: UUID | None, *, org: UUID = ORG, status: LeadStatus = LeadStatus.NEW, n: int = 0
) -> LeadRecord:
    when = datetime(2026, 12, 1, n, tzinfo=UTC)
    return LeadRecord(
        organization_id=org,
        id=uuid4(),
        first_name="A",
        last_name="B",
        email="a@example.com",
        phone=None,
        company_name=None,
        source=LeadSource.OTHER,
        status=status,
        lost_reason=None,
        owner_id=owner,
        created_by=ME,
        created_at=when,
        updated_at=when,
    )


def scope(
    kind: ScopeKind,
    owners: frozenset[UUID] = frozenset(),
    *,
    unassigned: bool = False,
    read_only: bool = False,
    org: UUID = ORG,
) -> VisibilityScope:
    return VisibilityScope(
        organization_id=org,
        kind=kind,
        owner_ids=owners,
        include_unassigned_leads=unassigned,
        assignee_id=ME,
        read_only=read_only,
    )


MINE, TEAMS, UNASSIGNED, STRANGERS = (
    lead(ME, n=1),
    lead(TEAMMATE, n=2),
    lead(None, n=3),
    lead(STRANGER, n=4),
)
FOREIGN = lead(None, org=OTHER_ORG, n=5)


def repo() -> InMemoryLeadRepository:
    return InMemoryLeadRepository([MINE, TEAMS, UNASSIGNED, STRANGERS, FOREIGN])


async def visible(s: VisibilityScope) -> set[UUID]:
    records, total = await repo().find_page(s, frozenset(), PageRequest(page_size=100))
    assert total == len(records)
    return {r.id for r in records}


@pytest.mark.asyncio
async def test_visibility_per_scope_kind() -> None:
    assert await visible(scope(ScopeKind.ORGANIZATION)) == {
        MINE.id,
        TEAMS.id,
        UNASSIGNED.id,
        STRANGERS.id,
    }
    executive = scope(ScopeKind.OWNERS, frozenset({ME}), unassigned=True)
    assert await visible(executive) == {MINE.id, UNASSIGNED.id}
    manager = scope(ScopeKind.OWNERS, frozenset({ME, TEAMMATE}), unassigned=True)
    assert await visible(manager) == {MINE.id, TEAMS.id, UNASSIGNED.id}
    team_viewer = scope(ScopeKind.OWNERS, frozenset({ME, TEAMMATE}), read_only=True)
    assert await visible(team_viewer) == {MINE.id, TEAMS.id}
    assert await visible(scope(ScopeKind.NONE, read_only=True)) == set()


@pytest.mark.asyncio
async def test_another_organization_is_never_visible() -> None:
    r = repo()
    assert await r.get(scope(ScopeKind.ORGANIZATION), FOREIGN.id) is None
    assert FOREIGN.id not in await visible(scope(ScopeKind.ORGANIZATION))
    other = scope(ScopeKind.ORGANIZATION, org=OTHER_ORG)
    assert await visible(other) == {FOREIGN.id}


@pytest.mark.asyncio
async def test_status_filter_paging_and_newest_first() -> None:
    r = InMemoryLeadRepository(
        [lead(None, n=i, status=LeadStatus.NEW) for i in range(5)]
        + [lead(None, n=9, status=LeadStatus.LOST)]
    )
    org = scope(ScopeKind.ORGANIZATION)
    page, total = await r.find_page(
        org, frozenset({LeadStatus.NEW}), PageRequest(page=1, page_size=2)
    )
    assert total == 5 and len(page) == 2
    assert page[0].created_at > page[1].created_at
    counts = await r.count_by_status(org)
    assert (
        counts[LeadStatus.NEW] == 5
        and counts[LeadStatus.LOST] == 1
        and counts[LeadStatus.CONVERTED] == 0
    )


@pytest.mark.asyncio
async def test_writes_refuse_read_only_scopes_other_orgs_and_invisible_leads() -> None:
    r = repo()
    with pytest.raises(PermissionDenied):
        await r.add(scope(ScopeKind.ORGANIZATION, read_only=True), lead(None))
    with pytest.raises(ScopeViolation):
        await r.add(scope(ScopeKind.ORGANIZATION), lead(None, org=OTHER_ORG))
    executive = scope(ScopeKind.OWNERS, frozenset({ME}), unassigned=True)
    with pytest.raises(ScopeViolation):
        await r.save(executive, dataclasses.replace(STRANGERS, first_name="X"))
    with pytest.raises(ScopeViolation):
        await r.add(scope(ScopeKind.ORGANIZATION), MINE)  # duplicate ID
