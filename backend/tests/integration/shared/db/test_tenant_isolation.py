"""Tenant isolation enforced by PostgreSQL itself, as the restricted runtime roles.

T-ISO-01, T-DB-01, T-DB-02, T-DB-22 and the parts of T-DB-03, T-DB-04, T-DB-09, T-DB-14 and
T-DB-20 that revisions 0001 to 0011 allow. Queries here carry no organization filter, so
only row-level security and grants can limit them.
"""

from collections.abc import Callable
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.integration.shared.db.support import (
    FOREIGN_KEY_VIOLATION,
    PERMISSION_DENIED,
    REAL_POSTGRES,
    TENANT_TABLES,
    Tenant,
    as_owner,
    organization_column,
    refused,
    set_tenant,
    sqlstate,
    table,
)

pytestmark = REAL_POSTGRES

type Tenants = tuple[Tenant, Tenant]
type EngineFor = Callable[[str], AsyncEngine]
TENANT_LOGINS = ["crm_app", "crm_worker"]

# Every table outside the tenant template, by name: a new table must be added here on purpose.
PLATFORM_TABLES = [  # revision 0003
    "platform.health_metrics",
    "platform.organization_closures",
    "platform.platform_audit",
    "platform.platform_settings",
    "platform.platform_users",
]
AUTH_TABLES = [  # revision 0004
    "auth.credentials",
    "auth.login_attempts",
    "auth.mfa_secrets",
    "auth.one_time_tokens",
    "auth.refresh_tokens",
    "auth.sessions",
]


def copy_of(tenant: Tenant, name: str) -> dict[str, object]:
    """A seeded row again under a new ID, valid except for who inserts it."""
    row = tenant.row(name)
    return row | {"id": uuid4()} if "id" in row else row


# ---------------------------------------------------------------- the catalogue


@pytest.mark.asyncio
async def test_the_seed_covers_every_table_and_both_tenants(
    owner_engine: AsyncEngine, tenants: Tenants
) -> None:
    """Guards the tests below: an empty or missing table would pass them for nothing."""
    tables = text(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
        "AND tablename <> 'alembic_version' ORDER BY tablename"
    )
    async with owner_engine.connect() as connection:
        await as_owner(connection)
        assert (await connection.execute(tables)).scalars().all() == TENANT_TABLES
        for name in TENANT_TABLES:
            column = organization_column(name)
            seen = set((await connection.execute(select(column))).scalars())
            assert {t.id for t in tenants} <= seen, name


@pytest.mark.asyncio
async def test_t_db_01_every_table_forces_rls(app_engine: AsyncEngine) -> None:
    query = text(
        "SELECT c.oid::regclass::text, c.relrowsecurity AND c.relforcerowsecurity, "
        "pg_get_userbyid(c.relowner)::text, "
        "EXISTS (SELECT FROM pg_policy p WHERE p.polrelid = c.oid "
        "        AND p.polroles = ARRAY['crm_owner'::regrole::oid]), "
        "EXISTS (SELECT FROM pg_policy p WHERE p.polrelid = c.oid "
        "        AND 'crm_tenant'::regrole::oid = ANY (p.polroles)) "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE c.relkind IN ('r', 'p') AND n.nspname IN ('public', 'auth', 'platform')"
    )
    async with app_engine.connect() as connection:
        rows = (await connection.execute(query)).all()
    expected = [*TENANT_TABLES, *PLATFORM_TABLES, *AUTH_TABLES, "alembic_version"]
    assert sorted(row[0] for row in rows) == sorted(expected)
    for name, forced, owner, owner_policy, tenant_policy in rows:
        assert (forced, owner, owner_policy) == (True, "crm_owner", True), name
        assert tenant_policy is (name in TENANT_TABLES), name


@pytest.mark.asyncio
async def test_auth_tables_have_only_the_owner_and_function_policies(
    app_engine: AsyncEngine,
) -> None:
    """Revision 0004: no login role, ``crm_tenant`` or PUBLIC has a policy on an auth table."""
    query = text(
        "SELECT p.polrelid::regclass::text, p.polroles::regrole[]::text[], p.polcmd::text, "
        "p.polpermissive, pg_get_expr(p.polqual, p.polrelid), "
        "pg_get_expr(p.polwithcheck, p.polrelid) "
        "FROM pg_policy p JOIN pg_class c ON c.oid = p.polrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'auth'"
    )
    async with app_engine.connect() as connection:
        rows = (await connection.execute(query)).all()
    # One permissive FOR ALL ('*') policy for each of the two roles, and nothing else.
    assert sorted((name, list(roles), *rest) for name, roles, *rest in rows) == [
        (name, [role], "*", True, "true", "true")
        for name in AUTH_TABLES
        for role in ("crm_fn_auth", "crm_owner")
    ]


# ---------------------------------------------------------------- no tenant, wrong tenant


@pytest.mark.parametrize("role", TENANT_LOGINS)
@pytest.mark.asyncio
async def test_t_iso_01_without_a_tenant_nothing_is_readable_or_writable(
    engine_for: EngineFor, tenants: Tenants, role: str
) -> None:
    async with engine_for(role).connect() as connection:
        for name in TENANT_TABLES:
            count = select(func.count()).select_from(table(name))
            assert (await connection.execute(count)).scalar_one() == 0, name
            statement = insert(table(name)).values(**copy_of(tenants[0], name))
            assert sqlstate(await refused(connection, statement)) == PERMISSION_DENIED, name


@pytest.mark.parametrize("role", TENANT_LOGINS)
@pytest.mark.asyncio
async def test_a_tenant_reads_its_own_rows_only(
    engine_for: EngineFor, tenants: Tenants, role: str
) -> None:
    for mine, other in (tenants, tenants[::-1]):
        async with engine_for(role).connect() as connection:
            await set_tenant(connection, mine.id, mine.admin)
            for name in TENANT_TABLES:
                column = organization_column(name)
                seen = set((await connection.execute(select(column))).scalars())
                assert seen == {mine.id}, name
                asked = select(column).where(column == other.id)
                assert (await connection.execute(asked)).all() == [], name


@pytest.mark.asyncio
async def test_rows_cannot_be_inserted_for_another_tenant(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, other = tenants
    stopped_by_policy = set()
    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        for name in TENANT_TABLES:
            statement = insert(table(name)).values(**copy_of(other, name))
            error = await refused(connection, statement)
            assert sqlstate(error) == PERMISSION_DENIED, name
            if "row-level security policy" in str(error):
                stopped_by_policy.add(name)
    # crm_app may never create an organization: that one is stopped by the missing grant.
    assert "organizations" not in stopped_by_policy
    assert stopped_by_policy >= {
        "activities",
        "audit_entries",
        "contacts",
        "customers",
        "jobs",
        "leads",
        "notifications",
        "opportunities",
        "pipeline_stages",
        "tasks",
        "teams",
        "users",
    }


@pytest.mark.asyncio
async def test_rows_of_another_tenant_cannot_be_changed_or_deleted(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, other = tenants
    changes = {
        "organizations": {"name": "Taken"},
        "users": {"full_name": "Taken"},
        "teams": {"name": "Taken"},
        "pipeline_stages": {"name": "Taken"},
        "customers": {"name": "Taken"},
        "leads": {"first_name": "Taken"},
        "tasks": {"title": "Taken"},
    }
    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        for name, values in changes.items():
            statement = update(table(name)).values(**values)
            for tenant, expected in ((other, False), (mine, True)):
                condition = organization_column(name) == tenant.id
                first = condition & (table(name).c.id == tenant.row(name)["id"])
                result = await connection.execute(statement.where(first))
                assert bool(result.rowcount) is expected, (name, tenant.name)
        for name in ("pipeline_stages", "teams", "notifications"):
            statement = delete(table(name)).where(organization_column(name) == other.id)
            assert (await connection.execute(statement)).rowcount == 0, name
        move = update(table("teams")).values(organization_id=other.id)
        assert sqlstate(await refused(connection, move)) == PERMISSION_DENIED
        await connection.rollback()


@pytest.mark.asyncio
async def test_a_row_cannot_point_at_another_tenants_row(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine, other = tenants
    row = copy_of(mine, "customers") | {"owner_id": other.executive}
    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        error = await refused(connection, insert(table("customers")).values(**row))
    assert sqlstate(error) == FOREIGN_KEY_VIOLATION


@pytest.mark.asyncio
async def test_ai_conversations_are_private_to_their_user(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    tenant = tenants[0]
    for user, expected in ((tenant.admin, 1), (tenant.manager, 0)):
        async with app_engine.connect() as connection:
            await set_tenant(connection, tenant.id, user)
            for name in ("ai_conversations", "ai_messages"):
                count = select(func.count()).select_from(table(name))
                assert (await connection.execute(count)).scalar_one() == expected, name


# ---------------------------------------------------------------- grants


@pytest.mark.asyncio
async def test_protected_columns_and_append_only_tables_stay_protected(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine = tenants[0]
    organizations = table("organizations")
    statements = [
        update(organizations).values(status="suspended", status_reason="x"),
        update(organizations).values(ai_monthly_token_limit=10**9),
        delete(organizations),
        update(table("pipeline_stages")).values(type="open"),
        *(update(table(n)).values(id=uuid4()) for n in ("audit_entries", "security_events")),
        *(delete(table(n)) for n in ("audit_entries", "security_events", "leads", "customers")),
        text("SELECT * FROM public.alembic_version"),
    ]
    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        for statement in statements:
            error = await refused(connection, statement)
            assert sqlstate(error) == PERMISSION_DENIED, str(statement)


@pytest.mark.asyncio
async def test_auth_scheduler_and_platform_cannot_read_crm_tables(
    engine_for: EngineFor, tenants: Tenants
) -> None:
    for role in ("crm_auth", "crm_scheduler", "crm_platform"):
        # Schema-qualified: without USAGE on ``public``, crm_auth and crm_scheduler would
        # otherwise only be told that the relation does not exist.
        engine = engine_for(role).execution_options(schema_translate_map={None: "public"})
        async with engine.connect() as connection:
            await set_tenant(connection, tenants[0].id, tenants[0].admin)
            for name in TENANT_TABLES:
                error = await refused(connection, select(table(name)))
                assert sqlstate(error) == PERMISSION_DENIED, (role, name)

    organizations = table("organizations")
    async with engine_for("crm_platform").connect() as connection:
        query = select(organizations.c.id, organizations.c.name, organizations.c.status)
        seen = {row.id for row in await connection.execute(query)}
        assert {t.id for t in tenants} <= seen  # only its granted columns (PLAT-06)


@pytest.mark.asyncio
async def test_no_runtime_login_can_become_another_role(engine_for: EngineFor) -> None:
    for role in ("crm_app", "crm_worker", "crm_scheduler", "crm_auth", "crm_platform"):
        async with engine_for(role).connect() as connection:
            names = (
                await connection.execute(
                    text("SELECT rolname::text FROM pg_roles WHERE rolname LIKE 'crm\\_%'")
                )
            ).scalars()
            for target in set(names) - {role}:
                error = await refused(connection, text(f"SET ROLE {target}"))
                assert sqlstate(error) == PERMISSION_DENIED, (role, target)
            owned = text(
                "SELECT count(*) FROM pg_class c WHERE pg_get_userbyid(c.relowner) = current_user"
            )
            assert (await connection.execute(owned)).scalar_one() == 0
