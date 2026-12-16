"""Identity routes approved for the MVP (Project Owner decision 2026-12-16; LLD 3.8.1, 3.8.2):

- ``POST /auth/login`` (AUTH-API-04, public);
- ``POST /auth/refresh`` (AUTH-API-06, public: refresh cookie and CSRF token);
- ``POST /auth/logout`` (AUTH-API-07, the caller's own session);
- ``GET /users/me`` (ME-API-01).

Cookies (LLD 3.5.1, D3-2, 4.4): ``__Secure-g1_refresh`` is ``HttpOnly; Secure;
SameSite=Strict; Path=/api/v1/auth/refresh``; ``__Host-g1_csrf`` is readable by the SPA,
``Secure; SameSite=Strict; Path=/``. Both last as long as the session (7 days from the last
refresh). The access token is only in the response body.

Signup, email verification, invitations, password reset, MFA and Super Admin login are not
approved for the MVP and have no route.
"""

from collections.abc import Callable
from typing import Annotated, Any, Final
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from g1crm.modules.identity.domain.secrets import PASSWORD_MAX_LENGTH, SESSION_LIFETIME
from g1crm.modules.identity.service.impl import IdentityService, IssuedSession
from g1crm.modules.identity.service.ports import LoginSteps, PrincipalState
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.envelopes import DataEnvelope
from g1crm.shared.errors import AuthenticationRequired
from g1crm.shared.fields import Input
from g1crm.shared.permissions import permissions_for

REFRESH_COOKIE: Final = "__Secure-g1_refresh"
REFRESH_COOKIE_PATH: Final = "/api/v1/auth/refresh"
CSRF_COOKIE: Final = "__Host-g1_csrf"
CSRF_HEADER: Final = "X-CSRF-Token"
_COOKIE_AGE: Final = int(SESSION_LIFETIME.total_seconds())


class LoginInput(Input):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class _View(BaseModel):
    model_config = ConfigDict(frozen=True)


class MeView(_View):
    id: UUID
    full_name: str
    email: str
    role: str
    team_id: UUID | None
    timezone: str
    permissions: list[str]


class OrganizationBrief(_View):
    """``OrganizationSummary`` (LLD 3.8.1): what every role may read."""

    id: UUID
    name: str
    currency: str
    default_country: str
    default_timezone: str
    status: str
    ai_enabled: bool


class LoginView(_View):
    access_token: str
    expires_in: int
    user: MeView
    organization: OrganizationBrief


class RefreshView(_View):
    access_token: str
    expires_in: int


def me_view(user_id: UUID, row: PrincipalState, permissions: list[str]) -> MeView:
    return MeView(
        id=user_id,
        full_name=row.full_name,
        email=row.email,
        role=row.role,
        team_id=row.team_id,
        timezone=row.timezone,
        permissions=sorted(permissions),
    )


def organization_brief(organization_id: UUID, row: PrincipalState) -> OrganizationBrief:
    return OrganizationBrief(
        id=organization_id,
        name=row.org_name,
        currency=row.currency,
        default_country=row.default_country,
        default_timezone=row.org_timezone,
        status=row.org_status,
        ai_enabled=row.ai_enabled,
    )


def _set_cookies(response: Response, issued: IssuedSession) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        issued.refresh_token,
        max_age=_COOKIE_AGE,
        path=REFRESH_COOKIE_PATH,
        secure=True,
        httponly=True,
        samesite="strict",
    )
    response.set_cookie(
        CSRF_COOKIE,
        issued.csrf_token,
        max_age=_COOKIE_AGE,
        path="/",
        secure=True,
        httponly=False,  # the SPA sends it back as X-CSRF-Token (double submit)
        samesite="strict",
    )


def _clear_cookies(response: Response) -> None:
    response.delete_cookie(
        REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, secure=True, httponly=True, samesite="strict"
    )
    response.delete_cookie(CSRF_COOKIE, path="/", secure=True, samesite="strict")


def build_router(
    context: Callable[..., Any],
    identity: Callable[..., Any],
    tenant_reads: Callable[..., Any],
) -> APIRouter:
    """``identity`` gives the ``IdentityService``; ``tenant_reads`` the request's ``crm_app``
    reads (after ``context`` has begun the unit of work)."""
    Ctx = Annotated[RequestContext, Depends(context)]  # noqa: N806 - type alias
    Identity = Annotated[IdentityService, Depends(identity)]  # noqa: N806
    Reads = Annotated[LoginSteps, Depends(tenant_reads)]  # noqa: N806
    router = APIRouter()

    @router.post("/auth/login", response_model=DataEnvelope[LoginView])
    async def login(
        body: LoginInput, request: Request, response: Response, service: Identity
    ) -> DataEnvelope[LoginView]:
        client = request.client.host if request.client is not None else None
        issued = await service.login(body.email, body.password, client)
        if issued.profile is None:  # the rows were read in the same transaction
            raise AuthenticationRequired("Authentication is required.")
        _set_cookies(response, issued)
        return DataEnvelope[LoginView](
            data=LoginView(
                access_token=issued.access_token,
                expires_in=issued.expires_in,
                user=me_view(
                    issued.principal_id,
                    issued.profile,
                    [p.value for p in permissions_for(Role(issued.profile.role))],
                ),
                organization=organization_brief(issued.organization_id, issued.profile),
            )
        )

    @router.post("/auth/refresh", response_model=DataEnvelope[RefreshView])
    async def refresh(
        request: Request, response: Response, service: Identity
    ) -> DataEnvelope[RefreshView]:
        issued = await service.refresh(
            request.cookies.get(REFRESH_COOKIE),
            request.headers.get(CSRF_HEADER),
            request.cookies.get(CSRF_COOKIE),
        )
        _set_cookies(response, issued)
        return DataEnvelope[RefreshView](
            data=RefreshView(access_token=issued.access_token, expires_in=issued.expires_in)
        )

    @router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
    async def logout(request: Request, ctx: Ctx, service: Identity, reads: Reads) -> Response:
        if ctx.user_id is None:
            raise AuthenticationRequired("Authentication is required.")
        await service.logout(
            ctx.session_id,
            request.headers.get(CSRF_HEADER),
            request.cookies.get(CSRF_COOKIE),
            reads,
            ctx.organization_id,
            ctx.user_id,
        )
        response = Response(status_code=status.HTTP_204_NO_CONTENT)
        _clear_cookies(response)
        return response

    @router.get("/users/me", response_model=DataEnvelope[MeView])
    async def me(ctx: Ctx, reads: Reads) -> DataEnvelope[MeView]:
        if ctx.user_id is None:
            raise AuthenticationRequired("Authentication is required.")
        row = await reads.principal(ctx.organization_id, ctx.user_id)
        if row is None:
            raise AuthenticationRequired("Authentication is required.")
        return DataEnvelope[MeView](
            data=me_view(ctx.user_id, row, [p.value for p in ctx.permissions])
        )

    return router
