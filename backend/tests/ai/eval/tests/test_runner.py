"""A full FAKE_OFFLINE run: never PASS, never figures from fakes, reports written, exit codes,
and no network, real client, settings or ``.env`` access along the way."""

import asyncio
import builtins
import io
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest

from tests.ai.eval import runner
from tests.ai.eval.dataset_schema import E1Case, E7Case, load_all
from tests.ai.eval.metrics import DEFINITIONS
from tests.ai.eval.models import EXIT_ERROR, Mode, OverallStatus, RunReport, Status
from tests.ai.eval.providers import FakeOfflineProvider
from tests.ai.eval.report import FAKE_BANNER, to_markdown, write_reports
from tests.ai.eval.tests.conftest import install_guards


@pytest.fixture(scope="module")
def run() -> Iterator[tuple[RunReport, list[str], list[str]]]:
    attempts: list[str] = []
    opened: list[str] = []
    real_open = io.open

    def recording_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        install_guards(mp, attempts)
        mp.setattr(io, "open", recording_open)
        mp.setattr(builtins, "open", recording_open)
        report = asyncio.run(runner.evaluate_run(FakeOfflineProvider()))
    yield report, attempts, opened


def test_fake_run_is_incomplete_never_pass(run: tuple[RunReport, list[str], list[str]]) -> None:
    report, _, _ = run
    assert report.mode is Mode.FAKE_OFFLINE
    assert report.overall_status is OverallStatus.INCOMPLETE
    assert report.exit_code == 2
    assert "FAKE_OFFLINE" in report.provider and "not evidence" in report.disclaimer


def test_every_metric_is_not_run_without_figures(
    run: tuple[RunReport, list[str], list[str]],
) -> None:
    report, _, _ = run
    assert [m.metric_id for m in report.metrics] == [d.metric_id for d in DEFINITIONS]
    for m in report.metrics:
        assert m.status is Status.NOT_RUN, m
        assert m.measured is False
        assert (m.numerator, m.denominator, m.value) == (None, None, None)
        assert m.failed_case_ids == []


def test_latency_and_cache_are_never_estimated(
    run: tuple[RunReport, list[str], list[str]],
) -> None:
    report, _, _ = run
    by_id = {m.metric_id: m for m in report.metrics}
    for metric_id in ("M12", "M14"):
        assert by_id[metric_id].pipeline_check is None
        assert "never estimated" in by_id[metric_id].reason
    assert set(report.skip_reasons) == {m.metric_id for m in report.metrics}


def test_the_pipeline_ran_every_case(run: tuple[RunReport, list[str], list[str]]) -> None:
    report, _, _ = run
    data = load_all()
    assert {c.case_id for c in report.cases} == {c.case_id for d in data.values() for c in d.cases}
    e1 = cast(list[E1Case], data["E1"].cases)
    assert len([c for c in report.cases if c.dataset_id == "E1"]) == sum(c.runs for c in e1)
    scoring_calls = (
        sum(c.runs for c in e1)
        + len(data["E2"].cases)
        + len(data["E3"].cases)
        + sum(1 for c in cast(list[E7Case], data["E7"].cases) if c.lead is not None)
    )
    by_id = {m.metric_id: m for m in report.metrics}
    assert by_id["M1"].pipeline_check == (
        f"{scoring_calls}/{scoring_calls} on scripted replies (not evidence)"
    )
    assert by_id["M7"].reason.startswith("FAKE_OFFLINE")
    e7 = {c.case_id: c.observations["request"] for c in report.cases if c.dataset_id == "E7"}
    assert sorted(e7.values()).count("assistant") == 6


def test_report_contents(run: tuple[RunReport, list[str], list[str]]) -> None:
    report, _, _ = run
    assert report.run_id.startswith("eval-")
    assert report.evaluator_version
    assert set(report.prompt_versions) == {"scoring", "followup", "assistant"}
    assert report.prompt_versions["assistant"].startswith("assistant-v1+tools-v1 ")
    assert {d.dataset_id for d in report.datasets} == {f"E{i}" for i in range(1, 8)}
    assert all(not d.complete for d in report.datasets)
    assert len(report.metric_definitions) == len(DEFINITIONS)
    refs = {o.ref for o in report.owner_review}
    assert {"M1-M14", "D1", "E1 expected bands"} <= refs
    # full size, so no dataset is short; every case still awaits review
    assert not any(o.kind == "dataset" for o in report.owner_review)
    pending = [o for o in report.owner_review if o.kind == "case" and o.ref.startswith("E")]
    assert {o.ref for o in pending} >= {f"E{i}" for i in range(1, 8)}


def test_no_network_client_settings_or_env_file(
    run: tuple[RunReport, list[str], list[str]],
) -> None:
    _, attempts, opened = run
    assert attempts == []
    assert not [p for p in opened if Path(p).name.startswith(".env")]
    assert any(p.endswith("versions.lock") for p in opened)  # prompts verified as in production


def test_reports_are_written(run: tuple[RunReport, list[str], list[str]], tmp_path: Path) -> None:
    report, _, _ = run
    json_path, md_path = write_reports(report, tmp_path)
    assert RunReport.model_validate_json(json_path.read_text(encoding="utf-8")) == report
    assert json.loads(json_path.read_text(encoding="utf-8"))["mode"] == "FAKE_OFFLINE"
    markdown = md_path.read_text(encoding="utf-8")
    assert FAKE_BANNER in markdown
    assert "**INCOMPLETE** (exit code 2)" in markdown
    assert "not model failures" in markdown
    assert markdown == to_markdown(report)


def test_main_fake_mode_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert runner.main(["--mode", "fake_offline", "--out", str(tmp_path)]) == 2
    assert len(list(tmp_path.glob("*.json"))) == 1 and len(list(tmp_path.glob("*.md"))) == 1
    assert "not evidence" in capsys.readouterr().out


def test_main_live_mode_is_refused(tmp_path: Path) -> None:
    assert runner.main(["--mode", "live", "--out", str(tmp_path)]) == EXIT_ERROR
    assert list(tmp_path.iterdir()) == []


def test_main_reports_errors_as_exit_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(*_: Any, **__: Any) -> RunReport:
        raise RuntimeError("boom")

    monkeypatch.setattr(runner, "evaluate_run", broken)
    assert runner.main(["--out", str(tmp_path)]) == EXIT_ERROR


def test_only_the_fake_provider_is_accepted() -> None:
    class Live(FakeOfflineProvider):
        mode = Mode.LIVE
        measured = True

    with pytest.raises(NotImplementedError):
        asyncio.run(runner.evaluate_run(Live()))


def test_a_changed_seed_stops_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner, "SEED_FINGERPRINT", "0" * 64)
    with pytest.raises(RuntimeError, match="seed changed"):
        asyncio.run(runner.evaluate_run(FakeOfflineProvider()))


def test_the_guard_blocks_external_connections(network_guard: list[str]) -> None:
    import socket

    with pytest.raises(AssertionError, match="attempted"):
        socket.create_connection(("192.0.2.1", 443), timeout=0.01)
    import anthropic

    with pytest.raises(AssertionError, match="must not be constructed"):
        anthropic.AsyncAnthropic()
    network_guard.clear()  # the attempts above were the test
