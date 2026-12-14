"""``eval.lock.json``: evaluation records per prompt version (decision D4).

A separate file, read only by the evaluation code. Production's ``versions.lock`` is never
changed: its loader splits each line into exactly two fields, so an extra field there would
stop the application from starting (conflict C1). ``fixed_input_tokens`` stays null until a
run measures it with the token-counting endpoint (LLD 6.16.4); nothing enforces this file.
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from tests.ai.eval.models import Status

LOCK_PATH = Path(__file__).parent / "eval.lock.json"


class VersionRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    version: str
    content_sha256: str
    fixed_input_tokens: int | None
    fixed_input_tokens_source: str
    evaluation_status: Status
    last_run_id: str | None
    last_run_mode: Literal["LIVE"] | None  # fake runs are never recorded here


class EvalLock(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    schema_version: Literal[1]
    enforced: Literal[False]
    note: str
    versions: list[VersionRecord]


def read_eval_lock(path: Path = LOCK_PATH) -> EvalLock:
    return EvalLock.model_validate_json(path.read_text(encoding="utf-8"))
