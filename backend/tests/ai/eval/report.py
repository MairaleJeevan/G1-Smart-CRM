"""JSON and Markdown reports. The Markdown repeats the JSON for people; the JSON is the record."""

from pathlib import Path

from tests.ai.eval.models import Mode, RunReport

FAKE_BANNER = (
    "> **FAKE_OFFLINE: not evidence of model quality.** Every reply came from a scripted fake "
    "provider. Figures under *pipeline check* only show that the evaluation pipeline runs; "
    "they measure nothing about the model. This run cannot pass and cannot release or block "
    "any prompt version."
)


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def to_markdown(report: RunReport) -> str:
    lines: list[str] = [f"# AI evaluation report: {report.run_id}", ""]
    if report.mode is Mode.FAKE_OFFLINE:
        lines += [FAKE_BANNER, ""]
    lines += [
        f"- Overall status: **{report.overall_status}** (exit code {report.exit_code})",
        f"- Mode: `{report.mode}`",
        f"- Provider: {report.provider}",
        f"- Timestamp (UTC): {report.timestamp}",
        f"- Evaluator version: {report.evaluator_version}",
        f"- Seed fingerprint: `{report.seed_fingerprint}`",
        "",
        "## Prompt versions",
        "",
        "| Feature | Version and content hash |",
        "|---|---|",
    ]
    lines += [f"| {k} | `{v}` |" for k, v in report.prompt_versions.items()]
    lines += [
        "",
        "## Datasets",
        "",
        "| Dataset | Version | Cases / target | Pending review | Complete | SHA-256 |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {d.dataset_id} | {d.version} | {d.case_count} / {d.target_size} | "
        f"{d.pending_review_cases} | {'yes' if d.complete else 'no'} | `{d.sha256[:12]}` |"
        for d in report.datasets
    ]
    lines += [
        "",
        "## Metrics",
        "",
        "| Metric | Required | Numerator / denominator | Value | Threshold | Status | Reason "
        "| Pipeline check |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for m in report.metrics:
        counts = f"{m.numerator} / {m.denominator}" if m.denominator is not None else "-"
        value = f"{m.value:.1%}" if m.value is not None else "-"
        lines.append(
            f"| {m.metric_id} {_cell(m.name)} | {'yes' if m.required else 'no'} | {counts} | "
            f"{value} | {_cell(m.threshold)} | **{m.status}** | {_cell(m.reason)} | "
            f"{_cell(m.pipeline_check or '-')} |"
        )
    lines += ["", "## Metric definitions", ""]
    lines += [
        f"- **{d.metric_id}** ({d.source}; datasets {', '.join(d.datasets)}): numerator = "
        f"{d.numerator}; denominator = {d.denominator}; threshold {d.threshold}."
        for d in report.metric_definitions
    ]
    lines += ["", "## Failed case IDs", ""]
    if report.mode is Mode.FAKE_OFFLINE:
        lines += [
            "Checks failed against scripted replies: pipeline output, not model failures.",
            "",
        ]
    lines += [f"- {i}" for i in report.failed_case_ids] or ["- none"]
    lines += ["", "## Skip reasons", ""]
    lines += [f"- {k}: {v}" for k, v in report.skip_reasons.items()] or ["- none"]
    lines += ["", "## Items for Project Owner review", ""]
    lines += [f"- [{o.kind}] {o.ref}: {o.reason}" for o in report.owner_review] or ["- none"]
    lines += [
        "",
        "## Cases",
        "",
        "| Case | Run | Graded | Failed checks | Error |",
        "|---|---|---|---|---|",
    ]
    for c in report.cases:
        failed = ", ".join(k for k, v in c.checks.items() if not v) or "-"
        graded = "not graded" if c.passed is None else ("pass" if c.passed else "fail")
        lines.append(f"| {c.case_id} | {c.run} | {graded} | {failed} | {c.error_code or '-'} |")
    return "\n".join(lines) + "\n"


def write_reports(report: RunReport, directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / f"{report.run_id}.json"
    md_path = directory / f"{report.run_id}.md"
    json_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    md_path.write_text(to_markdown(report), encoding="utf-8")
    return json_path, md_path
