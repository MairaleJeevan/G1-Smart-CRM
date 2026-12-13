"""Audit entry value types (LLD 1.8.3 ``AuditService``; FRD AUD-01, LEAD-08, OPP-14)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from g1crm.shared.records import RecordKey


class AuditAction(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    STATUS_CHANGED = "status_changed"
    STAGE_CHANGED = "stage_changed"
    ASSIGNED = "assigned"
    CONVERTED = "converted"
    ARCHIVED = "archived"
    RESTORED = "restored"


@dataclass(frozen=True, slots=True)
class FieldChange:
    field: str
    old: str | None
    new: str | None


@dataclass(frozen=True, slots=True)
class AuditEntryCreate:
    record: RecordKey
    action: AuditAction
    changes: tuple[FieldChange, ...] = ()


@dataclass(frozen=True, slots=True)
class AuditEntryView:
    id: UUID
    record: RecordKey
    action: AuditAction
    changes: tuple[FieldChange, ...]
    actor_id: UUID | None
    occurred_at: datetime


def _text(value: object) -> str | None:
    if value is None:
        return None
    return str(getattr(value, "value", value))


def diff(old: Mapping[str, object], new: Mapping[str, object]) -> tuple[FieldChange, ...]:
    """The fields whose value changed, as text (LEAD-08 "field changes")."""
    return tuple(
        FieldChange(name, _text(old.get(name)), _text(value))
        for name, value in new.items()
        if _text(old.get(name)) != _text(value)
    )
