"""Demo mode wiring (Project Owner decision for the presentation demo).

When ``G1CRM_DEMO_MODE=true`` (refused in production), ``install_demo`` registers the lead
workflow under ``/demo/api/v1``:

- the real leads module (domain rules, ``LeadServiceImpl``, router);
- an **in-memory** lead repository and owner directory with fictional demo data
  (``g1crm.api.demo_data``), fresh for each application instance;
- one fixed demo Org Admin context for every request (``deps.get_demo_context``): **no
  authentication**.

Nothing here touches the database. Replacing the in-memory repository with the PostgreSQL
``LeadRepository`` (F3/F6) and the demo context with ``get_request_context`` (F4b/F5)
leaves the module, service and router unchanged.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request
from pydantic import BaseModel

from g1crm.api.demo_data import DEMO_ADMIN, DemoState, build_demo_state
from g1crm.api.deps import get_demo_context
from g1crm.api.public_routes import DEMO_PREFIX
from g1crm.modules.leads.api.router import build_router
from g1crm.modules.leads.api.schemas import DataEnvelope
from g1crm.modules.leads.service.dtos import UserRef
from g1crm.modules.leads.service.impl import LeadServiceImpl
from g1crm.modules.leads.service.interface import LeadService
from g1crm.shared.clock import SystemClock
from g1crm.shared.context import RequestContext
from g1crm.shared.settings import Settings

DemoContext = Annotated[RequestContext, Depends(get_demo_context)]


class DemoInfo(BaseModel):
    mode: str
    storage: str
    authentication: str
    acting_user: UserRef


def get_demo_state(request: Request) -> DemoState:
    state = getattr(request.app.state, "demo", None)
    if not isinstance(state, DemoState):
        raise RuntimeError("Demo mode is not installed.")
    return state


def get_demo_lead_service(request: Request) -> LeadService:
    state = get_demo_state(request)
    return LeadServiceImpl(state.leads, state.owners, SystemClock())


def _demo_router() -> APIRouter:
    router = APIRouter()

    @router.get("/info", response_model=DataEnvelope[DemoInfo])
    async def info(ctx: DemoContext) -> DataEnvelope[DemoInfo]:
        return DataEnvelope[DemoInfo](
            data=DemoInfo(
                mode="demo",
                storage="in-memory (lost on restart); no database",
                authentication="none: every request acts as the fixed demo Org Admin",
                acting_user=UserRef(id=ctx.user_id, full_name=DEMO_ADMIN.full_name),
            )
        )

    @router.get("/users", response_model=DataEnvelope[list[UserRef]])
    async def users(ctx: DemoContext, request: Request) -> DataEnvelope[list[UserRef]]:
        owners = await get_demo_state(request).owners.assignable(ctx)
        return DataEnvelope[list[UserRef]](data=list(owners))

    return router


def install_demo(app: FastAPI, settings: Settings) -> None:
    if not settings.demo_mode or settings.is_production:
        return
    app.state.demo = build_demo_state()
    app.include_router(_demo_router(), prefix=DEMO_PREFIX, tags=["demo"])
    app.include_router(
        build_router(get_demo_context, get_demo_lead_service), prefix=DEMO_PREFIX, tags=["demo"]
    )
