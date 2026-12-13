"""Opportunity record and stage rules (LLD 2.3.5; FRD §3.8, OPP-12, OPP-13). Pure: no I/O.

In the UI an opportunity is shown as a "deal".
"""

import dataclasses
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Final
from uuid import UUID

from g1crm.shared.errors import ErrorDetail, ValidationFailed

LOST_REASON_FIELD: Final = "body.lost_reason"


@dataclass(frozen=True, slots=True, kw_only=True)
class OpportunityRecord:
    organization_id: UUID
    id: UUID
    name: str
    customer_id: UUID | None
    primary_contact_id: UUID | None
    associated_lead_id: UUID | None
    value: Decimal
    stage_id: UUID
    stage_type: str  # "open", "won" or "lost": a copy of the stage's type (LLD 2.3.5)
    expected_close_date: date
    owner_id: UUID
    lost_reason: str | None
    closed_at: datetime | None
    owner_at_close_id: UUID | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None
    archived_by: UUID | None = None

    @property
    def is_open(self) -> bool:
        return self.stage_type == "open"


def enter_stage(
    record: OpportunityRecord,
    *,
    stage_id: UUID,
    stage_type: str,
    lost_reason: str | None,
    now: datetime,
) -> OpportunityRecord:
    """OPP-12: Lost needs a reason; Won and Lost set ``closed_at`` and ``owner_at_close``;
    moving back to Open clears them and the lost reason."""
    if stage_type == "lost" and not lost_reason:
        raise ValidationFailed(
            "A lost reason is required.",
            details=[
                ErrorDetail(LOST_REASON_FIELD, "lost_reason_required", "Enter a lost reason.")
            ],
        )
    closing = stage_type in ("won", "lost")
    already_closed_same = closing and record.stage_type == stage_type and record.closed_at
    return dataclasses.replace(
        record,
        stage_id=stage_id,
        stage_type=stage_type,
        lost_reason=lost_reason if stage_type == "lost" else None,
        closed_at=(record.closed_at if already_closed_same else now) if closing else None,
        owner_at_close_id=(
            (record.owner_at_close_id if already_closed_same else record.owner_id)
            if closing
            else None
        ),
        updated_at=now,
    )


def is_close_date_overdue(record: OpportunityRecord, today: date) -> bool:
    """OPP-13: an open opportunity whose expected close date has passed."""
    return record.is_open and record.expected_close_date < today
