"""The models of LLD 2.3.3-2.3.11 against the LLD text itself. Needs NO PostgreSQL server.

Parsed from ``docs/04-LLD.md`` (static half of T-DB-10 and T-DB-11):

- every column the LLD lists exists, with the LLD type and nullability, and is generated
  exactly when the LLD says "generated";
- the model has no column the LLD does not list, except the common columns of 2.1.5;
- every value-set CHECK has exactly the LLD's values;
- every index and unique name of Section 2.6.2 and 2.3 exists on its table, and the models
  have no other index.

The organization tables (2.3.1) are covered by ``test_organization_models.py``; the
``auth`` tables (2.3.2) have no model yet (RB-04).
"""

import importlib
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pytest
from sqlalchemy import CheckConstraint, Computed, Index, Table, UniqueConstraint
from sqlalchemy.dialects import postgresql

from g1crm.shared.db.base import Base

LLD = Path(__file__).resolve().parents[2] / "docs" / "04-LLD.md"
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]

MODEL_MODULES = (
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

TABLES = (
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
    "public.leads",
    "public.customers",
    "public.contacts",
    "public.opportunities",
    "public.tasks",
    "public.activities",
    "public.imports",
    "public.exports",
    "public.notifications",
    "public.audit_entries",
    "public.security_events",
    "public.ai_score_records",
    "public.ai_conversations",
    "public.ai_messages",
    "public.ai_logs",
    "public.ai_log_tool_calls",
    "public.ai_usage",
    "public.jobs",
)

# LLD 2.1.5: listed once per table as "common" (or "common, including archive columns").
COMMON = {"created_at", "updated_at", "created_by", "archived_at", "archived_by"}

LLD_TYPES = {
    "uuid": "UUID",
    "text": "TEXT",
    "timestamptz": "TIMESTAMP WITH TIME ZONE",
    "boolean": "BOOLEAN",
    "bigint": "BIGINT",
    "integer": "INTEGER",
    "smallint": "SMALLINT",
    "jsonb": "JSONB",
    "numeric(14,2)": "NUMERIC(14, 2)",
    "numeric(5,2)": "NUMERIC(5, 2)",
    "date": "DATE",
    "bytea": "BYTEA",
    "inet": "INET",
    "text[]": "TEXT[]",
}

# Backticked words in a rule cell that are not values of the column's set, by column.
# Each is prose in the cell, not a permitted value.
NOT_VALUES = {
    ("public.exports", "record_type"): {"closing"},  # "allowed only while ... `closing`"
    ("public.imports", "status"): set(),
    ("public.jobs", "status"): set(),
}

_VALUE = re.compile(r"^[a-z0-9_+\-]+$")
_IN_LIST = re.compile(r"^(?P<column>\w+) IN \((?P<values>[^)]*)\)$")


@dataclass(frozen=True)
class LldColumn:
    name: str
    type: str
    nullable: bool
    generated: bool
    rules: str


def _cells(line: str) -> list[str]:
    """Split a markdown table row on ``|`` outside backticks (SQL uses ``||``)."""
    cells: list[str] = []
    current: list[str] = []
    in_code = False
    for char in line.strip().strip("|"):
        if char == "`":
            in_code = not in_code
        if char == "|" and not in_code:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    cells.append("".join(current).strip())
    return cells


@cache
def lld_columns() -> dict[str, dict[str, LldColumn]]:
    """``schema.table`` -> column -> definition, from the 2.3 column tables."""
    text = LLD.read_text(encoding="utf-8")
    start = text.index("### 2.3.2 identity module")
    end = text.index("### 2.3.12 Migration metadata")
    result: dict[str, dict[str, LldColumn]] = {}
    current: str | None = None
    for line in text[start:end].splitlines():
        if heading := re.match(r"^#{3,4} .*?`(?P<name>\w+\.\w+)`", line):
            current = heading["name"]
            result[current] = {}
            continue
        if current is None:
            continue
        # Generated columns written as SQL below a table (leads: ai_category, search_text).
        if generated := re.match(r"^(?P<name>\w+) text GENERATED ALWAYS AS", line):
            result[current].setdefault(
                generated["name"],
                LldColumn(generated["name"], "text", nullable=False, generated=True, rules=""),
            )
            continue
        if not line.startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) != 5 or cells[0] in ("Column", "---") or set(cells[0]) <= {"-"}:
            continue
        names = [n.strip() for n in cells[0].split(",")]
        if names[0] == "common":
            continue
        # Commas separate the types of a multi-column row, never inside numeric(p,s).
        types = [t.strip() for t in re.split(r",(?![^()]*\))", cells[1])] if cells[1] else []
        for i, name in enumerate(names):
            column_type = types[i] if len(types) == len(names) else (types[0] if types else "")
            result[current][name] = LldColumn(
                name=name,
                type=column_type,
                nullable=cells[2] == "N",
                generated=cells[3].startswith("generated"),
                rules=cells[4],
            )
    # "As for leads": the column takes the leads column's definition.
    leads = result["public.leads"]
    for columns in result.values():
        for name, column in list(columns.items()):
            if column.rules.startswith("As for leads") and name in leads:
                source = leads[name]
                columns[name] = LldColumn(
                    name,
                    column.type or source.type,
                    column.nullable,
                    source.generated,
                    source.rules,
                )
    return result


@cache
def lld_index_names() -> set[str]:
    """Index and unique names of Section 2.6.2 (shorthand ``__org_x`` expanded) and 2.3."""
    text = LLD.read_text(encoding="utf-8")
    start = text.index("### 2.6.2 Index catalogue")
    end = text.index("### 2.6.3")
    names: set[str] = set()
    for line in text[start:end].splitlines():
        cells = _cells(line) if line.startswith("|") else []
        if len(cells) < 2:
            continue
        base: str | None = None
        for token in re.findall(r"`([^`]+)`", cells[1]):
            if re.match(r"^(ix|uq)_\w+__\w+$", token):
                base = token.split("__", 1)[0]
                names.add(token)
            elif token.startswith("__") and base is not None:
                names.add(base + token)
    section = text[text.index("### 2.3.2 identity module") : text.index("### 2.3.12")]
    names |= set(re.findall(r"`((?:ix|uq)_\w+__\w+)\b", section))
    return names


def table(qualified: str) -> Table:
    for module in MODEL_MODULES:
        importlib.import_module(module)
    key = qualified.removeprefix("public.")
    return Base.metadata.tables[key]


def type_sql(t: Table, column: str) -> str:
    return t.columns[column].type.compile(dialect=DIALECT)


params = pytest.mark.parametrize("qualified", TABLES)


def test_the_lld_parser_finds_every_table() -> None:
    assert set(TABLES) <= set(lld_columns())
    assert all(lld_columns()[name] for name in TABLES)


@params
def test_columns_match_the_lld(qualified: str) -> None:
    t = table(qualified)
    expected = lld_columns()[qualified]

    missing = set(expected) - set(t.columns.keys())
    extra = set(t.columns.keys()) - set(expected) - COMMON
    assert not missing, f"{qualified}: columns in the LLD but not the model: {missing}"
    assert not extra, f"{qualified}: columns in the model but not the LLD: {extra}"


@params
def test_types_nullability_and_generation_match_the_lld(qualified: str) -> None:
    t = table(qualified)
    for name, column in lld_columns()[qualified].items():
        model = t.columns[name]
        if column.type:
            assert type_sql(t, name) == LLD_TYPES[column.type], f"{qualified}.{name}"
        # Primary-key columns are never nullable, whatever the row says.
        assert model.nullable == (column.nullable and not model.primary_key), f"{qualified}.{name}"
        assert isinstance(model.computed, Computed) == column.generated, f"{qualified}.{name}"


def value_set_checks(t: Table) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for constraint in t.constraints:
        if isinstance(constraint, CheckConstraint):
            if m := _IN_LIST.match(str(constraint.sqltext)):
                values = {v.strip().strip("'") for v in m["values"].split(",")}
                result[m["column"]] = values
    return result


@params
def test_value_sets_equal_the_lld(qualified: str) -> None:
    t = table(qualified)
    columns = lld_columns()[qualified]
    for column, values in value_set_checks(t).items():
        if column not in columns:
            continue  # rule checks on columns of other tables are not value sets
        listed = {
            token
            for token in re.findall(r"`([^`]+)`", columns[column].rules)
            if _VALUE.match(token) and not token.startswith(("ck_", "fk_", "uq_", "ix_"))
        }
        listed -= NOT_VALUES.get((qualified, column), set())
        assert values == listed, f"{qualified}.{column}: model {values} != LLD {listed}"


def test_every_lld_value_set_column_has_a_check() -> None:
    """A column whose LLD rule is a plain list of two or more values has a value-set check."""
    for qualified in TABLES:
        checked = value_set_checks(table(qualified))
        for name, column in lld_columns()[qualified].items():
            if column.type != "text" or column.generated:
                continue
            tokens = re.findall(r"`([^`]+)`", column.rules)
            leading = re.match(r"^`[a-z0-9_+\-]+`(, `[a-z0-9_+\-]+`)+", column.rules)
            if leading and len(tokens) >= 2:
                assert name in checked, f"{qualified}.{name} has no value-set check"


def model_index_names(t: Table) -> set[str]:
    names = {str(i.name) for i in t.indexes if isinstance(i, Index)}
    names |= {
        str(c.name)
        for c in t.constraints
        if isinstance(c, UniqueConstraint) and str(c.name).startswith("uq_")
    }
    return names


def test_index_names_equal_the_lld_catalogue() -> None:
    model = set().union(*(model_index_names(table(q)) for q in TABLES))
    tables = {q.split(".", 1)[1] for q in TABLES}
    lld = {
        name
        for name in lld_index_names()
        if name.split("__", 1)[0].removeprefix("ix_").removeprefix("uq_") in tables
    }

    assert model - lld == set(), "indexes in the models but not the LLD"
    assert lld - model == set(), "indexes in the LLD but not the models"
