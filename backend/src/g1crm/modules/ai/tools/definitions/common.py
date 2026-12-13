"""Shared argument types and result helpers of ``tools-v1`` (LLD 6.8.2).

- ``limit`` defaults to 20 and is at most 50; text arguments are 1 to 100 characters.
- Owners and assignees are ``{ref: "U<n>", name}``; an owner filter accepts ``me``,
  ``unassigned`` or a user handle issued in this answer.
- No email address or phone number is ever returned (D6-17).
- Dates are ISO dates in the user's time zone; money is a decimal string (6.8.5).
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from g1crm.modules.ai.tools.handles import HandleKind, HandleTable
from g1crm.shared.context import RequestContext
from g1crm.shared.errors import ErrorDetail, ValidationFailed
from g1crm.shared.records import RecordLink, RecordType, UserRef

STRICT_ARGS: Final = ConfigDict(frozen=True, extra="forbid", strict=True)
DEFAULT_LIMIT: Final = 20
Text = Annotated[str, Field(min_length=1, max_length=100)]
Limit = Annotated[int, Field(ge=1, le=50)]
HandleRef = Annotated[str, Field(min_length=2, max_length=5)]
OwnerRef = Annotated[str, Field(min_length=2, max_length=10)]

RECORD_KINDS: Final = {
    RecordType.LEAD: HandleKind.LEAD,
    RecordType.CUSTOMER: HandleKind.CUSTOMER,
    RecordType.CONTACT: HandleKind.CONTACT,
    RecordType.OPPORTUNITY: HandleKind.OPPORTUNITY,
    RecordType.TASK: HandleKind.TASK,
}


class UserOut(BaseModel):
    ref: str
    name: str


class RecordOut(BaseModel):
    ref: str | None  # None when the caller cannot see the linked record (VIS-09)
    type: str
    name: str


class ActivityBrief(BaseModel):
    ref: str
    type: str
    date: str
    subject: str


def limit_of(value: int | None) -> int:
    return value if value is not None else DEFAULT_LIMIT


def clip(text: str | None, size: int) -> str | None:
    """Cut at a character boundary with an ellipsis (6.7.1 rule 4)."""
    if text is None or len(text) <= size:
        return text
    return text[: size - 1] + "…"


def local_day(moment: datetime, ctx: RequestContext) -> str:
    return moment.astimezone(ctx.timezone).date().isoformat()


def money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def user_out(user: UserRef | None, handles: HandleTable) -> UserOut | None:
    if user is None:
        return None
    return UserOut(ref=handles.issue(HandleKind.USER, user.id, user.full_name), name=user.full_name)


def record_out(link: RecordLink | None, handles: HandleTable) -> RecordOut | None:
    """A visible linked record gets a handle; an invisible one is named only (VIS-09)."""
    if link is None:
        return None
    kind = RECORD_KINDS.get(link.type)
    ref = (
        handles.issue(kind, link.id, link.label, archived=link.archived)
        if link.visible and kind is not None
        else None
    )
    return RecordOut(ref=ref, type=str(link.type), name=link.label)


def brief(
    activity_id: UUID,
    kind: str,
    occurred_at: datetime,
    subject: str,
    ctx: RequestContext,
    handles: HandleTable,
) -> ActivityBrief:
    return ActivityBrief(
        ref=handles.issue(HandleKind.ACTIVITY, activity_id, subject),
        type=kind,
        date=local_day(occurred_at, ctx),
        subject=clip(subject, 200) or "",
    )


@dataclass(frozen=True, slots=True)
class OwnerFilter:
    ids: frozenset[UUID]
    unassigned: bool


def invalid_reference(field: str) -> ValidationFailed:
    return ValidationFailed(
        f"Unknown reference {field}",
        details=[ErrorDetail(field, "invalid_reference", f"Unknown reference {field}")],
    )


def owner_filter(
    value: str | None, field: str, ctx: RequestContext, handles: HandleTable
) -> OwnerFilter:
    """``me``, ``unassigned`` or a user handle of this answer (FRD AI-32). Never an ID."""
    if value is None:
        return OwnerFilter(frozenset(), False)
    choice = value.strip().lower()
    if choice == "me":
        return OwnerFilter(frozenset({ctx.user_id}), False)
    if choice == "unassigned":
        return OwnerFilter(frozenset(), True)
    entry = handles.resolve(value.strip().upper(), HandleKind.USER)
    if entry is None:
        raise invalid_reference(field)
    return OwnerFilter(frozenset({entry.id}), False)


def resolve_record(
    value: str, kinds: frozenset[HandleKind] | HandleKind, field: str, handles: HandleTable
) -> tuple[HandleKind, UUID]:
    entry = handles.resolve(value.strip().upper(), kinds)
    if entry is None:
        raise invalid_reference(field)
    return entry.kind, entry.id


def dates(start: date | None, end: date | None) -> tuple[date | None, date | None]:
    if start is not None and end is not None and end < start:
        raise ValidationFailed(
            "The end date is before the start date.",
            details=[ErrorDetail("to", "invalid_range", "The end date is before the start date.")],
        )
    return start, end
