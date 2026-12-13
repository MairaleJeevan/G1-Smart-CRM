"""Shared builder output and helpers (LLD 6.7.1)."""

from dataclasses import dataclass, field
from uuid import UUID

from pydantic import BaseModel

from g1crm.modules.ai.prompts.schemas.scoring_v1 import ActivityInput
from g1crm.modules.work.service import ActivityView
from g1crm.shared.context import RequestContext


@dataclass(frozen=True, slots=True)
class BuiltInput[P: BaseModel]:
    """The model input, plus the record IDs and field names sent (AI-40, AI-41)."""

    payload: P
    input_records: tuple[tuple[str, UUID], ...]
    input_fields: tuple[str, ...]
    activity_types: dict[str, str] = field(default_factory=dict)  # ref → type


def truncate(text: str | None, size: int, name: str, fields: list[str]) -> str | None:
    """Rule 4: cut at a character boundary with ``…``; the truncation is recorded in the
    field list, not in the text."""
    if text is None:
        return None
    fields.append(name)
    if len(text) <= size:
        return text
    fields[-1] = f"{name}[truncated]"
    return text[: size - 1] + "…"


def activity_inputs(
    ctx: RequestContext, activities: list[ActivityView], fields: list[str]
) -> tuple[list[ActivityInput], dict[str, str]]:
    """Newest first, then by ID (rule 5: deterministic). Refs A1…An, never IDs."""
    ordered = sorted(activities, key=lambda a: (-a.occurred_at.timestamp(), str(a.id)))
    out: list[ActivityInput] = []
    types: dict[str, str] = {}
    for index, activity in enumerate(ordered, start=1):
        ref = f"A{index}"
        types[ref] = str(activity.type)
        out.append(
            ActivityInput(
                ref=ref,
                type=str(activity.type),
                date=activity.occurred_at.astimezone(ctx.timezone).date().isoformat(),
                subject=activity.subject[:200],
                body_excerpt=truncate(activity.body, 500, "activity.body_excerpt", fields),
            )
        )
    if out:
        fields.extend(("activity.type", "activity.date", "activity.subject"))
    return out, types
