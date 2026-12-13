"""Record-level permission rules shared by the CRM modules (FRD §4.1; LLD 3.5.4, 3.8.0).

Visibility is checked first, by the repository (not visible means not found, VIS-08). These
helpers then check what the caller may do with a record they can see:

- edit: Org Admin all; Manager visible records; Executive own records; Viewer nothing;
- archive and restore: Org Admin and Manager (``record.archive``);
- an archived record refuses every edit and action with ``record_archived`` (D3-20).

``allowed_actions`` lists drive the UI (UI-01). They are computed by the same checks as
the endpoints and are a convenience, never a security control (LLD 3.8.7).
"""

from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from g1crm.shared.context import Permission, RequestContext, Role
from g1crm.shared.errors import (
    ErrorDetail,
    InvalidState,
    NotFound,
    PermissionDenied,
    RecordArchived,
    StaleRecord,
    ValidationFailed,
)

EXPECTED_UPDATED_AT_FIELD = "body.expected_updated_at"


def can_edit(ctx: RequestContext, owner_id: UUID | None) -> bool:
    if not ctx.has(Permission.RECORD_EDIT):
        return False
    return ctx.role is not Role.SALES_EXECUTIVE or owner_id == ctx.user_id


def require_edit(ctx: RequestContext, owner_id: UUID | None) -> None:
    ctx.require(Permission.RECORD_EDIT)
    if not can_edit(ctx, owner_id):
        raise PermissionDenied("Executives edit their own records only.")


def require_not_archived(archived_at: datetime | None) -> None:
    if archived_at is not None:
        raise RecordArchived("This record is archived.")


def require_fresh(stored: datetime, expected: datetime) -> None:
    """Optimistic concurrency (LLD 3.9.1): the stored ``updated_at`` must match exactly."""
    if stored != expected:
        raise StaleRecord(
            "This record was changed by someone else.",
            details=[
                ErrorDetail(
                    EXPECTED_UPDATED_AT_FIELD,
                    "stale_record",
                    "This record was updated by someone else. Reload to see the changes.",
                )
            ],
        )


def record_actions(
    ctx: RequestContext,
    *,
    owner_id: UUID | None,
    archived: bool,
    extra: Iterable[str] = (),
) -> list[str]:
    """``edit``, ``assign``, ``archive`` or ``restore``, plus record-specific actions."""
    if archived:
        return ["restore"] if ctx.has(Permission.RECORD_ARCHIVE) else []
    actions: list[str] = []
    if can_edit(ctx, owner_id):
        actions.append("edit")
    if ctx.has(Permission.RECORD_ASSIGN) and ctx.role is not Role.SALES_EXECUTIVE:
        actions.append("assign")
    if ctx.has(Permission.RECORD_ARCHIVE):
        actions.append("archive")
    actions.extend(extra)
    return actions


class ArchivedFilter(StrEnum):
    """LLD 3.6 ``archived``: ``exclude`` (default) or ``only``."""

    EXCLUDE = "exclude"
    ONLY = "only"


def check_archived_filter(ctx: RequestContext, archived: ArchivedFilter) -> None:
    """``archived=only`` needs ``record.archive`` (AUD-12): otherwise 403."""
    if archived is ArchivedFilter.ONLY:
        ctx.require(Permission.RECORD_ARCHIVE)


def archived_matches(archived_at: datetime | None, archived: ArchivedFilter) -> bool:
    return (archived_at is not None) == (archived is ArchivedFilter.ONLY)


def require_readable(ctx: RequestContext, archived_at: datetime | None, message: str) -> None:
    """An archived record is shown only to users who can restore it (D3-20)."""
    if archived_at is not None and not ctx.has(Permission.RECORD_ARCHIVE):
        raise NotFound(message)


def require_changeable(ctx: RequestContext, archived_at: datetime | None, message: str) -> None:
    """Edits and actions on an archived record: 409 with ``record.archive``, else 404 (D3-20)."""
    if archived_at is not None:
        if ctx.has(Permission.RECORD_ARCHIVE):
            raise RecordArchived("This record is archived.")
        raise NotFound(message)


def require_archive_change(
    ctx: RequestContext, archived_at: datetime | None, *, archive: bool
) -> None:
    """Archive (AUD-10) needs ``record.archive`` and an active record; restore, an archived one."""
    ctx.require(Permission.RECORD_ARCHIVE)
    if (archived_at is not None) == archive:
        raise InvalidState(
            "The record is already archived." if archive else "The record is not archived."
        )


def linked_archived(field: str) -> ValidationFailed:
    """CUST-06: archived customers and contacts cannot be linked to new or edited records."""
    return ValidationFailed(
        "The linked record is archived.",
        details=[ErrorDetail(field, "linked_record_archived", "This record is archived.")],
    )


def not_found_field(field: str, what: str = "record") -> NotFound:
    """A body ID that is not visible is not found, naming the field (VIS-10)."""
    return NotFound(
        f"The {what} was not found.",
        details=[ErrorDetail(field, "not_found", f"This {what} was not found.")],
    )
