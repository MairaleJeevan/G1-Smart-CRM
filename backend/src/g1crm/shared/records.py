"""Shared record shapes (LLD 3.3.4) and the date range used by metrics (LLD 1.8.3).

``UserRef`` and ``RecordLink`` are embedded wherever a user or a linked record is shown.
A linked record the caller cannot see is still named, with ``visible: false`` (VIS-09).
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Final
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict


class RecordType(StrEnum):
    """Audited records (LLD 2.3.9 ``record_type``). The first four are the records a task or
    an activity can relate to (LLD 2.3.6, ``RELATED_TYPES``); tasks are audited for their
    status changes (TASK-05); the last four for Org Admin changes (AUD-01)."""

    LEAD = "lead"
    CONTACT = "contact"
    CUSTOMER = "customer"
    OPPORTUNITY = "opportunity"
    TASK = "task"
    USER = "user"
    TEAM = "team"
    PIPELINE_STAGE = "pipeline_stage"
    ORGANIZATION = "organization"


RELATED_TYPES: Final = frozenset(
    {RecordType.LEAD, RecordType.CONTACT, RecordType.CUSTOMER, RecordType.OPPORTUNITY}
)


class UserRef(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    full_name: str


class RecordLink(BaseModel):
    """A linked record: always named, opened only when ``visible`` (VIS-09)."""

    model_config = ConfigDict(frozen=True)

    type: RecordType
    id: UUID
    label: str
    visible: bool
    archived: bool


@dataclass(frozen=True, slots=True)
class RecordKey:
    type: RecordType
    id: UUID


@dataclass(frozen=True, slots=True)
class RecordRef:
    """A visible record without its personal data (LLD 1.8.3 ``get_ref``)."""

    id: UUID
    owner_id: UUID | None
    archived: bool


@dataclass(frozen=True, slots=True)
class LinkedLabel:
    """All that ``OrgScopePurpose.LINKED_RECORD_LABEL`` may return about a record (VIS-09)."""

    id: UUID
    label: str
    archived: bool


@dataclass(frozen=True, slots=True)
class DateRange:
    """Inclusive calendar dates, interpreted in a time zone (LLD 3.6, FRD D1)."""

    start: date
    end: date
    timezone: ZoneInfo

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("A date range must not end before it starts.")

    @property
    def start_at(self) -> datetime:
        return datetime.combine(self.start, time.min, self.timezone)

    @property
    def end_before(self) -> datetime:
        """The first instant after the range (exclusive upper bound)."""
        return datetime.combine(self.end + timedelta(days=1), time.min, self.timezone)

    def contains(self, moment: datetime) -> bool:
        return self.start_at <= moment < self.end_before

    def contains_date(self, day: date) -> bool:
        return self.start <= day <= self.end


def local_date(moment: datetime, timezone: ZoneInfo) -> date:
    return moment.astimezone(timezone).date()
