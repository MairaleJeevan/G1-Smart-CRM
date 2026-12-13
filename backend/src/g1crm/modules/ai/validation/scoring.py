"""Scoring rules the schema cannot express (LLD 6.11.2). Returns the failed rule, or None."""

from typing import Final

from g1crm.modules.ai.prompts.schemas.scoring_v1 import Rating, ScoringOutputV1
from g1crm.modules.ai.validation.text_rules import contact_details_in, markup_in

POINTS: Final = {Rating.STRONG: 100, Rating.PARTIAL: 60, Rating.WEAK: 20, Rating.UNKNOWN: 20}
TOLERANCE: Final = 30  # D6-13; tuned by evaluation (OQ6-4)


def _texts(output: ScoringOutputV1) -> list[str]:
    criteria = output.criteria
    reasons = [
        c.reason
        for c in (
            criteria.budget,
            criteria.authority,
            criteria.need,
            criteria.timeline,
            criteria.fit,
            criteria.engagement,
        )
    ]
    return [
        *reasons,
        output.explanation,
        *output.positive_factors,
        *output.negative_factors,
        *output.missing_information,
        output.recommended_action.description,
    ]


def expected_score(output: ScoringOutputV1) -> float:
    c = output.criteria
    ratings = (c.budget, c.authority, c.need, c.timeline, c.fit, c.engagement)
    return sum(POINTS[r.rating] for r in ratings) / len(ratings)


def check_scoring(output: ScoringOutputV1) -> str | None:
    c = output.criteria
    ratings = (c.budget, c.authority, c.need, c.timeline, c.fit, c.engagement)
    if any(r.rating is Rating.UNKNOWN for r in ratings) and not output.missing_information:
        return "unknown_not_listed"  # rule 4
    if abs(output.score - expected_score(output)) > TOLERANCE:
        return "inconsistent_score"  # rule 5
    texts = _texts(output)
    if any(contact_details_in(t) for t in texts):
        return "contact_details"  # rule 6
    if any(markup_in(t) for t in texts):
        return "markup"  # rule 7
    return None
