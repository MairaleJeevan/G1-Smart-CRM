"""An ORM INSERT sends only columns that ``crm_tenant`` may insert (LLD 2.5.5). Offline.

SQLAlchemy sends NULL for every unset column that has no server default, and PostgreSQL
refuses the whole row if one of them is not granted. Such columns are therefore declared
with ``not_sent_on_insert()``. Found by the F2b integration tests: enqueueing a job, and
creating a lead or a contact, failed with "permission denied".
"""

import importlib
import importlib.util
import re
from pathlib import Path

import pytest
from sqlalchemy.schema import CreateTable

from g1crm.shared.db.base import Base

VERSIONS = Path(__file__).resolve().parents[1] / "migrations" / "versions"
GRANT = re.compile(
    r"GRANT INSERT \((?P<columns>.*)\) ON public\.(?P<table>\w+) TO .*\bcrm_tenant\b"
)

for _module in ("customers", "leads", "sales", "work", "dataio", "notifications", "audit", "ai"):
    importlib.import_module(f"g1crm.modules.{_module}.repository.models")
importlib.import_module("g1crm.modules.organization.repository.models")
importlib.import_module("g1crm.shared.jobs.models")


def insert_grants() -> dict[str, set[str]]:
    """Column-level INSERT grants of every revision, by table."""
    found: dict[str, set[str]] = {}
    for path in sorted(VERSIONS.glob("*.py")):
        spec = importlib.util.spec_from_file_location(path.stem, path)
        assert spec is not None and spec.loader is not None
        revision = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(revision)
        for statement in revision.upgrade_statements():
            if match := GRANT.match(statement):
                found[match["table"]] = set(match["columns"].split(", "))
    return found


GRANTS = insert_grants()


def test_the_grants_were_found() -> None:
    assert {"jobs", "leads", "contacts", "customers", "tasks", "users", "teams"} <= set(GRANTS)


@pytest.mark.parametrize("name", sorted(GRANTS))
def test_the_orm_sends_only_insertable_columns(name: str) -> None:
    columns = Base.metadata.tables[name].columns
    sent = {c.name for c in columns if c.server_default is None and c.computed is None}
    assert sent - GRANTS[name] == set()


def test_the_marker_adds_no_default_to_the_schema() -> None:
    for name, column in (("jobs", "locked_by"), ("leads", "ai_score"), ("contacts", "erased_at")):
        ddl = str(CreateTable(Base.metadata.tables[name]))
        (line,) = [x for x in ddl.splitlines() if x.strip().startswith(f"{column} ")]
        assert "DEFAULT" not in line
