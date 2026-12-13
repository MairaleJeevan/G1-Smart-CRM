"""Prompt registry (LLD 6.5.1, 6.5.2).

Loads the active version of each feature at start-up, assembles its system text, and checks
its content hash against ``versions.lock``: a released version is immutable, so a mismatch
stops start-up (T-AI-06). The hash covers the template, rubric, output-schema JSON and, for
the assistant, the tool-definition fingerprint supplied by the caller (this package may not
import the tools, contract C12).
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import BaseModel

from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.prompts.schemas.followup_v1 import FollowUpOutputV1
from g1crm.modules.ai.prompts.schemas.scoring_v1 import ScoringOutputV1

PROMPTS_DIR: Final = Path(__file__).resolve().parent
TEMPLATES_DIR: Final = PROMPTS_DIR / "templates"
LOCK_FILE: Final = PROMPTS_DIR / "versions.lock"


@dataclass(frozen=True, slots=True)
class _Version:
    prompt_version: str
    template: str
    rubric_version: str | None
    tools_version: str | None
    output_schema: type[BaseModel] | None


ACTIVE: Final[Mapping[AIFeature, _Version]] = {
    AIFeature.SCORING: _Version("scoring-v1", "scoring_v1.md", "rubric-v1", None, ScoringOutputV1),
    AIFeature.FOLLOWUP: _Version("followup-v1", "followup_v1.md", None, None, FollowUpOutputV1),
    AIFeature.ASSISTANT: _Version("assistant-v1", "assistant_v1.md", None, "tools-v1", None),
}


@dataclass(frozen=True, slots=True)
class PromptSpec:
    feature: AIFeature
    prompt_version: str
    rubric_version: str | None
    tools_version: str | None
    system_text: str
    output_schema: type[BaseModel] | None
    content_sha256: str
    fixed_input_tokens: int  # estimate: characters ÷ 3 (6.8.5); no tokenizer (AIP13)

    @property
    def logged_version(self) -> str:
        """``assistant-v1+tools-v1`` for the assistant (6.5.2 rule 6, D6-10)."""
        if self.tools_version:
            return f"{self.prompt_version}+{self.tools_version}"
        return self.prompt_version


class PromptVersionMismatch(RuntimeError):
    """A released prompt version's content changed: a new version is needed (6.5.2)."""


def _read(name: str) -> str:
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8").replace("\r\n", "\n").strip()


def read_lock(lock_file: Path = LOCK_FILE) -> dict[str, str]:
    entries: dict[str, str] = {}
    for line in lock_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            version, digest = line.split()
            entries[version] = digest
    return entries


def build_spec(feature: AIFeature, tools_fingerprint: str = "") -> PromptSpec:
    version = ACTIVE[feature]
    data_rule = _read("data_rule_v1.md")
    rubric = _read("rubric_v1.md") if version.rubric_version else ""
    system_text = (
        _read(version.template).replace("{{DATA_RULE}}", data_rule).replace("{{RUBRIC}}", rubric)
    )
    schema_json = (
        json.dumps(version.output_schema.model_json_schema(), sort_keys=True)
        if version.output_schema
        else ""
    )
    digest = hashlib.sha256(
        "\x1f".join((system_text, schema_json, tools_fingerprint)).encode("utf-8")
    ).hexdigest()
    return PromptSpec(
        feature=feature,
        prompt_version=version.prompt_version,
        rubric_version=version.rubric_version,
        tools_version=version.tools_version,
        system_text=system_text,
        output_schema=version.output_schema,
        content_sha256=digest,
        fixed_input_tokens=len(system_text) // 3 + 1,
    )


class PromptRegistry:
    def __init__(self, tools_fingerprint: str, lock_file: Path = LOCK_FILE) -> None:
        lock = read_lock(lock_file)
        self._specs: dict[AIFeature, PromptSpec] = {}
        for feature in AIFeature:
            spec = build_spec(feature, tools_fingerprint if feature is AIFeature.ASSISTANT else "")
            if lock.get(spec.logged_version) != spec.content_sha256:
                raise PromptVersionMismatch(
                    f"Prompt version {spec.logged_version} does not match versions.lock."
                )
            self._specs[feature] = spec

    def get(self, feature: AIFeature) -> PromptSpec:
        return self._specs[feature]
