"""The allowlist of unauthenticated routes (LLD 3.5.3; T-ARCH-11).

Every other route must depend on ``get_request_context`` or ``get_platform_context``
(``g1crm.api.deps``, added in F4b). ``tests/architecture/test_endpoint_auth.py`` checks the
route table against this module.

- ``PUBLIC_ROUTES``: the public endpoints that exist. The pre-authentication endpoints of
  LLD 3.5.3 (``/api/v1/auth/...``) are added here when F5 implements them.
- ``DEMO_ROUTES``: the demo-mode routes (``g1crm.api.demo``). They exist only when
  ``G1CRM_DEMO_MODE`` is on, which is refused in production, and each depends on
  ``g1crm.api.deps.get_demo_context`` (a fixed demo user, not authentication).
- ``DEVELOPMENT_DOCUMENTATION_PATHS``: FastAPI's interactive documentation. It is registered
  only outside production (``create_app``) and carries no data.
"""

from typing import Final

PUBLIC_ROUTES: Final = frozenset(
    {
        ("GET", "/health"),
        ("GET", "/health/db"),
    }
)

DEVELOPMENT_DOCUMENTATION_PATHS: Final = frozenset(
    {
        "/docs",
        "/docs/oauth2-redirect",
        "/openapi.json",
    }
)

DEMO_PREFIX: Final = "/demo/api/v1"

DEMO_ROUTES: Final = frozenset(
    {
        ("GET", f"{DEMO_PREFIX}/info"),
        ("GET", f"{DEMO_PREFIX}/users"),
        ("GET", f"{DEMO_PREFIX}/dashboard"),
        ("GET", f"{DEMO_PREFIX}/leads"),
        ("POST", f"{DEMO_PREFIX}/leads"),
        ("GET", f"{DEMO_PREFIX}/leads/{{lead_id}}"),
        ("POST", f"{DEMO_PREFIX}/leads/{{lead_id}}/status"),
        ("POST", f"{DEMO_PREFIX}/leads/{{lead_id}}/assign"),
    }
)
