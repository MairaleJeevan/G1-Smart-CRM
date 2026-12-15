"""Organization read routes (LLD 3.8.4 USR-API-01/03, 3.8.5 TEAM-API-01/02, 3.8.6 STG-API-01).

User invitations, role and team changes and stage management need authentication and
are out of the demo's scope: only the read endpoints exist.
"""

from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends

from g1crm.modules.organization.service import (
    AssignPurpose,
    PipelineService,
    StageView,
    TeamDetail,
    TeamService,
    TeamView,
    UserDirectory,
    UserSummary,
    UserView,
)
from g1crm.shared.context import RequestContext
from g1crm.shared.envelopes import DataEnvelope


def build_router(
    context: Callable[..., Any],
    users: Callable[..., Any],
    teams: Callable[..., Any],
    pipeline: Callable[..., Any],
) -> APIRouter:
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Users = Annotated[UserDirectory, Depends(users)]  # noqa: N806
    Teams = Annotated[TeamService, Depends(teams)]  # noqa: N806
    Pipeline = Annotated[PipelineService, Depends(pipeline)]  # noqa: N806
    router = APIRouter()

    @router.get("/users", response_model=DataEnvelope[list[UserView | UserSummary]])
    async def list_users(ctx: Ctx, service: Users) -> DataEnvelope[list[UserView | UserSummary]]:
        return DataEnvelope[list[UserView | UserSummary]](data=await service.list_users(ctx))

    @router.get("/users/assignable", response_model=DataEnvelope[list[UserSummary]])
    async def assignable(
        ctx: Ctx, service: Users, purpose: AssignPurpose = AssignPurpose.RECORD
    ) -> DataEnvelope[list[UserSummary]]:
        return DataEnvelope[list[UserSummary]](data=await service.assignable_users(ctx, purpose))

    @router.get("/teams", response_model=DataEnvelope[list[TeamView]])
    async def list_teams(ctx: Ctx, service: Teams) -> DataEnvelope[list[TeamView]]:
        return DataEnvelope[list[TeamView]](data=await service.list_teams(ctx))

    @router.get("/teams/{team_id}", response_model=DataEnvelope[TeamDetail])
    async def get_team(ctx: Ctx, service: Teams, team_id: UUID) -> DataEnvelope[TeamDetail]:
        return DataEnvelope[TeamDetail](data=await service.get_team(ctx, team_id))

    @router.get("/organization/pipeline-stages", response_model=DataEnvelope[list[StageView]])
    async def stages(ctx: Ctx, service: Pipeline) -> DataEnvelope[list[StageView]]:
        return DataEnvelope[list[StageView]](data=await service.list_stages(ctx))

    return router
