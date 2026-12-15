"""Stage removal (OPP-03), bulk reassignment (ORG-04), assignment events and notifications.

Runs the real event wiring (``SUBSCRIPTIONS``): the demo dispatches each event inside the
request, the unit of work does it before its commit (R-5).
"""

import dataclasses
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import ADMIN, KARAN, ORG, PRIYA, RAHUL, demo_id, stage_id
from g1crm.modules.audit.service import AuditAction
from g1crm.modules.customers.service import ContactAssign, CustomerAssign
from g1crm.modules.notifications.service import NotificationType, NotificationView
from g1crm.modules.organization.service import ReassignRecords
from g1crm.modules.sales.domain.records import OpportunityRecord
from g1crm.modules.sales.service import OpportunityAssign, SalesMetrics
from g1crm.modules.work.service import TaskMetrics
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.errors import NotFound, PermissionDenied, ValidationFailed
from g1crm.shared.pagination import PageRequest
from g1crm.shared.records import RecordKey, RecordType
from tests.factories import user_context
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    NOW,
    PRIYA_CTX,
    RAHUL_CTX,
    VIEWER_CTX,
    services,
)

pytestmark = pytest.mark.asyncio
FOREIGN_ADMIN_CTX = user_context(Role.ORG_ADMIN)
ALL_TYPES = ("lead", "customer", "contact", "opportunity")


def deals(s: DemoServices, stage: str) -> list[OpportunityRecord]:
    return [d for d in s.tables.opportunities.all_rows(ORG) if d.stage_id == stage_id(stage)]


def reassign(to: UUID, *types: str) -> ReassignRecords:
    return ReassignRecords.model_validate({"to_user_id": to, "record_types": types or ALL_TYPES})


async def inbox(
    s: DemoServices, context: RequestContext, *, unread_only: bool = False
) -> list[NotificationView]:
    page = await s.notifications.list(context, unread_only, PageRequest(page_size=100))
    return list(page.items)


# ---------------------------------------------------------------- stage removal


async def test_opp_03_removing_a_stage_moves_archived_opportunities_too() -> None:
    s = services()
    held = deals(s, "Proposal")
    s.tables.opportunities.table.replace(dataclasses.replace(held[0], archived_at=NOW))
    assert len(held) >= 2

    await s.opportunities.remove_stage(ADMIN_CTX, stage_id("Proposal"), stage_id("Negotiation"))

    assert deals(s, "Proposal") == []
    moved = {d.id: d for d in deals(s, "Negotiation")}
    for deal in held:
        assert (moved[deal.id].stage_type, moved[deal.id].owner_id) == ("open", deal.owner_id)
        history = await s.opportunities.history(ADMIN_CTX, deal.id)
        assert history[0].action is AuditAction.STAGE_CHANGED
        assert (history[0].changes[0].old, history[0].changes[0].new) == ("Proposal", "Negotiation")
    assert "Proposal" not in {x.name for x in await s.pipeline.list_stages(ADMIN_CTX)}


async def test_a_stage_with_only_an_archived_opportunity_still_needs_a_target() -> None:
    s = services()
    held = deals(s, "Proposal")
    for deal in held[1:]:
        s.tables.opportunities.table.remove(ORG, deal.id)
    s.tables.opportunities.table.replace(dataclasses.replace(held[0], archived_at=NOW))

    with pytest.raises(ValidationFailed) as error:
        await s.opportunities.remove_stage(ADMIN_CTX, stage_id("Proposal"))
    assert error.value.details[0].code == "move_target_required"

    s.tables.opportunities.table.remove(ORG, held[0].id)
    await s.opportunities.remove_stage(ADMIN_CTX, stage_id("Proposal"))  # empty: no target


@pytest.mark.parametrize("target", ["Proposal", "Won", "Lost"])
async def test_d3_19_the_target_is_a_different_open_stage(target: str) -> None:
    s = services()
    before = s.tables.snapshot()
    with pytest.raises(ValidationFailed):
        await s.opportunities.remove_stage(ADMIN_CTX, stage_id("Proposal"), stage_id(target))
    with pytest.raises(NotFound):
        await s.opportunities.remove_stage(ADMIN_CTX, stage_id("Proposal"), uuid4())
    assert s.tables.snapshot() == before


# ---------------------------------------------------------------- ORG-04


async def test_org_04_every_open_record_moves_and_is_audited_and_notified() -> None:
    s = services()
    before = await s.reporting.ownership_summary(ADMIN_CTX, PRIYA)
    total = before.leads + before.customers + before.contacts + before.open_opportunities
    assert min(before.leads, before.customers, before.contacts, before.open_opportunities) > 0

    await s.directory.request_reassignment(ADMIN_CTX, PRIYA, reassign(KARAN))

    after = await s.reporting.ownership_summary(ADMIN_CTX, PRIYA)
    assert (after.leads, after.customers, after.contacts, after.open_opportunities) == (0, 0, 0, 0)
    assert after.open_tasks == before.open_tasks  # tasks wait for RB-03
    karan = user_context(Role.SALES_EXECUTIVE, user_id=KARAN, organization_id=ORG)
    notices = await inbox(s, karan)
    assert len(notices) == total == len({n.target.id for n in notices if n.target})
    history = await s.leads.history(ADMIN_CTX, demo_id("lead", 2))
    assert history[0].action is AuditAction.ASSIGNED


async def test_converted_leads_and_closed_deals_keep_their_owner() -> None:
    s = services()
    await s.directory.request_reassignment(ADMIN_CTX, PRIYA, reassign(KARAN))

    converted = s.tables.leads.table.get(ORG, demo_id("lead", 16))
    won = s.tables.opportunities.table.get(ORG, demo_id("deal", "greenfield-expansion"))
    assert converted is not None and converted.owner_id == PRIYA
    assert won is not None and won.owner_id == PRIYA


async def test_only_the_requested_types_move() -> None:
    s = services()
    before = await s.reporting.ownership_summary(ADMIN_CTX, PRIYA)

    await s.directory.request_reassignment(ADMIN_CTX, PRIYA, reassign(KARAN, "customer"))

    after = await s.reporting.ownership_summary(ADMIN_CTX, PRIYA)
    assert after == before.model_copy(update={"customers": 0})  # no CUST-07 cascade


async def test_rb_03_reassigning_tasks_is_refused_not_ignored() -> None:
    with pytest.raises(ValidationError):
        reassign(KARAN, "lead", "task")


async def test_reassignment_checks_the_caller_and_both_users() -> None:
    s = services()
    before = s.tables.snapshot()
    for context in (MANAGER_CTX, PRIYA_CTX, VIEWER_CTX):
        with pytest.raises(PermissionDenied):
            await s.directory.request_reassignment(context, PRIYA, reassign(KARAN))
    for source, target, error in (
        (PRIYA, uuid4(), NotFound),
        (uuid4(), KARAN, NotFound),
        (PRIYA, PRIYA, ValidationFailed),
    ):
        with pytest.raises(error):
            await s.directory.request_reassignment(ADMIN_CTX, source, reassign(target))
    with pytest.raises(NotFound):
        await s.directory.request_reassignment(FOREIGN_ADMIN_CTX, PRIYA, reassign(KARAN))
    for context in (MANAGER_CTX, FOREIGN_ADMIN_CTX):
        for service in (s.leads, s.customers, s.contacts, s.opportunities):
            if context is MANAGER_CTX:
                with pytest.raises(PermissionDenied):
                    await service.reassign_owned(context, PRIYA, KARAN)
            else:
                assert await service.reassign_owned(context, PRIYA, KARAN) == 0
    assert s.tables.snapshot() == before


async def test_ownership_summary_is_for_org_admins_and_real_users() -> None:
    s = services()
    with pytest.raises(PermissionDenied):
        await s.reporting.ownership_summary(MANAGER_CTX, PRIYA)
    with pytest.raises(NotFound):
        await s.reporting.ownership_summary(ADMIN_CTX, uuid4())
    with pytest.raises(NotFound):
        await s.reporting.ownership_summary(FOREIGN_ADMIN_CTX, PRIYA)


async def test_dash_12_metrics_carry_no_ai_field() -> None:
    for metrics in (SalesMetrics, TaskMetrics):
        names = {f.name for f in dataclasses.fields(metrics)}
        assert not {n for n in names if n.startswith("ai") or "score" in n}


# ---------------------------------------------------------------- CUST-07


async def test_cust_07_the_cascade_moves_and_notifies_each_record_once() -> None:
    s = services()
    customer = demo_id("customer", "sunrise")
    record = s.tables.customers.table.get(ORG, customer)
    assert record is not None

    data = CustomerAssign(
        owner_id=RAHUL, reassign_linked=True, expected_updated_at=record.updated_at
    )
    await s.customers.assign(MANAGER_CTX, customer, data)

    contacts = [c for c in s.tables.contacts.all_rows(ORG) if c.customer_id == customer]
    open_deals = [
        d for d in s.tables.opportunities.all_rows(ORG) if d.customer_id == customer and d.is_open
    ]
    assert {c.owner_id for c in contacts} == {RAHUL} == {d.owner_id for d in open_deals}
    expected = {customer} | {c.id for c in contacts} | {d.id for d in open_deals}
    targets = [n.target.id for n in await inbox(s, RAHUL_CTX) if n.target]
    assert sorted(targets) == sorted(expected)


# ---------------------------------------------------------------- notifications


async def test_notif_02_each_kind_of_record_notifies_its_new_owner_once() -> None:
    s = services()
    lead = s.tables.leads.table.get(ORG, demo_id("lead", 2))
    contact = s.tables.contacts.table.get(ORG, demo_id("contact", "meera"))
    deal = s.tables.opportunities.table.get(ORG, demo_id("deal", "sunrise-uniforms"))
    assert lead is not None and contact is not None and deal is not None

    await s.leads.assign(MANAGER_CTX, lead.id, RAHUL, lead.updated_at)
    await s.contacts.assign(
        MANAGER_CTX,
        contact.id,
        ContactAssign(owner_id=RAHUL, expected_updated_at=contact.updated_at),
    )
    await s.opportunities.assign(
        MANAGER_CTX,
        deal.id,
        OpportunityAssign(owner_id=RAHUL, expected_updated_at=deal.updated_at),
    )

    notices = await inbox(s, RAHUL_CTX)
    assert {(n.type, n.target.type, n.target.id) for n in notices if n.target} == {
        (NotificationType.RECORD_ASSIGNED, RecordType.LEAD, lead.id),
        (NotificationType.RECORD_ASSIGNED, RecordType.CONTACT, contact.id),
        (NotificationType.RECORD_ASSIGNED, RecordType.OPPORTUNITY, deal.id),
    }
    assert len(notices) == 3
    assert all(n.target is not None and n.target.visible and n.target.label for n in notices)
    assert await inbox(s, PRIYA_CTX) == [] == await inbox(s, MANAGER_CTX)


async def test_claiming_or_unassigning_notifies_nobody() -> None:
    s = services()
    unassigned = s.tables.leads.table.get(ORG, demo_id("lead", 1))
    owned = s.tables.leads.table.get(ORG, demo_id("lead", 2))
    assert unassigned is not None and owned is not None

    await s.leads.assign(PRIYA_CTX, unassigned.id, PRIYA, unassigned.updated_at)
    await s.leads.assign(ADMIN_CTX, owned.id, None, owned.updated_at)

    assert list(s.tables.notifications.table.rows(ORG)) == []


async def test_d3_26_a_record_out_of_sight_loses_its_label() -> None:
    s = services()
    lead_id = demo_id("lead", 2)
    record = s.tables.leads.table.get(ORG, lead_id)
    assert record is not None
    await s.leads.assign(MANAGER_CTX, lead_id, RAHUL, record.updated_at)
    await s.leads.assign(ADMIN_CTX, lead_id, KARAN, NOW)

    (notice,) = await inbox(s, RAHUL_CTX)

    assert notice.target is not None
    assert (notice.target.visible, notice.target.label) == (False, None)
    assert "Pooja" not in notice.model_dump_json()


async def test_an_archived_target_is_shown_only_to_who_can_restore_it() -> None:
    s = services()
    lead_id = demo_id("lead", 2)
    for recipient in (RAHUL, ADMIN):
        actor = PRIYA_CTX
        await s.notifications.notify_assigned(actor, recipient, RecordKey(RecordType.LEAD, lead_id))
    record = s.tables.leads.table.get(ORG, lead_id)
    assert record is not None
    s.tables.leads.table.replace(dataclasses.replace(record, owner_id=RAHUL, archived_at=NOW))

    (executive,), (admin,) = await inbox(s, RAHUL_CTX), await inbox(s, ADMIN_CTX)
    assert executive.target is not None and executive.target.label is None
    assert admin.target is not None and (admin.target.visible, admin.target.archived) == (
        True,
        True,
    )


async def test_notifications_are_personal_even_for_an_org_admin() -> None:
    s = services()
    key = RecordKey(RecordType.LEAD, demo_id("lead", 3))
    await s.notifications.notify_assigned(MANAGER_CTX, RAHUL, key)
    (notice,) = await inbox(s, RAHUL_CTX)

    for context in (ADMIN_CTX, MANAGER_CTX, PRIYA_CTX, VIEWER_CTX, FOREIGN_ADMIN_CTX):
        assert await inbox(s, context) == []
        assert await s.notifications.unread_count(context) == 0
        with pytest.raises(NotFound):
            await s.notifications.mark_read(context, notice.id)
        await s.notifications.mark_all_read(context)

    assert await s.notifications.unread_count(RAHUL_CTX) == 1


async def test_reading_one_or_all() -> None:
    s = services()
    for n in (3, 7, 11):
        key = RecordKey(RecordType.LEAD, demo_id("lead", n))
        await s.notifications.notify_assigned(MANAGER_CTX, RAHUL, key)
    first = (await inbox(s, RAHUL_CTX))[0]

    await s.notifications.mark_read(RAHUL_CTX, first.id)
    await s.notifications.mark_read(RAHUL_CTX, first.id)  # again: nothing changes
    assert await s.notifications.unread_count(RAHUL_CTX) == 2
    assert first.id not in {n.id for n in await inbox(s, RAHUL_CTX, unread_only=True)}

    await s.notifications.mark_all_read(RAHUL_CTX)
    assert await inbox(s, RAHUL_CTX, unread_only=True) == []
    assert {n.read_at for n in await inbox(s, RAHUL_CTX)} == {NOW}


async def test_a_failing_handler_fails_the_assignment(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-5: handlers run in the change's transaction; the caller rolls the whole change back."""
    s = services()
    lead = s.tables.leads.table.get(ORG, demo_id("lead", 2))
    assert lead is not None

    async def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("broken")

    monkeypatch.setattr(type(s.notifications), "notify_assigned", broken)
    with pytest.raises(RuntimeError, match="broken"):
        await s.leads.assign(MANAGER_CTX, lead.id, RAHUL, lead.updated_at)
