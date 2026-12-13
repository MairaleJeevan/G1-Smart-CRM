"""Follow-up input and output (LLD 6.6.4; FRD AI-22)."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field

from g1crm.modules.ai.prompts.schemas import MODEL_FACING
from g1crm.modules.ai.prompts.schemas.scoring_v1 import ActivityInput


class Channel(StrEnum):
    EMAIL = "email"
    CALL_SCRIPT = "call_script"


class Purpose(StrEnum):
    INTRODUCTION = "introduction"
    FOLLOW_UP_AFTER_MEETING = "follow_up_after_meeting"
    RE_ENGAGEMENT = "re_engagement"
    PROPOSAL_FOLLOW_UP = "proposal_follow_up"
    CUSTOM = "custom"


class Tone(StrEnum):
    FORMAL = "formal"
    FRIENDLY = "friendly"
    CONCISE = "concise"


class FollowUpInputV1(BaseModel):
    """No lead email, phone, last name or owner. ``extra_instructions`` is not here: it is the
    salesperson's own text and travels in its own element (D6-42)."""

    model_config = MODEL_FACING
    first_name: str
    job_title: str | None
    company_name: str | None
    industry: str | None
    requirements: str | None
    status: str
    latest_score_explanation: str | None
    activities: list[ActivityInput]
    channel: Channel
    purpose: Purpose
    tone: Tone
    language: str
    sender_name: str
    organization_name: str | None


class FollowUpOutputV1(BaseModel):
    model_config = MODEL_FACING
    subject: str | None = Field(max_length=150)  # email: required; call script: null
    body: str = Field(min_length=1, max_length=3000)
    next_action: str = Field(min_length=1, max_length=300)
    referenced_activities: list[Annotated[str, Field(pattern=r"^A[1-5]$")]] = Field(max_length=5)
