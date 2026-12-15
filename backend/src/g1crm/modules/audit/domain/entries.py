"""Audit entry value types (LLD 1.8.3 ``AuditService``; FRD AUD-01, LEAD-08, OPP-14)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from g1crm.shared.records import RecordKey, RecordType


class AuditAction(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    STATUS_CHANGED = "status_changed"
    STAGE_CHANGED = "stage_changed"
    ASSIGNED = "assigned"
    CONVERTED = "converted"
    ARCHIVED = "archived"
    RESTORED = "restored"
    DELETED = "deleted"  # teams and pipeline stages
    SETTINGS_CHANGED = "settings_changed"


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


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditFilter:
    """AUD-API-01. The dates are inclusive calendar days in the caller's time zone (D1)."""

    actor_user_id: UUID | None = None
    record_types: frozenset[RecordType] = field(default_factory=frozenset)
    record_id: UUID | None = None
    actions: frozenset[AuditAction] = field(default_factory=frozenset)
    occurred_from: date | None = None
    occurred_to: date | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditQuery:
    """``AuditFilter`` with its days resolved to instants: ``since <= t < before``."""

    actor_user_id: UUID | None = None
    record_types: frozenset[RecordType] = field(default_factory=frozenset)
    record_id: UUID | None = None
    actions: frozenset[AuditAction] = field(default_factory=frozenset)
    since: datetime | None = None
    before: datetime | None = None

    def matches(self, entry: AuditEntryView) -> bool:
        return (
            (self.actor_user_id is None or entry.actor_id == self.actor_user_id)
            and (not self.record_types or entry.record.type in self.record_types)
            and (self.record_id is None or entry.record.id == self.record_id)
            and (not self.actions or entry.action in self.actions)
            and (self.since is None or entry.occurred_at >= self.since)
            and (self.before is None or entry.occurred_at < self.before)
        )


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
