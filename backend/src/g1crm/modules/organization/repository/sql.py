"""PostgreSQL organization reads (LLD 2.3.1). Async; read-only; never commits.

Every statement starts from ``OrgRepository._select`` with ``ORGANIZATION_CONFIG``. User
visibility uses the shared ``visibility_condition``: a user "owns" their own row, so the
owner column is ``users.id``. Row-level security filters again in the database.
"""

from collections.abc import Mapping
from typing import Any, Final
from uuid import UUID

from sqlalchemy import Select, func
from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.domain.records import (
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.modules.organization.repository.models import Organization, PipelineStage, Team, User
from g1crm.modules.organization.repository.port import require_organization_config
from g1crm.shared.context import OrganizationStatus, Role, UserStatus, ViewerScope
from g1crm.shared.db.scoped import OrgRepository, visibility_condition
from g1crm.shared.visibility import OrgScope, ScopeRule, VisibilityScope

_USER_RULE: Final = ScopeRule(
    owner_column="id",
    unassigned_is_lead=False,
    related_owner_column=None,
    related_type_column=None,
    assignee_column=None,
)


def organization_record(row: Organization) -> OrganizationRecord:
    return OrganizationRecord(
        id=row.id,
        name=row.name,
        business_email=row.business_email,
        contact_number=row.contact_number,
        default_country=row.default_country,
        currency=row.currency,
        default_timezone=row.default_timezone,
        viewer_scope=ViewerScope(row.viewer_scope),
        ai_enabled=row.ai_enabled,
        ideal_customer_profile=row.ideal_customer_profile,
        status=OrganizationStatus(row.status),
        status_reason=row.status_reason,
        ai_monthly_token_limit=row.ai_monthly_token_limit,
        updated_at=row.updated_at,
        closure_requested_at=row.closure_requested_at,
        closure_requested_by=row.closure_requested_by,
        closure_due_at=row.closure_due_at,
    )


def user_record(row: User) -> UserRecord:
    return UserRecord(
        organization_id=row.organization_id,
        id=row.id,
        full_name=row.full_name,
        email=row.email,
        role=Role(row.role),
        team_id=row.team_id,
        timezone=row.timezone,
        status=UserStatus(row.status),
        invited_by=row.invited_by,
        activated_at=row.activated_at,
        deactivated_at=row.deactivated_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def team_record(row: Team) -> TeamRecord:
    return TeamRecord(
        organization_id=row.organization_id,
        id=row.id,
        name=row.name,
        manager_id=row.manager_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def stage_record(row: PipelineStage) -> StageRecord:
    return StageRecord(
        organization_id=row.organization_id,
        id=row.id,
        name=row.name,
        position=row.position,
        type=PipelineStageType(row.type),
        updated_at=row.updated_at,
    )


class _OrganizationRows(OrgRepository[Any]):  # Organization has no TenantMixin (LLD 2.6.1)
    model = Organization


class _UserRows(OrgRepository[User]):
    model = User


class _TeamRows(OrgRepository[Team]):
    model = Team


class _StageRows(OrgRepository[PipelineStage]):
    model = PipelineStage


class SqlOrganizationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._organizations = _OrganizationRows(session)
        self._users = _UserRows(session)
        self._teams = _TeamRows(session)
        self._stages = _StageRows(session)

    def _visible_users(self, scope: OrgScope, visible: VisibilityScope) -> Select[tuple[User]]:
        require_organization_config(scope, visible)
        return self._users._select(scope).where(visibility_condition(User, _USER_RULE, visible))

    async def get_organization(self, scope: OrgScope) -> OrganizationRecord | None:
        require_organization_config(scope)
        result = await self._session.execute(self._organizations._select(scope))
        row = result.scalar_one_or_none()
        return organization_record(row) if row is not None else None

    async def list_users(
        self, scope: OrgScope, visible: VisibilityScope, *, active_only: bool
    ) -> list[UserRecord]:
        statement = self._visible_users(scope, visible)
        if active_only:
            statement = statement.where(User.status == UserStatus.ACTIVE.value)
        statement = statement.order_by(func.lower(User.full_name), User.id)
        result = await self._session.execute(statement)
        return [user_record(row) for row in result.scalars().all()]

    async def get_user(
        self, scope: OrgScope, visible: VisibilityScope, user_id: UUID
    ) -> UserRecord | None:
        statement = self._visible_users(scope, visible).where(User.id == user_id)
        row = (await self._session.execute(statement)).scalar_one_or_none()
        return user_record(row) if row is not None else None

    async def user_names(
        self, scope: OrgScope, visible: VisibilityScope, user_ids: frozenset[UUID]
    ) -> Mapping[UUID, str]:
        statement = self._visible_users(scope, visible)
        if not user_ids:
            return {}
        result = await self._session.execute(
            statement.where(User.id.in_(sorted(user_ids))).with_only_columns(
                User.id, User.full_name
            )
        )
        return {user_id: full_name for user_id, full_name in result.all()}

    async def team_member_ids(
        self, scope: OrgScope, visible: VisibilityScope, team_id: UUID
    ) -> frozenset[UUID]:
        statement = self._visible_users(scope, visible).where(User.team_id == team_id)
        result = await self._session.execute(statement.with_only_columns(User.id))
        return frozenset(result.scalars().all())

    async def list_teams(self, scope: OrgScope) -> list[TeamRecord]:
        require_organization_config(scope)
        statement = self._teams._select(scope).order_by(func.lower(Team.name), Team.id)
        result = await self._session.execute(statement)
        return [team_record(row) for row in result.scalars().all()]

    async def get_team(self, scope: OrgScope, team_id: UUID) -> TeamRecord | None:
        require_organization_config(scope)
        result = await self._session.execute(self._teams._select(scope).where(Team.id == team_id))
        row = result.scalar_one_or_none()
        return team_record(row) if row is not None else None

    async def team_members(
        self, scope: OrgScope, team_id: UUID, *, active_only: bool
    ) -> list[UserRecord]:
        require_organization_config(scope)
        statement = self._users._select(scope).where(User.team_id == team_id)
        if active_only:
            statement = statement.where(User.status == UserStatus.ACTIVE.value)
        statement = statement.order_by(func.lower(User.full_name), User.id)
        result = await self._session.execute(statement)
        return [user_record(row) for row in result.scalars().all()]

    async def manager_names(self, scope: OrgScope) -> Mapping[UUID, str]:
        require_organization_config(scope)
        managers = self._teams._select(scope).with_only_columns(Team.manager_id)
        result = await self._session.execute(
            self._users._select(scope)
            .where(User.id.in_(managers))
            .with_only_columns(User.id, User.full_name)
        )
        return {user_id: full_name for user_id, full_name in result.all()}

    async def member_counts(self, scope: OrgScope) -> Mapping[UUID, int]:
        require_organization_config(scope)
        result = await self._session.execute(
            self._users._select(scope)
            .where(User.team_id.is_not(None))
            .with_only_columns(User.team_id, func.count())
            .group_by(User.team_id)
        )
        return {team_id: count for team_id, count in result.all() if team_id is not None}

    async def list_stages(self, scope: OrgScope) -> list[StageRecord]:
        require_organization_config(scope)
        statement = self._stages._select(scope).order_by(PipelineStage.position, PipelineStage.id)
        result = await self._session.execute(statement)
        return [stage_record(row) for row in result.scalars().all()]

    async def get_stage(self, scope: OrgScope, stage_id: UUID) -> StageRecord | None:
        require_organization_config(scope)
        result = await self._session.execute(
            self._stages._select(scope).where(PipelineStage.id == stage_id)
        )
        row = result.scalar_one_or_none()
        return stage_record(row) if row is not None else None


__all__ = [
    "SqlOrganizationRepository",
    "organization_record",
    "stage_record",
    "team_record",
    "user_record",
]
