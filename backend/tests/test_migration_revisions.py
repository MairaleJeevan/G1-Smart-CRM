"""Static checks shared by every table-creating revision. Needs NO PostgreSQL server.

For each revision in ``REVISIONS``:
- its frozen ``TABLES_SQL`` equals the SQL compiled from the models now (T-DB-11, static);
- every table it creates has RLS ENABLEd and FORCEd and the ``crm_owner`` maintenance
  policy, and every ``public`` table a policy for ``crm_tenant`` (T-DB-01, static);
- every grant has a permissive policy for the grantee (or ``crm_tenant``, which
  ``crm_app`` and ``crm_worker`` inherit) covering the command (T-DB-31, static);
- no grant goes to ``PUBLIC``, a login of the migration path or ``ALL``;
- UPDATE grants never include protected or generated columns (LLD 2.5.5 rule 1), and
  INSERT/UPDATE column lists name real, non-generated columns;
- the downgrade drops every table the upgrade creates.

Real behaviour (policies evaluated, grants effective) is proven only by T-DB-01, T-DB-20 and
T-DB-31 against the bootstrapped database, which have not run yet.
"""

import re
from dataclasses import dataclass
from types import ModuleType

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Computed

from g1crm.shared.db.base import Base
from tests.support.frozen_ddl import compile_tables
from tests.test_migration_0001_foundation import BACKEND

# revision -> (model modules, metadata keys of its tables in creation order). A metadata
# key is the bare name for ``public`` tables and ``<schema>.<name>`` otherwise.
REVISIONS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "0002_organization": (
        ("g1crm.modules.organization.repository.models",),
        ("organizations", "users", "teams", "pipeline_stages"),
    ),
    "0003_platform": (
        ("g1crm.modules.platform.repository.models",),
        (
            "platform.platform_users",
            "platform.platform_audit",
            "platform.platform_settings",
            "platform.health_metrics",
            "platform.organization_closures",
        ),
    ),
    "0005_customers": (
        ("g1crm.modules.customers.repository.models",),
        (
            "customers",
            "contacts",
        ),
    ),
    "0006_leads_sales": (
        (
            "g1crm.modules.leads.repository.models",
            "g1crm.modules.sales.repository.models",
        ),
        (
            "leads",
            "opportunities",
        ),
    ),
    "0007_work": (
        ("g1crm.modules.work.repository.models",),
        (
            "tasks",
            "activities",
        ),
    ),
    "0008_dataio_notifications": (
        (
            "g1crm.modules.dataio.repository.models",
            "g1crm.modules.notifications.repository.models",
        ),
        (
            "imports",
            "exports",
            "notifications",
        ),
    ),
    "0009_audit": (
        ("g1crm.modules.audit.repository.models",),
        (
            "audit_entries",
            "security_events",
        ),
    ),
    "0010_ai": (
        ("g1crm.modules.ai.repository.models",),
        (
            "ai_score_records",
            "ai_conversations",
            "ai_messages",
            "ai_logs",
            "ai_log_tool_calls",
            "ai_usage",
        ),
    ),
    "0011_jobs": (
        ("g1crm.shared.jobs.models",),
        ("jobs",),
    ),
    "0004_identity": (
        ("g1crm.modules.identity.repository.models",),
        (
            "auth.credentials",
            "auth.sessions",
            "auth.refresh_tokens",
            "auth.one_time_tokens",
            "auth.mfa_secrets",
            "auth.login_attempts",
        ),
    ),
}

NEVER_UPDATED = {"id", "organization_id", "created_at", "created_by", "erased_at", "erased_by"}
ROLES = {
    "crm_tenant",
    "crm_app",
    "crm_worker",
    "crm_scheduler",
    "crm_auth",
    "crm_platform",
    "crm_fn_auth",
    "crm_fn_org",
    "crm_fn_score",
    "crm_fn_erasure",
    "crm_fn_queue",
    "crm_fn_purge",
    "crm_fn_maint",
    "crm_fn_platform",
}
INHERITS_TENANT = {"crm_app", "crm_worker"}

_POLICY = re.compile(
    r"^CREATE POLICY (?P<name>\w+) ON (?P<table>[\w.]+) (?P<restrictive>AS RESTRICTIVE )?"
    r"FOR (?P<command>\w+) TO (?P<role>\w+)"
)
_GRANT = re.compile(
    r"^GRANT (?P<privilege>\w+)(?: \((?P<columns>[^)]*)\))? ON (?P<table>[\w.]+) TO (?P<roles>.+)$"
)
_CREATE_TABLE = re.compile(r"^CREATE TABLE (?P<table>[\w.]+) \(")


@dataclass(frozen=True)
class Policy:
    table: str
    role: str
    command: str
    restrictive: bool


def config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    return cfg


def load(revision_id: str) -> ModuleType:
    module = ScriptDirectory.from_config(config()).get_revision(revision_id).module
    assert isinstance(module, ModuleType)
    return module


def parse(statements: list[str]) -> tuple[list[str], list[Policy], list[re.Match[str]], set[str]]:
    tables: list[str] = []
    policies: list[Policy] = []
    grants: list[re.Match[str]] = []
    rls: set[str] = set()
    for statement in statements:
        if m := _CREATE_TABLE.match(statement):
            tables.append(m["table"])
        elif m := _POLICY.match(statement):
            policies.append(Policy(m["table"], m["role"], m["command"], bool(m["restrictive"])))
        elif m := _GRANT.match(statement):
            grants.append(m)
        elif statement.endswith("FORCE ROW LEVEL SECURITY"):
            rls.add(statement.split()[2] + ":force")
        elif statement.endswith("ENABLE ROW LEVEL SECURITY"):
            rls.add(statement.split()[2] + ":enable")
    return tables, policies, grants, rls


def metadata_key(qualified: str) -> str:
    """``public.users`` -> ``users``; ``platform.platform_users`` stays as it is."""
    return qualified.removeprefix("public.")


def generated_columns(table: str) -> set[str]:
    return {c.name for c in Base.metadata.tables[table].columns if isinstance(c.computed, Computed)}


params = pytest.mark.parametrize("revision_id", sorted(REVISIONS))


@params
def test_frozen_ddl_equals_the_models(revision_id: str) -> None:
    modules, tables = REVISIONS[revision_id]
    frozen = [sql.strip() for sql in load(revision_id).TABLES_SQL]

    assert frozen == compile_tables(modules, tables)


@params
def test_every_table_has_forced_rls_and_the_owner_policy(revision_id: str) -> None:
    tables, policies, _, rls = parse(load(revision_id).upgrade_statements())
    assert [metadata_key(t) for t in tables] == list(REVISIONS[revision_id][1])

    for table in tables:
        assert f"{table}:enable" in rls, table
        assert f"{table}:force" in rls, table
        assert Policy(table, "crm_owner", "ALL", False) in policies, table
        if table.startswith("public."):
            assert any(p.table == table and p.role == "crm_tenant" for p in policies), table


@params
def test_every_grant_has_a_matching_policy(revision_id: str) -> None:
    _, policies, grants, _ = parse(load(revision_id).upgrade_statements())

    for g in grants:
        for role in g["roles"].split(", "):
            policy_roles = {role, "crm_tenant"} if role in INHERITS_TENANT else {role}
            assert any(
                p.table == g["table"]
                and p.role in policy_roles
                and not p.restrictive
                and p.command in (g["privilege"], "ALL")
                for p in policies
            ), f"{g['privilege']} on {g['table']} to {role} has no policy"


@params
def test_grants_go_only_to_design_roles_and_never_all(revision_id: str) -> None:
    for statement in load(revision_id).upgrade_statements():
        assert "GRANT ALL" not in statement
        if m := _GRANT.match(statement):
            for role in m["roles"].split(", "):
                assert role in ROLES, role


@params
def test_column_lists_name_real_columns_and_respect_rule_1(revision_id: str) -> None:
    _, _, grants, _ = parse(load(revision_id).upgrade_statements())

    for g in grants:
        table = metadata_key(g["table"])
        columns = set(g["columns"].split(", ")) if g["columns"] else set()
        if g["privilege"] == "UPDATE":
            assert columns, f"UPDATE on {table} must be a column list"
            assert not columns & NEVER_UPDATED, table
        if g["privilege"] in ("UPDATE", "INSERT"):
            assert columns <= set(Base.metadata.tables[table].columns.keys()), table
            assert not columns & generated_columns(table), table


@params
def test_the_downgrade_drops_every_created_table(revision_id: str) -> None:
    module = load(revision_id)
    tables, _, _, _ = parse(module.upgrade_statements())
    dropped = [s.split()[2] for s in module.downgrade_statements() if s.startswith("DROP TABLE")]

    assert sorted(dropped) == sorted(tables)
    assert not any("CASCADE" in s for s in module.downgrade_statements())
