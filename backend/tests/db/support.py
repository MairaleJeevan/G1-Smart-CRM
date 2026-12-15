"""Shared names for the T-DB tests: roles of LLD 2.5.1, tables, and error helpers."""

import importlib
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Table, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from g1crm.shared.db.base import Base
from tests.integration.shared.db.support import TENANT_TABLES, Tenant, sqlstate

importlib.import_module("g1crm.modules.platform.repository.models")

type Tenants = tuple[Tenant, Tenant]
type EngineFor = Callable[[str], AsyncEngine]

CHECK_VIOLATION = "23514"
NOT_NULL_VIOLATION = "23502"

RUNTIME_LOGINS = ["crm_app", "crm_worker", "crm_scheduler", "crm_auth", "crm_platform"]
TENANT_LOGINS = ["crm_app", "crm_worker"]
LOGINS = ["crm_migrate", *RUNTIME_LOGINS]
FUNCTION_OWNERS = [
    "crm_fn_auth",
    "crm_fn_org",
    "crm_fn_score",
    "crm_fn_erasure",
    "crm_fn_queue",
    "crm_fn_purge",
    "crm_fn_maint",
    "crm_fn_platform",
]
NOLOGINS = ["crm_owner", "crm_tenant", *FUNCTION_OWNERS]

# Tables of revisions 0001 to 0011. ``auth`` has none until 0004 (RB-04).
PLATFORM_TABLES = [
    "health_metrics",
    "organization_closures",
    "platform_audit",
    "platform_settings",
    "platform_users",
]
VERSION_TABLE = "public.alembic_version"
MODEL_TABLES = sorted(
    [f"public.{name}" for name in TENANT_TABLES] + [f"platform.{name}" for name in PLATFORM_TABLES]
)
ALL_TABLES = sorted([*MODEL_TABLES, VERSION_TABLE])


def model_table(qualified: str) -> Table:
    return Base.metadata.tables[qualified.removeprefix("public.")]


def new_row(tenant: Tenant, name: str, /, **changes: Any) -> dict[str, Any]:
    """A seeded row again under a new ID, with ``changes``."""
    return tenant.row(name) | {"id": uuid4()} | changes


async def rejected(connection: AsyncConnection, statement: Any, state: str, name: str) -> None:
    """``statement`` must fail with ``state`` because of the constraint ``name``."""
    with pytest.raises(DBAPIError) as caught:
        async with connection.begin_nested():
            await connection.execute(statement)
    assert sqlstate(caught.value) == state, str(caught.value)
    assert f'"{name}"' in str(caught.value), str(caught.value)


async def rows(connection: AsyncConnection, sql: str, **parameters: Any) -> list[tuple[Any, ...]]:
    return [tuple(row) for row in await connection.execute(text(sql), parameters)]
