"""Organization writes (LLD 1.7, 2.5.5, 3.9.1). Async; never commits.

Kept apart from the read-only ``OrganizationRepository``, so that a service wired without
this store cannot write. Every method takes the ``ORGANIZATION_CONFIG`` scope first.

Locks follow LLD 3.9.1: the ``organizations`` row first, then ``users`` rows in ascending
ID order. Holding the organization row serializes every change of settings, users, teams
and stages of one organization. A locked row is re-read, so checks see current values.
"""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from g1crm.modules.organization.domain.records import (
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.shared.visibility import OrgScope


class OrganizationWriteStore(Protocol):
    async def lock_organization(self, scope: OrgScope) -> OrganizationRecord | None: ...

    async def lock_users(
        self,
        scope: OrgScope,
        user_ids: frozenset[UUID],
        *,
        team_id: UUID | None = None,
        exclusive: bool = False,
    ) -> list[UserRecord]:
        """Lock these users and the members of ``team_id``: ``FOR SHARE``, or ``FOR UPDATE``
        when ``exclusive``. One statement, ascending ID order."""
        ...

    async def save_organization(self, scope: OrgScope, record: OrganizationRecord) -> None: ...

    async def save_user(self, scope: OrgScope, record: UserRecord) -> None: ...

    async def add_team(self, scope: OrgScope, record: TeamRecord, created_by: UUID) -> None: ...

    async def save_team(self, scope: OrgScope, record: TeamRecord) -> None: ...

    async def delete_team(self, scope: OrgScope, team_id: UUID) -> None: ...

    async def add_stage(self, scope: OrgScope, record: StageRecord) -> None: ...

    async def save_stages(self, scope: OrgScope, records: Sequence[StageRecord]) -> None:
        """Name and position only: a stage's type is never updated (OPP-02)."""
        ...

    async def delete_stage(self, scope: OrgScope, stage_id: UUID) -> None: ...


__all__ = ["OrganizationWriteStore"]
