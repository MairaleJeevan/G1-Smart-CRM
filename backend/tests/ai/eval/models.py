"""Statuses, per-case results, metric results and the run report."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Status(StrEnum):
    """Status of one metric."""

    PASS = "PASS"
    FAIL = "FAIL"
    NOT_RUN = "NOT_RUN"
    PENDING_OWNER_REVIEW = "PENDING_OWNER_REVIEW"


class OverallStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    INCOMPLETE = "INCOMPLETE"


class Mode(StrEnum):
    FAKE_OFFLINE = "FAKE_OFFLINE"
    LIVE = "LIVE"  # not implemented in the offline phase


class ReviewStatus(StrEnum):
    PENDING_OWNER_REVIEW = "pending_owner_review"
    APPROVED = "approved"


EXIT_CODES: dict[OverallStatus, int] = {
    OverallStatus.PASS: 0,
    OverallStatus.FAIL: 1,
    OverallStatus.INCOMPLETE: 2,
}
EXIT_ERROR = 3

_FROZEN = ConfigDict(frozen=True, extra="forbid")


class CaseResult(BaseModel):
    """What one case produced and how each check graded it. ``checks`` holds only
    deterministic checks; ``None`` in ``passed`` means the case could not be graded."""

    model_config = _FROZEN
    case_id: str
    dataset_id: str
    run: int = 1
    passed: bool | None
    checks: dict[str, bool] = Field(default_factory=dict)
    error_code: str | None = None
    detail: str = ""
    observations: dict[str, Any] = Field(default_factory=dict)


class MetricResult(BaseModel):
    model_config = _FROZEN
    metric_id: str
    name: str
    required: bool
    numerator: int | None
    denominator: int | None
    value: float | None
    threshold: str
    status: Status
    reason: str
    measured: bool
    failed_case_ids: list[str] = Field(default_factory=list)
    pipeline_check: str | None = None  # fake-mode arithmetic, never evidence


class MetricDefinitionView(BaseModel):
    model_config = _FROZEN
    metric_id: str
    name: str
    datasets: list[str]
    numerator: str
    denominator: str
    threshold: str
    required: bool
    needs_provider: bool
    source: str


class DatasetSummary(BaseModel):
    model_config = _FROZEN
    dataset_id: str
    version: str
    sha256: str
    case_count: int
    target_size: int
    pending_review_cases: int
    complete: bool


class OwnerReviewItem(BaseModel):
    model_config = _FROZEN
    kind: Literal["dataset", "case", "metric", "threshold"]
    ref: str
    reason: str


class RunReport(BaseModel):
    model_config = _FROZEN
    run_id: str
    timestamp: str
    mode: Mode
    provider: str
    evaluator_version: str
    disclaimer: str
    prompt_versions: dict[str, str]
    seed_fingerprint: str
    datasets: list[DatasetSummary]
    metric_definitions: list[MetricDefinitionView]
    metrics: list[MetricResult]
    cases: list[CaseResult]
    failed_case_ids: list[str]
    skip_reasons: dict[str, str]
    owner_review: list[OwnerReviewItem]
    overall_status: OverallStatus
    exit_code: int
