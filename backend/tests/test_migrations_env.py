"""Alembic configuration and ``migrations/env.py``. Needs NO PostgreSQL server.

``env.py`` is executed inside an Alembic ``EnvironmentContext`` whose migration function
does nothing, so no revision is applied. In offline mode it only renders SQL. Online-mode
tests stop at the configuration checks, before any engine is created; engine creation
is also replaced by a function that fails the test if it is ever called.
"""

import io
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
    for name in ("HOST", "PORT", "NAME", "USER", "PASSWORD"):
        monkeypatch.delenv(f"G1CRM_DB_{name}", raising=False)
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
