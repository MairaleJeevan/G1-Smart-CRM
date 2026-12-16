"""Alembic configuration and ``migrations/env.py``. Needs NO PostgreSQL server.

``env.py`` is executed inside an Alembic ``EnvironmentContext`` whose migration function
does nothing, so no revision is applied. In offline mode it only renders SQL. Online-mode
tests stop at the configuration checks, before any engine is created; engine creation
is also replaced by a function that fails the test if it is ever called.
"""

import io
import os
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.script import ScriptDirectory
from alembic.util import load_python_file
from sqlalchemy import MetaData

from g1crm.shared.db.base import Base
from g1crm.shared.db.target_guard import (
    BOOTSTRAP_PROVENANCE_MARKER,
    DATABASE_PROVENANCE_SQL,
    UnsafeDatabaseTargetError,
)
from tests.test_db_base import too_long_names

BACKEND = Path(__file__).resolve().parents[1]
ALEMBIC_INI = BACKEND / "alembic.ini"
MIGRATIONS = BACKEND / "migrations"


@pytest.fixture
def no_database_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No G1CRM_DB_* in the environment, and no .env in the working directory."""
    for name in list(os.environ):
        if name.upper().startswith("G1CRM_DB_"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)


def alembic_config() -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["configure_logger"] = False  # leave pytest's logging alone
    return config


def no_migrations(rev: Any, context: Any) -> list[Any]:
    return []


def run_env(config: Config, *, as_sql: bool) -> tuple[ModuleType, str]:
    """Execute env.py once, as Alembic would, applying no revision."""
    script = ScriptDirectory.from_config(config)
    buffer = io.StringIO()
    with EnvironmentContext(config, script, fn=no_migrations, as_sql=as_sql, output_buffer=buffer):
        module = load_python_file(str(MIGRATIONS), "env.py")
    return module, buffer.getvalue()


@pytest.fixture
def refuse_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        pytest.fail("env.py tried to create a database engine")

    monkeypatch.setattr("sqlalchemy.ext.asyncio.create_async_engine", fail)


# --------------------------------------------------------------------------- configuration


def test_alembic_ini_points_at_the_migrations_folder() -> None:
    script = ScriptDirectory.from_config(alembic_config())

    assert Path(script.dir).resolve() == MIGRATIONS.resolve()
    assert Path(script.versions).resolve() == (MIGRATIONS / "versions").resolve()


def test_alembic_ini_contains_no_database_url() -> None:
    config = alembic_config()

    assert config.get_main_option("sqlalchemy.url") is None
    assert "postgresql" not in ALEMBIC_INI.read_text(encoding="utf-8")


# LLD 2.8.2 order of the revisions written so far. 0004 (RB-04) and 0012 (RB-05) are excluded.
EXPECTED_CHAIN = [
    "0001_foundation",
    "0002_organization",
    "0003_platform",
    "0005_customers",
    "0006_leads_sales",
    "0007_work",
    "0008_dataio_notifications",
    "0009_audit",
    "0010_ai",
    "0011_jobs",
    # RB-04 (Project Owner, 2026-12-16): written after 0005-0011 were applied, so it revises
    # 0011_jobs and keeps one linear chain.
    "0004_identity",
]


def test_only_the_approved_revisions_exist_in_lld_order() -> None:
    script = ScriptDirectory.from_config(alembic_config())
    chain = [rev.revision for rev in script.walk_revisions("base", "heads")][::-1]

    assert script.get_heads() == [EXPECTED_CHAIN[-1]]
    assert chain == EXPECTED_CHAIN
    assert not any(r.startswith("0012") for r in chain)


# --------------------------------------------------------------------------- env.py


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
def test_env_offline_mode_needs_no_credentials_and_uses_base_metadata() -> None:
    module, sql = run_env(alembic_config(), as_sql=True)

    assert module.target_metadata is Base.metadata
    assert isinstance(module.target_metadata, MetaData)
    assert module.MODEL_MODULES == (
        "g1crm.modules.organization.repository.models",
        "g1crm.modules.platform.repository.models",
        "g1crm.modules.identity.repository.models",
        "g1crm.modules.customers.repository.models",
        "g1crm.modules.leads.repository.models",
        "g1crm.modules.sales.repository.models",
        "g1crm.modules.work.repository.models",
        "g1crm.modules.dataio.repository.models",
        "g1crm.modules.notifications.repository.models",
        "g1crm.modules.audit.repository.models",
        "g1crm.modules.ai.repository.models",
        "g1crm.shared.jobs.models",
    )
    assert set(module.target_metadata.tables) == {
        "organizations",
        "users",
        "teams",
        "pipeline_stages",
        "platform.platform_users",
        "platform.platform_audit",
        "platform.platform_settings",
        "platform.health_metrics",
        "platform.organization_closures",
        "auth.credentials",
        "auth.sessions",
        "auth.refresh_tokens",
        "auth.one_time_tokens",
        "auth.mfa_secrets",
        "auth.login_attempts",
        "customers",
        "contacts",
        "leads",
        "opportunities",
        "tasks",
        "activities",
        "imports",
        "exports",
        "notifications",
        "audit_entries",
        "security_events",
        "ai_score_records",
        "ai_conversations",
        "ai_messages",
        "ai_logs",
        "ai_log_tool_calls",
        "ai_usage",
        "jobs",
    }
    assert "password" not in sql.lower()


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
def test_env_online_mode_refuses_to_run_without_database_settings() -> None:
    with pytest.raises(RuntimeError, match="Database settings are missing"):
        run_env(alembic_config(), as_sql=False)


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
@pytest.mark.parametrize("as_sql", [True, False], ids=["offline", "online"])
def test_env_refuses_a_url_in_the_alembic_config(as_sql: bool) -> None:
    config = alembic_config()
    config.set_main_option("sqlalchemy.url", "postgresql+asyncpg://someone@elsewhere/other")

    with pytest.raises(RuntimeError, match=r"sqlalchemy\.url is set"):
        run_env(config, as_sql=as_sql)


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
def test_env_schema_filter_covers_default_and_model_schemas_only() -> None:
    module, _ = run_env(alembic_config(), as_sql=True)

    assert module.include_name(None, "schema", {}) is True
    # The platform models use the platform schema (LLD 2.3.3), the identity models the auth
    # schema (2.3.2, revision 0004); sec holds functions only.
    assert module.managed_schemas() == frozenset({"platform", "auth"})
    assert module.include_name("platform", "schema", {}) is True
    assert module.include_name("auth", "schema", {}) is True
    assert module.include_name("sec", "schema", {}) is False
    assert module.include_name("some_table", "table", {"schema_name": None}) is True


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
def test_env_puts_the_version_table_in_public_explicitly() -> None:
    """LLD 2.3.12 / D2-27: public.alembic_version, independent of search_path."""
    module, _ = run_env(alembic_config(), as_sql=True)

    options = module._configure_options()
    assert options["version_table"] == "alembic_version"
    assert options["version_table_schema"] == "public"


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
@pytest.mark.parametrize("schema_name", [None, "public"], ids=["default-schema", "public"])
def test_autogenerate_never_compares_the_version_table(schema_name: str | None) -> None:
    """Alembic passes the default schema as None, so its own exclusion would not apply."""
    module, _ = run_env(alembic_config(), as_sql=True)

    assert module.include_name("alembic_version", "table", {"schema_name": schema_name}) is False


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
def test_a_table_named_alembic_version_in_another_schema_is_still_compared() -> None:
    module, _ = run_env(alembic_config(), as_sql=True)

    assert module.include_name("alembic_version", "table", {"schema_name": "auth"}) is True


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
def test_every_registered_model_name_fits_postgres_identifier_limit() -> None:
    """Loads every module in MODEL_MODULES, then checks every declared name (LLD 2.1.2)."""
    module, _ = run_env(alembic_config(), as_sql=True)

    assert too_long_names(module.target_metadata) == []


# --------------------------------------------------------------------------- LLD 2.8.4
# Steps 1, 2 and 4 (login choice, SET ROLE crm_owner, version-table visibility) and the
# F3a hardening H1 (target database), M2 (migration identity) and M3 (no production
# fallback). The connection is a fake that records SQL text and returns scripted values;
# nothing connects. Real-PostgreSQL behaviour is verified only by the later T-DB tests.

MIGRATE_SECRET = "fake-migrate-password-do-not-echo"
DEV_SECRET = "fake-dev-password-do-not-echo"
THROWAWAY = "g1crm_throwaway_test"
SERVER_ENV = {"G1CRM_DB_HOST": "db.invalid", "G1CRM_DB_NAME": THROWAWAY}
MIGRATE_ENV = {"G1CRM_DB_MIGRATE_USER": "crm_migrate", "G1CRM_DB_MIGRATE_PASSWORD": MIGRATE_SECRET}
DEV_ENV = {"G1CRM_DB_USER": "g1crm_dev_login", "G1CRM_DB_PASSWORD": DEV_SECRET}
PRODUCTION_ENV = {"G1CRM_ENVIRONMENT": "production"}
PROTECTED = ["g1_smart_crm_dev", "g1crm_dev", "postgres", "template0", "template1"]
WRONG_COMMENT = "not the marker, do-not-echo"

HEALTHY_LOGIN = ("crm_migrate", "crm_migrate", False, True)
HEALTHY_PROVENANCE = (THROWAWAY, BOOTSTRAP_PROVENANCE_MARKER)


class FakeResult:
    def __init__(self, value: Any) -> None:
        self.value = value

    def scalar_one(self) -> Any:
        return self.value

    def one(self) -> Any:
        return self.value

    def one_or_none(self) -> Any:
        return self.value


def label(sql: str) -> str:
    """A short name for each env.py statement, for ordering assertions."""
    for key, name in (
        ("pg_has_role", "check_login"),
        ("shobj_description", "check_provenance"),
        ("SET ROLE crm_owner", "set_role"),
        ("SELECT current_user, session_user", "check_role"),
        ("to_regnamespace", "version_state"),
        ("FROM public.alembic_version", "version_row"),
    ):
        if key in sql:
            return name
    return sql


class FakeConnection:
    """Answers the env.py queries from scripted values and records every statement.

    The defaults describe a healthy migration-login session on a bootstrapped database.
    """

    def __init__(
        self,
        *,
        login_row: Any = HEALTHY_LOGIN,
        provenance_row: Any = HEALTHY_PROVENANCE,
        current_user: Any = "crm_owner",
        session_user: Any = "crm_migrate",
        util_exists: bool = False,
        version_table_exists: bool = False,
        version_row_visible: bool = False,
        fail_on: str | None = None,
    ) -> None:
        self.statements: list[str] = []
        self.answers = {
            "check_login": login_row,
            "check_provenance": provenance_row,
            "check_role": (current_user, session_user),
            "version_state": (util_exists, version_table_exists),
            "version_row": version_row_visible,
        }
        self.fail_on = fail_on

    def execute(self, clause: Any) -> FakeResult:
        sql = str(clause)
        self.statements.append(sql)
        if self.fail_on is not None and self.fail_on in sql:
            raise PermissionError("simulated database error")
        return FakeResult(self.answers.get(label(sql)))


@pytest.fixture
def env_module(no_database_settings: None, refuse_engine: None) -> ModuleType:
    module, _ = run_env(alembic_config(), as_sql=True)
    return module


def settings_from(monkeypatch: pytest.MonkeyPatch, *envs: dict[str, str]) -> Any:
    monkeypatch.delenv("G1CRM_DEMO_MODE", raising=False)

    for env in envs:
        for name, value in env.items():
            monkeypatch.setenv(name, value)

    from g1crm.shared.settings import Settings

    return Settings()


# ---- step 1: which login


def test_the_migration_login_is_used_when_its_user_setting_is_configured(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = env_module.migration_target(settings_from(monkeypatch, SERVER_ENV, MIGRATE_ENV))

    assert target.migration_login is True
    assert (target.url.host, target.url.database, target.url.username) == (
        "db.invalid",
        THROWAWAY,
        "crm_migrate",
    )
    assert MIGRATE_SECRET not in str(target.url)


def test_the_migration_login_wins_over_the_development_account(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_from(monkeypatch, SERVER_ENV, MIGRATE_ENV, DEV_ENV)

    target = env_module.migration_target(settings)

    assert target.migration_login is True
    assert target.url.username == "crm_migrate"


def test_without_the_migration_login_the_development_account_is_used_and_step_2_skipped(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = env_module.migration_target(settings_from(monkeypatch, SERVER_ENV, DEV_ENV))

    assert target.migration_login is False
    assert target.url.username == "g1crm_dev_login"


def test_the_development_account_may_still_use_the_development_database(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """H1 applies to the migration login only; local development is unchanged (2.8.4)."""
    settings = settings_from(monkeypatch, DEV_ENV, {**SERVER_ENV, "G1CRM_DB_NAME": "g1crm_dev"})

    target = env_module.migration_target(settings)

    assert (target.migration_login, target.url.database) == (False, "g1crm_dev")


def test_other_role_logins_alone_are_not_a_migration_login(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    app_only = {"G1CRM_DB_APP_USER": "crm_app", "G1CRM_DB_APP_PASSWORD": "fake-app-password"}
    settings = settings_from(monkeypatch, SERVER_ENV, app_only)

    with pytest.raises(RuntimeError, match="Database settings are missing"):
        env_module.migration_target(settings)


# ---- H1, before connecting: protected database names


@pytest.mark.parametrize("name", PROTECTED)
@pytest.mark.parametrize("variant", [str, str.upper], ids=["as-is", "upper"])
def test_the_migration_login_refuses_a_protected_database_name(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch, name: str, variant: Any
) -> None:
    settings = settings_from(
        monkeypatch, MIGRATE_ENV, {**SERVER_ENV, "G1CRM_DB_NAME": variant(name)}
    )

    with pytest.raises(UnsafeDatabaseTargetError, match="development or system database"):
        env_module.migration_target(settings)


@pytest.mark.parametrize("name", PROTECTED)
def test_an_online_run_against_a_protected_name_never_creates_an_engine(
    no_database_settings: None, refuse_engine: None, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """refuse_engine fails the test if env.py ever reaches engine creation."""
    for key, value in {**SERVER_ENV, **MIGRATE_ENV, "G1CRM_DB_NAME": name}.items():
        monkeypatch.setenv(key, value)

    with pytest.raises(UnsafeDatabaseTargetError):
        run_env(alembic_config(), as_sql=False)


# ---- M2, before connecting: the configured user


@pytest.mark.parametrize("user", ["crm_app", "CRM_MIGRATE", "crm_migrate_2", "crm_owner"])
def test_the_migration_user_setting_must_be_exactly_crm_migrate(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch, user: str
) -> None:
    settings = settings_from(
        monkeypatch, SERVER_ENV, {**MIGRATE_ENV, "G1CRM_DB_MIGRATE_USER": user}
    )

    with pytest.raises(RuntimeError, match="must be exactly crm_migrate"):
        env_module.migration_target(settings)


# ---- M3: no development fallback in production


def test_production_without_the_migration_login_is_refused(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_from(monkeypatch, PRODUCTION_ENV, SERVER_ENV, DEV_ENV)

    with pytest.raises(RuntimeError, match="Production migrations need G1CRM_DB_MIGRATE_USER"):
        env_module.migration_target(settings)


def test_production_with_no_login_at_all_is_refused(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_from(monkeypatch, PRODUCTION_ENV)

    with pytest.raises(RuntimeError, match="Production migrations need"):
        env_module.migration_target(settings)


@pytest.mark.parametrize(
    "partial",
    [
        {"G1CRM_DB_MIGRATE_USER": "crm_migrate"},
        {"G1CRM_DB_MIGRATE_PASSWORD": MIGRATE_SECRET},
    ],
    ids=["user-only", "password-only"],
)
def test_production_with_an_incomplete_migration_pair_is_refused(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch, partial: dict[str, str]
) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError) as info:
        settings_from(monkeypatch, PRODUCTION_ENV, SERVER_ENV, DEV_ENV, partial)

    assert "G1CRM_DB_MIGRATE_" in str(info.value)
    assert MIGRATE_SECRET not in str(info.value)


def test_production_with_the_complete_migration_pair_uses_the_migration_login(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_from(monkeypatch, PRODUCTION_ENV, SERVER_ENV, MIGRATE_ENV, DEV_ENV)

    target = env_module.migration_target(settings)

    assert (target.migration_login, target.url.username) == (True, "crm_migrate")


@pytest.mark.parametrize("environment", ["development", "test"])
def test_non_production_environments_keep_the_development_fallback(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    settings = settings_from(monkeypatch, {"G1CRM_ENVIRONMENT": environment}, SERVER_ENV, DEV_ENV)

    assert env_module.migration_target(settings).migration_login is False


def test_online_run_with_the_migration_login_stops_at_engine_creation_without_leaking(
    no_database_settings: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The real env.py online path picks crm_migrate; the engine factory is replaced."""
    requested: list[Any] = []

    class EngineRequested(Exception):
        pass

    def capture(url: Any, **kwargs: Any) -> None:
        requested.append(url)
        raise EngineRequested

    monkeypatch.setattr("sqlalchemy.ext.asyncio.create_async_engine", capture)
    for name, value in {**SERVER_ENV, **MIGRATE_ENV}.items():
        monkeypatch.setenv(name, value)

    with caplog.at_level("INFO", logger="alembic.env"), pytest.raises(EngineRequested):
        run_env(alembic_config(), as_sql=False)

    assert [url.username for url in requested] == ["crm_migrate"]
    # The project's log handling may strip arguments, so check the records themselves.
    records = [r for r in caplog.records if r.name == "alembic.env"]
    assert any(str(r.msg).startswith("Migration login") for r in records)
    for record in records:
        assert MIGRATE_SECRET not in f"{record.msg} {record.args!r}"
    assert MIGRATE_SECRET not in caplog.text


# ---- M2, after connecting: session identity


def test_m2_accepts_crm_migrate_without_superuser_that_may_set_role(
    env_module: ModuleType,
) -> None:
    connection = FakeConnection()

    env_module.verify_migration_login(connection)

    assert [label(s) for s in connection.statements] == ["check_login"]


def test_m2_query_reads_the_session_login_not_only_the_current_role(
    env_module: ModuleType,
) -> None:
    sql = env_module.MIGRATION_LOGIN_SQL
    assert "session_user" in sql and "current_user" in sql
    assert "rolsuper" in sql
    assert "pg_has_role(session_user, 'crm_owner', 'SET')" in sql
    assert ":" not in sql and "%" not in sql  # fixed text, no parameters


@pytest.mark.parametrize(
    ("login_row", "message"),
    [
        (("crm_app", "crm_app", False, True), "not logged in as crm_migrate"),
        (("postgres", "postgres", True, True), "not logged in as crm_migrate"),
        (("crm_migrate", "crm_owner", False, True), "not logged in as crm_migrate"),
        (("crm_migrate", "crm_migrate", True, True), "is a superuser"),
        (("crm_migrate", "crm_migrate", None, True), "is a superuser"),
        (("crm_migrate", "crm_migrate", False, False), "cannot SET ROLE crm_owner"),
        (("crm_migrate", "crm_migrate", False, None), "cannot SET ROLE crm_owner"),
        (None, "could not be read"),
    ],
    ids=[
        "other-login",
        "superuser-login",
        "role-already-switched",
        "crm_migrate-superuser",
        "superuser-unknown",
        "no-set-option",
        "set-option-unknown",
        "no-row",
    ],
)
def test_m2_refuses_any_other_identity(
    env_module: ModuleType, login_row: Any, message: str
) -> None:
    with pytest.raises(RuntimeError, match=message):
        env_module.verify_migration_login(FakeConnection(login_row=login_row))


# ---- H1, after connecting: provenance


def test_h1_accepts_a_bootstrapped_database(env_module: ModuleType) -> None:
    connection = FakeConnection()

    env_module.verify_database_provenance(connection)

    assert connection.statements == [DATABASE_PROVENANCE_SQL]


@pytest.mark.parametrize(
    "provenance_row",
    [
        None,
        (THROWAWAY, None),
        (THROWAWAY, WRONG_COMMENT),
        (THROWAWAY, BOOTSTRAP_PROVENANCE_MARKER + " "),
        *[(name, BOOTSTRAP_PROVENANCE_MARKER) for name in PROTECTED],
    ],
    ids=["no-row", "no-marker", "wrong-marker", "near-miss", *[f"server-{n}" for n in PROTECTED]],
)
def test_h1_refuses_an_unproven_or_protected_database(
    env_module: ModuleType, provenance_row: Any
) -> None:
    with pytest.raises(UnsafeDatabaseTargetError) as info:
        env_module.verify_database_provenance(FakeConnection(provenance_row=provenance_row))

    assert WRONG_COMMENT not in str(info.value)


# ---- step 2: SET ROLE crm_owner


def test_step_2_sets_the_owner_role_then_verifies_it(env_module: ModuleType) -> None:
    connection = FakeConnection()

    env_module.switch_to_owner_role(connection)

    assert connection.statements == ["SET ROLE crm_owner", "SELECT current_user, session_user"]


@pytest.mark.parametrize(
    ("current_user", "session_user"),
    [
        ("crm_migrate", "crm_migrate"),
        ("CRM_OWNER", "crm_migrate"),
        ("", "crm_migrate"),
        (None, "crm_migrate"),
        ("crm_owner", "postgres"),
    ],
    ids=["unchanged", "case", "empty", "none", "session-changed"],
)
def test_step_2_stops_when_the_role_did_not_change(
    env_module: ModuleType, current_user: Any, session_user: Any
) -> None:
    connection = FakeConnection(current_user=current_user, session_user=session_user)

    with pytest.raises(RuntimeError, match="SET ROLE crm_owner did not take effect"):
        env_module.switch_to_owner_role(connection)


def test_step_2_propagates_a_database_error(env_module: ModuleType) -> None:
    with pytest.raises(PermissionError):
        env_module.switch_to_owner_role(FakeConnection(fail_on="SET ROLE"))


def test_step_2_role_name_is_fixed_not_configurable(env_module: ModuleType) -> None:
    assert env_module.OWNER_ROLE == "crm_owner"
    assert env_module.MIGRATION_ROLE == "crm_migrate"
    assert env_module.SET_OWNER_ROLE_SQL == "SET ROLE crm_owner"


# ---- step 4: version-table visibility


def test_step_4_queries_name_the_version_table_with_its_schema(env_module: ModuleType) -> None:
    assert "to_regclass('public.alembic_version')" in env_module.VERSION_STATE_SQL
    assert "to_regnamespace('util')" in env_module.VERSION_STATE_SQL
    assert "FROM public.alembic_version" in env_module.VERSION_ROW_SQL


def test_step_4_accepts_a_new_database(env_module: ModuleType) -> None:
    connection = FakeConnection(util_exists=False, version_table_exists=False)

    env_module.check_version_table_visible(connection)

    assert len(connection.statements) == 1  # the row query is not even sent


def test_step_4_accepts_a_visible_version_row(env_module: ModuleType) -> None:
    env_module.check_version_table_visible(
        FakeConnection(util_exists=True, version_table_exists=True, version_row_visible=True)
    )


def test_step_4_stops_when_rows_are_hidden_although_util_exists(env_module: ModuleType) -> None:
    connection = FakeConnection(
        util_exists=True, version_table_exists=True, version_row_visible=False
    )

    with pytest.raises(RuntimeError, match="shows no row although the util schema exists"):
        env_module.check_version_table_visible(connection)


def test_step_4_accepts_an_empty_version_table_without_util(env_module: ModuleType) -> None:
    """LLD 2.8.4 stops only when util exists; an empty table alone is not the signal."""
    env_module.check_version_table_visible(
        FakeConnection(util_exists=False, version_table_exists=True, version_row_visible=False)
    )


def test_step_4_does_not_stop_when_only_util_exists(env_module: ModuleType) -> None:
    """Not a 2.8.4 stop condition; revision 0001 itself would then fail on CREATE SCHEMA."""
    env_module.check_version_table_visible(
        FakeConnection(util_exists=True, version_table_exists=False)
    )


def test_step_4_propagates_permission_denied(env_module: ModuleType) -> None:
    """Without SET ROLE, crm_migrate gets "permission denied", never an empty result."""
    connection = FakeConnection(version_table_exists=True, fail_on="FROM public.alembic_version")

    with pytest.raises(PermissionError):
        env_module.check_version_table_visible(connection)


# ---- ordering inside the migration transaction


class FakeAlembicContext:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def configure(self, **kwargs: Any) -> None:
        self.events.append("configure")

    def begin_transaction(self) -> Any:
        events = self.events

        class Transaction:
            def __enter__(self) -> None:
                events.append("begin")

            def __exit__(self, exc_type: Any, *args: Any) -> None:
                events.append("rollback" if exc_type else "commit")

        return Transaction()

    def run_migrations(self) -> None:
        self.events.append("run_migrations")


class RecordingConnection(FakeConnection):
    def __init__(self, events: list[str], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.events = events

    def execute(self, clause: Any) -> FakeResult:
        self.events.append(label(str(clause)))
        return super().execute(clause)


def test_every_check_runs_inside_the_transaction_before_alembic_reads_its_table(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    monkeypatch.setattr(env_module, "context", FakeAlembicContext(events))

    env_module._run_migrations(RecordingConnection(events), migration_login=True)

    assert events == [
        "configure",
        "begin",
        "check_login",  # M2
        "check_provenance",  # H1
        "set_role",  # LLD 2.8.4 step 2
        "check_role",
        "version_state",  # LLD 2.8.4 step 4
        "run_migrations",
        "commit",
    ]


def test_the_development_path_skips_the_login_checks_but_keeps_step_4(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    monkeypatch.setattr(env_module, "context", FakeAlembicContext(events))

    env_module._run_migrations(RecordingConnection(events), migration_login=False)

    assert events == ["configure", "begin", "version_state", "run_migrations", "commit"]


@pytest.mark.parametrize(
    ("connection_kwargs", "error", "last_check"),
    [
        ({"login_row": ("crm_app", "crm_app", False, True)}, RuntimeError, "check_login"),
        ({"login_row": ("crm_migrate", "crm_migrate", True, True)}, RuntimeError, "check_login"),
        ({"provenance_row": (THROWAWAY, None)}, UnsafeDatabaseTargetError, "check_provenance"),
        (
            {"provenance_row": ("g1_smart_crm_dev", BOOTSTRAP_PROVENANCE_MARKER)},
            UnsafeDatabaseTargetError,
            "check_provenance",
        ),
        ({"current_user": "crm_migrate"}, RuntimeError, "check_role"),
        (
            {"util_exists": True, "version_table_exists": True, "version_row_visible": False},
            RuntimeError,
            "version_row",
        ),
    ],
    ids=[
        "m2-other-login",
        "m2-superuser",
        "h1-no-marker",
        "h1-dev-database",
        "role-not-switched",
        "rows-hidden",
    ],
)
def test_a_failed_check_rolls_back_and_runs_no_revision(
    env_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    connection_kwargs: dict[str, Any],
    error: type[Exception],
    last_check: str,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(env_module, "context", FakeAlembicContext(events))

    with pytest.raises(error):
        env_module._run_migrations(
            RecordingConnection(events, **connection_kwargs), migration_login=True
        )

    assert "run_migrations" not in events
    assert events[-2:] == [last_check, "rollback"]
    if last_check in ("check_login", "check_provenance"):
        assert "set_role" not in events  # no role switch after a failed identity check
