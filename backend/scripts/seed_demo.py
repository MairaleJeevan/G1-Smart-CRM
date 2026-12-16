"""Seed one fictional demo organization into a bootstrapped throwaway database (RB-09, Project
Owner decision 2026-12-16: local demo only).

Run from ``backend`` with the virtual environment active:

    python scripts/seed_demo.py

It reads the operator's own settings (``.env``); it never prints a setting's value. Needed:

- ``G1CRM_DB_HOST``, ``G1CRM_DB_NAME``: the throwaway database. A development or system
  database name is refused before connecting, and the database must carry the bootstrap
  provenance marker (``ops/db/bootstrap_roles.sql``), as for the integration tests;
- ``G1CRM_DB_MIGRATE_USER`` / ``_PASSWORD``: inserts the organization, its users, team and
  stages as ``crm_owner`` (sign-up is not part of the MVP);
- ``G1CRM_DB_USER`` / ``_PASSWORD`` = ``crm_app``, ``G1CRM_DB_AUTH_USER`` / ``_PASSWORD`` =
  ``crm_auth`` and ``G1CRM_JWT_SIGNING_KEY``: the CRM records are created through the real
  ``/api/v1`` API, signed in as the demo users, so every business rule, audit entry and RLS
  policy applies.

The demo password is ``G1CRM_DEMO_PASSWORD`` when set (at least 10 characters, a letter and a
digit), otherwise a random one that is printed once. All five users share it.

The script refuses to run twice on the same database (the demo emails are unique).
"""

import asyncio
import os
import re
import secrets
import sys
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final
from uuid import UUID, uuid4

import httpx
from argon2 import PasswordHasher
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from g1crm.api.app import create_app
from g1crm.shared.db.engine import DatabaseCredentials, build_identity_url
from g1crm.shared.db.target_guard import (
    DATABASE_PROVENANCE_SQL,
    check_database_provenance,
    refuse_protected_database,
)
from g1crm.shared.db.uow import SET_TENANT_CONTEXT
from g1crm.shared.settings import Settings

ORGANIZATION: Final = "Lotus Peak Solutions (fictional demo)"
DOMAIN: Final = "lotuspeak.example"  # reserved for examples: no real mailbox
REQUIRED_REVISION: Final = "0004_identity"


def demo_password() -> tuple[str, bool]:
    given = os.environ.get("G1CRM_DEMO_PASSWORD")
    if given is not None:
        if len(given) < 10 or not re.search(r"[A-Za-z]", given) or not re.search(r"\d", given):
            sys.exit("G1CRM_DEMO_PASSWORD needs at least 10 characters, a letter and a digit.")
        return given, False
    return f"Demo-{secrets.token_urlsafe(9)}-7", True


def check_settings(settings: Settings) -> None:
    missing = [
        name
        for name, present in (
            ("G1CRM_DB_HOST", settings.db_host),
            ("G1CRM_DB_NAME", settings.db_name),
            ("G1CRM_DB_USER", settings.db_user),
            ("G1CRM_DB_MIGRATE_USER", settings.db_login("crm_migrate")),
            ("G1CRM_DB_AUTH_USER", settings.db_login("crm_auth")),
            ("G1CRM_JWT_SIGNING_KEY", settings.jwt_signing_key),
        )
        if present is None
    ]
    if missing:
        sys.exit("Missing settings: " + ", ".join(missing))
    if settings.db_user != "crm_app":
        sys.exit("G1CRM_DB_USER must be crm_app: the API runs as crm_app under RLS.")


async def as_owner(connection: AsyncConnection) -> None:
    await connection.execute(text("SET LOCAL ROLE crm_owner"))


async def verify_target(connection: AsyncConnection) -> None:
    current, comment = (await connection.execute(text(DATABASE_PROVENANCE_SQL))).one()
    check_database_provenance(current, comment)
    revision = (
        await connection.execute(text("SELECT version_num FROM alembic_version"))
    ).scalar_one_or_none()
    if revision != REQUIRED_REVISION:
        sys.exit(f"The database must be at revision {REQUIRED_REVISION}; run the migrations first.")
    organization_exists = (
        await connection.execute(
            text("SELECT 1 FROM public.organizations WHERE business_email = :email"),
            {"email": f"office@{DOMAIN}"},
        )
    ).first()
    admin_credential_exists = (
        await connection.execute(
            text("SELECT 1 FROM auth.credentials WHERE email_normalized = :email"),
            {"email": f"admin@{DOMAIN}"},
        )
    ).first()
    if organization_exists is not None or admin_credential_exists is not None:
        sys.exit(
            "Demo seed data already exists or is incomplete in this database. "
            "Stop and inspect the demo organization before attempting another seed."
        )


def users(organization: UUID, team: UUID) -> list[dict[str, Any]]:
    def user(local: str, name: str, role: str, on_team: bool) -> dict[str, Any]:
        return {
            "id": uuid4(),
            "organization_id": organization,
            "full_name": name,
            "email": f"{local}@{DOMAIN}",
            "role": role,
            "team_id": team if on_team else None,
            "timezone": "Asia/Kolkata",
            "status": "active",
        }

    return [
        user("admin", "Asha Rao", "org_admin", False),
        user("manager", "Meera Iyer", "sales_manager", True),
        user("eshan", "Eshan Kapoor", "sales_executive", True),
        user("priya", "Priya Nair", "sales_executive", True),
        user("viewer", "Vikram Shah", "viewer", False),
    ]


async def seed_organization(settings: Settings, password_hash: str) -> list[dict[str, Any]]:
    login = settings.db_login("crm_migrate")
    if login is None or settings.db_user is None or settings.db_password is None:
        sys.exit("The crm_migrate and crm_app logins must both be configured.")
    migrate = create_async_engine(
        build_identity_url(settings, DatabaseCredentials(*login)), poolclass=NullPool
    )
    app = create_async_engine(
        build_identity_url(settings, DatabaseCredentials(settings.db_user, settings.db_password)),
        poolclass=NullPool,
    )
    organization, team = uuid4(), uuid4()
    people = users(organization, team)
    admin, manager = people[0]["id"], people[1]["id"]
    try:
        async with migrate.begin() as connection:
            await as_owner(connection)
            await verify_target(connection)
            await connection.execute(
                text(
                    "INSERT INTO public.organizations (id, name, business_email, contact_number, "
                    "default_country, currency, default_timezone, viewer_scope, ai_enabled, "
                    "ai_monthly_token_limit) VALUES (:id, :name, :email, '+91 80 4000 0000', "
                    "'IN', 'INR', 'Asia/Kolkata', 'organization', false, 200000)"
                ),
                {"id": organization, "name": ORGANIZATION, "email": f"office@{DOMAIN}"},
            )
            for person in people:  # users first: the team's manager FK is deferred
                await connection.execute(
                    text(
                        "INSERT INTO public.users (id, organization_id, full_name, email, role, "
                        "team_id, timezone, status) VALUES (:id, :organization_id, :full_name, "
                        ":email, :role, :team_id, :timezone, :status)"
                    ),
                    person,
                )
            await connection.execute(
                text(
                    "INSERT INTO public.teams (id, organization_id, name, manager_id, created_by) "
                    "VALUES (:id, :org, 'North', :manager, :admin)"
                ),
                {"id": team, "org": organization, "manager": manager, "admin": admin},
            )
            stages = [
                ("New", "open"),
                ("Qualified", "open"),
                ("Proposal", "open"),
                ("Negotiation", "open"),
                ("Won", "won"),
                ("Lost", "lost"),
            ]
            for position, (name, kind) in enumerate(stages):
                await connection.execute(
                    text(
                        "INSERT INTO public.pipeline_stages (id, organization_id, name, position, "
                        "type) VALUES (:id, :org, :name, :position, :type)"
                    ),
                    {
                        "id": uuid4(),
                        "org": organization,
                        "name": name,
                        "position": position,
                        "type": kind,
                    },
                )

        # Credentials through the real crm_app functions, as the Org Admin of the demo.
        async with app.begin() as connection:
            await connection.execute(
                SET_TENANT_CONTEXT, {"org_id": str(organization), "user_id": str(admin)}
            )
            for person in people:
                await connection.execute(
                    text("SELECT auth.create_user_credential(:user, :email)"),
                    {"user": person["id"], "email": person["email"]},
                )
                await connection.execute(
                    text("SELECT auth.set_password(:user, :hash, NULL)"),
                    {"user": person["id"], "hash": password_hash},
                )
        # Email verification is not part of the MVP: the demo emails are marked verified.
        async with migrate.begin() as connection:
            await as_owner(connection)
            await connection.execute(
                text(
                    "UPDATE auth.credentials SET email_verified_at = now() "
                    "WHERE organization_id = :org"
                ),
                {"org": organization},
            )
    finally:
        await migrate.dispose()
        await app.dispose()
    return people


class Api:
    """The real application in process: /api/v1 as one signed-in demo user."""

    def __init__(self, client: httpx.AsyncClient, password: str) -> None:
        self._client = client
        self._password = password
        self._bearer: dict[str, str] = {}

    async def sign_in(self, email: str) -> None:
        response = await self._client.post(
            "/api/v1/auth/login", json={"email": email, "password": self._password}
        )
        self._check(response)
        self._bearer = {"Authorization": f"Bearer {response.json()['data']['access_token']}"}

    async def get(self, path: str) -> Any:
        response = await self._client.get(f"/api/v1{path}", headers=self._bearer)
        self._check(response)
        return response.json()["data"]

    async def post(self, path: str, body: dict[str, Any]) -> Any:
        response = await self._client.post(f"/api/v1{path}", json=body, headers=self._bearer)
        self._check(response)
        return response.json()["data"]

    @staticmethod
    def _check(response: httpx.Response) -> None:
        if response.status_code >= 400:
            error = response.json().get("error", {})
            sys.exit(
                f"{response.request.method} {response.request.url.path} failed: "
                f"{response.status_code} {error.get('code')} {error.get('details') or ''}"
            )


def days(n: int) -> str:
    return (datetime.now(UTC) + timedelta(days=n)).replace(microsecond=0).isoformat()


async def seed_records(api: Api) -> None:
    """Realistic fictional records, created by the executives who own them."""
    await api.sign_in(f"eshan@{DOMAIN}")
    stages = {s["name"]: s["id"] for s in await api.get("/organization/pipeline-stages")}
    acme = await api.post(
        "/customers",
        {
            "name": "Kaveri Textiles Pvt Ltd",
            "industry": "Manufacturing",
            "company_size": "201-1000",
            "website": "https://kaveri-textiles.example",
            "phone": "+91 80 4111 2222",
        },
    )
    harbor = await api.post(
        "/customers",
        {"name": "Harbor Logistics", "industry": "Logistics", "company_size": "51-200"},
    )
    nila = await api.post(
        "/contacts",
        {
            "first_name": "Nila",
            "last_name": "Menon",
            "email": f"nila.menon@kaveri.{DOMAIN}",
            "designation": "Procurement Head",
            "customer_id": acme["id"],
        },
    )
    await api.post(
        "/contacts",
        {
            "first_name": "Arjun",
            "last_name": "Das",
            "email": f"arjun@harbor.{DOMAIN}",
            "designation": "Operations Director",
            "customer_id": harbor["id"],
        },
    )
    leads = []
    for first, last, company, source, budget, timeline in (
        ("Rohan", "Mehta", "Mehta Agro Exports", "website", "1200000.00", "1_3_months"),
        ("Sara", "Thomas", "BlueOrbit Analytics", "referral", "450000.00", "within_1_month"),
        ("Kabir", "Singh", "Singh Motors", "event", "800000.00", "unknown"),
        ("Ananya", "Gupta", "Gupta Pharma", "social_media", "2500000.00", "3_6_months"),
    ):
        leads.append(
            await api.post(
                "/leads",
                {
                    "first_name": first,
                    "last_name": last,
                    "company_name": company,
                    "email": f"{first.lower()}@{company.split()[0].lower()}.{DOMAIN}",
                    "source": source,
                    "estimated_budget": budget,
                    "timeline": timeline,
                    "requirements": "Wants a CRM rollout for the sales team.",
                },
            )
        )
    for name, customer, stage, value, close_in in (
        ("Kaveri ERP integration", acme["id"], "Proposal", "1800000.00", 30),
        ("Kaveri annual support", acme["id"], "Negotiation", "600000.00", 14),
        ("Harbor fleet tracking", harbor["id"], "Qualified", "950000.00", 45),
        ("Harbor pilot", harbor["id"], "Won", "150000.00", 0),
    ):
        await api.post(
            "/opportunities",
            {
                "name": name,
                "customer_id": customer,
                "stage_id": stages[stage],
                "value": value,
                "expected_close_date": (date.today() + timedelta(days=close_in)).isoformat(),
                **({"primary_contact_id": nila["id"]} if customer == acme["id"] else {}),
            },
        )
    await api.post(
        "/tasks",
        {
            "title": "Send revised proposal to Kaveri",
            "due_at": days(2),
            "priority": "high",
            "related": {"type": "customer", "id": acme["id"]},
        },
    )
    await api.post(
        "/tasks",
        {
            "title": "Discovery call with Rohan",
            "due_at": days(1),
            "priority": "urgent",
            "related": {"type": "lead", "id": leads[0]["id"]},
        },
    )
    await api.post(
        "/tasks", {"title": "Update pipeline notes", "due_at": days(-1), "priority": "low"}
    )
    await api.post(
        "/activities",
        {
            "type": "call",
            "subject": "Intro call with Nila",
            "duration_minutes": 25,
            "body": "Discussed integration scope and timeline.",
            "related": {"type": "contact", "id": nila["id"]},
        },
    )
    await api.post(
        "/activities",
        {
            "type": "meeting",
            "subject": "Site visit at Harbor Logistics",
            "duration_minutes": 60,
            "related": {"type": "customer", "id": harbor["id"]},
        },
    )

    await api.sign_in(f"priya@{DOMAIN}")
    await api.post(
        "/leads",
        {
            "first_name": "Imran",
            "last_name": "Qureshi",
            "company_name": "Qureshi Retail",
            "email": f"imran@qureshi.{DOMAIN}",
            "source": "cold_call",
            "estimated_budget": "300000.00",
        },
    )
    await api.post(
        "/customers",
        {"name": "Sunrise Hospitals", "industry": "Healthcare", "company_size": "1000+"},
    )


async def main() -> None:
    settings = Settings()
    check_settings(settings)
    refuse_protected_database(settings.db_name)  # before any connection
    password, generated = demo_password()
    password_hash = PasswordHasher().hash(password)

    people = await seed_organization(settings, password_hash)
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
        async with httpx.AsyncClient(transport=transport, base_url="https://localhost") as client:
            await seed_records(Api(client, password))

    print(f"Seeded {ORGANIZATION}.")
    for person in people:
        print(f"  {person['role']:<16} {person['full_name']:<14} {person['email']}")
    if generated:
        print(f"Demo password (shown once; all five users): {password}")
    else:
        print("Demo password: the value of G1CRM_DEMO_PASSWORD.")


if __name__ == "__main__":
    asyncio.run(main())
