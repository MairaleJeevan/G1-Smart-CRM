"""A fake ``AsyncSession`` for offline repository tests. Never touches a database.

It compiles each statement with the PostgreSQL dialect, records the SQL text and the bound
parameters, and returns the canned ``rows`` for every query.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy.dialects import postgresql

DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]


class FakeResult:
    def __init__(self, rows: Sequence[Any]) -> None:
        self._rows = list(rows)

    def scalar_one_or_none(self) -> Any:
        assert len(self._rows) <= 1
        return self._rows[0] if self._rows else None

    def one_or_none(self) -> Any:
        return self.scalar_one_or_none()

    def scalar(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalars(self) -> "FakeResult":
        return self

    def all(self) -> list[Any]:
        return self._rows


class FakeSession:
    def __init__(self, rows: Sequence[Any] = ()) -> None:
        self.rows = list(rows)
        self.statements: list[str] = []
        self.params: list[dict[str, Any]] = []
        self.added: list[Any] = []
        self.flushes = 0

    async def execute(self, statement: Any) -> FakeResult:
        compiled = statement.compile(dialect=DIALECT)
        self.statements.append(str(compiled))
        self.params.append(dict(compiled.params))
        return FakeResult(self.rows)

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        self.flushes += 1


def set_columns(row: Any) -> set[str]:
    """The attributes set on a new ORM row (what an INSERT would send)."""
    return {key for key in row.__dict__ if not key.startswith("_sa_")}
