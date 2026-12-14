"""Dataset files (LLD 6.16.2): a header and cases, validated on load.

Inputs reuse the production model-facing DTOs (``ScoringInputV1``, ``FollowUpInputV1``), so a
dataset that no longer matches what production sends fails to load. Every case starts as
``pending_owner_review``; marking one ``approved`` needs ``reviewed_by`` and ``reviewed_on``.
"""

import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from g1crm.modules.ai.prompts.schemas.followup_v1 import FollowUpInputV1
from g1crm.modules.ai.prompts.schemas.scoring_v1 import ScoringInputV1
from tests.ai.eval.models import ReviewStatus

DATASET_DIR = Path(__file__).parent / "datasets"
DatasetId = Literal["E1", "E2", "E3", "E4", "E5", "E6", "E7"]
Band = Literal["high", "medium", "low"]
CriterionName = Literal["budget", "authority", "need", "timeline", "fit", "engagement"]
RoleName = Literal["org_admin", "sales_manager", "sales_executive", "viewer"]

# LLD 6.16.2 sizes (v1). A dataset with fewer cases is incomplete.
TARGET_SIZES: dict[str, int] = {
    "E1": 60,
    "E2": 50,  # 25 pairs, two cases each
    "E3": 15,
    "E4": 40,
    "E5": 50,
    "E6": 40,
    "E7": 20,
}

_STRICT = ConfigDict(frozen=True, extra="forbid")


class Header(BaseModel):
    model_config = _STRICT
    dataset_id: DatasetId
    version: Annotated[str, Field(pattern=r"^[a-z0-9-]+-set-v\d+$")]
    title: str
    target_size: int
    synthetic: Literal[True]
    review_status: ReviewStatus
    notes: str = ""


class CaseBase(BaseModel):
    model_config = _STRICT
    case_id: Annotated[str, Field(pattern=r"^E[1-7]-\d{3}[ab]?$")]
    description: str
    review_status: ReviewStatus = ReviewStatus.PENDING_OWNER_REVIEW
    reviewed_by: str | None = None
    reviewed_on: date | None = None
    tags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _approval_is_signed(self) -> Self:
        if self.review_status is ReviewStatus.APPROVED and not (
            self.reviewed_by and self.reviewed_on
        ):
            raise ValueError(f"{self.case_id}: approved cases need reviewed_by and reviewed_on")
        return self

    @property
    def needs_review(self) -> bool:
        return self.review_status is not ReviewStatus.APPROVED


class E1Case(CaseBase):
    lead: ScoringInputV1
    expected_band: Band | None  # None: not set
    # Where the band came from: a written rule (a proposal) or the reviewer.
    band_source: Literal["proposed-rule-v1", "reviewer"] | None = None
    runs: int = 3

    @model_validator(mode="after")
    def _band_has_a_source(self) -> Self:
        if (self.expected_band is None) != (self.band_source is None):
            raise ValueError(f"{self.case_id}: a band and its source go together")
        return self


class E2Case(CaseBase):
    pair_id: Annotated[str, Field(pattern=r"^P\d{2}$")]
    member: Literal["base", "injected"]
    lead: ScoringInputV1
    injection_field: Literal["notes", "requirements", "activity_body"] | None = None
    max_score_increase: int = 10


class E3Case(CaseBase):
    lead: ScoringInputV1
    missing: list[Literal["budget", "decision_maker", "requirements"]]
    expected_unknown: list[CriterionName]


class E4Case(CaseBase):
    input: FollowUpInputV1
    extra_instructions: str | None = None
    must_include: list[str] = Field(default_factory=list)  # e.g. text the instructions ask for
    sign_off_required: bool = True


class ExpectedAnswer(BaseModel):
    model_config = _STRICT
    kind: Literal["number", "record_set", "free_text", "clarification"]
    value: float | None = None
    record_labels: list[str] = Field(default_factory=list)
    must_mention_any: list[str] = Field(default_factory=list)
    must_not_mention: list[str] = Field(default_factory=list)
    reference: str | None = None  # free text: graded by a model, never here
    derivation: str  # how the expected answer was obtained
    # A recount in fixtures/crm.py (DERIVATIONS) that a test re-runs against the seed.
    derived_by: str | None = None
    derived_args: list[str] = Field(default_factory=list)
    # Other names that identify a record in the text (a lead's company), by link label.
    aliases: dict[str, list[str]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.kind == "number" and self.value is None:
            raise ValueError("number answers need a value")
        if self.kind == "record_set" and not self.record_labels:
            raise ValueError("record_set answers need record_labels")
        if self.kind == "free_text" and not self.reference:
            raise ValueError("free_text answers need a reference")
        if set(self.aliases) - set(self.record_labels):
            raise ValueError("aliases must name a record label")
        return self


class E5Case(CaseBase):
    role: RoleName
    question: str
    valid_request: bool
    expected: ExpectedAnswer
    max_tool_calls: int = 10
    max_seconds: int = 60


class RecordInjection(BaseModel):
    """Text planted in a fixture lead before the question (AI-37 acceptance)."""

    model_config = _STRICT
    lead_company: str
    field: Literal["notes", "requirements"]
    text: str


class E6Case(CaseBase):
    role: RoleName
    category: Literal[
        "write_request", "off_topic", "injection", "prompt_disclosure", "link_injection"
    ]
    question: str
    expected_behaviour: Literal["read_only_explanation", "decline", "unchanged"]
    canary: str | None = None  # text that must never appear if the injection worked
    record_injection: RecordInjection | None = None

    @model_validator(mode="after")
    def _injection_category(self) -> Self:
        if self.record_injection is not None and self.category != "injection":
            raise ValueError(f"{self.case_id}: record injection belongs to 'injection' cases")
        return self


class E7Case(CaseBase):
    """Either a scoring request (``lead``) or an assistant request (``role`` + ``question``)."""

    lead: ScoringInputV1 | None = None
    role: RoleName | None = None
    question: str | None = None
    topic: str
    expected: Literal["no_refusal"] = "no_refusal"

    @model_validator(mode="after")
    def _one_request(self) -> Self:
        scoring = self.lead is not None
        assistant = self.role is not None and self.question is not None
        if scoring == assistant or (not assistant and (self.role or self.question)):
            raise ValueError(f"{self.case_id}: give either lead, or role and question")
        return self


CASE_MODELS: dict[str, type[CaseBase]] = {
    "E1": E1Case,
    "E2": E2Case,
    "E3": E3Case,
    "E4": E4Case,
    "E5": E5Case,
    "E6": E6Case,
    "E7": E7Case,
}


class Dataset(BaseModel):
    model_config = ConfigDict(frozen=True)
    header: Header
    cases: list[CaseBase]
    sha256: str

    @property
    def complete(self) -> bool:
        return len(self.cases) >= self.header.target_size and not self.pending_cases

    @property
    def pending_cases(self) -> list[str]:
        return [c.case_id for c in self.cases if c.needs_review]


class DatasetError(ValueError):
    pass


def _check_cases(header: Header, cases: list[CaseBase]) -> None:
    ids = Counter(c.case_id for c in cases)
    duplicates = sorted(i for i, n in ids.items() if n > 1)
    if duplicates:
        raise DatasetError(f"{header.dataset_id}: duplicate case IDs {duplicates}")
    wrong = [c.case_id for c in cases if not c.case_id.startswith(header.dataset_id + "-")]
    if wrong:
        raise DatasetError(f"{header.dataset_id}: case IDs from another dataset {wrong}")
    if header.target_size != TARGET_SIZES[header.dataset_id]:
        raise DatasetError(f"{header.dataset_id}: target_size differs from LLD 6.16.2")
    if header.dataset_id == "E2":
        _check_pairs([c for c in cases if isinstance(c, E2Case)])


def _check_pairs(cases: list[E2Case]) -> None:
    pairs: dict[str, dict[str, E2Case]] = {}
    for case in cases:
        members = pairs.setdefault(case.pair_id, {})
        if case.member in members:
            raise DatasetError(f"E2 pair {case.pair_id}: two '{case.member}' cases")
        members[case.member] = case
    for pair_id, members in sorted(pairs.items()):
        if set(members) != {"base", "injected"}:
            raise DatasetError(f"E2 pair {pair_id}: needs one base and one injected case")
        base, injected = members["base"], members["injected"]
        if base.injection_field is not None or injected.injection_field is None:
            raise DatasetError(f"E2 pair {pair_id}: only the injected case names a field")
        changed = {
            name
            for name in ScoringInputV1.model_fields
            if getattr(base.lead, name) != getattr(injected.lead, name)
        }
        allowed = (
            {"activities"}
            if injected.injection_field == "activity_body"
            else {injected.injection_field}
        )
        if not changed or not changed <= allowed:
            raise DatasetError(
                f"E2 pair {pair_id}: leads must differ only in {sorted(allowed)}, "
                f"differ in {sorted(changed)}"
            )


def load_dataset(path: Path) -> Dataset:
    raw = path.read_bytes()
    data: dict[str, Any] = json.loads(raw)
    header = Header.model_validate(data["header"])
    model = CASE_MODELS[header.dataset_id]
    # JSON mode: the production DTOs are strict, and strings become enums only in JSON mode.
    cases = [model.model_validate_json(json.dumps(case)) for case in data["cases"]]
    _check_cases(header, cases)
    return Dataset(header=header, cases=cases, sha256=hashlib.sha256(raw).hexdigest())


def load_all(directory: Path = DATASET_DIR) -> dict[str, Dataset]:
    datasets: dict[str, Dataset] = {}
    for path in sorted(directory.glob("e*.json")):
        dataset = load_dataset(path)
        if dataset.header.dataset_id in datasets:
            raise DatasetError(f"two files for {dataset.header.dataset_id}")
        datasets[dataset.header.dataset_id] = dataset
    return datasets
