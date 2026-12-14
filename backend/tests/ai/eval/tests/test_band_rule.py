"""The written band rule (proposed-rule-v1) on hand-built leads."""

import json
from typing import Any

from g1crm.modules.ai.prompts.schemas.scoring_v1 import Rating, ScoringInputV1
from tests.ai.eval import band_rule as rule


def activity(ref: str, kind: str) -> dict[str, Any]:
    return {"ref": ref, "type": kind, "date": "2026-12-10", "subject": kind, "body_excerpt": None}


def lead(**overrides: Any) -> ScoringInputV1:
    value: dict[str, Any] = {
        "company_name": "Test (synthetic)", "job_title": "CEO", "industry": "Retail",
        "company_size": "51-200", "source": "website", "estimated_budget": "500000.00",
        "currency": "INR", "requirements": "x" * 80, "timeline": "within_1_month",
        "decision_maker": "yes", "status": "qualified", "notes": None, "linked_customer": None,
        "lead_age_days": 3, "ideal_customer_profile": None,
        "activities": [activity("A1", "meeting"), activity("A2", "call")],
    }  # fmt: skip
    value.update(overrides)
    return ScoringInputV1.model_validate_json(json.dumps(value))


def test_a_strong_lead_without_a_profile_is_high() -> None:
    r = rule.ratings(lead())
    assert r["fit"] is Rating.UNKNOWN  # no ideal customer profile exists (G6-4)
    assert [r[k] for k in ("budget", "authority", "need", "timeline", "engagement")] == [
        Rating.STRONG
    ] * 5
    assert rule.proposed_band(lead()) == "high"


def test_unknowns_follow_the_rubric() -> None:
    r = rule.ratings(
        lead(estimated_budget=None, requirements=None, timeline="unknown", activities=[],
             decision_maker="unknown", job_title=None)
    )  # fmt: skip
    assert set(r.values()) == {Rating.UNKNOWN}
    assert rule.proposed_band(lead(estimated_budget=None, requirements=None,
                                   timeline="unknown", activities=[], decision_maker="unknown",
                                   job_title=None)) == "low"  # fmt: skip


def test_partial_and_weak_readings() -> None:
    assert rule.budget(lead(estimated_budget="40000.00")) is Rating.PARTIAL
    assert rule.authority(lead(decision_maker="no", job_title="Intern")) is Rating.WEAK
    assert rule.authority(lead(decision_maker="unknown", job_title="Director")) is Rating.PARTIAL
    assert rule.need(lead(requirements="Some software.")) is Rating.PARTIAL
    assert rule.timeline(lead(timeline="3_6_months")) is Rating.PARTIAL
    assert rule.timeline(lead(timeline="6_plus_months")) is Rating.WEAK
    one_email = [{"ref": "A1", "type": "email", "date": "2026-12-10", "subject": "Hi",
                  "body_excerpt": None}]  # fmt: skip
    assert rule.engagement(lead(activities=one_email)) is Rating.PARTIAL


def test_the_score_uses_the_production_points() -> None:
    # five strong (100) and fit unknown (20): (500 + 20) / 6
    assert rule.proposed_score(lead()) == (500 + 20) / 6
