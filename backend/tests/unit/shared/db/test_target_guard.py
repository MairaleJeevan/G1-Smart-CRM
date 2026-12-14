"""Database target guard (F3a hardening H1). Needs NO PostgreSQL server.

Covers the pure checks in ``g1crm.shared.db.target_guard`` and the integration-test guard
``tests.support.db_target.verify_test_database``, which is driven here by a fake engine
that records what it was asked to do. Nothing connects.
"""

import re
from pathlib import Path
from typing import Any

import pytest

from g1crm.shared.db.target_guard import (
    BOOTSTRAP_PROVENANCE_MARKER,
    DATABASE_PROVENANCE_SQL,
    PROTECTED_DATABASE_NAMES,
    UnsafeDatabaseTargetError,
    check_database_provenance,
    refuse_protected_database,
)
from tests.conftest import FAKE_DB_PASSWORD, FAKE_DB_SETTINGS, make_settings
from tests.support.db_target import verify_test_database

BOOTSTRAP_SQL = Path(__file__).resolve().parents[5] / "ops" / "db" / "bootstrap_roles.sql"
PROTECTED = ["g1_smart_crm_dev", "g1crm_dev", "postgres", "template0", "template1"]
WRONG_COMMENT = "some other comment, do-not-echo"


# --------------------------------------------------------------------------- by name


def test_the_protected_names_are_exactly_the_approved_ones() -> None:
    assert frozenset(PROTECTED) == PROTECTED_DATABASE_NAMES


@pytest.mark.parametrize("name", PROTECTED)
@pytest.mark.parametrize(
    "variant", [str, str.upper, lambda n: f" {n} "], ids=["as-is", "upper", "padded"]
)
def test_every_protected_name_is_refused(name: str, variant: Any) -> None:
    with pytest.raises(UnsafeDatabaseTargetError, match="development or system database"):
        refuse_protected_database(variant(name))


@pytest.mark.parametrize("name", [None, "", "   "])
def test_a_missing_name_is_refused(name: str | None) -> None:
    with pytest.raises(UnsafeDatabaseTargetError, match="No database name"):
        refuse_protected_database(name)


@pytest.mark.parametrize("name", ["g1crm_f3a_throwaway_20261214", "g1_smart_crm_dev_copy"])
def test_an_unprotected_name_passes_the_name_check(name: str) -> None:
    refuse_protected_database(name)


# --------------------------------------------------------------------------- by provenance


def test_the_exact_marker_on_an_unprotected_database_is_accepted() -> None:
    check_database_provenance("g1crm_f3a_throwaway_20261214", BOOTSTRAP_PROVENANCE_MARKER)


@pytest.mark.parametrize(
    "comment",
    [
        None,
        "",
        WRONG_COMMENT,
        BOOTSTRAP_PROVENANCE_MARKER + " ",
        " " + BOOTSTRAP_PROVENANCE_MARKER,
        BOOTSTRAP_PROVENANCE_MARKER.upper(),
        BOOTSTRAP_PROVENANCE_MARKER.replace("v1", "v2"),
    ],
    ids=["missing", "empty", "other", "trailing-space", "leading-space", "upper", "v2"],
)
def test_a_missing_or_different_marker_is_refused(comment: str | None) -> None:
    with pytest.raises(UnsafeDatabaseTargetError, match="provenance marker") as info:
        check_database_provenance("g1crm_f3a_throwaway_20261214", comment)

    assert WRONG_COMMENT not in str(info.value)


@pytest.mark.parametrize("name", PROTECTED)
def test_a_protected_database_is_refused_even_with_the_marker(name: str) -> None:
    with pytest.raises(UnsafeDatabaseTargetError, match="development or system database"):
        check_database_provenance(name, BOOTSTRAP_PROVENANCE_MARKER)


def test_the_marker_matches_the_bootstrap_script_exactly() -> None:
    script = BOOTSTRAP_SQL.read_text(encoding="utf-8")

    assert f"'{BOOTSTRAP_PROVENANCE_MARKER}'" in script


def test_the_bootstrap_script_refuses_the_same_names() -> None:
    script = BOOTSTRAP_SQL.read_text(encoding="utf-8")

    for name in PROTECTED:
        assert re.search(rf"'{name}'", script), name


def test_the_provenance_query_is_fixed_text_without_parameters() -> None:
    assert ":" not in DATABASE_PROVENANCE_SQL
    assert "%" not in DATABASE_PROVENANCE_SQL
    assert "{" not in DATABASE_PROVENANCE_SQL
    assert "current_database()" in DATABASE_PROVENANCE_SQL
    assert "shobj_description(d.oid, 'pg_database')" in DATABASE_PROVENANCE_SQL


# --------------------------------------------------------------------------- test fixtures


class FakeEngine:
    """Records the SQL it is asked to run; answers with a scripted row."""

    def __init__(self, row: Any, fail: bool = False) -> None:
        self.row = row
        self.fail = fail
        self.statements: list[str] = []
        self.disposed = False

    def connect(self) -> "FakeEngine":
        return self

    async def __aenter__(self) -> "FakeEngine":
        if self.fail:
            raise ConnectionError("simulated connection failure")
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def execute(self, clause: Any) -> "FakeEngine":
        self.statements.append(str(clause))
        return self

    def one_or_none(self) -> Any:
        return self.row

    async def dispose(self) -> None:
        self.disposed = True


class Factory:
    def __init__(self, engine: FakeEngine) -> None:
        self.engine = engine
        self.calls: list[Any] = []

    def __call__(self, url: Any, **kwargs: Any) -> FakeEngine:
        self.calls.append(url)
        return self.engine


def settings_for(db_name: str) -> Any:
    return make_settings(**{**FAKE_DB_SETTINGS, "db_name": db_name})


@pytest.mark.asyncio
@pytest.mark.parametrize("name", PROTECTED)
async def test_fixture_refuses_a_protected_name_without_connecting(name: str) -> None:
    factory = Factory(FakeEngine(row=(name, BOOTSTRAP_PROVENANCE_MARKER)))

    with pytest.raises(UnsafeDatabaseTargetError):
        await verify_test_database(settings_for(name), engine_factory=factory)

    assert factory.calls == []  # no engine, so no connection


@pytest.mark.asyncio
async def test_fixture_accepts_a_bootstrapped_database_and_disposes_the_engine() -> None:
    engine = FakeEngine(row=("g1crm_f3a_throwaway_20261214", BOOTSTRAP_PROVENANCE_MARKER))
    factory = Factory(engine)

    await verify_test_database(settings_for("g1crm_f3a_throwaway_20261214"), engine_factory=factory)

    assert engine.statements == [DATABASE_PROVENANCE_SQL]
    assert engine.disposed is True
    assert FAKE_DB_PASSWORD not in str(factory.calls[0])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "row",
    [
        None,
        ("g1crm_f3a_throwaway_20261214", None),
        ("g1crm_f3a_throwaway_20261214", WRONG_COMMENT),
        ("g1_smart_crm_dev", BOOTSTRAP_PROVENANCE_MARKER),
    ],
    ids=["no-row", "no-marker", "wrong-marker", "server-reports-dev-database"],
)
async def test_fixture_refuses_an_unproven_database_and_still_disposes(row: Any) -> None:
    engine = FakeEngine(row=row)

    with pytest.raises(UnsafeDatabaseTargetError) as info:
        await verify_test_database(
            settings_for("g1crm_f3a_throwaway_20261214"), engine_factory=Factory(engine)
        )

    assert engine.disposed is True
    assert WRONG_COMMENT not in str(info.value)


@pytest.mark.asyncio
async def test_fixture_disposes_the_engine_when_the_connection_fails() -> None:
    engine = FakeEngine(row=None, fail=True)

    with pytest.raises(ConnectionError):
        await verify_test_database(
            settings_for("g1crm_f3a_throwaway_20261214"), engine_factory=Factory(engine)
        )

    assert engine.disposed is True
