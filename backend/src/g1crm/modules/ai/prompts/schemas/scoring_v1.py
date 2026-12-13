"""Scoring input and output (LLD 6.6.2, 6.6.3)."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field

from g1crm.modules.ai.prompts.schemas import MODEL_FACING


class ActivityInput(BaseModel):
    """One activity sent to the model. ``ref`` is A1…An, never a database ID."""

    model_config = MODEL_FACING
    ref: str
    type: str
    date: str
    subject: str
    body_excerpt: str | None


class LinkedCustomerInput(BaseModel):
    model_config = MODEL_FACING
    industry: str | None
    company_size: str | None


class ScoringInputV1(BaseModel):
    """AI-03 fields only. No name, email, phone, owner or creator (T-AI-04)."""

    model_config = MODEL_FACING
    company_name: str | None
    job_title: str | None
    industry: str | None
    company_size: str | None
    source: str
    estimated_budget: str | None
    currency: str
    requirements: str | None
    timeline: str
    decision_maker: str
    status: str
    notes: str | None
    linked_customer: LinkedCustomerInput | None
    lead_age_days: int
    ideal_customer_profile: str | None
    activities: list[ActivityInput]


class Rating(StrEnum):
    STRONG = "strong"
    PARTIAL = "partial"
    WEAK = "weak"
    UNKNOWN = "unknown"


class CriterionResult(BaseModel):
    model_config = MODEL_FACING
    rating: Rating
    reason: str = Field(min_length=1, max_length=200)


class Criteria(BaseModel):
    """Exactly six by structure (D6-12)."""

    model_config = MODEL_FACING
    budget: CriterionResult
    authority: CriterionResult
    need: CriterionResult
    timeline: CriterionResult
    fit: CriterionResult
    engagement: CriterionResult


class ActionType(StrEnum):
    CALL = "call"
    EMAIL = "email"
    MEETING = "meeting"
    NURTURE = "nurture"
    DISQUALIFY = "disqualify"


class RecommendedAction(BaseModel):
    model_config = MODEL_FACING
    type: ActionType
    description: str = Field(min_length=1, max_length=300)


ShortItem = Annotated[str, Field(min_length=1, max_length=200)]


class ScoringOutputV1(BaseModel):
    model_config = MODEL_FACING
    score: int = Field(ge=0, le=100)
    criteria: Criteria
    explanation: str = Field(min_length=1, max_length=1000)
    positive_factors: list[ShortItem] = Field(max_length=5)
    negative_factors: list[ShortItem] = Field(max_length=5)
    missing_information: list[ShortItem] = Field(max_length=5)
    recommended_action: RecommendedAction
