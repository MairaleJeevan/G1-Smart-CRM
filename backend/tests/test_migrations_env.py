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


def test_no_revision_exists_yet() -> None:
    script = ScriptDirectory.from_config(alembic_config())

    assert script.get_heads() == []
    assert [p.name for p in (MIGRATIONS / "versions").iterdir() if p.suffix == ".py"] == []


# --------------------------------------------------------------------------- env.py


@pytest.mark.usefixtures("no_database_settings", "refuse_engine")
def test_env_offline_mode_needs_no_credentials_and_uses_base_metadata() -> None:
    module, sql = run_env(alembic_config(), as_sql=True)

    assert module.target_metadata is Base.metadata
    assert isinstance(module.target_metadata, MetaData)
    assert module.MODEL_MODULES == (
        "g1crm.modules.organization.repository.models",
        "g1crm.shared.jobs.models",
    )
    assert set(module.target_metadata.tables) == {
        "organizations",
        "users",
        "teams",
        "pipeline_stages",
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
    # No registered model uses another schema yet, so none is compared.
    assert module.managed_schemas() == frozenset()
    assert module.include_name("auth", "schema", {}) is False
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
# Steps 1, 2 and 4: login choice, SET ROLE crm_owner, version-table visibility. The
# connection is a fake that records SQL text and returns scripted values; nothing connects.

MIGRATE_SECRET = "fake-migrate-password-do-not-echo"
DEV_SECRET = "fake-dev-password-do-not-echo"
SERVER_ENV = {"G1CRM_DB_HOST": "db.invalid", "G1CRM_DB_NAME": "g1crm_throwaway_test"}
MIGRATE_ENV = {"G1CRM_DB_MIGRATE_USER": "crm_migrate", "G1CRM_DB_MIGRATE_PASSWORD": MIGRATE_SECRET}
DEV_ENV = {"G1CRM_DB_USER": "g1crm_dev_login", "G1CRM_DB_PASSWORD": DEV_SECRET}


class FakeResult:
    def __init__(self, value: Any) -> None:
        self.value = value

    def scalar_one(self) -> Any:
        return self.value

    def one(self) -> Any:
        return self.value


class FakeConnection:
    """Answers the env.py queries from scripted values and records every statement."""

    def __init__(
        self,
        *,
        current_user: str = "crm_owner",
        util_exists: bool = False,
        version_table_exists: bool = False,
        version_row_visible: bool = False,
        fail_on: str | None = None,
    ) -> None:
        self.statements: list[str] = []
        self.answers = {
            "SELECT current_user": current_user,
            "to_regnamespace": (util_exists, version_table_exists),
            "SELECT EXISTS (SELECT 1 FROM public.alembic_version)": version_row_visible,
        }
        self.fail_on = fail_on

    def execute(self, clause: Any) -> FakeResult:
        sql = str(clause)
        self.statements.append(sql)
        if self.fail_on is not None and self.fail_on in sql:
            raise PermissionError("simulated database error")
        for key, value in self.answers.items():
            if key in sql:
                return FakeResult(value)
        return FakeResult(None)


@pytest.fixture
def env_module(no_database_settings: None, refuse_engine: None) -> ModuleType:
    module, _ = run_env(alembic_config(), as_sql=True)
    return module


def settings_from(monkeypatch: pytest.MonkeyPatch, *envs: dict[str, str]) -> Any:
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

    assert target.switch_to_owner is True
    assert (target.url.host, target.url.database, target.url.username) == (
        "db.invalid",
        "g1crm_throwaway_test",
        "crm_migrate",
    )
    assert MIGRATE_SECRET not in str(target.url)


def test_the_migration_login_wins_over_the_development_account(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_from(monkeypatch, SERVER_ENV, MIGRATE_ENV, DEV_ENV)

    target = env_module.migration_target(settings)

    assert target.switch_to_owner is True
    assert target.url.username == "crm_migrate"


def test_without_the_migration_login_the_development_account_is_used_and_step_2_skipped(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = env_module.migration_target(settings_from(monkeypatch, SERVER_ENV, DEV_ENV))

    assert target.switch_to_owner is False
    assert target.url.username == "g1crm_dev_login"


def test_other_role_logins_alone_are_not_a_migration_login(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    app_only = {"G1CRM_DB_APP_USER": "crm_app", "G1CRM_DB_APP_PASSWORD": "fake-app-password"}
    settings = settings_from(monkeypatch, SERVER_ENV, app_only)

    with pytest.raises(RuntimeError, match="Database settings are missing"):
        env_module.migration_target(settings)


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


# ---- step 2: SET ROLE crm_owner


def test_step_2_sets_the_owner_role_then_verifies_it(env_module: ModuleType) -> None:
    connection = FakeConnection(current_user="crm_owner")

    env_module.switch_to_owner_role(connection)

    assert connection.statements == ["SET ROLE crm_owner", "SELECT current_user"]


@pytest.mark.parametrize("current_user", ["crm_migrate", "CRM_OWNER", "", None])
def test_step_2_stops_when_the_role_did_not_change(
    env_module: ModuleType, current_user: str | None
) -> None:
    connection = FakeConnection(current_user=current_user)  # type: ignore[arg-type]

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
        self.events.append(str(clause).split(" AS ")[0])
        return super().execute(clause)


def test_steps_2_and_4_run_inside_the_transaction_before_alembic_reads_its_table(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    monkeypatch.setattr(env_module, "context", FakeAlembicContext(events))

    env_module._run_migrations(RecordingConnection(events), switch_to_owner=True)

    assert events == [
        "configure",
        "begin",
        "SET ROLE crm_owner",
        "SELECT current_user",
        "SELECT to_regnamespace('util') IS NOT NULL",
        "run_migrations",
        "commit",
    ]


def test_the_development_path_skips_step_2_but_keeps_step_4(
    env_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    monkeypatch.setattr(env_module, "context", FakeAlembicContext(events))

    env_module._run_migrations(RecordingConnection(events), switch_to_owner=False)

    assert "SET ROLE crm_owner" not in events
    assert events.index("SELECT to_regnamespace('util') IS NOT NULL") < events.index(
        "run_migrations"
    )


@pytest.mark.parametrize(
    ("connection_kwargs", "message"),
    [
        ({"current_user": "crm_migrate"}, "did not take effect"),
        (
            {"util_exists": True, "version_table_exists": True, "version_row_visible": False},
            "shows no row",
        ),
    ],
    ids=["role-not-switched", "rows-hidden"],
)
def test_a_stop_rolls_back_and_runs_no_revision(
    env_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    connection_kwargs: dict[str, Any],
    message: str,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(env_module, "context", FakeAlembicContext(events))

    with pytest.raises(RuntimeError, match=message):
        env_module._run_migrations(
            RecordingConnection(events, **connection_kwargs), switch_to_owner=True
        )

    assert "run_migrations" not in events
    assert events[-1] == "rollback"
