"""Lead status and source value sets, and the status lifecycle (FRD 6.2, LEAD-06, LEAD-14).

The values are the database values of LLD 2.3.4.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Final

from g1crm.shared.errors import ErrorDetail, InvalidTransition, RecordReadOnly, ValidationFailed


class LeadStatus(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    QUALIFIED = "qualified"
    UNQUALIFIED = "unqualified"
    LOST = "lost"
    CONVERTED = "converted"


class LeadSource(StrEnum):
    WEBSITE = "website"
    REFERRAL = "referral"
    EVENT = "event"
    COLD_CALL = "cold_call"
    SOCIAL_MEDIA = "social_media"
    ADVERTISEMENT = "advertisement"
    IMPORT = "import"
    OTHER = "other"


class LeadTimeline(StrEnum):
    """FRD 3.5 ``timeline``: expected purchase timing. Default: Unknown."""

    WITHIN_1_MONTH = "within_1_month"
    ONE_TO_3_MONTHS = "1_3_months"
    THREE_TO_6_MONTHS = "3_6_months"
    OVER_6_MONTHS = "6_plus_months"
    UNKNOWN = "unknown"


class DecisionMaker(StrEnum):
    """FRD 3.5 ``decision_maker``. Default: Unknown."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class AIScoreStatus(StrEnum):
    """``leads.ai_score_status`` (LLD 2.3.4; AI-01, AI-10, AI-12)."""

    NOT_SCORED = "not_scored"
    SCORING = "scoring"
    SCORED = "scored"
    FAILED = "failed"
    LIMIT_REACHED = "limit_reached"
    AI_DISABLED = "ai_disabled"


# FRD 6.2. Qualified → Converted happens only through conversion (LEAD-10), never through a
# plain status change, so it is not listed here.
STATUS_CHANGES: Final[Mapping[LeadStatus, frozenset[LeadStatus]]] = {
    LeadStatus.NEW: frozenset({LeadStatus.CONTACTED, LeadStatus.UNQUALIFIED, LeadStatus.LOST}),
    LeadStatus.CONTACTED: frozenset(
        {LeadStatus.QUALIFIED, LeadStatus.UNQUALIFIED, LeadStatus.LOST}
    ),
    LeadStatus.QUALIFIED: frozenset(
        {LeadStatus.CONTACTED, LeadStatus.UNQUALIFIED, LeadStatus.LOST}
    ),
    LeadStatus.UNQUALIFIED: frozenset({LeadStatus.CONTACTED}),
    LeadStatus.LOST: frozenset({LeadStatus.CONTACTED}),
    LeadStatus.CONVERTED: frozenset(),  # final (LEAD-14)
}

LOST_REASON_FIELD: Final = "body.lost_reason"


def check_status_change(current: LeadStatus, target: LeadStatus, lost_reason: str | None) -> None:
    """Raise unless ``current → target`` is an allowed plain status change."""
    if current is LeadStatus.CONVERTED:
        raise RecordReadOnly("A converted lead is read-only.")
    if target not in STATUS_CHANGES[current]:
        raise InvalidTransition("This status change is not allowed.")
    if target is LeadStatus.LOST and not lost_reason:
        raise ValidationFailed(
            "A lost lead needs a reason.",
            details=[
                ErrorDetail(LOST_REASON_FIELD, "lost_reason_required", "Enter a lost reason.")
            ],
        )
