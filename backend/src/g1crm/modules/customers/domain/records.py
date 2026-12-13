"""Customer and contact records (LLD 2.3.4 ``customers``, ``contacts``; FRD §3.6, §3.7).

In the UI a customer is shown as a "company". Pure values and rules: no I/O.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from urllib.parse import urlsplit
from uuid import UUID


class CompanySize(StrEnum):
    S1_10 = "1-10"
    S11_50 = "11-50"
    S51_200 = "51-200"
    S201_1000 = "201-1000"
    S1000_PLUS = "1000+"


@dataclass(frozen=True, slots=True, kw_only=True)
class CustomerRecord:
    organization_id: UUID
    id: UUID
    name: str
    industry: str | None
    website: str | None
    business_email: str | None
    phone_raw: str | None
    phone_e164: str | None
    address: str | None
    company_size: CompanySize | None
    owner_id: UUID  # always set (VIS-07)
    notes: str | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None
    archived_by: UUID | None = None

    @property
    def website_domain(self) -> str | None:
        return website_domain(self.website)


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactRecord:
    organization_id: UUID
    id: UUID
    first_name: str
    last_name: str
    email: str | None
    phone_raw: str | None
    phone_e164: str | None
    designation: str | None
    customer_id: UUID | None  # empty for an individual (B2C) buyer
    owner_id: UUID  # always set (VIS-07)
    notes: str | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None
    archived_by: UUID | None = None

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


def website_domain(website: str | None) -> str | None:
    """Lower-case host without ``www.`` (LLD 2.3.4), for the CUST-04 duplicate check."""
    if not website:
        return None
    host = (urlsplit(website).hostname or "").lower()
    return re.sub(r"^www\.", "", host) or None


def normalized_name(name: str) -> str:
    return name.strip().lower()
