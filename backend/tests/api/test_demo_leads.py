"""The demo lead workflow end to end through the real application (demo mode, no database)."""

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio

from g1crm.api.demo_data import DEMO_EXECUTIVE_1, DEMO_EXECUTIVE_2, demo_leads
from g1crm.shared.settings import Environment
from tests.api.support import assert_err01, assert_security_headers, client_for, make_app

API = "/demo/api/v1"


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(make_app(demo_mode=True)) as c:
        yield c


@pytest.mark.asyncio
async def test_info_labels_the_demo(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/info")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["mode"] == "demo"
    assert "in-memory" in data["storage"]
    assert data["authentication"].startswith("none")
    assert_security_headers(response)


@pytest.mark.asyncio
async def test_list_returns_the_seeded_leads_newest_first(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/leads")

    body = response.json()
    assert response.status_code == 200
    assert body["meta"] == {"page": 1, "page_size": 25, "total_items": 9, "total_pages": 1}
    assert body["warnings"] == []
    created = [lead["created_at"] for lead in body["data"]]
    assert created == sorted(created, reverse=True)


@pytest.mark.asyncio
async def test_filter_by_one_or_more_statuses(client: httpx.AsyncClient) -> None:
    contacted = await client.get(f"{API}/leads", params={"status": "contacted"})
    several = await client.get(f"{API}/leads", params=[("status", "new"), ("status", "qualified")])
    invalid = await client.get(f"{API}/leads", params={"status": "proposal"})

    assert {lead["status"] for lead in contacted.json()["data"]} == {"contacted"}
    assert contacted.json()["meta"]["total_items"] == 2
    assert several.json()["meta"]["total_items"] == 4
    error = assert_err01(invalid, 422, "validation_failed")
    assert error["details"][0] == {
        "field": "query.status.0",
        "code": "invalid_choice",
        "message": "This value is not one of the allowed choices.",
    }


@pytest.mark.asyncio
async def test_paging(client: httpx.AsyncClient) -> None:
    second = await client.get(f"{API}/leads", params={"page": 2, "page_size": 4})

    assert second.json()["meta"] == {"page": 2, "page_size": 4, "total_items": 9, "total_pages": 3}
    assert len(second.json()["data"]) == 4


@pytest.mark.asyncio
async def test_the_full_workflow(client: httpx.AsyncClient) -> None:
    before = (await client.get(f"{API}/dashboard")).json()["data"]

    created = await client.post(
        f"{API}/leads",
        json={
            "first_name": "  Karan ",
            "last_name": "Malhotra",
            "email": "karan.malhotra@example.com",
            "company_name": "Northwind Traders (demo)",
            "source": "website",
        },
    )
    assert created.status_code == 201
    lead = created.json()["data"]
    assert lead["first_name"] == "Karan" and lead["status"] == "new" and lead["owner"] is None
    lead_id = lead["id"]

    detail = await client.get(f"{API}/leads/{lead_id}")
    assert detail.json()["data"] == lead

    assigned = await client.post(
        f"{API}/leads/{lead_id}/assign", json={"owner_id": str(DEMO_EXECUTIVE_1.id)}
    )
    assert assigned.json()["data"]["owner"] == {
        "id": str(DEMO_EXECUTIVE_1.id),
        "full_name": DEMO_EXECUTIVE_1.full_name,
    }

    contacted = await client.post(f"{API}/leads/{lead_id}/status", json={"status": "contacted"})
    qualified = await client.post(f"{API}/leads/{lead_id}/status", json={"status": "qualified"})
    assert contacted.json()["data"]["status"] == "contacted"
    assert qualified.json()["data"]["status"] == "qualified"

    after = (await client.get(f"{API}/dashboard")).json()["data"]
    assert after["total"] == before["total"] + 1
    assert after["qualified"] == before["qualified"] + 1
    assert after["new"] == before["new"]

    listed = await client.get(f"{API}/leads", params={"status": "qualified"})
    assert lead_id in {item["id"] for item in listed.json()["data"]}


@pytest.mark.asyncio
async def test_dashboard_counts_the_seed_data(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/dashboard")

    assert response.json() == {
        "data": {
            "total": 9,
            "new": 2,
            "contacted": 2,
            "qualified": 2,
            "unqualified": 1,
            "lost": 1,
            "converted": 1,
        },
        "warnings": [],
    }


@pytest.mark.asyncio
async def test_business_rule_errors_use_err01(client: httpx.AsyncClient) -> None:
    seeded = {lead.status.value: lead for lead in demo_leads()}
    new_id = seeded["new"].id
    converted_id = seeded["converted"].id

    skip = await client.post(f"{API}/leads/{new_id}/status", json={"status": "qualified"})
    assert_err01(skip, 409, "invalid_transition")

    convert = await client.post(f"{API}/leads/{new_id}/status", json={"status": "converted"})
    assert_err01(convert, 409, "invalid_transition")

    no_reason = await client.post(f"{API}/leads/{new_id}/status", json={"status": "lost"})
    error = assert_err01(no_reason, 422, "validation_failed")
    assert error["details"][0]["code"] == "lost_reason_required"

    read_only = await client.post(
        f"{API}/leads/{converted_id}/assign", json={"owner_id": str(DEMO_EXECUTIVE_2.id)}
    )
    assert_err01(read_only, 409, "record_read_only")


@pytest.mark.asyncio
async def test_validation_and_not_found(client: httpx.AsyncClient) -> None:
    missing_contact = await client.post(
        f"{API}/leads", json={"first_name": "A", "last_name": "B", "source": "other"}
    )
    error = assert_err01(missing_contact, 422, "validation_failed")
    assert error["details"][0]["code"] == "email_or_phone_required"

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

    unknown = await client.get(f"{API}/leads/0196f3c4-0000-7000-8000-000000000000")
    assert_err01(unknown, 404, "not_found")
    malformed = await client.get(f"{API}/leads/not-a-uuid")
    assert_err01(malformed, 404, "not_found")

    bad_owner = await client.post(
        f"{API}/leads/{demo_leads()[0].id}/assign",
        json={"owner_id": "0196f3c4-0000-7000-8000-000000000001"},
    )
    error = assert_err01(bad_owner, 404, "not_found")
    assert error["details"][0]["field"] == "body.owner_id"


@pytest.mark.asyncio
async def test_users_lists_the_demo_owners(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/users")

    names = {user["full_name"] for user in response.json()["data"]}
    assert DEMO_EXECUTIVE_1.full_name in names and len(names) == 4


@pytest.mark.asyncio
async def test_each_app_instance_starts_from_fresh_demo_data() -> None:
    async with client_for(make_app(demo_mode=True)) as first:
        await first.post(
            f"{API}/leads",
            json={"first_name": "A", "last_name": "B", "phone": "+910000000099", "source": "other"},
        )
        assert (await first.get(f"{API}/dashboard")).json()["data"]["total"] == 10
    async with client_for(make_app(demo_mode=True)) as second:
        assert (await second.get(f"{API}/dashboard")).json()["data"]["total"] == 9


@pytest.mark.asyncio
async def test_demo_routes_do_not_exist_without_demo_mode() -> None:
    for app in (make_app(), make_app(environment=Environment.PRODUCTION, debug=False)):
        async with client_for(app) as plain:
            for path in ("/leads", "/dashboard", "/info"):
                assert_err01(await plain.get(f"{API}{path}"), 404, "not_found")
