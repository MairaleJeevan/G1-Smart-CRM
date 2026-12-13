"""Lead DTOs: frozen, strict input models and the views services return (LLD 1.8.1, 3.3)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from g1crm.modules.leads.domain.status import LeadSource, LeadStatus


def _blank_to_none(value: object) -> object:
    """LLD 3.3.3: surrounding white space is removed; an empty optional field becomes null."""
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


Email = Annotated[
    str | None,
    BeforeValidator(_blank_to_none),
    Field(default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$"),
]
Phone = Annotated[
    str | None, BeforeValidator(_blank_to_none), Field(default=None, min_length=7, max_length=20)
]
CompanyName = Annotated[
    str | None, BeforeValidator(_blank_to_none), Field(default=None, max_length=120)
]
Name = Annotated[str, Field(min_length=1, max_length=60)]


class _Input(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class _View(BaseModel):
    model_config = ConfigDict(frozen=True)


class LeadCreate(_Input):
    first_name: Name
    last_name: Name
    email: Email = None
    phone: Phone = None
    company_name: CompanyName = None
    source: LeadSource
    owner_id: UUID | None = None


class StatusChange(_Input):
    status: LeadStatus
    lost_reason: Annotated[
        str | None, BeforeValidator(_blank_to_none), Field(default=None, max_length=500)
    ] = None


class Assignment(_Input):
    owner_id: UUID | None  # null unassigns (VIS-07)


class LeadFilter(_Input):
    statuses: frozenset[LeadStatus] = frozenset()


class UserRef(_View):
    id: UUID
    full_name: str


class LeadSummary(_View):
    id: UUID
    first_name: str
    last_name: str
    company_name: str | None
    status: LeadStatus
    owner: UserRef | None
    created_at: datetime


class LeadView(_View):
    id: UUID
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    source: LeadSource
    status: LeadStatus
    lost_reason: str | None
    owner: UserRef | None
    created_at: datetime
    updated_at: datetime


class LeadStatusCounts(_View):
    total: int
    new: int
    contacted: int
    qualified: int
    unqualified: int
    lost: int
    converted: int
