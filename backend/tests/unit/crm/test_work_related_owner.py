"""The work module over its async repositories (L1-2, R-3; RB-03 option (a) and the
``related_owner_id`` synchronization, option A, Project Owner decisions 2026-12-16).

The real demo wiring with a fixed clock: tasks and activities store the owner of their
related record, visibility follows that stored value, and the ``…OwnerChanged`` handlers
move it under the acting user's own scope. Behaviour against PostgreSQL is covered by
``tests/integration/shared/db/test_work_services_postgres.py``.
"""

import dataclasses
from datetime import timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import KARAN, ORG, PRIYA, RAHUL, TEAM_WEST, demo_id
from g1crm.modules.customers.service import CustomerAssign
from g1crm.modules.reporting.service import RangeName
from g1crm.modules.sales.service import OpportunityAssign
from g1crm.modules.work.domain.records import TaskPriority, TaskRecord
from g1crm.modules.work.service import (
    ActivityCreate,
    MyTaskGroup,
    TaskCreate,
    TaskFilter,
    TaskStatus,
    TaskUpdate,
)
from g1crm.modules.work.service.impl import RelatedOwnerOutOfSync
from g1crm.shared.context import RequestContext, Role, ViewerScope
from g1crm.shared.errors import NotFound
from g1crm.shared.ids import new_id
from g1crm.shared.pagination import PageRequest, SortSpec
from g1crm.shared.records import RecordKey, RecordType
from tests.api.support import client_for, make_app
from tests.factories import user_context
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    NOW,
    PRIYA_CTX,
    RAHUL_CTX,
    ctx,
    services,
)

ALL = PageRequest(page=1, page_size=100)
PRIYA_LEAD = demo_id("lead", 2)
SUNRISE = demo_id("customer", "sunrise")
UNIFORMS = demo_id("deal", "sunrise-uniforms")
KARAN_CTX = ctx(Role.SALES_EXECUTIVE, KARAN, TEAM_WEST)
# VIS-05: a Viewer with team scope and no team has scope NONE (the RB-03 case).
NONE_VIEWER = user_context(
    Role.VIEWER,
    user_id=UUID("00000000-0000-4000-8000-0000000000bb"),
    organization_id=ORG,
    viewer_scope=ViewerScope.TEAM,
)


@pytest.fixture
def s() -> DemoServices:
    return services()


def task(**extra: object) -> TaskCreate:
    data: dict[str, object] = {"title": "Call back", "due_at": NOW + timedelta(days=2)}
    data.update(extra)
    return TaskCreate.model_validate(data)


def related(kind: str, record_id: UUID) -> dict[str, str]:
    return {"type": kind, "id": str(record_id)}


def call(kind: str, record_id: UUID) -> ActivityCreate:
    return ActivityCreate.model_validate(
        {"type": "note", "subject": "Spoke to them", "related": related(kind, record_id)}
    )


def task_owner(s: DemoServices, task_id: UUID) -> UUID | None:
    return s.tables.work.tasks.related_owner(ORG, task_id)


def activity_owner(s: DemoServices, activity_id: UUID) -> UUID | None:
    return s.tables.work.activities.related_owner(ORG, activity_id)


async def task_ids(s: DemoServices, who: RequestContext) -> set[UUID]:
    page = await s.tasks.list(who, TaskFilter(), ALL, SortSpec("due_at"))
    return {t.id for t in page.items}


async def assign_lead(s: DemoServices, who: RequestContext, owner: UUID | None) -> None:
    lead = await s.leads.get(who, PRIYA_LEAD)
    await s.leads.assign(who, PRIYA_LEAD, owner, lead.updated_at)


def live_owner(s: DemoServices, key: RecordKey) -> UUID | None:
    tables: Any = {
        RecordType.LEAD: s.tables.leads.table,
        RecordType.CUSTOMER: s.tables.customers.table,
        RecordType.CONTACT: s.tables.contacts.table,
        RecordType.OPPORTUNITY: s.tables.opportunities.table,
    }[key.type]
    owner: UUID | None = tables.get(ORG, key.id).owner_id
    return owner


# ---------------------------------------------------------------- demo seeding


def test_the_demo_seed_stores_the_owner_of_every_related_record(s: DemoServices) -> None:
    tasks = list(s.tables.work.tasks.rows(ORG))
    activities = list(s.tables.work.activities.rows(ORG))
    assert tasks and activities
    for t in tasks:
        expected = live_owner(s, t.related) if t.related else None
        assert task_owner(s, t.id) == expected
    for a in activities:
        assert activity_owner(s, a.id) == live_owner(s, a.related)


# ---------------------------------------------------------------- tasks


@pytest.mark.asyncio
async def test_task_create_list_complete_and_reassign(s: DemoServices) -> None:
    created = await s.tasks.create(
        MANAGER_CTX, task(assignee_id=RAHUL, related=related("lead", PRIYA_LEAD))
    )
    assert task_owner(s, created.id) == PRIYA  # the lead's owner, not the assignee
    assert created.id in await task_ids(s, RAHUL_CTX)  # path 2: assigned to Rahul
    assert created.id in await task_ids(s, PRIYA_CTX)  # path 1: Priya owns the lead

    # Rahul cannot see Priya's lead: completing keeps the stored owner.
    done = await s.tasks.update(
        RAHUL_CTX,
        created.id,
        TaskUpdate(status=TaskStatus.COMPLETED, expected_updated_at=created.updated_at),
        created.updated_at,
    )
    assert done.status is TaskStatus.COMPLETED and done.completed_at == NOW
    assert task_owner(s, created.id) == PRIYA

    moved = await s.tasks.update(
        MANAGER_CTX,
        created.id,
        TaskUpdate(assignee_id=PRIYA, expected_updated_at=done.updated_at),
        done.updated_at,
    )
    assert moved.assignee.id == PRIYA
    assert created.id not in await task_ids(s, RAHUL_CTX)
    with pytest.raises(NotFound):
        await s.tasks.get(RAHUL_CTX, created.id)


@pytest.mark.asyncio
async def test_changing_the_related_record_stores_its_owner(s: DemoServices) -> None:
    created = await s.tasks.create(PRIYA_CTX, task(related=related("lead", PRIYA_LEAD)))
    changed = await s.tasks.update(
        ADMIN_CTX,
        created.id,
        TaskUpdate.model_validate(
            {
                "related": related("customer", demo_id("customer", "pinnacle")),
                "expected_updated_at": created.updated_at.isoformat(),
            }
        ),
        created.updated_at,
    )
    assert changed.related is not None and changed.related.id == demo_id("customer", "pinnacle")
    assert task_owner(s, created.id) == KARAN

    detached = await s.tasks.update(
        ADMIN_CTX,
        created.id,
        TaskUpdate.model_validate(
            {"related": None, "expected_updated_at": changed.updated_at.isoformat()}
        ),
        changed.updated_at,
    )
    assert detached.related is None and task_owner(s, created.id) is None


# ---------------------------------------------------------------- activities


@pytest.mark.parametrize(
    ("kind", "record_id"),
    [("lead", PRIYA_LEAD), ("customer", SUNRISE), ("opportunity", UNIFORMS)],
)
@pytest.mark.asyncio
async def test_activities_store_the_owner_of_their_record(
    s: DemoServices, kind: str, record_id: UUID
) -> None:
    logged = await s.activities.log(PRIYA_CTX, call(kind, record_id))
    assert activity_owner(s, logged.activity.id) == PRIYA

    assert (await s.activities.get(MANAGER_CTX, logged.activity.id)).id == logged.activity.id
    with pytest.raises(NotFound):  # path 3 only: Rahul does not see Priya's record
        await s.activities.get(RAHUL_CTX, logged.activity.id)


# ---------------------------------------------------------------- owner changes


@pytest.mark.asyncio
async def test_a_lead_reassignment_moves_task_and_activity_visibility(s: DemoServices) -> None:
    own_task = await s.tasks.create(PRIYA_CTX, task(related=related("lead", PRIYA_LEAD)))
    note = (await s.activities.log(PRIYA_CTX, call("lead", PRIYA_LEAD))).activity
    with pytest.raises(NotFound):
        await s.activities.get(RAHUL_CTX, note.id)
    assert own_task.id not in await task_ids(s, RAHUL_CTX)

    await assign_lead(s, MANAGER_CTX, RAHUL)

    assert task_owner(s, own_task.id) == RAHUL and activity_owner(s, note.id) == RAHUL
    assert (await s.activities.get(RAHUL_CTX, note.id)).id == note.id
    assert own_task.id in await task_ids(s, RAHUL_CTX)  # path 1: Rahul's lead now
    assert own_task.id in await task_ids(s, PRIYA_CTX)  # path 2: still assigned to Priya
    with pytest.raises(NotFound):
        await s.activities.get(PRIYA_CTX, note.id)  # activities follow the record only


@pytest.mark.asyncio
async def test_unassigning_a_lead_stores_no_owner(s: DemoServices) -> None:
    own_task = await s.tasks.create(PRIYA_CTX, task(related=related("lead", PRIYA_LEAD)))
    await assign_lead(s, ADMIN_CTX, None)
    assert task_owner(s, own_task.id) is None
    assert own_task.id in await task_ids(s, RAHUL_CTX)  # an unassigned lead's task (VIS-07)


@pytest.mark.asyncio
async def test_an_opportunity_reassignment_moves_its_activities(s: DemoServices) -> None:
    note = (await s.activities.log(PRIYA_CTX, call("opportunity", UNIFORMS))).activity
    deal = await s.opportunities.get(MANAGER_CTX, UNIFORMS)

    await s.opportunities.assign(
        MANAGER_CTX,
        UNIFORMS,
        OpportunityAssign(owner_id=RAHUL, expected_updated_at=deal.updated_at),
    )

    assert activity_owner(s, note.id) == RAHUL
    assert (await s.activities.get(RAHUL_CTX, note.id)).id == note.id


@pytest.mark.asyncio
async def test_a_customer_reassignment_cascades_to_contact_and_deal_records(
    s: DemoServices,
) -> None:
    contact = next(c for c in s.tables.contacts.table.rows(ORG) if c.customer_id == SUNRISE)
    on_customer = (await s.activities.log(PRIYA_CTX, call("customer", SUNRISE))).activity
    on_contact = await s.tasks.create(PRIYA_CTX, task(related=related("contact", contact.id)))
    on_deal = (await s.activities.log(PRIYA_CTX, call("opportunity", UNIFORMS))).activity
    customer = await s.customers.get(MANAGER_CTX, SUNRISE)

    await s.customers.assign(
        MANAGER_CTX,
        SUNRISE,
        CustomerAssign(
            owner_id=RAHUL, reassign_linked=True, expected_updated_at=customer.updated_at
        ),
    )

    assert activity_owner(s, on_customer.id) == RAHUL
    assert task_owner(s, on_contact.id) == RAHUL  # ContactOwnerChanged from the cascade
    assert activity_owner(s, on_deal.id) == RAHUL  # OpportunityOwnerChanged from the cascade


def stale_task(owner: UUID) -> TaskRecord:
    """A task linked to Priya's lead whose stored owner is wrong and outside the North
    manager's scope (assigned to Karan, West): only a broken invariant produces one."""
    return TaskRecord(
        organization_id=ORG,
        id=new_id(),
        title="Stale row",
        description=None,
        due_at=NOW + timedelta(days=1),
        priority=TaskPriority.LOW,
        status=TaskStatus.PENDING,
        assignee_id=KARAN,
        related=RecordKey(RecordType.LEAD, PRIYA_LEAD),
        completed_at=None,
        created_by=KARAN,
        created_at=NOW,
        updated_at=NOW,
    )


@pytest.mark.asyncio
async def test_a_hidden_stale_task_makes_the_owner_change_fail(s: DemoServices) -> None:
    """Decision B: the integrity check finds the row the actor cannot see; the error rolls the
    whole request back (here: the snapshot that ``demo_unit_of_work`` restores)."""
    in_scope = await s.tasks.create(PRIYA_CTX, task(related=related("lead", PRIYA_LEAD)))
    stale = stale_task(KARAN)
    s.tables.work.tasks.insert(stale, KARAN)
    snapshot = s.tables.snapshot()

    with pytest.raises(RelatedOwnerOutOfSync) as error:
        await assign_lead(s, MANAGER_CTX, RAHUL)
    assert str(stale.id) not in str(error.value) and str(KARAN) not in str(error.value)

    s.tables.restore(snapshot)
    assert s.tables.leads.table.get(ORG, PRIYA_LEAD).owner_id == PRIYA  # type: ignore[union-attr]
    assert task_owner(s, in_scope.id) == PRIYA and task_owner(s, stale.id) == KARAN
    assert s.tables.work.tasks.get(ORG, stale.id) == stale


@pytest.mark.asyncio
async def test_a_hidden_stale_activity_makes_the_owner_change_fail(s: DemoServices) -> None:
    note = (await s.activities.log(PRIYA_CTX, call("lead", PRIYA_LEAD))).activity
    s.tables.work.activities.set_related_owner(ORG, note.id, KARAN)  # broken invariant

    with pytest.raises(RelatedOwnerOutOfSync):
        await assign_lead(s, MANAGER_CTX, RAHUL)


@pytest.mark.asyncio
async def test_an_org_admin_repairs_what_a_manager_cannot_see(s: DemoServices) -> None:
    """The Org Admin's scope is the organization: every linked row is visible and synced."""
    stale = stale_task(KARAN)
    s.tables.work.tasks.insert(stale, KARAN)

    await assign_lead(s, ADMIN_CTX, RAHUL)

    assert task_owner(s, stale.id) == RAHUL
    assert s.tables.work.tasks.get(ORG, stale.id) == stale  # only the stored owner changed


@pytest.mark.asyncio
async def test_a_hidden_stale_row_fails_the_demo_request_without_naming_it() -> None:
    app = make_app(demo_mode=True)
    async with client_for(app) as client:
        demo: DemoServices = app.state.demo
        stale = stale_task(KARAN)
        demo.tables.work.tasks.insert(stale, KARAN)
        api = "/demo/api/v1"
        lead = (await client.get(f"{api}/leads/{PRIYA_LEAD}")).json()["data"]

        # The demo acts as the Org Admin, who sees every row: the sync repairs it.
        response = await client.post(
            f"{api}/leads/{PRIYA_LEAD}/assign",
            json={"owner_id": str(RAHUL), "expected_updated_at": lead["updated_at"]},
        )
        assert response.status_code == 200
        assert task_owner(demo, stale.id) == RAHUL

        demo.tables.work.tasks.set_related_owner(ORG, stale.id, KARAN)  # broken again
        lead = (await client.get(f"{api}/leads/{PRIYA_LEAD}")).json()["data"]

        async def sees_nothing(*args: object) -> int:  # as if the row were outside the scope
            return 0

        demo.tasks._tasks.set_related_owner = sees_nothing  # type: ignore[attr-defined]
        failed = await client.post(
            f"{api}/leads/{PRIYA_LEAD}/assign",
            json={"owner_id": str(PRIYA), "expected_updated_at": lead["updated_at"]},
        )
        assert failed.status_code == 500
        assert str(stale.id) not in failed.text and str(KARAN) not in failed.text
        after = (await client.get(f"{api}/leads/{PRIYA_LEAD}")).json()["data"]
        assert after["owner"]["id"] == str(RAHUL)  # rolled back
        assert task_owner(demo, stale.id) == KARAN


@pytest.mark.asyncio
async def test_the_sync_changes_no_content_and_no_timestamp(s: DemoServices) -> None:
    created = await s.tasks.create(PRIYA_CTX, task(related=related("lead", PRIYA_LEAD)))
    before = s.tables.work.tasks.get(ORG, created.id)

    moved = await s.tasks.sync_related_owner(
        MANAGER_CTX, RecordKey(RecordType.LEAD, PRIYA_LEAD), RAHUL
    )

    on_lead = [
        t
        for t in s.tables.work.tasks.rows(ORG)
        if t.related == RecordKey(RecordType.LEAD, PRIYA_LEAD)
    ]
    assert moved == len(on_lead) >= 2  # the seeded task and the new one
    assert s.tables.work.tasks.get(ORG, created.id) == before


@pytest.mark.asyncio
async def test_a_failing_sync_propagates_and_the_snapshot_restores_everything(
    s: DemoServices, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = await s.tasks.create(PRIYA_CTX, task(related=related("lead", PRIYA_LEAD)))
    snapshot = s.tables.snapshot()

    async def fails(*args: object) -> int:
        raise RuntimeError("sync failed")

    monkeypatch.setattr(s.activities, "sync_related_owner", fails)
    with pytest.raises(RuntimeError, match="sync failed"):
        await assign_lead(s, MANAGER_CTX, RAHUL)
    assert task_owner(s, created.id) == RAHUL  # tasks ran first; the error was not swallowed

    s.tables.restore(snapshot)  # what demo_unit_of_work does for a failed request
    assert task_owner(s, created.id) == PRIYA
    assert (await s.leads.get(MANAGER_CTX, PRIYA_LEAD)).owner is not None
    assert s.tables.leads.table.get(ORG, PRIYA_LEAD).owner_id == PRIYA  # type: ignore[union-attr]


@pytest.mark.asyncio
async def test_a_failing_sync_rolls_the_whole_demo_request_back() -> None:
    app = make_app(demo_mode=True)
    async with client_for(app) as client:
        demo: DemoServices = app.state.demo
        api = "/demo/api/v1"
        lead = (await client.get(f"{api}/leads/{PRIYA_LEAD}")).json()["data"]
        seeded = [
            t.id
            for t in demo.tables.work.tasks.rows(ORG)
            if t.related == RecordKey(RecordType.LEAD, PRIYA_LEAD)
        ]
        assert seeded

        async def fails(*args: object) -> int:
            raise RuntimeError("sync failed")

        demo.activities.sync_related_owner = fails  # type: ignore[method-assign]
        response = await client.post(
            f"{api}/leads/{PRIYA_LEAD}/assign",
            json={"owner_id": str(RAHUL), "expected_updated_at": lead["updated_at"]},
        )

        assert response.status_code == 500
        after = (await client.get(f"{api}/leads/{PRIYA_LEAD}")).json()["data"]
        assert after["owner"]["id"] == str(PRIYA)
        assert all(task_owner(demo, task_id) == PRIYA for task_id in seeded)
        assert isinstance(client, httpx.AsyncClient)


# ---------------------------------------------------------------- RB-03 and isolation


@pytest.mark.asyncio
async def test_rb_03_a_viewer_with_scope_none_sees_no_task(s: DemoServices) -> None:
    """Option (a): not even a task assigned to them."""
    assigned = dataclasses.replace(
        s.tables.work.tasks.get(ORG, demo_id("task", 3)),  # type: ignore[type-var]
        id=new_id(),
        assignee_id=NONE_VIEWER.user_id,
    )
    s.tables.work.tasks.insert(assigned, None)

    assert await task_ids(s, NONE_VIEWER) == set()
    with pytest.raises(NotFound):
        await s.tasks.get(NONE_VIEWER, assigned.id)
    assert not (await s.tasks.my_tasks(NONE_VIEWER, MyTaskGroup.OVERDUE, ALL)).items
    summary = await s.tasks.my_tasks_summary(NONE_VIEWER)
    assert summary.model_dump() == dict.fromkeys(summary.model_dump(), 0)
    assert await s.activities.recent(NONE_VIEWER) == []


@pytest.mark.asyncio
async def test_another_organization_sees_nothing(s: DemoServices) -> None:
    created = await s.tasks.create(PRIYA_CTX, task(related=related("lead", PRIYA_LEAD)))
    note = (await s.activities.log(PRIYA_CTX, call("lead", PRIYA_LEAD))).activity
    stranger = user_context(Role.ORG_ADMIN, organization_id=UUID(int=7))

    assert await task_ids(s, stranger) == set()
    with pytest.raises(NotFound):
        await s.tasks.get(stranger, created.id)
    with pytest.raises(NotFound):
        await s.activities.get(stranger, note.id)
    assert await s.activities.recent(stranger) == []


# ---------------------------------------------------------------- reporting


@pytest.mark.asyncio
async def test_reporting_counts_open_tasks_through_the_tasks_service(s: DemoServices) -> None:
    async def pending() -> int:
        return (await s.reporting.dashboard(ADMIN_CTX, RangeName.THIS_YEAR)).metrics.pending_tasks

    before = await pending()
    created = await s.tasks.create(ADMIN_CTX, task())
    assert await pending() == before + 1

    await s.tasks.update(
        ADMIN_CTX,
        created.id,
        TaskUpdate(status=TaskStatus.COMPLETED, expected_updated_at=created.updated_at),
        created.updated_at,
    )
    assert await pending() == before
    viewer = (await s.reporting.dashboard(NONE_VIEWER, RangeName.THIS_YEAR)).metrics
    assert viewer.pending_tasks == 0 and viewer.overdue_follow_ups == 0  # RB-03 option (a)
