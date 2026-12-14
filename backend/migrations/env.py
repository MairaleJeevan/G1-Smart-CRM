"""Alembic environment (async, asyncpg).

Database URL and login (LLD 2.8.4 step 1; setting names approved as RB-02)
    Built from the ``G1CRM_DB_*`` settings (environment variables or ``backend/.env``),
    never from ``alembic.ini``. When ``G1CRM_DB_MIGRATE_USER`` is set, the run connects as
    that login (``crm_migrate``) with ``G1CRM_DB_MIGRATE_PASSWORD``; otherwise it uses the
    local development account (``G1CRM_DB_USER``/``G1CRM_DB_PASSWORD``). If
    ``sqlalchemy.url`` is set anywhere in the Alembic configuration, the run stops instead
    of silently using one URL over the other.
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

Migration connection (LLD 2.8.4, D2-27)
    Inside the migration transaction, before Alembic reads or creates its version table:
    - Step 2, only with the migration login: ``SET ROLE crm_owner``, then a check that
      ``current_user = 'crm_owner'``; otherwise the run stops. The local development
      account has no ``crm_owner`` role, so step 2 is skipped for it (2.8.4, last notes).
    - Step 4, always: stop if ``public.alembic_version`` exists but shows no row while the
      ``util`` schema exists (under forced RLS a missing policy hides rows instead of
      failing). A new database, with neither the table nor ``util``, is accepted.
    Both run in the same transaction as the revisions, so a stop rolls everything back.
    ``lock_timeout`` for ``crm_migrate`` is a role setting (bootstrap, Section 2.8.1).
"""

import asyncio
import importlib
import logging
from collections.abc import Iterable
from logging.config import fileConfig
from typing import Any, NamedTuple

from alembic import context
from alembic.operations import ops
from alembic.runtime.migration import MigrationContext
from sqlalchemy import URL, pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from g1crm.shared.db.base import Base
from g1crm.shared.db.engine import DatabaseCredentials, build_database_url, build_identity_url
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

# LLD 2.8.4. Fixed role names from LLD 2.5.1: never taken from configuration.
MIGRATION_ROLE = "crm_migrate"
OWNER_ROLE = "crm_owner"
SET_OWNER_ROLE_SQL = "SET ROLE crm_owner"
CURRENT_USER_SQL = "SELECT current_user"
VERSION_STATE_SQL = (
    "SELECT to_regnamespace('util') IS NOT NULL AS util_exists, "
    "to_regclass('public.alembic_version') IS NOT NULL AS version_table_exists"
)
VERSION_ROW_SQL = "SELECT EXISTS (SELECT 1 FROM public.alembic_version)"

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


class MigrationTarget(NamedTuple):
    url: URL
    switch_to_owner: bool  # LLD 2.8.4 step 2 applies


def migration_target(settings: Settings) -> MigrationTarget:
    """Choose the login: the migration role when configured, else the development account."""
    login = settings.db_login(MIGRATION_ROLE)
    if login is not None and settings.db_host is not None and settings.db_name is not None:
        user, password = login
        credentials = DatabaseCredentials(user=user, password=password)
        return MigrationTarget(build_identity_url(settings, credentials), switch_to_owner=True)
    if settings.database_configured:
        return MigrationTarget(build_database_url(settings), switch_to_owner=False)
    raise RuntimeError(
        "Database settings are missing: set G1CRM_DB_HOST, G1CRM_DB_NAME and either "
        "G1CRM_DB_MIGRATE_USER/G1CRM_DB_MIGRATE_PASSWORD or, for local development, "
        "G1CRM_DB_USER/G1CRM_DB_PASSWORD (environment or .env)."
    )


def configured_settings() -> Settings:
    settings = Settings()
    migration_target(settings)  # stops here when no login is configured
    return settings


def switch_to_owner_role(connection: Connection) -> None:
    """LLD 2.8.4 step 2: ``SET ROLE crm_owner`` and verify it; otherwise stop."""
    connection.execute(text(SET_OWNER_ROLE_SQL))
    current = connection.execute(text(CURRENT_USER_SQL)).scalar_one()
    if current != OWNER_ROLE:
        raise RuntimeError(
            "SET ROLE crm_owner did not take effect on the migration connection; "
            "stopping before the version table is read (LLD 2.8.4 step 2)."
        )


def check_version_table_visible(connection: Connection) -> None:
    """LLD 2.8.4 step 4: stop when the version table hides its rows from this role."""
    util_exists, version_table_exists = connection.execute(text(VERSION_STATE_SQL)).one()
    if not version_table_exists:
        return  # a new database: Alembic creates the table in this transaction
    if connection.execute(text(VERSION_ROW_SQL)).scalar_one():
        return
    if util_exists:
        raise RuntimeError(
            "public.alembic_version shows no row although the util schema exists. A missing "
            "or wrong row-level-security policy may be hiding the applied revisions; "
            "stopping so that no revision runs twice (LLD 2.8.4 step 4)."
        )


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


def _run_migrations(connection: Connection, *, switch_to_owner: bool) -> None:
    context.configure(connection=connection, **_configure_options())
    with context.begin_transaction():
        # Before Alembic reads or creates its version table (LLD 2.8.4 steps 2 and 4).
        if switch_to_owner:
            switch_to_owner_role(connection)
        check_version_table_visible(connection)
        context.run_migrations()


async def run_migrations_online() -> None:
    refuse_url_in_alembic_config()
    settings = configured_settings()
    target = migration_target(settings)
    url: URL = target.url
    logger.info("Database target: %s:%s/%s as %s", url.host, url.port, url.database, url.username)
    logger.info(
        "Migration login: %s",
        "migration role, SET ROLE crm_owner" if target.switch_to_owner else "development account",
    )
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
            await connection.run_sync(_run_migrations, switch_to_owner=target.switch_to_owner)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
