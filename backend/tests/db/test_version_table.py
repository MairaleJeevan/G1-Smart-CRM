"""T-DB-33: ``public.alembic_version`` under forced RLS (LLD 2.3.12, 2.8.4)."""

import asyncio
import io

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.db.support import LOGINS, NOLOGINS, VERSION_TABLE, rows
from tests.integration.shared.db.support import REAL_POSTGRES, as_owner
from tests.test_migrations_env import alembic_config, run_env

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

POLICY = "alembic_version__crm_owner__maintenance"
POLICIES_SQL = (
    "SELECT policyname::text, permissive, roles::text[], cmd, qual, with_check FROM pg_policies "
    "WHERE schemaname = 'public' AND tablename = 'alembic_version'"
)
ONE_POLICY = [(POLICY, "PERMISSIVE", ["crm_owner"], "ALL", "true", "true")]


async def test_one_owner_policy_and_forced_rls(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        state = await rows(
            connection,
            "SELECT relowner::regrole::text, relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE oid = 'public.alembic_version'::regclass",
        )
        assert state == [("crm_owner", True, True)]
        assert await rows(connection, POLICIES_SQL) == ONE_POLICY


async def test_no_other_role_holds_any_privilege(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT r, p FROM unnest(CAST(:roles AS text[])) r, unnest(ARRAY['SELECT', 'INSERT', "
            "'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER']) p "
            "WHERE has_table_privilege(r, 'public.alembic_version'::regclass::oid, p)",
            roles=LOGINS + NOLOGINS,
        )
    assert {role for role, _ in found} == {"crm_owner"}


async def test_one_version_table_and_exactly_the_application_schemas(
    app_engine: AsyncEngine,
) -> None:
    async with app_engine.connect() as connection:
        tables = await rows(
            connection,
            "SELECT relnamespace::regnamespace::text FROM pg_class WHERE relname = "
            "'alembic_version'",
        )
        schemas = await rows(
            connection,
            "SELECT nspname::text FROM pg_namespace "
            "WHERE nspname !~ '^pg_' AND nspname <> 'information_schema' ORDER BY nspname",
        )
    assert tables == [("public",)]
    assert [name for (name,) in schemas] == ["auth", "platform", "public", "sec", "util"]


async def test_alembic_current_reports_the_head_through_the_migration_path(
    owner_engine: AsyncEngine,
) -> None:
    """``owner_engine`` fails first when the crm_migrate login is missing, so ``env.py`` can
    not fall back to the development account."""
    config = alembic_config()
    config.stdout = output = io.StringIO()
    await asyncio.to_thread(command.current, config)
    head = ScriptDirectory.from_config(config).get_current_head()
    assert output.getvalue().split() == [head, "(head)"]


async def test_env_stops_when_the_owner_policy_is_missing(owner_engine: AsyncEngine) -> None:
    """The policy is removed only inside this transaction, which is always rolled back: no
    other session can see it, and an interrupted test rolls back too."""
    env, _ = run_env(alembic_config(), as_sql=True)
    async with owner_engine.connect() as connection:
        await as_owner(connection)
        await connection.run_sync(env.check_version_table_visible)  # healthy: accepted
        await connection.execute(text(f"DROP POLICY {POLICY} ON {VERSION_TABLE}"))
        try:
            with pytest.raises(RuntimeError, match="no revision runs twice"):
                await connection.run_sync(env.check_version_table_visible)
        finally:
            await connection.rollback()
    async with owner_engine.connect() as connection:
        assert await rows(connection, POLICIES_SQL) == ONE_POLICY
        await as_owner(connection)
        await connection.run_sync(env.check_version_table_visible)
