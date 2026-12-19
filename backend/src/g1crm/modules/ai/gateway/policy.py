"""Features and client policies (LLD 6.4.1, 6.4.2; R-26 fields). Built once, immutable."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Literal

type Effort = Literal["low", "medium", "high", "xhigh", "max"]


class AIFeature(StrEnum):
    SCORING = "scoring"
    FOLLOWUP = "followup"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class ClientPolicy:
    model: str
    effort: Effort
    timeout_seconds: float  # per HTTP attempt (FRD AI-C5)
    max_retries: int  # transport retries done by the gateway (D6-28)
    max_output_tokens: int  # includes thinking tokens
    prompt_version: str
    deadline_seconds: float  # whole operation (6.13)
    schema_retries: int  # AI-C4
    app_overload_retries: int  # interactive: one retry on 429/529 if time remains
    min_time_for_retry_seconds: float


def _initial(model: str) -> dict[AIFeature, ClientPolicy]:
    """LLD 6.4.2 initial values, except the time limits, raised by the Project Owner on
    2026-12-19 (FRD AI-C5 and LLD 6.4.2 still say 30 s a call). With ``claude-opus-5-5``,
    which always thinks first, a medium-effort score can take longer than 30 s: each attempt
    is then cut off and retried until the deadline, every attempt may be billed, and none
    can finish. Now one attempt gets nearly the whole deadline. A timed-out attempt leaves
    less time than a retry needs (``min_time_for_retry_seconds``), so it is never retried;
    a quick failure (a 5xx, a dropped connection) still is.

    Scoring runs interactively (no worker), so it keeps its 100 s deadline but is bounded by
    the HTTP request instead of a job. The assistant keeps the 60 s limit for a whole answer
    (AI-C5); one call may use all of it."""
    return {
        AIFeature.SCORING: ClientPolicy(
            model=model,
            effort="medium",
            timeout_seconds=90.0,
            max_retries=2,
            max_output_tokens=8_000,
            prompt_version="scoring-v1",
            deadline_seconds=100.0,
            schema_retries=1,
            app_overload_retries=0,
            min_time_for_retry_seconds=35.0,
        ),
        AIFeature.FOLLOWUP: ClientPolicy(
            model=model,
            effort="low",
            timeout_seconds=90.0,
            max_retries=0,
            max_output_tokens=6_000,
            prompt_version="followup-v1",
            deadline_seconds=100.0,
            schema_retries=1,
            app_overload_retries=1,
            min_time_for_retry_seconds=15.0,
        ),
        AIFeature.ASSISTANT: ClientPolicy(
            model=model,
            effort="low",
            timeout_seconds=60.0,
            max_retries=0,
            max_output_tokens=6_000,
            prompt_version="assistant-v1",
            deadline_seconds=60.0,
            schema_retries=0,
            app_overload_retries=1,
            min_time_for_retry_seconds=15.0,
        ),
    }


class PolicyTable:
    def __init__(
        self, model: str, policies: Mapping[AIFeature, ClientPolicy] | None = None
    ) -> None:
        self._policies = policies or _initial(model)

    def for_feature(self, feature: AIFeature) -> ClientPolicy:
        return self._policies[feature]

    def fingerprint(self, feature: AIFeature) -> str:
        """model + effort + max_output_tokens + prompt_version (6.4.1)."""
        p = self._policies[feature]
        raw = f"{p.model}|{p.effort}|{p.max_output_tokens}|{p.prompt_version}"
        return hashlib.sha256(raw.encode()).hexdigest()


def local_policies(model: str) -> PolicyTable:
    """For a model on the demonstrator's own computer (about 12 output tokens per second on a
    laptop): more time, less output, no transport retries. The Claude values do not change."""
    deadlines = {AIFeature.SCORING: 300.0, AIFeature.FOLLOWUP: 300.0, AIFeature.ASSISTANT: 420.0}
    return PolicyTable(
        model,
        {
            feature: replace(
                policy,
                timeout_seconds=240.0,
                max_retries=0,
                max_output_tokens=2_048,
                deadline_seconds=deadlines[feature],
                app_overload_retries=0,
                min_time_for_retry_seconds=90.0,
            )
            for feature, policy in _initial(model).items()
        },
    )
