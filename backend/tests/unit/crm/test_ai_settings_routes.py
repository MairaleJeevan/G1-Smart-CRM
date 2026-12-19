"""ORG-API-03, 04 over HTTP: the organization's AI settings, Org Admin only.

The request context is replaced by one of the demo contexts, with the demo services (real
organization service, in-memory tables). Authentication itself is covered by
``tests/architecture/test_endpoint_auth.py``; row locks and RLS by the PostgreSQL tests."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from g1crm.api.app import create_app
from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import ORG
from g1crm.api.deps import get_request_context
from g1crm.modules.audit.service import AuditAction
from g1crm.shared.context import RequestContext
from g1crm.shared.records import RecordType
from g1crm.shared.settings import Environment
from tests.architecture.test_endpoint_auth import AUTH_CONFIGURED
from tests.conftest import make_settings
from tests.unit.crm.support import ADMIN_CTX, MANAGER_CTX, PRIYA_CTX, VIEWER_CTX, services
from tests.unit.crm.test_organization_writes import audit_of

AI_SETTINGS = "/api/v1/organization/ai-settings"


class Caller:
    def __init__(self) -> None:
        self.ctx: RequestContext = ADMIN_CTX
        self.services: DemoServices = services()


@pytest.fixture
def caller() -> Caller:
    return Caller()


@pytest.fixture
def client(caller: Caller) -> Iterator[TestClient]:
    app = create_app(make_settings(environment=Environment.DEVELOPMENT, **AUTH_CONFIGURED))

    async def as_caller(request: Request) -> RequestContext:
        request.state.services = caller.services
        return caller.ctx

    app.dependency_overrides[get_request_context] = as_caller
    # No lifespan: nothing connects.
    yield TestClient(app, base_url="https://testserver")


def version(caller: Caller) -> str:
    return caller.services.tables.organization.organizations[ORG].updated_at.isoformat()


def test_org_admin_reads_only_the_ai_settings(client: TestClient, caller: Caller) -> None:
    response = client.get(AI_SETTINGS)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert set(data) == {"ai_enabled", "ideal_customer_profile", "updated_at"}
    assert data["ai_enabled"] is False


@pytest.mark.parametrize("ctx", [MANAGER_CTX, PRIYA_CTX, VIEWER_CTX], ids=lambda c: c.role)
def test_only_org_admins_may_read_or_change_them(
    client: TestClient, caller: Caller, ctx: RequestContext
) -> None:
    caller.ctx = ctx
    before = version(caller)

    assert client.get(AI_SETTINGS).status_code == 403
    refused = client.patch(AI_SETTINGS, json={"ai_enabled": True, "expected_updated_at": before})
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "permission_denied"
    assert version(caller) == before


@pytest.mark.asyncio
async def test_the_switch_and_profile_change_together_and_are_audited(
    client: TestClient, caller: Caller
) -> None:
    response = client.patch(
        AI_SETTINGS,
        json={
            "ai_enabled": True,
            "ideal_customer_profile": "Textile mills",
            "expected_updated_at": version(caller),
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert (data["ai_enabled"], data["ideal_customer_profile"]) == (True, "Textile mills")
    assert datetime.fromisoformat(data["updated_at"]).isoformat() == version(caller)
    stored = caller.services.tables.organization.organizations[ORG]
    assert stored.ai_enabled is True
    audit = await audit_of(caller.services, RecordType.ORGANIZATION, ORG)
    assert audit == [AuditAction.SETTINGS_CHANGED] * 2


def test_a_stale_version_is_refused_and_changes_nothing(client: TestClient, caller: Caller) -> None:
    before = version(caller)
    changed = client.patch(AI_SETTINGS, json={"ai_enabled": True, "expected_updated_at": before})
    assert changed.status_code == 200

    stale = client.patch(AI_SETTINGS, json={"ai_enabled": False, "expected_updated_at": before})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "stale_record"
    assert caller.services.tables.organization.organizations[ORG].ai_enabled is True
    empty = client.patch(AI_SETTINGS, json={"expected_updated_at": before})
    assert empty.status_code == 409


@pytest.mark.parametrize(
    "body",
    [{"ai_enabled": None}, {"ai_enabled": "yes please"}, {"unknown": 1}, {}],
    ids=["null", "not a boolean", "unknown field", "no version"],
)
def test_malformed_changes_are_refused(
    client: TestClient, caller: Caller, body: dict[str, object]
) -> None:
    payload = body if body == {} else body | {"expected_updated_at": version(caller)}
    before = version(caller)

    assert client.patch(AI_SETTINGS, json=payload).status_code == 422
    assert version(caller) == before


def test_the_profile_can_be_cleared(client: TestClient, caller: Caller) -> None:
    set_it = client.patch(
        AI_SETTINGS,
        json={"ideal_customer_profile": "Mills", "expected_updated_at": version(caller)},
    )
    assert set_it.status_code == 200
    cleared = client.patch(
        AI_SETTINGS,
        json={"ideal_customer_profile": None, "expected_updated_at": version(caller)},
    )
    assert cleared.status_code == 200
    assert cleared.json()["data"]["ideal_customer_profile"] is None
    assert cleared.json()["data"]["ai_enabled"] is False
