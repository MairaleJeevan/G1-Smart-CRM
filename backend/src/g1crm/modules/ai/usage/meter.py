"""Usage reservation and settlement (LLD 6.12; AIP7).

No Claude call is made without a successful reservation; the reservation is settled with
the actual counts afterwards, or released on failure. **In-process implementation**: the
``ai_usage`` table (LLD 2.3.10) needs PostgreSQL, which is not available in this build, so
counts are kept per organization and month in memory and reset on restart.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from g1crm.shared.errors import AILimitReached


@dataclass(frozen=True, slots=True)
class Reservation:
    organization_id: UUID
    month: str
    tokens: int


@dataclass(frozen=True, slots=True)
class UsageSnapshot:
    month: str
    tokens_used: int
    limit: int

    @property
    def percent(self) -> float:
        return round(100 * self.tokens_used / self.limit, 1) if self.limit else 0.0


class UsageMeter:
    def __init__(self, monthly_limit: int) -> None:
        self._limit = monthly_limit
        self._used: dict[tuple[UUID, str], int] = {}
        self._reserved: dict[tuple[UUID, str], int] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _month(now: datetime) -> str:
        return f"{now.year:04d}-{now.month:02d}"

    async def reserve(self, organization_id: UUID, tokens: int, now: datetime) -> Reservation:
        key = (organization_id, self._month(now))
        async with self._lock:
            if self._used.get(key, 0) + self._reserved.get(key, 0) + tokens > self._limit:
                raise AILimitReached("The monthly AI limit has been reached.")
            self._reserved[key] = self._reserved.get(key, 0) + tokens
        return Reservation(organization_id, key[1], tokens)

    async def settle(self, reservation: Reservation, counted: int) -> None:
        """Replace the reservation with the counted tokens (may exceed it, AI-50)."""
        key = (reservation.organization_id, reservation.month)
        async with self._lock:
            self._reserved[key] = max(0, self._reserved.get(key, 0) - reservation.tokens)
            self._used[key] = self._used.get(key, 0) + counted

    async def snapshot(self, organization_id: UUID, now: datetime) -> UsageSnapshot:
        month = self._month(now)
        return UsageSnapshot(month, self._used.get((organization_id, month), 0), self._limit)
