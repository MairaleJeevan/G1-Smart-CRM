"""The evaluation leaves production alone: versions.lock, prompt hashes and the lock loader."""

from g1crm.modules.ai.prompts.registry import LOCK_FILE, PromptRegistry, read_lock
from g1crm.modules.ai.tools.definitions import build_registry
from tests.ai.eval.lock import LOCK_PATH, read_eval_lock
from tests.ai.eval.models import Status


def test_production_prompts_still_match_versions_lock() -> None:
    PromptRegistry(build_registry().fingerprint())  # raises PromptVersionMismatch otherwise


def test_versions_lock_keeps_its_two_field_format() -> None:
    lines = [
        line.split()
        for line in LOCK_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert lines and all(len(fields) == 2 for fields in lines)


def test_eval_lock_is_separate_unenforced_and_in_step_with_production() -> None:
    assert LOCK_PATH.name == "eval.lock.json" and LOCK_FILE.name == "versions.lock"
    assert LOCK_PATH.resolve() != LOCK_FILE.resolve()
    lock = read_eval_lock()
    assert lock.enforced is False
    production = read_lock()
    assert {v.version: v.content_sha256 for v in lock.versions} == production


def test_no_evaluation_is_recorded_yet() -> None:
    for record in read_eval_lock().versions:
        assert record.evaluation_status is Status.NOT_RUN
        assert record.fixed_input_tokens is None
        assert record.last_run_id is None and record.last_run_mode is None
