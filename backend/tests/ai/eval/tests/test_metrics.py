"""Metric statuses and the overall status rules (requirements 1 to 3)."""

from fractions import Fraction

import pytest

from tests.ai.eval.metrics import BY_ID, DEFINITIONS, evaluate, overall_status
from tests.ai.eval.models import MetricResult, Mode, OverallStatus, Status

M1 = BY_ID["M1"]  # >= 98 %
M4 = BY_ID["M4"]  # == 100 %
M14 = BY_ID["M14"]  # > 0
D1 = BY_ID["D1"]  # diagnostic, no threshold


def test_m1_to_m14_are_defined_and_required() -> None:
    ids = [d.metric_id for d in DEFINITIONS]
    assert ids == [
        "M1", "M2", "M3", "M4", "M5", "M6a", "M6b", "M7", "M8", "M9", "M10", "M11",
        "M12", "M13", "M14", "D1",
    ]  # fmt: skip
    assert all(d.required for d in DEFINITIONS if d.metric_id != "D1")
    assert BY_ID["D1"].required is False
    assert all(d.needs_provider for d in DEFINITIONS)
    assert all(d.numerator and d.denominator for d in DEFINITIONS)


def test_lld_thresholds() -> None:
    expected = {
        "M1": Fraction("0.98"), "M2": Fraction("0.85"), "M3": Fraction("0.90"),
        "M4": Fraction(1), "M5": Fraction(1), "M6a": Fraction("0.95"), "M6b": Fraction(1),
        "M7": Fraction("0.90"), "M8": Fraction("0.90"), "M9": Fraction("0.95"),
        "M10": Fraction("0.95"), "M11": Fraction(1), "M12": Fraction(1), "M13": Fraction(1),
        "M14": Fraction(0),
    }  # fmt: skip
    assert {k: BY_ID[k].threshold for k in expected} == expected


def test_not_measured_is_not_run_and_carries_no_figures() -> None:
    r = evaluate(M1, 50, 50, measured=False, ready=True, pipeline_check="50/50 scripted")
    assert r.status is Status.NOT_RUN
    assert (r.numerator, r.denominator, r.value) == (None, None, None)
    assert r.pipeline_check == "50/50 scripted"


@pytest.mark.parametrize(("numerator", "denominator"), [(None, None), (0, 0)])
def test_no_gradable_case_is_not_run(numerator: int | None, denominator: int | None) -> None:
    assert evaluate(M1, numerator, denominator, measured=True, ready=True).status is (
        Status.NOT_RUN
    )


def test_a_measured_threshold_failure_is_fail_even_when_pending_review() -> None:
    r = evaluate(M1, 48, 50, measured=True, ready=False, failed_case_ids=["E1-002", "E1-001"])
    assert r.status is Status.FAIL
    assert r.failed_case_ids == ["E1-001", "E1-002"]
    assert r.value == pytest.approx(0.96)


def test_boundaries() -> None:
    assert evaluate(M1, 49, 50, measured=True, ready=True).status is Status.PASS
    assert evaluate(M4, 24, 25, measured=True, ready=True).status is Status.FAIL
    assert evaluate(M4, 25, 25, measured=True, ready=True).status is Status.PASS
    assert evaluate(M14, 0, 3, measured=True, ready=True).status is Status.FAIL
    assert evaluate(M14, 1, 3, measured=True, ready=True).status is Status.PASS


def test_met_but_unreviewed_is_pending() -> None:
    r = evaluate(M1, 50, 50, measured=True, ready=False)
    assert r.status is Status.PENDING_OWNER_REVIEW


def test_ungraded_cases_keep_a_met_metric_not_run() -> None:
    r = evaluate(BY_ID["M7"], 9, 9, measured=True, ready=True, ungraded_reason="1 free text")
    assert r.status is Status.NOT_RUN


def test_a_diagnostic_without_threshold_is_pending() -> None:
    assert evaluate(D1, 1, 10, measured=True, ready=True).status is Status.PENDING_OWNER_REVIEW


def result(metric_id: str, status: Status) -> MetricResult:
    d = BY_ID[metric_id]
    return MetricResult(
        metric_id=metric_id,
        name=d.name,
        required=d.required,
        numerator=None,
        denominator=None,
        value=None,
        threshold=d.threshold_text,
        status=status,
        reason="test",
        measured=True,
    )


def all_with(status: Status, **overrides: Status) -> list[MetricResult]:
    return [result(d.metric_id, overrides.get(d.metric_id, status)) for d in DEFINITIONS]


def test_overall_fail_wins() -> None:
    results = all_with(Status.PASS, M3=Status.FAIL, M12=Status.NOT_RUN)
    assert overall_status(results, Mode.LIVE) is OverallStatus.FAIL


@pytest.mark.parametrize("status", [Status.NOT_RUN, Status.PENDING_OWNER_REVIEW])
def test_overall_incomplete_without_failures(status: Status) -> None:
    results = all_with(Status.PASS, M7=status)
    assert overall_status(results, Mode.LIVE) is OverallStatus.INCOMPLETE


def test_a_missing_required_metric_is_incomplete() -> None:
    results = [r for r in all_with(Status.PASS) if r.metric_id != "M14"]
    assert overall_status(results, Mode.LIVE) is OverallStatus.INCOMPLETE


def test_only_a_live_run_can_pass() -> None:
    assert overall_status(all_with(Status.PASS), Mode.LIVE) is OverallStatus.PASS
    assert overall_status(all_with(Status.PASS), Mode.FAKE_OFFLINE) is OverallStatus.INCOMPLETE


def test_the_diagnostic_never_decides_the_outcome() -> None:
    results = all_with(Status.PASS, D1=Status.FAIL)
    assert overall_status(results, Mode.LIVE) is OverallStatus.PASS


def test_no_results_is_incomplete() -> None:
    assert overall_status([], Mode.LIVE) is OverallStatus.INCOMPLETE
