"""In-memory organization writes over ``OrganizationTables``. **Demo and tests only**: no
locks (the demo runs one write at a time) and no database constraints."""

import dataclasses
from collections.abc import Sequence
from uuid import UUID

from g1crm.modules.organization.domain.records import (
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.modules.organization.repository.memory import OrganizationTables
from g1crm.modules.organization.repository.port import require_organization_config
from g1crm.shared.db.scoped import ScopeViolation
from g1crm.shared.visibility import OrgScope


def _check(scope: OrgScope, organization_id: UUID) -> None:
    require_organization_config(scope)
    if organization_id != scope.organization_id:
        raise ScopeViolation("The record belongs to another organization.")


class InMemoryOrganizationWriter:
    def __init__(self, tables: OrganizationTables) -> None:
        self._tables = tables

    async def lock_organization(self, scope: OrgScope) -> OrganizationRecord | None:
        require_organization_config(scope)
        return self._tables.organizations.get(scope.organization_id)

    async def lock_users(
        self,
        scope: OrgScope,
        user_ids: frozenset[UUID],
        *,
        team_id: UUID | None = None,
        exclusive: bool = False,
    ) -> list[UserRecord]:
        require_organization_config(scope)
        return sorted(
            (
                u
                for u in self._tables.users.rows(scope.organization_id)
                if u.id in user_ids or (team_id is not None and u.team_id == team_id)
            ),
            key=lambda u: u.id,
        )

    async def save_organization(self, scope: OrgScope, record: OrganizationRecord) -> None:
        _check(scope, record.id)
        self._tables.organizations[record.id] = record

    async def save_user(self, scope: OrgScope, record: UserRecord) -> None:
        _check(scope, record.organization_id)
        self._tables.users.replace(record)

    async def add_team(self, scope: OrgScope, record: TeamRecord, created_by: UUID) -> None:
        _check(scope, record.organization_id)
        self._tables.teams.insert(record)

    async def save_team(self, scope: OrgScope, record: TeamRecord) -> None:
        _check(scope, record.organization_id)
        self._tables.teams.replace(record)

    async def delete_team(self, scope: OrgScope, team_id: UUID) -> None:
        require_organization_config(scope)
        self._tables.teams.remove(scope.organization_id, team_id)

    async def add_stage(self, scope: OrgScope, record: StageRecord) -> None:
        _check(scope, record.organization_id)
        self._tables.stages.insert(record)

    async def save_stages(self, scope: OrgScope, records: Sequence[StageRecord]) -> None:
        require_organization_config(scope)
        for record in records:
            _check(scope, record.organization_id)
            stored = self._tables.stages.get(record.organization_id, record.id)
            kept = record if stored is None else dataclasses.replace(record, type=stored.type)
            self._tables.stages.replace(kept)  # the type is never updated (OPP-02)

    async def delete_stage(self, scope: OrgScope, stage_id: UUID) -> None:
        require_organization_config(scope)
        self._tables.stages.remove(scope.organization_id, stage_id)


__all__ = ["InMemoryOrganizationWriter"]
