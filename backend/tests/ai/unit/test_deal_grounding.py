"""Deal totals in assistant answers: the right scope, figures from the tools only, and no
partial data presented as an organization total.

Regression (live trial, 2026-12-16): asked for the number and value of the open deals, the
model filtered by ``owner: "me"`` and told an Org Admin "0 open deals, INR 0.00"; the demo
organization has 9, worth INR 6,575,000.

The whole path runs for both providers with scripted replies: no network, model, key or
database. The figures are the demo data's, at the fixed clock of ``tests.unit.crm.support``.
"""

import json
from dataclasses import replace
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from pydantic import SecretStr

from g1crm.api.demo import DemoServices, build_demo_ai
from g1crm.api.demo_data import ORG
from g1crm.modules.ai.gateway.requests import ToolCall
from g1crm.modules.ai.service.dtos import ChatRequest
from g1crm.modules.ai.tools.definitions import build_registry
from g1crm.modules.ai.tools.executor import ToolExecutor
from g1crm.modules.ai.tools.handles import HandleTable
from g1crm.modules.ai.validation.deals import (
    LABELS,
    NOT_SHOWN,
    STATEMENTS,
    DealScope,
    OpenDealTotal,
    asks_for_own_deals,
    deal_counts,
    ground_deals,
)
from g1crm.shared.context import RequestContext, Role, ViewerScope
from g1crm.shared.inmemory import InMemoryTable
from tests.ai.fakes import FakeAnthropic, text, tool_use
from tests.ai.unit.test_reporting_accuracy import crm_of, run
from tests.api.test_ai_provider import FakeOllama, call
from tests.conftest import make_settings
from tests.factories import user_context
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    NOW,
    PRIYA_CTX,
    RAHUL_CTX,
    VIEWER_CTX,
    WEST_MANAGER_CTX,
    services,
)

QUESTION = "How many open deals are there and what is their value?"
ORG_TOTAL = "All deals in the organization: **9** open, INR 6,575,000.00"
NO_ORG_TOTAL = "so these are not organization totals"


async def ask(
    provider: str,
    ctx: RequestContext,
    question: str,
    *replies: tuple[str, dict[str, Any]] | str,
    s: DemoServices | None = None,
) -> str:
    """The shown answer. A reply is a tool call (name, arguments) or the model's text."""
    claude = FakeAnthropic(*(text(r) if isinstance(r, str) else tool_use(*r) for r in replies))
    ollama = FakeOllama(*({"content": r} if isinstance(r, str) else call(*r) for r in replies))
    settings = make_settings(
        ai_enabled=True, ai_provider=provider, anthropic_api_key=SecretStr("sk-test-not-real")
    )
    ai = build_demo_ai(s or services(), settings, lambda _: claude, ollama.client)  # type: ignore[arg-type,return-value]
    prepared = await ai.prepare_answer(ctx, ChatRequest(question=question))
    events = [event async for event in ai.answer(ctx, prepared)]
    (answer,) = [e["data"]["content"] for e in events if e["event"] == "answer"]
    stored = await ai.get_conversation(ctx, prepared.conversation_id)
    assert stored.messages[-1].content == answer  # what is stored is what was checked
    return str(answer)


both = pytest.mark.parametrize("provider", ["claude", "ollama"])
PIPELINE: tuple[str, dict[str, Any]] = ("get_pipeline_summary", {})
MINE: tuple[str, dict[str, Any]] = ("get_pipeline_summary", {"owner": "me"})


# ---------------------------------------------------------------- the reported failure


@both
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "wrong",
    [
        "The pipeline summary shows **0 open deals**. The total pipeline value is **0.00 INR**.",
        "There are no open deals, worth INR 0.",
        "Open deals: 0",
    ],
)
async def test_an_unrequested_owner_filter_cannot_hide_the_total(provider: str, wrong: str) -> None:
    answer = await ask(provider, ADMIN_CTX, QUESTION, MINE, wrong)

    assert ORG_TOTAL in answer
    assert "Your own deals: **0** open, INR 0.00" in answer
    assert wrong not in answer and NOT_SHOWN in answer


@both
@pytest.mark.asyncio
@pytest.mark.parametrize("tool", [PIPELINE, MINE, ("search_opportunities", {"status": "open"})])
async def test_the_right_total_is_shown_with_its_scope(
    provider: str, tool: tuple[str, dict[str, Any]]
) -> None:
    right = "There are 9 open deals worth INR 6,575,000."

    answer = await ask(provider, ADMIN_CTX, QUESTION, tool, right)

    assert answer.startswith(f"**Scope:** {STATEMENTS['organization']}")
    assert ORG_TOTAL in answer and right in answer and NOT_SHOWN not in answer


# ---------------------------------------------------------------- tool results by role


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("ctx", "expected"),
    [
        (ADMIN_CTX, [("organization", 9, "6575000.00"), ("own", 0, "0.00")]),
        (VIEWER_CTX, [("organization", 9, "6575000.00")]),
        (MANAGER_CTX, [("team", 7, "3915000.00"), ("own", 1, "360000.00")]),
        (WEST_MANAGER_CTX, [("team", 2, "2660000.00"), ("own", 1, "2400000.00")]),
        (PRIYA_CTX, [("own", 3, "1745000.00")]),
    ],
    ids=["admin", "organization viewer", "north manager", "west manager", "executive"],
)
async def test_each_role_gets_only_the_totals_it_may_see(
    ctx: RequestContext, expected: list[tuple[str, int, str]]
) -> None:
    s = services()
    for name, args in (
        ("get_pipeline_summary", {}),
        ("get_pipeline_summary", {"owner": "me"}),  # the filter changes no total
        ("search_opportunities", {"status": "open"}),
        ("get_sales_summary", {"range": "this_month"}),
    ):
        scope = (await run(s, name, args, ctx))["deal_scope"]
        totals = [
            (t["covers"], t["open_deals"], t["open_value"]) for t in scope["open_deal_totals"]
        ]
        assert totals == expected, name
        assert (NO_ORG_TOTAL in scope["statement"]) is (expected[0][0] != "organization")


@pytest.mark.asyncio
async def test_a_viewer_without_a_team_sees_no_totals() -> None:
    ctx = user_context(Role.VIEWER, organization_id=ORG, viewer_scope=ViewerScope.TEAM)
    scope = (await run(services(), "get_pipeline_summary", {}, ctx))["deal_scope"]

    assert scope == {
        "user_can_see": "none",
        "statement": STATEMENTS["none"],
        "open_deal_totals": [],
    }


@pytest.mark.asyncio
async def test_a_filtered_search_does_not_claim_to_be_a_total() -> None:
    scope = (
        await run(services(), "search_opportunities", {"status": "open", "value_min": 500000})
    )["deal_scope"]

    assert scope["user_can_see"] == "organization" and scope["open_deal_totals"] == []


@pytest.mark.asyncio
async def test_another_users_deals_are_labelled_and_stay_in_scope() -> None:
    executor, handles = ToolExecutor(build_registry(), crm_of(services())), HandleTable()

    async def pipeline(args: dict[str, Any], name: str = "get_pipeline_summary") -> Any:
        return await executor.execute(MANAGER_CTX, ToolCall("t", name, args), handles, NOW)

    await pipeline({"status": "open"}, "search_opportunities")
    priya = next(r for r, e in handles.issued().items() if e.id == PRIYA_CTX.user_id)
    outcome = await pipeline({"owner": priya})

    assert [(t.covers, t.label, t.open_deals) for t in outcome.deal_scope.open_deal_totals] == [
        ("team", LABELS["team"], 7),
        ("own", LABELS["own"], 1),
        ("user", "Deals of Priya Nair", 3),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["get_pipeline_summary", "search_opportunities"])
async def test_unassigned_deals_are_refused_instead_of_returning_every_deal(name: str) -> None:
    outcome = await ToolExecutor(build_registry(), crm_of(services())).execute(
        ADMIN_CTX, ToolCall("t", name, {"owner": "unassigned"}), HandleTable(), NOW
    )

    assert outcome.is_error and outcome.content == "Unknown reference owner"


# ---------------------------------------------------------------- organization-wide questions


@both
@pytest.mark.asyncio
async def test_an_executive_never_gets_an_organization_total(provider: str) -> None:
    question = "What is the total number and value of open deals in the whole organization?"
    claim = "The organization has 3 open deals worth INR 1,745,000."
    honest = "You have 3 open deals worth INR 1,745,000. I cannot see the organization's total."

    claimed = await ask(provider, PRIYA_CTX, question, PIPELINE, claim)
    admitted = await ask(provider, PRIYA_CTX, question, PIPELINE, honest)

    for answer in (claimed, admitted):
        assert answer.startswith(f"**Scope:** {STATEMENTS['own']}")
        assert NO_ORG_TOTAL in answer and "Your own deals: **3** open" in answer
        assert "6,575,000" not in answer
    assert claim not in claimed and NOT_SHOWN in claimed
    assert honest in admitted


@both
@pytest.mark.asyncio
async def test_a_manager_gets_the_team_total_as_a_team_total(provider: str) -> None:
    """Sales Managers see their team, not the organization (FRD VIS-03): no role grants a
    manager more. Organization-wide reporting is for Org Admins and organization viewers."""
    question = "What is our company's total pipeline?"
    claim = "Across the company there are 7 open deals worth INR 3,915,000."

    answer = await ask(provider, MANAGER_CTX, question, PIPELINE, claim)

    assert answer.startswith(f"**Scope:** {STATEMENTS['team']}")
    assert "Your team's deals: **7** open, INR 3,915,000.00" in answer
    assert claim not in answer and "6,575,000" not in answer


@both
@pytest.mark.asyncio
async def test_an_organization_viewer_gets_the_organization_total(provider: str) -> None:
    answer = await ask(provider, VIEWER_CTX, QUESTION, PIPELINE, "There are 9 open deals.")

    assert ORG_TOTAL in answer and "Your own deals" not in answer


@both
@pytest.mark.asyncio
async def test_partial_data_is_labelled_even_without_a_total(provider: str) -> None:
    tool = ("get_team_performance", {"range": "this_month"})

    answer = await ask(provider, MANAGER_CTX, "How is everyone doing?", tool, "Doing well.")

    assert answer == f"**Scope:** {STATEMENTS['team']}\n\nDoing well."


# ---------------------------------------------------------------- my deals or all deals


@both
@pytest.mark.asyncio
async def test_personal_and_organization_questions_get_different_totals(provider: str) -> None:
    all_deals = "You have 9 open deals worth INR 6,575,000."
    own = "You have no open deals."
    question = "How many open deals do I have?"

    wrong = await ask(provider, ADMIN_CTX, question, PIPELINE, all_deals)
    right = await ask(provider, ADMIN_CTX, question, MINE, own)

    assert all_deals not in wrong and NOT_SHOWN in wrong
    assert own in right and NOT_SHOWN not in right
    for answer in (wrong, right):  # the user's own deals first, then the rest
        assert answer.index("Your own deals: **0**") < answer.index(ORG_TOTAL)


@pytest.mark.parametrize(
    ("question", "own"),
    [
        ("How many open deals do I have?", True),
        ("What is the value of my pipeline?", True),
        ("Deals assigned to me", True),
        ("Show me how many open deals there are", False),
        ("What is my team's pipeline worth?", False),
        ("What is the total for my whole company?", False),
        ("How many open deals do we have?", False),
    ],
)
def test_personal_questions(question: str, own: bool) -> None:
    assert asks_for_own_deals(question) is own


# ---------------------------------------------------------------- empty and other organizations


@both
@pytest.mark.asyncio
async def test_an_organization_without_open_deals(provider: str) -> None:
    s = services()
    table = s.tables.opportunities
    table.table = InMemoryTable([r for r in table.all_rows(ORG) if not r.is_open])
    reply = "There are no open deals; the pipeline is worth INR 0."

    answer = await ask(provider, ADMIN_CTX, QUESTION, PIPELINE, reply, s=s)

    assert "All deals in the organization: **0** open, INR 0.00" in answer
    assert reply in answer and NOT_SHOWN not in answer


@both
@pytest.mark.asyncio
async def test_another_organizations_deals_never_count(provider: str) -> None:
    s = services()
    ours = list(s.tables.opportunities.all_rows(ORG))
    other = uuid4()
    theirs = [
        replace(r, id=uuid4(), organization_id=other, value=Decimal("99000000")) for r in ours
    ]
    s.tables.opportunities.table = InMemoryTable([*ours, *theirs])

    for ctx in (ADMIN_CTX, MANAGER_CTX, RAHUL_CTX):
        for name in ("get_pipeline_summary", "get_sales_summary", "search_opportunities"):
            args = {"range": "this_month"} if name == "get_sales_summary" else {}
            result = json.dumps(await run(s, name, args, ctx))
            assert "99000000" not in result and '"open_deals": 0' not in result.split('"own"')[0]
    assert len(theirs) == len(ours) >= 9
    answer = await ask(provider, ADMIN_CTX, QUESTION, PIPELINE, "There are 9 open deals.", s=s)
    assert ORG_TOTAL in answer


# ---------------------------------------------------------------- figures must come from a tool


@both
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invented",
    [
        "There are about 12 open deals.",
        "There are twelve open deals.",
        "The pipeline is worth INR 7,000,000.",
        "The pipeline is worth ₹70 lakh.",
        "On average a deal is worth INR 730,555.56.",
    ],
)
async def test_invented_figures_are_not_shown(provider: str, invented: str) -> None:
    answer = await ask(provider, ADMIN_CTX, QUESTION, PIPELINE, invented)

    assert invented not in answer and ORG_TOTAL in answer


@both
@pytest.mark.asyncio
@pytest.mark.parametrize("tools", [(), (("search_leads", {"limit": 3}),)])
async def test_totals_without_a_deal_tool_are_not_shown(
    provider: str, tools: tuple[tuple[str, dict[str, Any]], ...]
) -> None:
    question = "How many open deals are there today?"  # not one the server starts itself
    answer = await ask(provider, ADMIN_CTX, question, *tools, "There are 3 open deals.")

    assert "3 open deals" not in answer and answer.startswith(NOT_SHOWN)


SCOPE = DealScope(
    user_can_see="organization",
    statement=STATEMENTS["organization"],
    open_deal_totals=[
        OpenDealTotal(
            covers="organization",
            label=LABELS["organization"],
            open_deals=9,
            open_value="6575000.00",
        )
    ],
)


@pytest.mark.parametrize(
    ("claim", "shown"),
    [
        ("Worth INR 6,575,000.00.", True),
        ("Worth INR 65,75,000.", True),  # Indian grouping
        ("Worth ₹65.75 lakh.", True),
        ("Worth about INR 6.6 million.", True),
        ("Worth 6.58 million rupees.", True),
        ("Worth about INR 6.5 million.", False),
        ("Worth INR 6,575.", False),
        ("The **9** open opportunities close within the next 30 days.", True),
        ("The 9 open deals include O3.", True),
        ("1. Acme deal\n2. Beta deal", True),  # list numbers are not counts
        ("The win rate is 50% for the deals closed in 2026.", True),
    ],
)
def test_amount_and_count_formats(claim: str, shown: bool) -> None:
    sources = ['{"open_deals":9,"open_value":"6575000.00"}']
    answer = ground_deals(claim, question=QUESTION, scopes=[SCOPE], sources=sources, currency="INR")

    assert (claim in answer) is shown


def test_answers_that_are_not_about_deal_figures_are_unchanged() -> None:
    assert deal_counts("Call the customer about the deal.") == []
    for scopes in ([], [SCOPE]):
        answer = ground_deals(
            "Call them.", question="What next?", scopes=scopes, sources=[], currency="INR"
        )
        assert answer == "Call them."
