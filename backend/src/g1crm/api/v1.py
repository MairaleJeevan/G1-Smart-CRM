"""The authenticated CRM API under ``/api/v1`` (LLD Section 3; MVP subset approved by the
Project Owner on 2026-12-16).

Installed only when the database (``crm_app``), the ``crm_auth`` login and
``G1CRM_JWT_SIGNING_KEY`` are all configured; otherwise no ``/api/v1`` route exists and the
demo mode (``/demo/api/v1``) is the only CRM API.

Every route except ``POST /auth/login`` and ``POST /auth/refresh`` (``public_routes``)
depends on ``get_request_context`` (LLD 3.5.2; T-ARCH-11). Services come from the request's
``ServiceContainer`` over PostgreSQL, in the request's single ``crm_app`` transaction:
RLS and the module visibility rules apply to every read and write.
"""

from typing import Annotated, Final

from fastapi import APIRouter, Depends, FastAPI

from g1crm.api.deps import (
    RequestContextDep,
    get_ai_context,
    get_api_ai,
    get_identity_service,
    get_request_context,
    get_tenant_reads,
    request_service,
)
from g1crm.modules.ai.api.router import build_router as ai_router
from g1crm.modules.customers.api.router import build_router as customers_router
from g1crm.modules.identity.api.router import build_router as identity_router
from g1crm.modules.leads.api.router import build_router as leads_router
from g1crm.modules.notifications.api.router import build_router as notifications_router
from g1crm.modules.organization.api.router import build_router as organization_router
from g1crm.modules.organization.service import (
    AISettingsUpdate,
    AISettingsView,
    OrganizationService,
    OrganizationSettingsUpdate,
    OrganizationSummary,
    OrganizationView,
)
from g1crm.modules.reporting.api.router import build_router as reporting_router
from g1crm.modules.sales.api.router import build_router as sales_router
from g1crm.modules.work.api.router import build_router as work_router
from g1crm.shared.context import Permission, RequestContext
from g1crm.shared.envelopes import DataEnvelope
from g1crm.shared.record_rules import require_fresh
from g1crm.shared.settings import Settings

API_PREFIX: Final = "/api/v1"


def api_configured(settings: Settings) -> bool:
    return (
        settings.database_configured
        and settings.jwt_signing_key is not None
        and settings.db_login("crm_auth") is not None
    )


def _ai_settings(view: OrganizationView | OrganizationSummary) -> AISettingsView:
    if not isinstance(view, OrganizationView):  # pragma: no cover - callers require Org Admin
        raise TypeError("AI settings need the Org Admin view of the organization")
    return AISettingsView(
        ai_enabled=view.ai_enabled,
        ideal_customer_profile=view.ideal_customer_profile,
        updated_at=view.updated_at,
    )


async def _update_ai_settings(
    ctx: RequestContext, service: OrganizationService, body: AISettingsUpdate
) -> OrganizationView | OrganizationSummary:
    """ORG-API-04 through the existing service methods, in the request's transaction: the
    switch first (ORG-09), then the profile (ORG-10) with the ``updated_at`` it returned, as
    ``OrganizationService.set_ai_enabled`` documents. Each locks the row, requires
    ``org.administer``, checks the version and writes its own audit entry."""
    ctx.require(Permission.ORG_ADMINISTER)
    changes = body.changes()
    expected = body.expected_updated_at
    view: OrganizationView | None = None
    if body.ai_enabled is not None:
        view = await service.set_ai_enabled(ctx, body.ai_enabled, expected)
        expected = view.updated_at
    if "ideal_customer_profile" in changes:
        profile = OrganizationSettingsUpdate(
            ideal_customer_profile=body.ideal_customer_profile, expected_updated_at=expected
        )
        view = await service.update_settings(ctx, profile, expected)
    if view is not None:
        return view
    current = await service.settings(ctx)  # nothing to change: still a fresh version
    require_fresh(_ai_settings(current).updated_at, expected)
    return current


def _organization_router() -> APIRouter:
    """ORG-API-01: Org Admins get ``OrganizationView``, everyone else the summary.
    ORG-API-03, 04: the AI settings, Org Admin only."""
    router = APIRouter()
    Organization = Annotated[  # noqa: N806 - type alias
        OrganizationService, Depends(request_service("organization"))
    ]

    @router.get(
        "/organization", response_model=DataEnvelope[OrganizationView | OrganizationSummary]
    )
    async def organization(
        ctx: RequestContextDep, service: Organization
    ) -> DataEnvelope[OrganizationView | OrganizationSummary]:
        return DataEnvelope[OrganizationView | OrganizationSummary](
            data=await service.settings(ctx)
        )

    @router.get("/organization/ai-settings", response_model=DataEnvelope[AISettingsView])
    async def ai_settings(
        ctx: RequestContextDep, service: Organization
    ) -> DataEnvelope[AISettingsView]:
        ctx.require(Permission.ORG_ADMINISTER)
        return DataEnvelope[AISettingsView](data=_ai_settings(await service.settings(ctx)))

    @router.patch("/organization/ai-settings", response_model=DataEnvelope[AISettingsView])
    async def update_ai_settings(
        body: AISettingsUpdate, ctx: RequestContextDep, service: Organization
    ) -> DataEnvelope[AISettingsView]:
        view = await _update_ai_settings(ctx, service, body)
        return DataEnvelope[AISettingsView](data=_ai_settings(view))

    return router


def install_api(app: FastAPI, settings: Settings) -> None:
    if not api_configured(settings):
        return
    ctx = get_request_context
    routers = (
        identity_router(ctx, get_identity_service, get_tenant_reads),
        _organization_router(),
        organization_router(
            ctx, request_service("users"), request_service("teams"), request_service("pipeline")
        ),
        customers_router(ctx, request_service("customers"), request_service("contacts")),
        sales_router(ctx, request_service("opportunities")),
        leads_router(ctx, request_service("leads")),
        work_router(ctx, request_service("tasks"), request_service("activities")),
        reporting_router(ctx, request_service("reporting")),
        notifications_router(ctx, request_service("notifications")),
    )
    for router in routers:
        app.include_router(router, prefix=API_PREFIX)
    # AI: the request's transaction ends once the context is built (AIP8; g1crm.api.ai_wiring).
    app.include_router(ai_router(get_ai_context, get_api_ai), prefix=API_PREFIX, tags=["ai"])
