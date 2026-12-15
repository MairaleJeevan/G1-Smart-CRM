"""Bulk lead actions (LEAD-API-09), search, references and the AI inputs of the lead service.

Interim behaviour under test: D3-38 (per-lead results, as the LLD specifies while the Project
Owner decides on partial success) and D3-43 (the caller is checked again before a batch).
"""

import dataclasses
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import KARAN, ORG, PRIYA, RAHUL, TEAM_WEST, demo_id
from g1crm.modules.audit.service import AuditAction
from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.modules.leads.service import (
    BulkLeadChange,
    BulkResult,
    LeadFollowUpInput,
    LeadScoringInput,
    LeadStatus,
)
from g1crm.shared.context import RequestContext, Role, UserStatus
from g1crm.shared.errors import (
    ContextChanged,
    NotFound,
    PermissionDenied,
    StaleRecord,
    ValidationFailed,
)
from g1crm.shared.readonly import is_read_only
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


def lead_id(n: int) -> UUID:
    return demo_id("lead", n)


def lead(s: DemoServices, n: int) -> LeadRecord:
    record = s.tables.leads.table.get(ORG, lead_id(n))
    assert record is not None
    return record


def change(**values: Any) -> BulkLeadChange:
    return BulkLeadChange.model_validate(values)


def assign(owner: UUID | None) -> BulkLeadChange:
    return change(action="assign", owner_id=owner)


def outcomes(result: BulkResult) -> list[str | None]:
    return [r.error_code for r in result.results]


# ---------------------------------------------------------------- bulk


async def test_bulk_assign_moves_audits_and_notifies_each_lead() -> None:
    s = services()
    ids = [lead_id(n) for n in (1, 2, 6)]  # unassigned, Priya's, Priya's

    result = await s.leads.bulk_update(MANAGER_CTX, ids, assign(RAHUL))

    assert (result.updated, result.failed) == (3, 0)
    assert [r.lead_id for r in result.results] == ids
    for n in (1, 2, 6):
        assert lead(s, n).owner_id == RAHUL
        history = await s.leads.history(ADMIN_CTX, lead_id(n))
        assert history[0].action is AuditAction.ASSIGNED
    assert await s.notifications.unread_count(RAHUL_CTX) == 3


async def test_d3_38_failed_leads_are_reported_and_the_others_still_change() -> None:
    """Open Project Owner decision D3-38: the LLD interim is per-lead results."""
    s = services()
    table = s.tables.leads.table
    table.replace(dataclasses.replace(lead(s, 3), archived_at=NOW))
    ids = [lead_id(n) for n in (6, 4, 16, 3, 14)] + [uuid4()]
    before = {n: lead(s, n) for n in (4, 16, 3, 14)}

    result = await s.leads.bulk_update(
        MANAGER_CTX, ids, change(action="change_status", status="qualified")
    )

    assert outcomes(result) == [
        None,
        "not_found",  # the West team's lead looks exactly like one that does not exist
        "record_read_only",  # converted
        "record_archived",
        "invalid_transition",  # Lost → Qualified
        "not_found",
    ]
    assert (result.updated, result.failed) == (1, 5)
    assert lead(s, 6).status is LeadStatus.QUALIFIED
    assert {n: lead(s, n) for n in before} == before  # a failed lead is untouched


async def test_bulk_lost_needs_a_reason_for_each_lead() -> None:
    s = services()
    ids = [lead_id(2), lead_id(6)]

    missing = await s.leads.bulk_update(
        ADMIN_CTX, ids, change(action="change_status", status="lost")
    )
    assert outcomes(missing) == ["lost_reason_required"] * 2

    given = await s.leads.bulk_update(
        ADMIN_CTX, ids, change(action="change_status", status="lost", lost_reason="Budget")
    )
    assert given.updated == 2 and lead(s, 2).lost_reason == "Budget"


async def test_a_bulk_status_change_never_converts() -> None:
    s = services()
    result = await s.leads.bulk_update(
        ADMIN_CTX, [lead_id(10)], change(action="change_status", status="converted")
    )
    assert outcomes(result) == ["invalid_transition"]


@pytest.mark.parametrize("context", [PRIYA_CTX, VIEWER_CTX], ids=lambda c: c.role)
async def test_bulk_is_for_admins_and_managers(context: RequestContext) -> None:
    s = services()
    for data in (assign(PRIYA), change(action="change_status", status="contacted")):
        with pytest.raises(PermissionDenied):
            await s.leads.bulk_update(context, [lead_id(2)], data)


async def test_bulk_takes_one_to_a_hundred_different_leads() -> None:
    s = services()
    for ids in ([], [lead_id(1)] * 2, [uuid4() for _ in range(101)]):
        with pytest.raises(ValidationFailed):
            await s.leads.bulk_update(ADMIN_CTX, ids, assign(RAHUL))
    result = await s.leads.bulk_update(ADMIN_CTX, [uuid4() for _ in range(100)], assign(RAHUL))
    assert result.failed == 100


async def test_a_bad_target_fails_the_whole_batch() -> None:
    s = services()
    before = s.tables.snapshot()

    with pytest.raises(NotFound) as outside:
        await s.leads.bulk_update(MANAGER_CTX, [lead_id(2)], assign(KARAN))
    assert outside.value.details[0].field == "body.owner_id"
    assert s.tables.snapshot() == before

    users = s.tables.organization.users
    priya = users.get(ORG, PRIYA)
    assert priya is not None
    users.replace(dataclasses.replace(priya, status=UserStatus.DEACTIVATED))
    with pytest.raises(ValidationFailed) as inactive:
        await s.leads.bulk_update(MANAGER_CTX, [lead_id(1)], assign(PRIYA))
    assert inactive.value.details[0].code == "user_not_active"
    assert lead(s, 1).owner_id is None


async def test_d3_43_a_batch_is_refused_when_the_caller_changed_meanwhile() -> None:
    s = services()
    users = s.tables.organization.users
    rahul = users.get(ORG, RAHUL)
    assert rahul is not None
    users.replace(dataclasses.replace(rahul, team_id=TEAM_WEST))

    with pytest.raises(ContextChanged):
        await s.leads.bulk_update(MANAGER_CTX, [lead_id(1)], assign(PRIYA))
    assert lead(s, 1).owner_id is None


async def test_d3_21_only_an_org_admin_unassigns_and_only_explicitly() -> None:
    s = services()
    with pytest.raises(PermissionDenied):
        await s.leads.bulk_update(MANAGER_CTX, [lead_id(2)], assign(None))
    assert (await s.leads.bulk_update(ADMIN_CTX, [lead_id(2)], assign(None))).updated == 1
    assert lead(s, 2).owner_id is None

    for incomplete in (
        {"action": "assign"},  # a forgotten owner_id never unassigns
        {"action": "assign", "owner_id": None, "status": "new"},
        {"action": "change_status"},
        {"action": "change_status", "status": "new", "owner_id": str(PRIYA)},
    ):
        with pytest.raises(ValidationError):
            change(**incomplete)


async def test_bulk_in_another_organization_finds_no_lead_and_no_caller() -> None:
    s = services()
    with pytest.raises(ContextChanged):  # the caller is not a user of these tables
        await s.leads.bulk_update(FOREIGN_ADMIN_CTX, [lead_id(1)], assign(None))
    assert lead(s, 1).owner_id is None


# ---------------------------------------------------------------- assignment under lock


async def test_a_claimed_lead_cannot_be_claimed_again() -> None:
    s = services()
    at = lead(s, 1).updated_at
    await s.leads.assign(PRIYA_CTX, lead_id(1), PRIYA, at)

    with pytest.raises(NotFound):  # it left Rahul's scope
        await s.leads.assign(RAHUL_CTX, lead_id(1), RAHUL, at)
    with pytest.raises(StaleRecord):
        await s.leads.assign(MANAGER_CTX, lead_id(1), RAHUL, at)


async def test_a_lead_changed_while_the_new_owner_was_checked_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LLD 3.9.1: the value checked is the locked one, not the one read first."""
    s = services()
    at = lead(s, 2).updated_at
    original = s.directory.assert_can_assign_to

    async def slow(*args: Any, **kwargs: Any) -> None:
        await original(*args, **kwargs)
        s.tables.leads.table.replace(dataclasses.replace(lead(s, 2), updated_at=NOW))

    monkeypatch.setattr(type(s.directory), "assert_can_assign_to", lambda _, *a, **k: slow(*a, **k))
    with pytest.raises(StaleRecord):
        await s.leads.assign(ADMIN_CTX, lead_id(2), RAHUL, at)
    assert lead(s, 2).owner_id == PRIYA


# ---------------------------------------------------------------- search and references


async def test_search_returns_visible_active_leads_only() -> None:
    s = services()

    async def found(context: RequestContext, text: str, limit: int = 20) -> set[UUID]:
        return {x.id for x in await s.leads.search(context, text, limit)}

    assert await found(ADMIN_CTX, "Ghosh") == {lead_id(4)}
    assert await found(MANAGER_CTX, "Ghosh") == set()  # West team
    assert await found(ADMIN_CTX, "   ") == set()
    assert len(await found(ADMIN_CTX, "demo", 3)) == 3
    s.tables.leads.table.replace(dataclasses.replace(lead(s, 4), archived_at=NOW))
    assert await found(ADMIN_CTX, "Ghosh") == set()


async def test_get_ref_and_converted_contact_follow_visibility() -> None:
    s = services()
    ref = await s.leads.get_ref(PRIYA_CTX, lead_id(2))
    assert (ref.id, ref.owner_id, ref.archived) == (lead_id(2), PRIYA, False)
    with pytest.raises(NotFound):
        await s.leads.get_ref(PRIYA_CTX, lead_id(3))

    contact = demo_id("contact", "neha")
    assert [r.id for r in await s.leads.find_by_converted_contact(PRIYA_CTX, contact)] == [
        lead_id(16)
    ]
    assert await s.leads.find_by_converted_contact(RAHUL_CTX, contact) == []


# ---------------------------------------------------------------- AI inputs (no AI write path)


async def test_ai_03_the_scoring_input_has_no_personal_data() -> None:
    s = services()
    # The company is an approved AI-03 field; the demo one happens to contain the surname.
    s.tables.leads.table.replace(dataclasses.replace(lead(s, 2), company_name="Acme"))
    data = await s.leads.get_scoring_input(PRIYA_CTX, lead_id(2))

    assert set(LeadScoringInput.model_fields) == {
        "company_name",
        "job_title",
        "industry",
        "company_size",
        "source",
        "estimated_budget",
        "requirements",
        "timeline",
        "decision_maker",
        "status",
        "notes",
        "linked_customer",
        "lead_age_days",
    }
    record = lead(s, 2)
    text = data.model_dump_json()
    for secret in (record.first_name, record.last_name, record.email, record.phone_e164, PRIYA):
        assert str(secret) not in text
    assert data.lead_age_days == 2


async def test_ai_22_the_followup_input_has_only_the_first_name() -> None:
    s = services()
    data = await s.leads.get_followup_input(PRIYA_CTX, lead_id(2))

    assert data.first_name == "Pooja"
    assert set(LeadFollowUpInput.model_fields) == {
        "first_name",
        "job_title",
        "company_name",
        "industry",
        "requirements",
        "status",
    }
    assert "pooja.agarwal@example.com" not in data.model_dump_json()


async def test_the_linked_customer_is_sent_only_when_the_caller_sees_it() -> None:
    s = services()
    table = s.tables.leads.table
    for customer, visible in (("greenfield", True), ("bluocean", False)):
        table.replace(dataclasses.replace(lead(s, 2), customer_id=demo_id("customer", customer)))
        data = await s.leads.get_scoring_input(PRIYA_CTX, lead_id(2))
        assert (data.linked_customer is not None) is visible


async def test_ai_inputs_check_visibility_then_permission() -> None:
    s = services()
    for read in (s.leads.get_scoring_input, s.leads.get_followup_input):
        with pytest.raises(NotFound):
            await read(PRIYA_CTX, lead_id(3))
        with pytest.raises(PermissionDenied):
            await read(VIEWER_CTX, lead_id(3))
        with pytest.raises(NotFound):
            await read(FOREIGN_ADMIN_CTX, lead_id(3))
        assert is_read_only(read)


async def test_there_is_no_ai_write_method() -> None:
    """AI-C9 writes need revision 0012 (RB-05): nothing pretends to store a score."""
    s = services()
    assert not hasattr(s.leads, "record_ai_score")
    assert not hasattr(s.leads, "set_scoring_state")
