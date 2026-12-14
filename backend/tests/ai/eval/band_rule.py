"""Proposed E1 bands (rule ``proposed-rule-v1``): a written, deterministic reading of rubric-v1.

The Project Owner chose (2026-12-14) to have bands proposed by a rule and reviewed by them.
These are proposals: every E1 case stays ``pending_owner_review`` and ``band_source`` records
that the band came from this rule, not from a reviewer.

Each criterion is rated from the lead's input fields as rubric-v1 describes it. The score is the
production consistency target (``validation.scoring.expected_score``: strong 100, partial 60,
weak 20, unknown 20, averaged over the six criteria), and the band is the production category
(high >= 70, medium >= 40, otherwise low). The rubric leaves "typical deal" and "senior role"
open; this rule fixes them as written below, and the reviewer may disagree.
"""

from decimal import Decimal
from typing import Final

from g1crm.modules.ai.prompts.schemas.scoring_v1 import Rating, ScoringInputV1
from g1crm.modules.ai.service.impl import category_of
from g1crm.modules.ai.validation.scoring import POINTS

RULE_VERSION: Final = "proposed-rule-v1"
LOW_BUDGET: Final = Decimal("100000")  # below this a stated budget is "low" (partial)
SENIOR: Final = ("managing director", "ceo", "owner", "director", "founder", "president")
VAGUE_CHARS: Final = 60  # shorter requirements are "general interest" (partial)


def budget(lead: ScoringInputV1) -> Rating:
    if lead.estimated_budget is None:
        return Rating.UNKNOWN
    return Rating.PARTIAL if Decimal(lead.estimated_budget) < LOW_BUDGET else Rating.STRONG


def authority(lead: ScoringInputV1) -> Rating:
    senior = any(s in (lead.job_title or "").lower() for s in SENIOR)
    if lead.decision_maker == "yes" or (senior and lead.decision_maker != "no"):
        return Rating.STRONG if lead.decision_maker == "yes" else Rating.PARTIAL
    if lead.decision_maker == "no":
        return Rating.WEAK
    return Rating.PARTIAL if lead.job_title else Rating.UNKNOWN  # an influencer role


def need(lead: ScoringInputV1) -> Rating:
    text = " ".join(t for t in (lead.requirements, lead.notes) if t).strip()
    if not text:
        return Rating.UNKNOWN
    return Rating.STRONG if len(text) >= VAGUE_CHARS else Rating.PARTIAL


def timeline(lead: ScoringInputV1) -> Rating:
    if lead.timeline == "within_1_month":
        return Rating.STRONG
    if lead.timeline in ("1_3_months", "3_6_months"):
        return Rating.PARTIAL
    if lead.timeline == "6_plus_months":
        return Rating.WEAK
    return Rating.PARTIAL if lead.activities else Rating.UNKNOWN


def fit(lead: ScoringInputV1) -> Rating:
    # rubric-v1: unknown when there is no ideal customer profile (none exists yet, G6-4)
    return Rating.UNKNOWN if lead.ideal_customer_profile is None else Rating.PARTIAL


def engagement(lead: ScoringInputV1) -> Rating:
    meetings_or_calls = sum(1 for a in lead.activities if a.type in ("meeting", "call"))
    if meetings_or_calls >= 2:
        return Rating.STRONG
    return Rating.PARTIAL if lead.activities else Rating.UNKNOWN


CRITERIA: Final = (budget, authority, need, timeline, fit, engagement)


def ratings(lead: ScoringInputV1) -> dict[str, Rating]:
    return {rule.__name__: rule(lead) for rule in CRITERIA}


def proposed_score(lead: ScoringInputV1) -> float:
    values = ratings(lead).values()
    return sum(POINTS[r] for r in values) / len(CRITERIA)


def proposed_band(lead: ScoringInputV1) -> str:
    return category_of(round(proposed_score(lead)))
