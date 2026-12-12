"""Alembic environment (async, asyncpg).

Database URL
    Built from the ``G1CRM_DB_*`` settings (environment variables or ``backend/.env``),
    never from ``alembic.ini``. If ``sqlalchemy.url`` is set anywhere in the Alembic
    configuration, the run stops instead of silently using one URL over the other.
    Online runs log the target database (host, port, name, user); never the password.

Offline mode (``--sql``)
    Only renders SQL for the PostgreSQL dialect. It needs no credentials and never
    connects, so generated SQL files cannot contain connection details.

Metadata
    ``target_metadata`` is the shared ``Base.metadata`` (``g1crm.shared.db.base``). It
    holds a table only after the module that defines it is imported: every module's ORM
    models must be listed in ``MODEL_MODULES`` below, or autogenerate cannot see them.

Schemas
    Autogenerate compares the default schema (``public``) and every schema used by a
    registered model (``__table_args__ = {"schema": ...}``). Other schemas in the database
    are ignored, so autogenerate never proposes to drop objects it does not manage.

Version table (LLD Section 2.3.12, proposed decision D2-27)
    ``public.alembic_version``, with the schema set explicitly so it never depends on
    ``search_path``. Alembic passes the default schema to autogenerate as ``None``, not
    ``"public"``, so its own exclusion of the version table would not apply; ``include_name``
    excludes it explicitly, or autogenerate would propose to drop it.

Pending LLD Section 2 approval (not implemented here)
    - AD-1: production migrations run as the trusted ``crm_migrate`` identity; locally the
      development account is used.
    - Section 2.8.4 (v0.5): ``SET ROLE crm_owner`` on the migration connection before
      Alembic reads or creates the version table, and a stop when the version table shows
      no row although the ``util`` schema exists.
    - ``lock_timeout`` for ``crm_migrate`` is a role setting (bootstrap, Section 2.8.1).
"""

import asyncio
import importlib
import logging
from collections.abc import Iterable
from logging.config import fileConfig
from typing import Any

from alembic import context
from alembic.operations import ops
from alembic.runtime.migration import MigrationContext
from sqlalchemy import URL, pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from g1crm.shared.db.base import Base
from g1crm.shared.db.engine import build_database_url
from g1crm.shared.settings import Settings

# --------------------------------------------------------------------------- models
# Every module that defines ORM models adds its models module here, in dependency order
# (LLD Section 1.2: "env.py imports every module's models for metadata only"). Example:
#
#     MODEL_MODULES = (
#         "g1crm.modules.organization.repository.models",
#         "g1crm.modules.leads.repository.models",
#     )
MODEL_MODULES: tuple[str, ...] = (
    "g1crm.modules.organization.repository.models",
    "g1crm.shared.jobs.models",  # public.jobs (LLD 2.3.11); references organizations, users
)

MIGRATION_APPLICATION_NAME = "g1crm-migrate"

VERSION_TABLE = "alembic_version"
VERSION_TABLE_SCHEMA = "public"

logger = logging.getLogger("alembic.env")

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    # disable_existing_loggers=False: keep application and test loggers working.
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def load_models(modules: Iterable[str] = MODEL_MODULES) -> None:
    """Import every registered models module, so its tables join ``Base.metadata``."""
    for module in modules:
        importlib.import_module(module)


load_models()
target_metadata = Base.metadata


def managed_schemas() -> frozenset[str]:
    """Schemas named by registered models, in addition to the default schema."""
    return frozenset(
        table.schema for table in target_metadata.tables.values() if table.schema is not None
    )


def include_name(name: str | None, type_: str, parent_names: dict[str, str | None]) -> bool:
    """Autogenerate filter.

    - Schemas: only the default schema and the schemas of registered models.
    - Tables: never the version table. The default schema arrives here as ``None``, so
      both ``None`` and ``"public"`` are matched.
    """
    if type_ == "schema":
        return name is None or name in managed_schemas()
    if type_ == "table" and name == VERSION_TABLE:
        return parent_names.get("schema_name") not in (None, VERSION_TABLE_SCHEMA)
    return True


def skip_empty_autogenerate(
    migration_context: MigrationContext,
    revision: str | Iterable[str | None] | Iterable[str],
    directives: list[ops.MigrationScript],
) -> None:
    """Write no revision file when ``--autogenerate`` finds no change."""
    cmd_opts = migration_context.config.cmd_opts if migration_context.config else None
    if cmd_opts is not None and getattr(cmd_opts, "autogenerate", False):
        script = directives[0]
        if script.upgrade_ops is not None and script.upgrade_ops.is_empty():
            directives[:] = []
            logger.info("No changes detected; no revision file written.")


def _configure_options() -> dict[str, Any]:
    return {
        "target_metadata": target_metadata,
        "version_table": VERSION_TABLE,
        "version_table_schema": VERSION_TABLE_SCHEMA,
        "include_schemas": True,
        "include_name": include_name,
        "process_revision_directives": skip_empty_autogenerate,
    }


def refuse_url_in_alembic_config() -> None:
    if config.get_main_option("sqlalchemy.url"):
        raise RuntimeError(
            "sqlalchemy.url is set in the Alembic configuration. Remove it: the database "
            "URL comes only from the G1CRM_DB_* settings."
        )


def configured_settings() -> Settings:
    settings = Settings()
    if not settings.database_configured:
        raise RuntimeError(
            "Database settings are missing: set G1CRM_DB_HOST, G1CRM_DB_NAME, "
            "G1CRM_DB_USER and G1CRM_DB_PASSWORD (environment or .env)."
        )
    return settings


def run_migrations_offline() -> None:
    """Render SQL to stdout (``alembic upgrade --sql``). Never connects."""
    refuse_url_in_alembic_config()
    context.configure(
        dialect_name="postgresql",
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **_configure_options(),
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, **_configure_options())
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    refuse_url_in_alembic_config()
    settings = configured_settings()
    url: URL = build_database_url(settings)
    logger.info("Database target: %s:%s/%s as %s", url.host, url.port, url.database, url.username)
    engine = create_async_engine(
        url,
        poolclass=pool.NullPool,
        connect_args={
            "timeout": settings.db_connect_timeout_seconds,
            "server_settings": {"application_name": MIGRATION_APPLICATION_NAME},
        },
    )
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
