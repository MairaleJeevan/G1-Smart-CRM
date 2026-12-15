"""The live catalogue against the models: T-DB-10, T-DB-11, T-DB-27, T-ARCH-12 (database).

The models are compared with the LLD offline (``test_lld_schema_conformance.py``,
``test_organization_models.py``); this is the other half, models against PostgreSQL.
"""

import asyncio
import re

import pytest
from alembic import command
from sqlalchemy import CheckConstraint, Computed, insert
from sqlalchemy.ext.asyncio import AsyncEngine

from g1crm.shared.db.base import Base, TenantMixin
from tests.db.support import (
    CHECK_VIOLATION,
    MODEL_TABLES,
    TENANT_LOGINS,
    EngineFor,
    Tenants,
    model_table,
    new_row,
    rejected,
    rows,
)
from tests.integration.shared.db.support import REAL_POSTGRES, TENANT_TABLES, set_tenant, table
from tests.test_migrations_env import alembic_config

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

IN_LIST = re.compile(r"^(?P<column>\w+) IN \((?P<values>[^)]*)\)$")
LITERAL = re.compile(r"'([^']*)'")

# LLD 2.6.1: every index of a public table that does not start with organization_id.
NOT_LED_BY_ORGANIZATION = {
    "pk_organizations",
    "ix_organizations__status_due",
    "pk_jobs",
    "ix_jobs__claimable",
    "ix_jobs__lease",
    "ix_jobs__finished",
    "uq_jobs__type_dedupe",
    "ix_ai_logs__started_outcome",
    "alembic_version_pkc",
}


async def test_t_db_11_autogenerate_proposes_nothing(owner_engine: AsyncEngine) -> None:
    """``alembic check`` over the migration path. Reads only; raises on any difference."""
    await asyncio.to_thread(command.check, alembic_config())


async def test_t_db_11_constraint_and_index_names(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        constraints = await rows(
            connection,
            "SELECT n.nspname || '.' || r.relname, c.contype::text, c.conname::text "
            "FROM pg_constraint c JOIN pg_class r ON r.oid = c.conrelid "
            "JOIN pg_namespace n ON n.oid = r.relnamespace "
            "WHERE n.nspname IN ('public', 'auth', 'platform') "
            "AND c.contype IN ('p', 'u', 'f', 'c', 'x')",
        )
        indexes = await rows(
            connection,
            "SELECT n.nspname || '.' || r.relname, i.relname::text FROM pg_index x "
            "JOIN pg_class r ON r.oid = x.indrelid JOIN pg_class i ON i.oid = x.indexrelid "
            "JOIN pg_namespace n ON n.oid = r.relnamespace "
            "WHERE n.nspname IN ('public', 'auth', 'platform') AND NOT EXISTS "
            "(SELECT FROM pg_constraint c WHERE c.conindid = x.indexrelid "
            "AND c.contype IN ('p', 'u'))",
        )
    kinds = {"PrimaryKeyConstraint": "p", "UniqueConstraint": "u", "ForeignKeyConstraint": "f"}
    expected = {("public.alembic_version", "p", "alembic_version_pkc")}
    expected_indexes = set()
    for name in MODEL_TABLES:
        for constraint in model_table(name).constraints:
            kind = kinds.get(type(constraint).__name__, "c")
            expected.add((name, kind, str(constraint.name)))
        expected_indexes |= {(name, str(index.name)) for index in model_table(name).indexes}
    assert set(constraints) == expected
    assert set(indexes) == expected_indexes


async def test_t_db_11_generated_columns_and_defaults(app_engine: AsyncEngine) -> None:
    """Two things autogenerate does not compare."""
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT n.nspname || '.' || c.relname, a.attname::text, a.attgenerated = 's', "
            "a.atthasdef AND a.attgenerated = '', pg_get_expr(d.adbin, d.adrelid) "
            "FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
            "WHERE a.attnum > 0 AND NOT a.attisdropped AND c.relkind = 'r' "
            "AND n.nspname || '.' || c.relname = ANY (:tables)",
            tables=MODEL_TABLES,
        )
    seen = set()
    for name, column_name, generated, has_default, default in found:
        column = model_table(name).columns[column_name]
        seen.add((name, column_name))
        assert generated is isinstance(column.computed, Computed), (name, column_name)
        declared = column.server_default is not None and hasattr(column.server_default, "arg")
        assert has_default is (declared and not generated), (name, column_name)
        if column_name == "id" and name != "platform.platform_settings":
            assert default == "util.uuid_v7()", name
    assert seen == {(n, c) for n in MODEL_TABLES for c in model_table(n).columns.keys()}


async def test_t_db_10_the_value_sets_in_the_database(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        definitions = {
            (name, constraint): definition
            for name, constraint, definition in await rows(
                connection,
                "SELECT n.nspname || '.' || r.relname, c.conname::text, "
                "pg_get_constraintdef(c.oid) FROM pg_constraint c "
                "JOIN pg_class r ON r.oid = c.conrelid "
                "JOIN pg_namespace n ON n.oid = r.relnamespace WHERE c.contype = 'c'",
            )
        }
    compared = 0
    for name in MODEL_TABLES:
        for constraint in model_table(name).constraints:
            if not isinstance(constraint, CheckConstraint):
                continue
            if match := IN_LIST.match(str(constraint.sqltext)):
                live = definitions[name, str(constraint.name)]
                assert set(LITERAL.findall(live)) == set(LITERAL.findall(match["values"])), live
                assert re.search(rf"\b{match['column']}\b", live), live
                compared += 1
    assert compared > 30


async def test_t_db_27_keys_and_indexes_start_with_the_organization(
    app_engine: AsyncEngine,
) -> None:
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT c.relname::text, i.relname::text, x.indisprimary, a.attname::text "
            "FROM pg_index x JOIN pg_class c ON c.oid = x.indrelid "
            "JOIN pg_class i ON i.oid = x.indexrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "LEFT JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = x.indkey[0] "
            "WHERE n.nspname = 'public'",
        )
    assert {name for _, name, _, first in found if first != "organization_id"} == (
        NOT_LED_BY_ORGANIZATION
    )
    keys = {name for name, _, primary, first in found if primary and first == "organization_id"}
    assert keys == set(TENANT_TABLES) - {"organizations", "jobs"}


@pytest.mark.parametrize("role", TENANT_LOGINS)
async def test_t_db_27_a_dedupe_key_must_carry_its_organization(
    engine_for: EngineFor, tenants: Tenants, role: str
) -> None:
    mine, other = tenants
    jobs = table("jobs")
    async with engine_for(role).connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        for key in ("nightly", f"{other.id}:nightly"):
            statement = insert(jobs).values(**new_row(mine, "jobs", dedupe_key=key))
            await rejected(connection, statement, CHECK_VIOLATION, "ck_jobs__dedupe_scoped")
        row = new_row(mine, "jobs", dedupe_key=f"{mine.id}:nightly")
        await connection.execute(insert(jobs).values(**row))
        await connection.rollback()


async def test_t_arch_12_every_tenant_model_is_isolated_in_the_database(
    app_engine: AsyncEngine,
) -> None:
    names = sorted(
        str(mapper.local_table)
        for mapper in Base.registry.mappers
        if issubclass(mapper.class_, TenantMixin)
    )
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT c.relname::text, c.relrowsecurity AND c.relforcerowsecurity, EXISTS ("
            "SELECT FROM pg_index x WHERE x.indrelid = c.oid AND x.indisunique "
            "AND x.indpred IS NULL AND ARRAY(SELECT a.attname::text FROM "
            "unnest(x.indkey::int2[]) WITH ORDINALITY k(n, o) JOIN pg_attribute a "
            "ON a.attrelid = c.oid AND a.attnum = k.n ORDER BY k.o) "
            "= ARRAY['organization_id', 'id']) FROM pg_class c "
            "WHERE c.relnamespace = 'public'::regnamespace AND c.relname = ANY (:names)",
            names=names,
        )
    assert len(names) == len(TENANT_TABLES) - 3  # organizations, jobs and ai_usage have none
    assert sorted(found) == [(name, True, True) for name in names]
