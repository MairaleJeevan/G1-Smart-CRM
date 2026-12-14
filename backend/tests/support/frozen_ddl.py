"""Compile model metadata to the frozen DDL text used in migration revisions. No connection.

A revision's ``TABLES_SQL`` was produced by this function when the revision was written;
the tests compile the models again and compare, so models and migrations cannot drift
(static half of T-DB-11).
"""

import importlib
import re
from collections.abc import Iterable

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable

from g1crm.shared.db.base import Base

# ``schema_translate_map`` renders schemas as placeholders: ``__[SCHEMA__none].`` for the
# default schema and ``__[SCHEMA_<name>].`` for an explicit one.
_SCHEMA_PLACEHOLDER = re.compile(r"__\[SCHEMA_(_none|[a-z_]+)\]\.")


def _schema(match: re.Match[str]) -> str:
    name = match.group(1)
    return "public." if name == "_none" else f"{name}."


def _clean(sql: str) -> str:
    return _SCHEMA_PLACEHOLDER.sub(_schema, sql.strip().replace(" \n", "\n").replace("\t", "    "))


def compile_tables(modules: Iterable[str], tables: Iterable[str]) -> list[str]:
    """CREATE TABLE statements, then deferred (``use_alter``) FKs, then indexes."""
    for module in modules:
        importlib.import_module(module)
    dialect = postgresql.dialect()  # type: ignore[no-untyped-call]
    translate = {None: "public"}
    creates: list[str] = []
    alters: list[str] = []
    indexes: list[str] = []
    for name in tables:
        table = Base.metadata.tables[name]
        creates.append(
            _clean(str(CreateTable(table).compile(dialect=dialect, schema_translate_map=translate)))
        )
        for constraint in table.constraints:
            if getattr(constraint, "use_alter", False):
                alters.append(
                    _clean(
                        str(
                            AddConstraint(constraint).compile(
                                dialect=dialect, schema_translate_map=translate
                            )
                        )
                    )
                )
        for index in sorted(table.indexes, key=lambda i: str(i.name)):
            indexes.append(
                _clean(
                    str(CreateIndex(index).compile(dialect=dialect, schema_translate_map=translate))
                )
            )
    return creates + alters + indexes
