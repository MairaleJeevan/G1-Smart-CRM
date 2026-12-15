"""Two complete tenants for the real-PostgreSQL tests: one row in every tenant table each.

``crm_app`` may not create organizations (LLD 2.5.5), so rows are seeded and removed over
the migration path: log in as ``crm_migrate``, then ``SET LOCAL ROLE crm_owner``. Nothing
is asserted through that role, and no test connects as a superuser.
"""

import importlib
import os
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Table, delete, insert, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from g1crm.shared.db.base import Base
from g1crm.shared.db.uow import SET_TENANT_CONTEXT, UnitOfWork
from g1crm.shared.events import EventBus
from g1crm.shared.jobs.api import SqlJobQueue

for _module in (
    "g1crm.modules.organization.repository.models",
    "g1crm.modules.customers.repository.models",
    "g1crm.modules.leads.repository.models",
    "g1crm.modules.sales.repository.models",
    "g1crm.modules.work.repository.models",
    "g1crm.modules.dataio.repository.models",
    "g1crm.modules.notifications.repository.models",
    "g1crm.modules.audit.repository.models",
    "g1crm.modules.ai.repository.models",
    "g1crm.shared.jobs.models",
):
    importlib.import_module(_module)

REAL_POSTGRES = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("G1CRM_RUN_DB_TESTS") != "1",
        reason="real PostgreSQL tests: set G1CRM_RUN_DB_TESTS=1 to run",
    ),
]

PERMISSION_DENIED = "42501"  # insufficient_privilege: a missing grant, or a policy refusal
FOREIGN_KEY_VIOLATION = "23503"
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def table(name: str) -> Table:
    return Base.metadata.tables[name]


@dataclass(slots=True)
class Tenant:
    """The IDs of one seeded organization, and its rows in insertion order."""

    name: str
    id: UUID = field(default_factory=uuid4)
    admin: UUID = field(default_factory=uuid4)
    manager: UUID = field(default_factory=uuid4)
    executive: UUID = field(default_factory=uuid4)
    former: UUID = field(default_factory=uuid4)  # deactivated, same team as the manager
    west_manager: UUID = field(default_factory=uuid4)
    north: UUID = field(default_factory=uuid4)
    west: UUID = field(default_factory=uuid4)
    open_stage: UUID = field(default_factory=uuid4)
    won_stage: UUID = field(default_factory=uuid4)
    customer: UUID = field(default_factory=uuid4)
    lead: UUID = field(default_factory=uuid4)
    rows: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def row(self, table_name: str) -> dict[str, Any]:
        """The first seeded row of ``table_name`` (a copy)."""
        return dict(next(values for name, values in self.rows if name == table_name))


def _user(id: UUID, full_name: str, role: str, team: UUID | None = None) -> dict[str, Any]:
    return {
        "id": id,
        "full_name": full_name,
        "email": f"{id}@example.com",
        "role": role,
        "team_id": team,
        "timezone": "Asia/Kolkata",
        "status": "active",
        "created_at": T0,
        "updated_at": T0,
    }


def build_tenant(name: str) -> Tenant:
    t = Tenant(name)
    former = _user(t.former, f"{name} Leela", "sales_executive", t.north)
    conversation, ai_log = uuid4(), uuid4()
    rows: list[tuple[str, dict[str, Any]]] = [
        ("users", _user(t.admin, f"{name} Asha", "org_admin")),
        ("users", _user(t.manager, f"{name} Meera", "sales_manager", t.north)),
        # Lower case on purpose: the directory orders names without regard to case.
        ("users", _user(t.executive, f"{name} eshan", "sales_executive", t.north)),
        ("users", former | {"status": "deactivated", "deactivated_at": T0}),
        ("users", _user(t.west_manager, f"{name} Wasim", "sales_manager", t.west)),
        ("teams", {"id": t.north, "name": "north", "manager_id": t.manager}),
        ("teams", {"id": t.west, "name": "West", "manager_id": t.west_manager}),
        ("pipeline_stages", {"id": t.won_stage, "name": "Won", "position": 1, "type": "won"}),
        ("pipeline_stages", {"id": t.open_stage, "name": "New", "position": 0, "type": "open"}),
        ("customers", {"id": t.customer, "name": f"{name} Ltd", "owner_id": t.executive}),
        (
            "contacts",
            {
                "id": uuid4(),
                "first_name": "Cara",
                "last_name": name,
                "email": "cara@example.com",
                "owner_id": t.executive,
            },
        ),
        (
            "leads",
            {
                "id": t.lead,
                "first_name": "Lena",
                "last_name": name,
                "email": "lena@example.com",
                "source": "website",
            },
        ),
        (
            "opportunities",
            {
                "id": uuid4(),
                "name": "Deal",
                "value": 10,
                "stage_id": t.open_stage,
                "stage_type": "open",
                "expected_close_date": date(2026, 12, 31),
                "owner_id": t.executive,
                "customer_id": t.customer,
            },
        ),
        ("tasks", {"id": uuid4(), "title": "Call", "due_at": T0, "assignee_id": t.executive}),
        ("activities", {"id": uuid4(), "type": "note", "subject": "Hi", "lead_id": t.lead}),
        (
            "imports",
            {
                "id": uuid4(),
                "record_type": "lead",
                "file_name": "leads.csv",
                "file_size_bytes": 10,
                "file_sha256": bytes(32),
                "files_expire_at": T0 + timedelta(days=30),
            },
        ),
        ("exports", {"id": uuid4(), "record_type": "lead"}),
        ("notifications", {"id": uuid4(), "recipient_id": t.admin, "type": "task_assigned"}),
        (
            "audit_entries",
            {
                "id": uuid4(),
                "actor_kind": "user",
                "actor_user_id": t.admin,
                "action": "create",
                "record_type": "lead",
                "record_id": t.lead,
            },
        ),
        ("security_events", {"id": uuid4(), "event_type": "login"}),
        (
            "ai_score_records",
            {
                "id": uuid4(),
                "lead_id": t.lead,
                "score": 50,
                "criteria": [{}] * 6,
                "explanation": "Test",
                "recommended_action_type": "call",
                "recommended_action_description": "Call",
                "rubric_version": "v1",
                "prompt_version": "v1",
                "model": "test",
                "trigger": "reanalyse",
            },
        ),
        ("ai_conversations", {"id": conversation, "user_id": t.admin, "title": "Pipeline"}),
        (
            "ai_messages",
            {
                "id": uuid4(),
                "conversation_id": conversation,
                "user_id": t.admin,
                "role": "user",
                "content": "Hello",
            },
        ),
        (
            "ai_logs",
            {"id": ai_log, "feature": "assistant", "model": "test", "prompt_version": "v1"},
        ),
        (
            "ai_log_tool_calls",
            {
                "id": uuid4(),
                "ai_log_id": ai_log,
                "seq": 1,
                "tool_name": "search_leads",
                "parameters": {},
                "decision": "allowed",
            },
        ),
        ("ai_usage", {"month": date(2026, 12, 1)}),
        ("jobs", {"id": uuid4(), "acting_user_id": t.admin, "type": "leads.score"}),
    ]
    created_by = {"teams", "customers", "contacts", "leads", "opportunities", "tasks"}
    created_by |= {"activities", "imports", "exports"}
    organization = {
        "id": t.id,
        "name": name,
        "business_email": "office@example.com",
        "contact_number": "+911234567",
        "default_country": "IN",
        "currency": "INR",
        "default_timezone": "Asia/Kolkata",
        "ai_monthly_token_limit": 1000,
        "updated_at": T0,
    }
    t.rows = [("organizations", organization)]
    for table_name, values in rows:
        extra = {"created_by": t.admin} if table_name in created_by else {}
        t.rows.append((table_name, {"organization_id": t.id} | extra | values))
    return t


TENANT_TABLES = sorted({name for name, _ in build_tenant("Any").rows})


def organization_column(name: str) -> Any:
    columns = table(name).c
    return columns.id if name == "organizations" else columns.organization_id


async def as_owner(connection: AsyncConnection) -> None:
    await connection.execute(text("SET LOCAL ROLE crm_owner"))


async def seed(engine: AsyncEngine, *tenants: Tenant) -> None:
    async with engine.begin() as connection:
        await as_owner(connection)
        for tenant in tenants:
            for name, values in tenant.rows:
                await connection.execute(insert(table(name)).values(**values))


async def remove(engine: AsyncEngine, *tenants: Tenant) -> None:
    """Delete only the rows of these tenants, children first. A converted lead and its deal
    point at each other, so the lead lets go first."""
    leads = table("leads")
    async with engine.begin() as connection:
        await as_owner(connection)
        for tenant in tenants:
            await connection.execute(
                update(leads)
                .where(leads.c.organization_id == tenant.id)
                .values(converted_opportunity_id=None)
            )
            for name in reversed(list(dict.fromkeys(name for name, _ in tenant.rows))):
                await connection.execute(
                    delete(table(name)).where(organization_column(name) == tenant.id)
                )


async def set_tenant(connection: AsyncConnection, organization_id: UUID, user_id: UUID) -> None:
    """The tenant context of ``UnitOfWork.begin``, for checks on a bare connection."""
    await connection.execute(
        SET_TENANT_CONTEXT, {"org_id": str(organization_id), "user_id": str(user_id)}
    )


def make_uow(engine: AsyncEngine, bus: EventBus | None = None) -> UnitOfWork:
    uow: UnitOfWork
    uow = UnitOfWork(engine, bus or EventBus(), SqlJobQueue(lambda: uow))
    return uow


def sqlstate(error: DBAPIError) -> str | None:
    return getattr(error.orig, "sqlstate", None)


async def refused(connection: AsyncConnection, statement: Any) -> DBAPIError:
    """Run a statement that must fail, inside a savepoint; returns the database's error."""
    with pytest.raises(DBAPIError) as caught:
        async with connection.begin_nested():
            await connection.execute(statement)
    return caught.value
