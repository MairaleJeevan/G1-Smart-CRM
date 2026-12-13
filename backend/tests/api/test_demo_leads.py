"""The demo CRM end to end through the real application (demo mode, no database)."""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio

from g1crm.api.demo_data import DEMO_EXECUTIVE_1, DEMO_EXECUTIVE_2, demo_id, stage_id
from g1crm.shared.settings import Environment
from tests.api.support import assert_err01, assert_security_headers, client_for, make_app

API = "/demo/api/v1"


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(make_app(demo_mode=True)) as c:
        yield c


async def data(response: httpx.Response, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json()["data"]


@pytest.mark.asyncio
async def test_info_labels_the_demo(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/info")

    info = await data(response)
    assert info["mode"] == "demo"
    assert "in-memory" in info["storage"]
    assert info["authentication"].startswith("none")
    assert "fictional" in info["data"]
    assert info["acting_user"]["role"] == "org_admin"
    assert "record.archive" in info["acting_user"]["permissions"]
    assert_security_headers(response)


@pytest.mark.asyncio
async def test_seed_volumes(client: httpx.AsyncClient) -> None:
    totals = {}
    for path in ("leads", "contacts", "customers", "opportunities", "tasks"):
        totals[path] = (await client.get(f"{API}/{path}")).json()["meta"]["total_items"]
    activities = await data(await client.get(f"{API}/activities/recent", params={"limit": 50}))
    users = await data(await client.get(f"{API}/users"))
    teams = await data(await client.get(f"{API}/teams"))

    assert totals["leads"] >= 20 and totals["contacts"] >= 10 and totals["customers"] >= 5
    assert totals["opportunities"] >= 10 and totals["tasks"] >= 15 and len(activities) >= 20
    assert len(users) >= 6 and len(teams) == 2
    assert all(
        c["name"].endswith("(demo)") for c in (await client.get(f"{API}/customers")).json()["data"]
    )


@pytest.mark.asyncio
async def test_list_paging_sorting_and_filters(client: httpx.AsyncClient) -> None:
    second = await client.get(f"{API}/leads", params={"page": 2, "page_size": 5})
    by_name = await client.get(f"{API}/leads", params={"sort": "name", "page_size": 100})
    contacted = await client.get(f"{API}/leads", params={"status": "contacted"})
    bad_sort = await client.get(f"{API}/leads", params={"sort": "salary"})
    bad_status = await client.get(f"{API}/leads", params={"status": "proposal"})

    assert second.json()["meta"]["page"] == 2 and len(second.json()["data"]) == 5
    names = [lead["last_name"].lower() for lead in by_name.json()["data"]]
    assert names == sorted(names)
    assert {lead["status"] for lead in contacted.json()["data"]} == {"contacted"}
    assert assert_err01(bad_sort, 422, "validation_failed")["details"][0]["field"] == "query.sort"
    error = assert_err01(bad_status, 422, "validation_failed")
    assert error["details"][0]["code"] == "invalid_choice"


@pytest.mark.asyncio
async def test_lead_to_deal_workflow(client: httpx.AsyncClient) -> None:
    before = await data(await client.get(f"{API}/dashboard"))

    lead = await data(
        await client.post(
            f"{API}/leads",
            json={
                "first_name": "  Karan ",
                "last_name": "Sethi",
                "email": "karan.sethi@example.com",
                "company_name": "Northwind Traders (demo)",
                "source": "website",
                "estimated_budget": "150000",
            },
        ),
        201,
    )
    assert lead["first_name"] == "Karan" and lead["status"] == "new"
    assert lead["estimated_budget"] == "150000.00"

    for status in ("contacted", "qualified"):
        lead = await data(
            await client.post(
                f"{API}/leads/{lead['id']}/status",
                json={"status": status, "expected_updated_at": lead["updated_at"]},
            )
        )
    assert "convert" in lead["allowed_actions"]

    result = await data(
        await client.post(
            f"{API}/leads/{lead['id']}/convert",
            json={
                "customer": {"action": "create", "new": {"name": "Northwind Traders (demo)"}},
                "contact": {
                    "action": "create",
                    "new": {"first_name": "Karan", "last_name": "Sethi", "email": "k2@example.com"},
                },
                "opportunity": {
                    "create": True,
                    "name": "Northwind CRM rollout",
                    "value": "150000",
                    "stage_id": str(stage_id("Qualification")),
                    "expected_close_date": "2027-02-28",
                },
                "expected_updated_at": lead["updated_at"],
            },
        )
    )
    assert result["lead"]["status"] == "converted"
    deal = await data(await client.get(f"{API}/opportunities/{result['opportunity']['id']}"))
    assert deal["customer"]["id"] == result["customer"]["id"]
    assert deal["primary_contact"]["id"] == result["contact"]["id"]

    moved = await data(
        await client.post(
            f"{API}/opportunities/{deal['id']}/stage",
            json={"stage_id": str(stage_id("Won")), "expected_updated_at": deal["updated_at"]},
        )
    )
    assert moved["closed_at"] is not None

    after = await data(await client.get(f"{API}/dashboard"))
    assert after["metrics"]["total_leads"] == before["metrics"]["total_leads"] + 1
    assert after["metrics"]["won"]["count"] == before["metrics"]["won"]["count"] + 1
    history = await data(await client.get(f"{API}/leads/{lead['id']}/history"))
    assert [h["action"] for h in history][:1] == ["converted"]


@pytest.mark.asyncio
async def test_failed_conversion_saves_nothing(client: httpx.AsyncClient) -> None:
    """LEAD-12: the customer is created first, then the deal fails; everything rolls back."""
    qualified = await data(await client.get(f"{API}/leads/{demo_id('lead', 10)}"))
    customers_before = (await client.get(f"{API}/customers")).json()["meta"]["total_items"]

    failed = await client.post(
        f"{API}/leads/{qualified['id']}/convert",
        json={
            "customer": {"action": "create", "new": {"name": "Half Done (demo)"}},
            "contact": {
                "action": "create",
                "new": {"first_name": "A", "last_name": "B", "phone": "+91 90000 99999"},
            },
            "opportunity": {
                "create": True,
                "name": "Lost at once",
                "value": "10",
                "stage_id": str(stage_id("Lost")),  # no lost reason: 422
                "expected_close_date": "2027-01-01",
            },
            "expected_updated_at": qualified["updated_at"],
        },
    )

    assert_err01(failed, 422, "validation_failed")
    assert (await client.get(f"{API}/customers")).json()["meta"]["total_items"] == customers_before
    unchanged = await data(await client.get(f"{API}/leads/{qualified['id']}"))
    assert unchanged["status"] == "qualified"


@pytest.mark.asyncio
async def test_business_rule_errors_use_err01(client: httpx.AsyncClient) -> None:
    new = await data(await client.get(f"{API}/leads/{demo_id('lead', 2)}"))
    converted = await data(await client.get(f"{API}/leads/{demo_id('lead', 16)}"))
    stamp = new["updated_at"]

    skip = await client.post(
        f"{API}/leads/{new['id']}/status",
        json={"status": "qualified", "expected_updated_at": stamp},
    )
    assert_err01(skip, 409, "invalid_transition")
    no_reason = await client.post(
        f"{API}/leads/{new['id']}/status", json={"status": "lost", "expected_updated_at": stamp}
    )
    assert (
        assert_err01(no_reason, 422, "validation_failed")["details"][0]["code"]
        == "lost_reason_required"
    )
    stale = await client.post(
        f"{API}/leads/{new['id']}/status",
        json={"status": "contacted", "expected_updated_at": "2020-01-01T00:00:00Z"},
    )
    assert_err01(stale, 409, "stale_record")
    read_only = await client.post(
        f"{API}/leads/{converted['id']}/assign",
        json={"owner_id": str(DEMO_EXECUTIVE_2.id), "expected_updated_at": converted["updated_at"]},
    )
    assert_err01(read_only, 409, "record_read_only")
    open_deals = await client.post(f"{API}/customers/{demo_id('customer', 'sunrise')}/archive")
    assert_err01(open_deals, 409, "open_opportunities")


@pytest.mark.asyncio
async def test_validation_and_not_found(client: httpx.AsyncClient) -> None:
    missing_contact = await client.post(
        f"{API}/leads", json={"first_name": "A", "last_name": "B", "source": "other"}
    )
    assert (
        assert_err01(missing_contact, 422, "validation_failed")["details"][0]["code"]
        == "email_or_phone_required"
    )

    forged = await client.post(
        f"{API}/leads",
        json={
            "first_name": "A",
            "last_name": "B",
            "email": "a@example.com",
            "source": "other",
            "organization_id": "00000000-0000-0000-0000-000000000000",
        },
    )
    error = assert_err01(forged, 422, "validation_failed")
    assert {
        "field": "body.organization_id",
        "code": "unknown_field",
        "message": "This field is not allowed.",
    } in error["details"]
    assert_err01(
        await client.get(f"{API}/leads/0196f3c4-0000-7000-8000-000000000000"), 404, "not_found"
    )
    assert_err01(await client.get(f"{API}/leads/not-a-uuid"), 404, "not_found")

    lead = await data(await client.get(f"{API}/leads/{demo_id('lead', 1)}"))
    bad_owner = await client.post(
        f"{API}/leads/{lead['id']}/assign",
        json={
            "owner_id": "0196f3c4-0000-7000-8000-000000000001",
            "expected_updated_at": lead["updated_at"],
        },
    )
    assert assert_err01(bad_owner, 404, "not_found")["details"][0]["field"] == "body.owner_id"


@pytest.mark.asyncio
async def test_kanban_and_task_workflow(client: httpx.AsyncClient) -> None:
    pipeline = await data(await client.get(f"{API}/opportunities/pipeline"))
    first = pipeline["columns"][0]
    cards = (
        await client.get(f"{API}/opportunities", params={"stage_id": first["stage"]["id"]})
    ).json()
    assert cards["meta"]["total_items"] == first["count"]

    task = await data(
        await client.post(
            f"{API}/tasks",
            json={
                "title": "Demo follow-up",
                "due_at": "2020-01-01T09:00:00Z",
                "assignee_id": str(DEMO_EXECUTIVE_1.id),
                "related": {"type": "customer", "id": str(demo_id("customer", "sunrise"))},
            },
        ),
        201,
    )
    assert task["is_overdue"] and task["related"]["label"] == "Sunrise Textiles (demo)"
    done = await data(
        await client.patch(
            f"{API}/tasks/{task['id']}",
            json={"status": "completed", "expected_updated_at": task["updated_at"]},
        )
    )
    assert done["completed_at"] is not None and not done["is_overdue"]

    logged = await data(
        await client.post(
            f"{API}/activities",
            json={
                "type": "meeting",
                "subject": "Quarterly review",
                "duration_minutes": 45,
                "related": {"type": "customer", "id": str(demo_id("customer", "sunrise"))},
            },
        ),
        201,
    )
    timeline = (
        await client.get(
            f"{API}/activities",
            params={"record_type": "customer", "record_id": str(demo_id("customer", "sunrise"))},
        )
    ).json()
    assert timeline["data"][0]["id"] == logged["activity"]["id"]


@pytest.mark.asyncio
async def test_reports_and_csv(client: httpx.AsyncClient) -> None:
    performance = await data(
        await client.get(f"{API}/reports/sales-performance", params={"range": "this_year"})
    )
    leads = await data(await client.get(f"{API}/reports/leads", params={"range": "this_year"}))
    pipeline = await data(
        await client.get(f"{API}/reports/pipeline", params={"range": "this_year"})
    )
    export = await client.get(f"{API}/reports/sales-performance/export")
    custom = await client.get(
        f"{API}/dashboard", params={"range": "custom", "from": "2026-02-01", "to": "2026-01-01"}
    )

    assert {r["user"]["full_name"] for r in performance["rows"]} >= {DEMO_EXECUTIVE_1.full_name}
    assert sum(s["created"] for s in leads["sources"]) == leads["total"]
    assert pipeline["active"]["count"] == sum(s["count"] for s in pipeline["stages"])
    assert export.headers["content-type"].startswith("text/csv")
    assert "attachment" in export.headers["content-disposition"]
    assert_err01(custom, 422, "validation_failed")


@pytest.mark.asyncio
async def test_each_app_instance_starts_from_fresh_demo_data() -> None:
    async with client_for(make_app(demo_mode=True)) as first:
        await first.post(
            f"{API}/leads",
            json={
                "first_name": "A",
                "last_name": "B",
                "phone": "+91 90000 88888",
                "source": "other",
            },
        )
        assert (await first.get(f"{API}/leads")).json()["meta"]["total_items"] == 25
    async with client_for(make_app(demo_mode=True)) as second:
        assert (await second.get(f"{API}/leads")).json()["meta"]["total_items"] == 24


@pytest.mark.asyncio
async def test_demo_routes_do_not_exist_without_demo_mode() -> None:
    for app in (make_app(), make_app(environment=Environment.PRODUCTION, debug=False)):
        async with client_for(app) as plain:
            for path in ("/leads", "/dashboard", "/info", "/customers", "/opportunities", "/tasks"):
                assert_err01(await plain.get(f"{API}{path}"), 404, "not_found")
