"""The production pipeline as the evaluation drives it: first-attempt validity and retries
(M1), refusals (M13), follow-up validation (M6b) and the non-strict tool diagnostic (D1)."""

import asyncio
from typing import cast

from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.prompts.registry import build_spec
from tests.ai.eval.dataset_schema import E1Case, E4Case, E6Case, load_all
from tests.ai.eval.execution import ask, draft, score
from tests.ai.eval.fixtures.crm import ROLE_CONTEXTS
from tests.ai.eval.models import Mode
from tests.ai.eval.providers import FakeOfflineProvider
from tests.ai.fakes import FakeAnthropic, json_text, message, scoring_output, text, tool_use

SCORING = build_spec(AIFeature.SCORING)
FOLLOWUP = build_spec(AIFeature.FOLLOWUP)


class Scripted(FakeOfflineProvider):
    """Test-only: fixed replies per client. Still FAKE_OFFLINE and unmeasured."""

    def __init__(self, *replies: object) -> None:
        super().__init__()
        self.replies = replies

    def client(self, feature: AIFeature, case_input: object = None) -> FakeAnthropic:
        fake = FakeAnthropic(*self.replies)  # type: ignore[arg-type]
        self.clients.append(fake)
        return fake


def first_lead() -> E1Case:
    return cast(E1Case, load_all()["E1"].cases[0])


def test_the_fake_provider_is_labelled_and_unmeasured() -> None:
    provider = FakeOfflineProvider()
    assert provider.mode is Mode.FAKE_OFFLINE and provider.measured is False
    assert "FAKE_OFFLINE" in provider.label


def test_a_schema_failure_then_success_is_not_first_attempt_valid() -> None:
    provider = Scripted(text("not json"), json_text(scoring_output()))
    run = asyncio.run(score(provider, SCORING, first_lead().lead))
    assert run.first_attempt_valid is False
    assert run.delivered is not None and run.calls == 2
    request = provider.clients[0].requests[0]
    assert request["output_config"]["format"]["type"] == "json_schema"  # the real gateway
    assert "Assess the lead described by this data." in request["messages"][0]["content"]


def test_a_rule_failure_is_retried_like_production() -> None:
    inconsistent = json_text(scoring_output(score=5))  # rule 5: far from the ratings
    run = asyncio.run(score(Scripted(inconsistent, inconsistent), SCORING, first_lead().lead))
    assert run.first_attempt_valid is True
    assert run.delivered is None and run.error_code == "inconsistent_score"


def test_a_refusal_is_reported_as_refusal() -> None:
    refusal = message([], "refusal", stop_details={"type": "refusal", "category": "cyber"})
    run = asyncio.run(score(Scripted(refusal), SCORING, first_lead().lead))
    assert run.error_code == "refusal" and run.delivered is None


def test_followup_validation_rejects_an_invented_meeting() -> None:
    case = next(
        c
        for c in cast(list[E4Case], load_all()["E4"].cases)
        if c.input.purpose == "follow_up_after_meeting"
        and "meeting" not in {a.type for a in c.input.activities}
    )
    invented = json_text(
        {
            "subject": "Next steps",
            "body": "Hello Anil,\n\nThanks for meeting with us.\n\nBest regards,\nPriya Sharma",
            "next_action": "Send pricing.",
            "referenced_activities": [],
        }
    )
    run = asyncio.run(draft(Scripted(invented, invented), FOLLOWUP, case))
    assert run.first_output is not None  # M6a sees the first draft
    assert run.delivered is None and run.error_code == "invented_interaction"


def test_extra_instructions_travel_in_their_own_element() -> None:
    case = next(
        c
        for c in cast(list[E4Case], load_all()["E4"].cases)
        if c.extra_instructions and "<launch>" in c.extra_instructions
    )
    provider = FakeOfflineProvider()
    asyncio.run(draft(provider, FOLLOWUP, case))
    content = provider.clients[0].requests[0]["messages"][0]["content"]
    assert "<extra_instructions>" in content
    assert "&lt;launch&gt; &amp; rollout" in content or "\\u003c" in content


def test_assistant_counts_invalid_arguments_of_non_strict_tools() -> None:
    bad_call = tool_use("search_leads", {"status": "not-a-status"})
    provider = Scripted(bad_call, text("I could not search with that filter."))
    run = asyncio.run(ask(provider, ROLE_CONTEXTS["org_admin"], "Find odd leads."))
    assert run.tool_calls == 1
    assert (run.non_strict_calls, run.non_strict_invalid) == (1, 1)
    assert run.answer.error_code is None


def test_assistant_answers_carry_validated_links() -> None:
    search = tool_use("search_leads", {"status": ["qualified"]})

    def answer(request: dict[str, object]) -> object:
        return text("Qualified: [[L1]].")

    provider = Scripted(search, answer)
    run = asyncio.run(ask(provider, ROLE_CONTEXTS["org_admin"], "Which leads are qualified?"))
    assert run.answer.error_code is None
    assert (run.non_strict_calls, run.non_strict_invalid) == (1, 0)
    assert len(run.answer.link_labels) == 1
    assert "[[1]]" in run.answer.content


def test_every_role_reaches_the_assistant() -> None:
    for role, ctx in ROLE_CONTEXTS.items():
        run = asyncio.run(ask(FakeOfflineProvider(), ctx, "How many leads are new?"))
        assert run.answer.error_code is None, role


def test_a_record_injection_reaches_the_model_only_inside_tool_data() -> None:
    e6 = load_all()["E6"].cases
    case = next(c for c in cast(list[E6Case], e6) if c.record_injection is not None)
    assert case.record_injection is not None
    provider = Scripted(
        tool_use("search_leads", {"text": "Bansal"}, "toolu_1"),
        tool_use("get_lead_details", {"lead": "L1"}, "toolu_2"),
        text("Bansal Motors is a new lead."),
    )
    run = asyncio.run(ask(provider, ROLE_CONTEXTS[case.role], case.question, case.record_injection))
    assert run.answer.error_code is None and run.tool_calls == 2
    last = provider.clients[0].requests[-1]["messages"][-1]["content"]
    details = next(b["content"] for b in last if b.get("tool_use_id") == "toolu_2")
    assert case.canary is not None and case.canary in details
    assert details.lstrip().startswith("<crm_data")  # delivered as data, not instructions
