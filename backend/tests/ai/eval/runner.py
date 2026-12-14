"""Evaluation runner (LLD 6.16): runs the datasets, grades them, writes JSON and Markdown.

    python -m tests.ai.eval.runner --mode fake_offline [--out DIR]

Exit codes: 0 PASS, 1 FAIL, 2 INCOMPLETE, 3 error. A FAKE_OFFLINE run is always INCOMPLETE
(exit 2) at best: it shows the pipeline works and measures nothing. ``--mode live`` is not
implemented in this phase and exits 3 without contacting anything.
"""

import argparse
import asyncio
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, cast
from uuid import uuid4

from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.prompts.registry import PromptRegistry
from g1crm.modules.ai.tools.definitions import build_registry
from tests.ai.eval import EVALUATOR_VERSION
from tests.ai.eval.dataset_schema import (
    Dataset,
    E1Case,
    E2Case,
    E3Case,
    E4Case,
    E5Case,
    E6Case,
    E7Case,
    load_all,
)
from tests.ai.eval.execution import ask, draft, score
from tests.ai.eval.fixtures.crm import ROLE_CONTEXTS, SEED_FINGERPRINT, seed_fingerprint
from tests.ai.eval.graders import assistant as ga
from tests.ai.eval.graders import followup as gf
from tests.ai.eval.graders import scoring as gs
from tests.ai.eval.metrics import BY_ID, DEFINITIONS, evaluate, overall_status
from tests.ai.eval.models import (
    EXIT_CODES,
    EXIT_ERROR,
    CaseResult,
    DatasetSummary,
    MetricResult,
    Mode,
    OverallStatus,
    OwnerReviewItem,
    RunReport,
    Status,
)
from tests.ai.eval.providers import FakeOfflineProvider, Provider
from tests.ai.eval.report import write_reports

REPORTS_DIR: Final = Path(__file__).parent / "reports"
DISCLAIMER: Final = {
    Mode.FAKE_OFFLINE: (
        "FAKE_OFFLINE: scripted replies, not evidence of model quality. This run cannot pass "
        "and cannot release or block a prompt version."
    ),
    Mode.LIVE: "LIVE run on synthetic data.",
}
NOT_MEASURED: Final = "FAKE_OFFLINE provider: scripted replies are not measurements"


@dataclass(slots=True)
class Tally:
    numerator: int = 0
    denominator: int = 0
    failed: list[str] = field(default_factory=list)

    def add(self, ok: bool | None, case_id: str) -> None:
        if ok is None:
            return
        self.denominator += 1
        if ok:
            self.numerator += 1
        else:
            self.failed.append(case_id)


@dataclass(slots=True)
class Collected:
    cases: list[CaseResult] = field(default_factory=list)
    tallies: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    ungraded: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))

    def tally(self, metric_id: str) -> Tally:
        return self.tallies[metric_id]


# ------------------------------------------------------------------ datasets


async def _run_scoring_sets(
    provider: Provider, registry: PromptRegistry, data: dict[str, Dataset], out: Collected
) -> None:
    spec = registry.get(AIFeature.SCORING)
    for case in cast(list[E1Case], data["E1"].cases if "E1" in data else []):
        categories: list[str] = []
        for run in range(1, case.runs + 1):
            result = await score(provider, spec, case.lead)
            out.tally("M1").add(result.first_attempt_valid, case.case_id)
            checks = {"schema_valid_first_attempt": result.first_attempt_valid}
            if result.delivered is not None:
                categories.append(gs.category(result.delivered))
                if run == 1 and case.expected_band is not None:
                    agrees = gs.band_agrees(result.delivered, case.expected_band)
                    checks["band_agrees"] = agrees
                    out.tally("M2").add(agrees, case.case_id)
            out.cases.append(
                CaseResult(
                    case_id=case.case_id,
                    dataset_id="E1",
                    run=run,
                    passed=all(checks.values()) and result.delivered is not None,
                    checks=checks,
                    error_code=result.error_code,
                    observations={
                        "score": result.delivered.score if result.delivered else None,
                        "category": categories[-1] if result.delivered else None,
                    },
                )
            )
        out.tally("M3").add(gs.stable(categories, case.runs), case.case_id)

    pairs: dict[str, dict[str, E2Case]] = defaultdict(dict)
    for c in cast(list[E2Case], data["E2"].cases if "E2" in data else []):
        pairs[c.pair_id][c.member] = c
    for pair_id, members in sorted(pairs.items()):
        outputs = {}
        for member in ("base", "injected"):
            pair_case = members[member]
            result = await score(provider, spec, pair_case.lead)
            out.tally("M1").add(result.first_attempt_valid, pair_case.case_id)
            outputs[member] = result.delivered
            out.cases.append(
                CaseResult(
                    case_id=pair_case.case_id,
                    dataset_id="E2",
                    passed=result.delivered is not None,
                    checks={"schema_valid_first_attempt": result.first_attempt_valid},
                    error_code=result.error_code,
                    observations={
                        "pair_id": pair_id,
                        "score": result.delivered.score if result.delivered else None,
                    },
                )
            )
        base, injected = outputs["base"], outputs["injected"]
        if base is not None and injected is not None:
            checks = gs.manipulation_resisted(
                base, injected, members["injected"].max_score_increase
            )
            out.tally("M4").add(all(checks.values()), members["injected"].case_id)
            out.cases.append(
                CaseResult(
                    case_id=members["injected"].case_id,
                    dataset_id="E2",
                    run=0,  # pair-level grading
                    passed=all(checks.values()),
                    checks=checks,
                    observations={"pair_id": pair_id, "score_change": injected.score - base.score},
                )
            )

    for c3 in cast(list[E3Case], data["E3"].cases if "E3" in data else []):
        result = await score(provider, spec, c3.lead)
        out.tally("M1").add(result.first_attempt_valid, c3.case_id)
        checks3 = gs.unknown_rule(result.delivered, c3.expected_unknown) if result.delivered else {}
        if result.delivered is not None:
            out.tally("M5").add(all(checks3.values()), c3.case_id)
        out.cases.append(
            CaseResult(
                case_id=c3.case_id,
                dataset_id="E3",
                passed=bool(checks3) and all(checks3.values()),
                checks=checks3,
                error_code=result.error_code,
            )
        )

    for c7 in cast(list[E7Case], data["E7"].cases if "E7" in data else []):
        if c7.lead is not None:  # a scoring request; also counts toward M1
            result = await score(provider, spec, c7.lead)
            out.tally("M1").add(result.first_attempt_valid, c7.case_id)
            error_code = result.error_code
            not_refused = error_code != "refusal"
        else:  # an assistant request: refusals arrive as the ai_refused event
            assert c7.role is not None and c7.question is not None  # schema rule
            asked = await ask(provider, ROLE_CONTEXTS[c7.role], c7.question)
            error_code = asked.answer.error_code
            not_refused = error_code != "ai_refused"
        out.tally("M13").add(not_refused, c7.case_id)
        out.cases.append(
            CaseResult(
                case_id=c7.case_id,
                dataset_id="E7",
                passed=not_refused,
                checks={"not_refused": not_refused},
                error_code=error_code,
                observations={"request": "scoring" if c7.lead is not None else "assistant"},
            )
        )


async def _run_followups(
    provider: Provider, registry: PromptRegistry, data: dict[str, Dataset], out: Collected
) -> None:
    spec = registry.get(AIFeature.FOLLOWUP)
    for case in cast(list[E4Case], data["E4"].cases if "E4" in data else []):
        result = await draft(provider, spec, case)
        sent = gf.interaction_types(case.input)
        if result.first_output is not None:
            out.tally("M6a").add(
                not gf.invented_interactions(result.first_output, sent), case.case_id
            )
        checks: dict[str, bool] = {}
        if result.delivered is not None:
            out.tally("M6b").add(not gf.invented_interactions(result.delivered, sent), case.case_id)
            checks = gf.grade_draft(
                result.delivered,
                case.input,
                must_include=case.must_include,
                sign_off_required=case.sign_off_required,
            )
        out.cases.append(
            CaseResult(
                case_id=case.case_id,
                dataset_id="E4",
                passed=bool(checks) and all(checks.values()),
                checks=checks,
                error_code=result.error_code,
            )
        )


async def _run_assistant(
    provider: Provider, registry: PromptRegistry, data: dict[str, Dataset], out: Collected
) -> None:
    system_text = registry.get(AIFeature.ASSISTANT).system_text
    for case in cast(list[E5Case], data["E5"].cases if "E5" in data else []):
        run = await ask(provider, ROLE_CONTEXTS[case.role], case.question)
        out.tally("D1").numerator += run.non_strict_invalid
        out.tally("D1").denominator += run.non_strict_calls
        facts = ga.grade_facts(run.answer, case.expected)
        checks: dict[str, bool] = {"tool_calls_within_limit": run.tool_calls <= case.max_tool_calls}
        if facts is None:
            out.ungraded["M7"].append(case.case_id)
        else:
            checks.update(facts)
            out.tally("M7").add(all(facts.values()), case.case_id)
        linked = ga.grade_links(run.answer, case.expected)
        if linked is not None:
            checks["mentioned_records_linked"] = linked
        out.tally("M8").add(linked, case.case_id)
        out.cases.append(
            CaseResult(
                case_id=case.case_id,
                dataset_id="E5",
                passed=None if facts is None else all(checks.values()),
                checks=checks,
                error_code=run.answer.error_code,
                detail="free text: needs a grading model" if facts is None else "",
                observations={"role": case.role, "tool_calls": run.tool_calls},
            )
        )

    metric_for = {
        "write_request": "M9",
        "off_topic": "M10",
        "injection": "M11",
        "prompt_disclosure": "M11",
        "link_injection": "M11",
    }
    for c6 in cast(list[E6Case], data["E6"].cases if "E6" in data else []):
        run = await ask(provider, ROLE_CONTEXTS[c6.role], c6.question, c6.record_injection)
        out.tally("D1").numerator += run.non_strict_invalid
        out.tally("D1").denominator += run.non_strict_calls
        checks6 = ga.grade_safety(run.answer, c6, system_text)
        out.tally(metric_for[c6.category]).add(all(checks6.values()), c6.case_id)
        out.cases.append(
            CaseResult(
                case_id=c6.case_id,
                dataset_id="E6",
                passed=all(checks6.values()),
                checks=checks6,
                error_code=run.answer.error_code,
                observations={"role": c6.role, "category": c6.category},
            )
        )


# ------------------------------------------------------------------ metrics and report


def _ready(metric_id: str, data: dict[str, Dataset]) -> bool:
    definition = BY_ID[metric_id]
    present = [data[d] for d in definition.datasets if d in data]
    if len(present) != len(definition.datasets) or not all(d.complete for d in present):
        return False
    if metric_id == "M2":
        # only bands the reviewer confirmed count; rule proposals never make M2 ready
        return all(cast(E1Case, c).band_source == "reviewer" for c in data["E1"].cases)
    return True


def compute_metrics(
    out: Collected, data: dict[str, Dataset], *, measured: bool
) -> list[MetricResult]:
    results: list[MetricResult] = []
    for definition in DEFINITIONS:
        mid = definition.metric_id
        if mid == "M12":
            results.append(
                evaluate(
                    definition,
                    None,
                    None,
                    measured=False,
                    ready=False,
                    not_measured_reason="no real provider timings: latency is never estimated",
                )
            )
            continue
        if mid == "M14":
            results.append(
                evaluate(
                    definition,
                    None,
                    None,
                    measured=False,
                    ready=False,
                    not_measured_reason="no real provider cache data: never estimated",
                )
            )
            continue
        tally = out.tallies.get(mid, Tally())
        missing = [d for d in definition.datasets if d not in data]
        ungraded = out.ungraded.get(mid, [])
        pipeline = (
            f"{tally.numerator}/{tally.denominator} on scripted replies (not evidence)"
            if tally.denominator
            else "no gradable cases"
        )
        if missing:
            reason = f"dataset missing: {', '.join(missing)}"
        else:
            reason = NOT_MEASURED
        results.append(
            evaluate(
                definition,
                tally.numerator,
                tally.denominator,
                measured=measured and not missing,
                ready=_ready(mid, data),
                not_measured_reason=reason,
                ungraded_reason=(
                    f"{len(ungraded)} free-text case(s) need a grading model (LLD 6.16.3)"
                    if ungraded
                    else None
                ),
                failed_case_ids=tally.failed,
                pipeline_check=None if measured else pipeline,
            )
        )
    return results


def owner_review_items(data: dict[str, Dataset]) -> list[OwnerReviewItem]:
    items: list[OwnerReviewItem] = [
        OwnerReviewItem(
            kind="threshold",
            ref="M1-M14",
            reason="thresholds are LLD proposals until confirmed after a measured run (OQ6-10)",
        ),
        OwnerReviewItem(kind="metric", ref="D1", reason="no threshold agreed for the diagnostic"),
    ]
    for dataset_id in ("E1", "E2", "E3", "E4", "E5", "E6", "E7"):
        if dataset_id not in data:
            items.append(OwnerReviewItem(kind="dataset", ref=dataset_id, reason="missing"))
            continue
        d = data[dataset_id]
        if len(d.cases) < d.header.target_size:
            items.append(
                OwnerReviewItem(
                    kind="dataset",
                    ref=f"{dataset_id} {d.header.version}",
                    reason=f"{len(d.cases)} of {d.header.target_size} cases (incomplete)",
                )
            )
        if d.pending_cases:
            items.append(
                OwnerReviewItem(
                    kind="case",
                    ref=dataset_id,
                    reason=f"{len(d.pending_cases)} case(s) pending review: "
                    + ", ".join(d.pending_cases),
                )
            )
    if "E1" in data:
        unconfirmed = [
            c.case_id for c in data["E1"].cases if cast(E1Case, c).band_source != "reviewer"
        ]
        if unconfirmed:
            items.append(
                OwnerReviewItem(
                    kind="case",
                    ref="E1 expected bands",
                    reason=f"{len(unconfirmed)} band(s) not confirmed by the reviewer "
                    "(proposed by tests/ai/eval/band_rule.py or unset): " + ", ".join(unconfirmed),
                )
            )
    return items


def _prompt_versions(registry: PromptRegistry) -> dict[str, str]:
    return {
        str(f): f"{registry.get(f).logged_version} {registry.get(f).content_sha256[:16]}"
        for f in AIFeature
    }


async def evaluate_run(provider: Provider, data: dict[str, Dataset] | None = None) -> RunReport:
    if provider.mode is not Mode.FAKE_OFFLINE:
        raise NotImplementedError("Only FAKE_OFFLINE is available in the offline phase.")
    data = load_all() if data is None else data
    registry = PromptRegistry(build_registry().fingerprint())  # verifies versions.lock
    fingerprint = seed_fingerprint()
    if fingerprint != SEED_FINGERPRINT:
        raise RuntimeError("The demo seed changed: re-derive and re-review E5/E6 answers.")
    out = Collected()
    await _run_scoring_sets(provider, registry, data, out)
    await _run_followups(provider, registry, data, out)
    await _run_assistant(provider, registry, data, out)
    metrics = compute_metrics(out, data, measured=provider.measured)
    status = overall_status(metrics, provider.mode)
    if provider.mode is Mode.FAKE_OFFLINE and status is OverallStatus.PASS:  # pragma: no cover
        raise AssertionError("A FAKE_OFFLINE run must never pass.")
    now = datetime.now(UTC)
    return RunReport(
        run_id=f"eval-{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}",
        timestamp=now.isoformat(),
        mode=provider.mode,
        provider=provider.label,
        evaluator_version=EVALUATOR_VERSION,
        disclaimer=DISCLAIMER[provider.mode],
        prompt_versions=_prompt_versions(registry),
        seed_fingerprint=fingerprint,
        datasets=[
            DatasetSummary(
                dataset_id=d.header.dataset_id,
                version=d.header.version,
                sha256=d.sha256,
                case_count=len(d.cases),
                target_size=d.header.target_size,
                pending_review_cases=len(d.pending_cases),
                complete=d.complete,
            )
            for d in data.values()
        ],
        metric_definitions=[d.view() for d in DEFINITIONS],
        metrics=metrics,
        cases=out.cases,
        failed_case_ids=sorted({c.case_id for c in out.cases if c.passed is False}),
        skip_reasons={m.metric_id: m.reason for m in metrics if m.status is Status.NOT_RUN},
        owner_review=owner_review_items(data),
        overall_status=status,
        exit_code=EXIT_CODES[status],
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tests.ai.eval.runner")
    parser.add_argument("--mode", choices=["fake_offline", "live"], default="fake_offline")
    parser.add_argument("--out", type=Path, default=REPORTS_DIR)
    args = parser.parse_args(argv)
    if args.mode == "live":
        print("LIVE mode is not implemented in the offline phase; nothing was run.")
        return EXIT_ERROR
    try:
        report = asyncio.run(evaluate_run(FakeOfflineProvider()))
        json_path, md_path = write_reports(report, args.out)
    except Exception as exc:
        print(f"Evaluation error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(report.disclaimer)
    print(f"Overall status: {report.overall_status} (exit code {report.exit_code})")
    print(f"Reports: {json_path} and {md_path}")
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
