"""UUID-T-05 (roadmap 4.1.7.2): the existing database default, checked statically.

Every primary-key ``id`` column of every registered model has type ``Uuid`` and the server
default ``util.uuid_v7()`` (``g1crm.shared.db.base.uuid_v7_default``), and the PostgreSQL DDL
renders ``DEFAULT util.uuid_v7()``. Compiled only; nothing connects to a database. Re-run as
F3 adds models: every ``models.py`` under ``src/g1crm`` is imported first.
"""

import importlib
from pathlib import Path

from sqlalchemy import Table, Uuid
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

import g1crm
from g1crm.shared.db.base import Base, uuid_v7_default

PRODUCTION_ROOT = Path(g1crm.__file__).resolve().parent
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
EXPECTED_DEFAULT = str(uuid_v7_default())

# LLD 2.3.3: platform_settings has one row; its key is ``id boolean DEFAULT true CHECK (id)``,
# not an identifier. The only exception.
NOT_AN_IDENTIFIER = {"platform.platform_settings"}


def _import_all_models() -> list[str]:
    imported: list[str] = []
    for path in sorted(PRODUCTION_ROOT.rglob("models.py")):
        relative = path.relative_to(PRODUCTION_ROOT.parent).with_suffix("")
        name = ".".join(relative.parts)
        importlib.import_module(name)
        imported.append(name)
    return imported


def _tables_with_id_key() -> list[Table]:
    _import_all_models()
    return [
        table
        for table in Base.metadata.sorted_tables
        if "id" in table.columns
        and table.columns["id"].primary_key
        and table.fullname not in NOT_AN_IDENTIFIER
    ]


def test_the_scan_finds_the_known_models() -> None:
    imported = _import_all_models()
    names = {table.name for table in _tables_with_id_key()}

    assert "g1crm.modules.organization.repository.models" in imported
    assert "g1crm.shared.jobs.models" in imported
    assert {"organizations", "users", "teams", "pipeline_stages", "jobs"} <= names


def test_every_primary_key_id_has_the_uuid_v7_server_default() -> None:
    problems: list[str] = []
    for table in _tables_with_id_key():
        column = table.columns["id"]
        default = column.server_default
        if not isinstance(column.type, Uuid):
            problems.append(f"{table.name}.id is not Uuid")
        rendered = str(getattr(default, "arg", "")) if default is not None else ""
        if rendered != EXPECTED_DEFAULT:
            problems.append(f"{table.name}.id default is {rendered!r}")
        sql = str(CreateTable(table).compile(dialect=DIALECT))
        if f"id UUID DEFAULT {EXPECTED_DEFAULT} NOT NULL" not in sql:
            problems.append(f"{table.name}: DDL lacks DEFAULT {EXPECTED_DEFAULT}")

    assert problems == []


def test_the_expected_default_is_the_database_function() -> None:
    assert EXPECTED_DEFAULT == "util.uuid_v7()"
