"""The allowlist of unauthenticated routes (LLD 3.5.3; T-ARCH-11).

Every other route must depend on ``get_request_context`` or ``get_platform_context``
(``g1crm.api.deps``, added in F4b). ``tests/architecture/test_endpoint_auth.py`` checks the
route table against this module.

- ``PUBLIC_ROUTES``: the public endpoints that exist. Of the pre-authentication endpoints of
  LLD 3.5.3 only login and refresh exist (MVP subset, Project Owner decision 2026-12-16);
  they are installed only when authentication is configured (``g1crm.api.v1``).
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
        ("POST", "/api/v1/auth/login"),  # AUTH-API-04
        ("POST", "/api/v1/auth/refresh"),  # AUTH-API-06: refresh cookie and CSRF token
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
        ("GET", f"{DEMO_PREFIX}/users/assignable"),
        ("GET", f"{DEMO_PREFIX}/teams"),
        ("GET", f"{DEMO_PREFIX}/teams/{{team_id}}"),
        ("GET", f"{DEMO_PREFIX}/organization/pipeline-stages"),
        ("GET", f"{DEMO_PREFIX}/customers"),
        ("POST", f"{DEMO_PREFIX}/customers/duplicate-check"),
        ("POST", f"{DEMO_PREFIX}/customers"),
        ("GET", f"{DEMO_PREFIX}/customers/{{customer_id}}"),
        ("PATCH", f"{DEMO_PREFIX}/customers/{{customer_id}}"),
        ("POST", f"{DEMO_PREFIX}/customers/{{customer_id}}/assign"),
        ("POST", f"{DEMO_PREFIX}/customers/{{customer_id}}/archive"),
        ("POST", f"{DEMO_PREFIX}/customers/{{customer_id}}/restore"),
        ("GET", f"{DEMO_PREFIX}/customers/{{customer_id}}/history"),
        ("GET", f"{DEMO_PREFIX}/contacts"),
        ("POST", f"{DEMO_PREFIX}/contacts/duplicate-check"),
        ("POST", f"{DEMO_PREFIX}/contacts"),
        ("GET", f"{DEMO_PREFIX}/contacts/{{contact_id}}"),
        ("PATCH", f"{DEMO_PREFIX}/contacts/{{contact_id}}"),
        ("POST", f"{DEMO_PREFIX}/contacts/{{contact_id}}/assign"),
        ("POST", f"{DEMO_PREFIX}/contacts/{{contact_id}}/archive"),
        ("POST", f"{DEMO_PREFIX}/contacts/{{contact_id}}/restore"),
        ("GET", f"{DEMO_PREFIX}/contacts/{{contact_id}}/history"),
        ("GET", f"{DEMO_PREFIX}/opportunities"),
        ("GET", f"{DEMO_PREFIX}/opportunities/pipeline"),
        ("POST", f"{DEMO_PREFIX}/opportunities"),
        ("GET", f"{DEMO_PREFIX}/opportunities/{{opportunity_id}}"),
        ("PATCH", f"{DEMO_PREFIX}/opportunities/{{opportunity_id}}"),
        ("POST", f"{DEMO_PREFIX}/opportunities/{{opportunity_id}}/stage"),
        ("POST", f"{DEMO_PREFIX}/opportunities/{{opportunity_id}}/assign"),
        ("POST", f"{DEMO_PREFIX}/opportunities/{{opportunity_id}}/archive"),
        ("POST", f"{DEMO_PREFIX}/opportunities/{{opportunity_id}}/restore"),
        ("GET", f"{DEMO_PREFIX}/opportunities/{{opportunity_id}}/history"),
        ("GET", f"{DEMO_PREFIX}/leads"),
        ("POST", f"{DEMO_PREFIX}/leads/duplicate-check"),
        ("POST", f"{DEMO_PREFIX}/leads"),
        ("GET", f"{DEMO_PREFIX}/leads/{{lead_id}}"),
        ("PATCH", f"{DEMO_PREFIX}/leads/{{lead_id}}"),
        ("POST", f"{DEMO_PREFIX}/leads/{{lead_id}}/status"),
        ("POST", f"{DEMO_PREFIX}/leads/{{lead_id}}/assign"),
        ("POST", f"{DEMO_PREFIX}/leads/{{lead_id}}/convert"),
        ("POST", f"{DEMO_PREFIX}/leads/{{lead_id}}/archive"),
        ("POST", f"{DEMO_PREFIX}/leads/{{lead_id}}/restore"),
        ("GET", f"{DEMO_PREFIX}/leads/{{lead_id}}/history"),
        ("GET", f"{DEMO_PREFIX}/tasks"),
        ("GET", f"{DEMO_PREFIX}/tasks/my"),
        ("GET", f"{DEMO_PREFIX}/tasks/my/summary"),
        ("POST", f"{DEMO_PREFIX}/tasks"),
        ("GET", f"{DEMO_PREFIX}/tasks/{{task_id}}"),
        ("PATCH", f"{DEMO_PREFIX}/tasks/{{task_id}}"),
        ("POST", f"{DEMO_PREFIX}/tasks/{{task_id}}/archive"),
        ("POST", f"{DEMO_PREFIX}/tasks/{{task_id}}/restore"),
        ("GET", f"{DEMO_PREFIX}/activities"),
        ("GET", f"{DEMO_PREFIX}/activities/recent"),
        ("POST", f"{DEMO_PREFIX}/activities"),
        ("GET", f"{DEMO_PREFIX}/activities/{{activity_id}}"),
        ("PATCH", f"{DEMO_PREFIX}/activities/{{activity_id}}"),
        ("POST", f"{DEMO_PREFIX}/activities/{{activity_id}}/archive"),
        ("POST", f"{DEMO_PREFIX}/activities/{{activity_id}}/restore"),
        ("GET", f"{DEMO_PREFIX}/dashboard"),
        ("GET", f"{DEMO_PREFIX}/reports/sales-performance"),
        ("GET", f"{DEMO_PREFIX}/reports/sales-performance/export"),
        ("GET", f"{DEMO_PREFIX}/reports/leads"),
        ("GET", f"{DEMO_PREFIX}/reports/pipeline"),
        # AI (LLD 3.8.17 to 3.8.19; Section 6). 503 "not configured" without a key.
        ("GET", f"{DEMO_PREFIX}/ai/status"),
        ("POST", f"{DEMO_PREFIX}/ai/leads/{{lead_id}}/score"),
        ("POST", f"{DEMO_PREFIX}/ai/leads/{{lead_id}}/follow-up"),
        ("POST", f"{DEMO_PREFIX}/ai/chat"),
        ("GET", f"{DEMO_PREFIX}/ai/conversations"),
        ("GET", f"{DEMO_PREFIX}/ai/conversations/{{conversation_id}}"),
    }
)
