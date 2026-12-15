"""Roles, memberships and ownership (LLD 2.5.1): T-DB-06, T-DB-22, T-DB-32 and T-ISO-02."""

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.db.support import (
    ALL_TABLES,
    FUNCTION_OWNERS,
    LOGINS,
    NOLOGINS,
    RUNTIME_LOGINS,
    EngineFor,
    rows,
)
from tests.integration.shared.db.support import REAL_POSTGRES

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

SCHEMAS = ["public", "auth", "platform", "util", "sec"]


async def test_t_db_06_the_role_set_and_attributes(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT rolname::text, rolcanlogin, rolsuper OR rolbypassrls OR rolreplication "
            "OR rolcreatedb OR rolcreaterole FROM pg_roles WHERE rolname ~ '^crm_'",
        )
    assert sorted(found) == sorted(
        [(name, True, False) for name in LOGINS] + [(name, False, False) for name in NOLOGINS]
    )


async def test_t_db_06_the_memberships_are_exactly_those_of_the_design(
    app_engine: AsyncEngine,
) -> None:
    """Every membership that a crm_ role gives or receives; so none is in a ``pg_*`` role."""
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT m.member::regrole::text, m.roleid::regrole::text, "
            "m.inherit_option, m.set_option, m.admin_option FROM pg_auth_members m "
            "WHERE m.member::regrole::text ~ '^crm_' OR m.roleid::regrole::text ~ '^crm_'",
        )
    trusted = [
        ("crm_migrate", role, False, True, False) for role in ["crm_owner", *FUNCTION_OWNERS]
    ]
    tenant = [(role, "crm_tenant", True, False, False) for role in ("crm_app", "crm_worker")]
    assert sorted(found) == sorted(trusted + tenant)


async def test_login_settings_match_2_5_1(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT rolname::text, rolconfig FROM pg_roles WHERE rolname = ANY (:names)",
            names=LOGINS,
        )
    extra = {
        "crm_app": {"statement_timeout=15s"},
        "crm_worker": {"statement_timeout=5min"},
        "crm_migrate": {"lock_timeout=5s"},
    }
    for name, config in found:
        assert set(config) == {
            "TimeZone=UTC",
            "idle_in_transaction_session_timeout=30s",
        } | extra.get(name, set()), name


async def test_t_db_22_no_runtime_login_can_reach_another_role(app_engine: AsyncEngine) -> None:
    """The catalogue half; ``SET ROLE`` itself is tried in the F2b isolation tests."""
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT l, r, pg_has_role(l, r, 'SET'), pg_has_role(l, r, 'MEMBER') "
            "FROM unnest(CAST(:logins AS text[])) l, unnest(CAST(:roles AS text[])) r",
            logins=RUNTIME_LOGINS,
            roles=NOLOGINS,
        )
    assert len(found) == len(RUNTIME_LOGINS) * len(NOLOGINS)
    for login, role, can_set, member in found:
        assert can_set is False, (login, role)
        assert member is (role == "crm_tenant" and login in ("crm_app", "crm_worker")), (
            login,
            role,
        )


async def test_t_iso_02_every_runtime_login_is_the_restricted_role(engine_for: EngineFor) -> None:
    """The tests really run as the role they name, not as a superuser or the owner."""
    for login in RUNTIME_LOGINS:
        async with engine_for(login).connect() as connection:
            [identity] = await rows(
                connection,
                "SELECT session_user::text, current_user::text, rolsuper, rolbypassrls "
                "FROM pg_roles WHERE rolname = session_user",
            )
        assert identity == (login, login, False, False)


async def test_t_db_32_every_relation_belongs_to_crm_owner(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT n.nspname || '.' || c.relname, c.relkind::text, c.relowner::regrole::text, "
            "coalesce(c.reloptions::text, '') FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = ANY (:schemas)",
            schemas=SCHEMAS,
        )
    assert {owner for _, _, owner, _ in found} == {"crm_owner"}
    assert sorted(name for name, kind, _, _ in found if kind in "rp") == ALL_TABLES
    assert not [name for name, kind, _, _ in found if kind == "m"]  # no materialized view
    for name, kind, _, options in found:
        if kind == "v":
            assert "security_invoker=true" in options, name


async def test_t_db_32_function_owners(app_engine: AsyncEngine) -> None:
    """Extension functions are left out: PostgreSQL gives those of a trusted extension to the
    bootstrap superuser. The definer rules bind from revision 0004 on; today there is none."""
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT p.oid::regprocedure::text, p.proowner::regrole::text, p.prosecdef, "
            "coalesce(p.proconfig::text, ''), EXISTS (SELECT FROM aclexplode("
            "coalesce(p.proacl, acldefault('f', p.proowner))) a WHERE a.grantee = 0) "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = ANY (:schemas) AND NOT EXISTS (SELECT FROM pg_depend d "
            "WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')",
            schemas=SCHEMAS,
        )
    names = {name for name, *_ in found}
    assert {"util.uuid_v7()", "util.current_org_id()", "util.current_user_id()"} <= names
    for name, owner, definer, config, public in found:
        assert public is False, name
        if definer:
            assert owner in FUNCTION_OWNERS, name
            assert "search_path=pg_catalog, pg_temp" in config, name
        else:
            assert owner == "crm_owner", name


async def test_t_db_32_only_the_owner_may_create_objects(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        creators = await rows(
            connection,
            "SELECT r, s FROM unnest(CAST(:roles AS text[])) r, "
            "unnest(CAST(:schemas AS text[])) s WHERE has_schema_privilege(r, s, 'CREATE')",
            roles=LOGINS + NOLOGINS,
            schemas=SCHEMAS,
        )
        public = await rows(
            connection,
            "SELECT n.nspname::text FROM pg_namespace n, aclexplode(n.nspacl) a "
            "WHERE n.nspname = ANY (:schemas) AND a.grantee = 0",
            schemas=SCHEMAS,
        )
        database = await rows(
            connection,
            "SELECT r FROM unnest(CAST(:roles AS text[])) r WHERE "
            "has_database_privilege(r, current_database(), 'CREATE') "
            "OR has_database_privilege(r, current_database(), 'TEMP')",
            roles=LOGINS + NOLOGINS,
        )
    assert sorted(creators) == sorted(("crm_owner", schema) for schema in SCHEMAS)
    assert public == []
    assert database == [("crm_owner",)]
