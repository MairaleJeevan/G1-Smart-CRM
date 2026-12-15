"""PostgreSQL organization writes (LLD 2.3.1, 2.5.5). Async; flushes but never commits.

Only columns that ``crm_tenant`` may update (LLD 2.5.5) are ever set. Each method flushes,
so later reads of the same transaction see the change (the session does not autoflush).
Row-level security filters every statement again in the database.
"""

from collections.abc import Sequence
from typing import Any, Final
from uuid import UUID

from sqlalchemy import Select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.organization.domain.records import (
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.modules.organization.repository.models import Organization, PipelineStage, Team, User
from g1crm.modules.organization.repository.port import require_organization_config
from g1crm.modules.organization.repository.sql import organization_record, user_record
from g1crm.shared.db.scoped import OrgRepository, ScopeViolation
from g1crm.shared.visibility import OrgScope

# The UPDATE grants of LLD 2.5.5 that a service here changes. ``users.email`` and
# ``activated_at`` are granted too, but belong to the identity module's flows.
ORGANIZATION_UPDATE_COLUMNS: Final = (
    "name",
    "business_email",
    "contact_number",
    "default_country",
    "currency",
    "default_timezone",
    "viewer_scope",
    "ai_enabled",
    "ideal_customer_profile",
    "updated_at",
)
USER_UPDATE_COLUMNS: Final = (
    "full_name",
    "role",
    "team_id",
    "timezone",
    "status",
    "deactivated_at",
    "updated_at",
)
TEAM_UPDATE_COLUMNS: Final = ("name", "manager_id", "updated_at")
STAGE_UPDATE_COLUMNS: Final = ("name", "position", "updated_at")


class _OrganizationRows(OrgRepository[Any]):  # Organization has no TenantMixin (LLD 2.6.1)
    model = Organization


class _UserRows(OrgRepository[User]):
    model = User


class _TeamRows(OrgRepository[Team]):
    model = Team


class _StageRows(OrgRepository[PipelineStage]):
    model = PipelineStage


def _check(scope: OrgScope, organization_id: UUID) -> None:
    require_organization_config(scope)
    if organization_id != scope.organization_id:
        raise ScopeViolation("The record belongs to another organization.")


def _copy(record: object, row: object, columns: Sequence[str]) -> None:
    for column in columns:
        value = getattr(record, column)
        setattr(row, column, getattr(value, "value", value))  # StrEnum -> its text


class SqlOrganizationWriter:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._organizations = _OrganizationRows(session)
        self._users = _UserRows(session)
        self._teams = _TeamRows(session)
        self._stages = _StageRows(session)

    async def _existing(self, statement: Select[Any]) -> Any:
        row = (await self._session.execute(statement)).scalar_one_or_none()
        if row is None:
            raise ScopeViolation("Only an existing record can be changed.")
        return row

    async def lock_organization(self, scope: OrgScope) -> OrganizationRecord | None:
        require_organization_config(scope)
        await self._session.flush()
        result = await self._session.execute(
            self._organizations._select(scope)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        row = result.scalar_one_or_none()
        return organization_record(row) if row is not None else None

    async def lock_users(
        self,
        scope: OrgScope,
        user_ids: frozenset[UUID],
        *,
        team_id: UUID | None = None,
        exclusive: bool = False,
    ) -> list[UserRecord]:
        require_organization_config(scope)
        await self._session.flush()
        wanted = User.id.in_(sorted(user_ids))
        statement = (
            self._users._select(scope)
            .where(wanted if team_id is None else or_(wanted, User.team_id == team_id))
            .order_by(User.id)
            .with_for_update(read=not exclusive)
            .execution_options(populate_existing=True)
        )
        result = await self._session.execute(statement)
        return [user_record(row) for row in result.scalars().all()]

    async def save_organization(self, scope: OrgScope, record: OrganizationRecord) -> None:
        _check(scope, record.id)
        row = await self._existing(self._organizations._select(scope))
        _copy(record, row, ORGANIZATION_UPDATE_COLUMNS)
        await self._session.flush()

    async def save_user(self, scope: OrgScope, record: UserRecord) -> None:
        _check(scope, record.organization_id)
        row = await self._existing(self._users._select(scope).where(User.id == record.id))
        _copy(record, row, USER_UPDATE_COLUMNS)
        await self._session.flush()

    async def add_team(self, scope: OrgScope, record: TeamRecord, created_by: UUID) -> None:
        _check(scope, record.organization_id)
        self._session.add(
            Team(
                organization_id=record.organization_id,
                id=record.id,
                name=record.name,
                manager_id=record.manager_id,
                created_by=created_by,
                created_at=record.created_at,
                updated_at=record.updated_at,
            )
        )
        await self._session.flush()  # the manager's membership key is checked at commit

    async def save_team(self, scope: OrgScope, record: TeamRecord) -> None:
        _check(scope, record.organization_id)
        row = await self._existing(self._teams._select(scope).where(Team.id == record.id))
        _copy(record, row, TEAM_UPDATE_COLUMNS)
        await self._session.flush()

    async def delete_team(self, scope: OrgScope, team_id: UUID) -> None:
        require_organization_config(scope)
        row = await self._existing(self._teams._select(scope).where(Team.id == team_id))
        await self._session.delete(row)
        await self._session.flush()

    async def add_stage(self, scope: OrgScope, record: StageRecord) -> None:
        _check(scope, record.organization_id)
        self._session.add(
            PipelineStage(
                organization_id=record.organization_id,
                id=record.id,
                name=record.name,
                position=record.position,
                type=record.type.value,
                created_at=record.updated_at,
                updated_at=record.updated_at,
            )
        )
        await self._session.flush()

    async def save_stages(self, scope: OrgScope, records: Sequence[StageRecord]) -> None:
        require_organization_config(scope)
        for record in records:
            _check(scope, record.organization_id)
        if not records:
            return
        result = await self._session.execute(
            self._stages._select(scope).where(PipelineStage.id.in_(sorted(r.id for r in records)))
        )
        rows = {row.id: row for row in result.scalars().all()}
        if set(rows) != {r.id for r in records}:
            raise ScopeViolation("Only an existing record can be changed.")
        for record in records:
            _copy(record, rows[record.id], STAGE_UPDATE_COLUMNS)
        await self._session.flush()  # positions are unique at commit (deferred)

    async def delete_stage(self, scope: OrgScope, stage_id: UUID) -> None:
        """The foreign key of opportunities refuses a stage that still holds any (OPP-03)."""
        require_organization_config(scope)
        await self._session.flush()  # moved opportunities first
        row = await self._existing(self._stages._select(scope).where(PipelineStage.id == stage_id))
        await self._session.delete(row)
        await self._session.flush()


__all__ = ["SqlOrganizationWriter"]
