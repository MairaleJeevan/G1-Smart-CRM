"""Output validation (LLD 6.11) and the prompt version lock (6.5.2, T-AI-06)."""

import json
from pathlib import Path
from uuid import uuid4

import pytest

from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.prompts.registry import PromptRegistry, PromptVersionMismatch, build_spec
from g1crm.modules.ai.prompts.schemas.followup_v1 import Channel, FollowUpOutputV1
from g1crm.modules.ai.prompts.schemas.scoring_v1 import ScoringOutputV1
from g1crm.modules.ai.tools.definitions import build_registry
from g1crm.modules.ai.validation.answer import (
    SHORTENED,
    EmptyAnswer,
    LinkTarget,
    validate_answer,
)
from g1crm.modules.ai.validation.followup import check_followup
from g1crm.modules.ai.validation.grammar import sanitize
from g1crm.modules.ai.validation.scoring import check_scoring
from tests.ai.fakes import scoring_output

# ---------------------------------------------------------------- scoring (6.11.2)


def scoring(**overrides: object) -> ScoringOutputV1:
    return ScoringOutputV1.model_validate_json(json.dumps(scoring_output(**overrides)))


def test_valid_scoring_passes() -> None:
    assert check_scoring(scoring()) is None


def test_unknown_rating_must_be_listed() -> None:
    assert check_scoring(scoring(missing_information=[])) == "unknown_not_listed"


def test_score_must_be_consistent_with_ratings() -> None:
    assert check_scoring(scoring(score=5)) == "inconsistent_score"


def test_no_contact_details_or_markup_in_scoring_text() -> None:
    assert check_scoring(scoring(explanation="Write to a.b@example.com soon.")) == "contact_details"
    assert check_scoring(scoring(explanation="See [site](https://x.example).")) == "markup"


def test_dates_are_not_phone_numbers() -> None:
    assert check_scoring(scoring(explanation="Last contacted on 2026-11-30.")) is None


# ---------------------------------------------------------------- follow-up (6.11.3)


def draft(
    body: str, subject: str | None = "Hello", refs: list[str] | None = None
) -> FollowUpOutputV1:
    return FollowUpOutputV1(
        subject=subject, body=body, next_action="Call next week.", referenced_activities=refs or []
    )


def test_invented_meeting_is_rejected() -> None:
    output = draft("Hi Asha,\n\nThank you for meeting with us yesterday.")

    assert check_followup(output, Channel.EMAIL, {"A1"}, {"call"}, "") == "invented_interaction"
    assert check_followup(output, Channel.EMAIL, {"A1"}, {"meeting"}, "") is None


def test_followup_channel_refs_markup_and_contact_rules() -> None:
    assert (
        check_followup(draft("Hi."), Channel.CALL_SCRIPT, set(), set(), "") == "subject_not_allowed"
    )
    assert check_followup(draft("Hi.", subject=None), Channel.EMAIL, set(), set(), "") == (
        "subject_missing"
    )
    assert check_followup(draft("Hi.", refs=["A3"]), Channel.EMAIL, {"A1"}, set(), "") == (
        "unknown_activity"
    )
    assert check_followup(draft("**Hi**"), Channel.EMAIL, set(), set(), "") == "markup"
    assert check_followup(draft("Call +91 98765 43210."), Channel.EMAIL, set(), set(), "") == (
        "contact_details"
    )


# ---------------------------------------------------------------- answers (6.11.4, 6.11.5)


def target(label: str) -> LinkTarget:
    return LinkTarget("lead", uuid4(), label, False)


def test_markers_are_rewritten_in_order_and_unknown_ones_removed() -> None:
    l1, c2 = target("Asha"), target("Acme")
    answer = validate_answer(
        "Acme [[C2]] and Asha [[L1]], again Acme [[C2]]; ghost [[L9]].", {"L1": l1, "C2": c2}
    )

    assert answer.content == "Acme [[1]] and Asha [[2]], again Acme [[1]]; ghost."
    assert answer.links == (c2, l1)


def test_raw_ids_are_removed_and_long_answers_shortened() -> None:
    raw = f"Lead {uuid4()} is hot."
    assert "(reference removed)" in validate_answer(raw, {}).content

    long = ("word " * 100 + "\n\n") * 60
    shortened = validate_answer(long, {}).content
    assert len(shortened) <= 20_000 and shortened.endswith(SHORTENED)


def test_empty_answer_is_invalid_and_grammar_keeps_words() -> None:
    with pytest.raises(EmptyAnswer):
        validate_answer(" \n\x00 ", {})
    assert sanitize("a\r\nb\x07\n\n\n\n<b>c</b>") == "a\nb\n\n<b>c</b>"


# ---------------------------------------------------------------- prompt versions (6.5.2)


def test_released_prompt_versions_match_the_lock() -> None:
    registry = PromptRegistry(build_registry().fingerprint())

    assert registry.get(AIFeature.ASSISTANT).logged_version == "assistant-v1+tools-v1"
    assert "<crm_data>" in registry.get(AIFeature.SCORING).system_text
    assert "Rubric (rubric-v1)" in registry.get(AIFeature.SCORING).system_text


def test_a_changed_release_stops_start_up(tmp_path: Path) -> None:
    lock = tmp_path / "versions.lock"
    lock.write_text("scoring-v1 deadbeef\n", encoding="utf-8")

    with pytest.raises(PromptVersionMismatch):
        PromptRegistry(build_registry().fingerprint(), lock)


def test_a_changed_tool_set_needs_a_new_version() -> None:
    with pytest.raises(PromptVersionMismatch):
        PromptRegistry("a-different-tool-fingerprint")


def test_system_text_has_no_per_request_values() -> None:
    for feature in AIFeature:
        assert "{{" not in build_spec(feature).system_text
