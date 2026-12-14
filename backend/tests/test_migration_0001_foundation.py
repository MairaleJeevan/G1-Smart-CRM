"""Revision 0001_foundation, checked statically. Needs NO PostgreSQL server.

The statements are compared with LLD Sections 2.3.12, 2.5.1, 2.5.2 and 2.8.2, and the
upgrade is rendered with Alembic's offline mode (``--sql``), which never connects.
Whether the SQL runs correctly is proven only by the T-DB tests on the bootstrapped
throwaway database (T-DB-01, T-DB-19, T-DB-32, T-DB-33), which have not run yet.
"""

import io
import re
from pathlib import Path
from types import ModuleType

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
LLD = REPO / "docs" / "04-LLD.md"
BOOTSTRAP = REPO / "ops" / "db" / "bootstrap_roles.sql"

LOGIN_ROLES = {"crm_migrate", "crm_app", "crm_worker", "crm_scheduler", "crm_auth", "crm_platform"}
NOLOGIN_ROLES = {
    "crm_owner",
    "crm_tenant",
    "crm_fn_auth",
    "crm_fn_org",
    "crm_fn_score",
    "crm_fn_erasure",
    "crm_fn_queue",
    "crm_fn_purge",
    "crm_fn_maint",
    "crm_fn_platform",
}


def alembic_config() -> Config:
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="module")
def revision() -> ModuleType:
    script = ScriptDirectory.from_config(alembic_config())
    module = script.get_revision("0001_foundation").module
    assert isinstance(module, ModuleType)
    return module


def normalize(sql: str) -> str:
    return " ".join(sql.split())


def lld_section(heading: str) -> str:
    text = LLD.read_text(encoding="utf-8")
    start = text.index(heading)
    end = text.index("\n### ", start + len(heading))
    return text[start:end]


# --------------------------------------------------------------------------- identity


def test_0001_is_the_base_revision(revision: ModuleType) -> None:
    script = ScriptDirectory.from_config(alembic_config())

    assert script.get_bases() == ["0001_foundation"]
    assert revision.down_revision is None
    assert len(revision.revision) <= 32  # alembic_version.version_num is varchar(32)


# --------------------------------------------------------------------------- LLD text


def test_util_functions_are_the_lld_2_5_2_text_verbatim(revision: ModuleType) -> None:
    block = lld_section("### 2.5.2 Helper functions and the organization context")
    code = normalize(block.split("```sql", 1)[1].split("```", 1)[0])

    assert len(revision.UTIL_FUNCTIONS_SQL) == code.count("CREATE FUNCTION") == 3
    for function_sql in revision.UTIL_FUNCTIONS_SQL:
        assert normalize(function_sql) in code


def test_version_table_rls_is_the_lld_2_3_12_text(revision: ModuleType) -> None:
    block = normalize(lld_section("### 2.3.12 Migration metadata"))
    for statement in revision.VERSION_TABLE_RLS_SQL:
        assert normalize(statement) in block.replace(";", ""), statement


def test_the_version_table_has_exactly_one_policy_for_crm_owner(revision: ModuleType) -> None:
    policies = [s for s in revision.upgrade_statements() if s.startswith("CREATE POLICY")]

    assert policies == [
        "CREATE POLICY alembic_version__crm_owner__maintenance ON public.alembic_version "
        "FOR ALL TO crm_owner USING (true) WITH CHECK (true)"
    ]


def test_the_extensions_are_those_of_2_8_2(revision: ModuleType) -> None:
    extensions = [s for s in revision.upgrade_statements() if s.startswith("CREATE EXTENSION")]

    assert [s.split()[5] for s in extensions] == ["pg_trgm", "btree_gin"]


def test_the_schemas_are_those_of_2_1_1_owned_by_crm_owner(revision: ModuleType) -> None:
    created = [s for s in revision.upgrade_statements() if s.startswith("CREATE SCHEMA")]

    assert created == [
        f"CREATE SCHEMA {schema} AUTHORIZATION crm_owner"
        for schema in ("util", "auth", "platform", "sec")
    ]


# --------------------------------------------------------------------------- privileges


def test_public_loses_every_schema_and_function_privilege(revision: ModuleType) -> None:
    statements = revision.upgrade_statements()

    for schema in ("public", "util", "auth", "platform", "sec"):
        assert f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC" in statements
    for signature in revision.UTIL_FUNCTION_SIGNATURES:
        assert f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC" in statements
    for kind in ("TABLES", "SEQUENCES", "FUNCTIONS", "TYPES"):
        assert f"ALTER DEFAULT PRIVILEGES FOR ROLE crm_owner REVOKE ALL ON {kind} FROM PUBLIC" in (
            statements
        )


def test_nothing_is_granted_to_public(revision: ModuleType) -> None:
    grants = [s for s in revision.upgrade_statements() if s.startswith("GRANT")]

    assert grants
    assert not any(re.search(r"\bTO\b.*\bPUBLIC\b", s) for s in grants)


def test_create_is_granted_to_nobody(revision: ModuleType) -> None:
    """Only crm_owner has CREATE, as the owner of the schemas (T-DB-32)."""
    for statement in revision.upgrade_statements():
        assert not re.search(r"\bGRANT\b.*\bCREATE\b", statement), statement
        assert "GRANT ALL" not in statement


def test_no_grant_goes_to_trusted_roles(revision: ModuleType) -> None:
    """crm_migrate and crm_owner never receive a grant; crm_owner already owns everything."""
    for statement in revision.upgrade_statements():
        if statement.startswith("GRANT"):
            grantees = statement.split(" TO ", 1)[1]
            assert "crm_migrate" not in grantees
            assert "crm_owner" not in grantees


def test_every_grantee_is_a_role_of_2_5_1_and_of_the_bootstrap(revision: ModuleType) -> None:
    bootstrap = BOOTSTRAP.read_text(encoding="utf-8")
    for statement in revision.upgrade_statements():
        if statement.startswith("GRANT"):
            for role in statement.split(" TO ", 1)[1].split(", "):
                assert role in LOGIN_ROLES | NOLOGIN_ROLES, role
                assert f"CREATE ROLE {role} " in bootstrap, role


def test_crm_scheduler_gets_no_public_or_platform_schema(revision: ModuleType) -> None:
    """crm_scheduler has no table rights (2.5.1)."""
    usage = revision.SCHEMA_USAGE
    assert "crm_scheduler" not in usage["public"]
    assert "crm_scheduler" not in usage["platform"]
    assert "crm_scheduler" not in usage["auth"]


def test_crm_auth_gets_only_auth_and_util(revision: ModuleType) -> None:
    """2.5.1: crm_auth has USAGE on auth and util only."""
    schemas = {schema for schema, roles in revision.SCHEMA_USAGE.items() if "crm_auth" in roles}
    assert schemas == {"auth", "util"}


def test_uuid_v7_execute_matches_2_5_2(revision: ModuleType) -> None:
    """2.5.2: the tenant, worker (by inheritance) and function-owner roles; 2.1.1 and
    2.5.5: crm_platform, which inserts platform_audit rows with a uuid_v7() default."""
    assert set(revision.UUID_V7_EXECUTE) == {"crm_tenant", "crm_platform"} | {
        r for r in NOLOGIN_ROLES if r.startswith("crm_fn_")
    }


def test_no_security_definer_function_in_0001(revision: ModuleType) -> None:
    for statement in revision.upgrade_statements():
        assert "SECURITY DEFINER" not in statement


# --------------------------------------------------------------------------- offline render


def test_the_upgrade_renders_offline_in_one_transaction() -> None:
    """``alembic upgrade head --sql``: never connects; shows the order of 2.3.12."""
    buffer = io.StringIO()
    config = alembic_config()
    config.output_buffer = buffer

    command.upgrade(config, "0001_foundation", sql=True)

    sql = buffer.getvalue()
    assert sql.count("BEGIN;") == 1
    assert sql.count("COMMIT;") == 1
    assert sql.index("CREATE TABLE public.alembic_version") < sql.index(
        "ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY"
    )
    assert sql.index("FORCE ROW LEVEL SECURITY") < sql.index("INSERT INTO public.alembic_version")
    assert "password" not in sql.lower()


def test_the_downgrade_drops_schemas_with_restrict(revision: ModuleType) -> None:
    drops = [s for s in revision.downgrade_statements() if s.startswith("DROP SCHEMA")]

    assert drops == [f"DROP SCHEMA {s} RESTRICT" for s in ("sec", "platform", "auth", "util")]
    assert not any("CASCADE" in s for s in revision.downgrade_statements())
