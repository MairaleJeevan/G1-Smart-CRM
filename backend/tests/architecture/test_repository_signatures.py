"""T-ARCH-07 (LLD 1.17): repository signatures.

Every public async method of every ``ScopedRepository`` / ``OrgRepository`` subclass (and of
the two bases) has a first parameter ``scope`` annotated ``VisibilityScope`` or ``OrgScope``,
with no default. Every repository package under ``src/g1crm`` is imported first, so each
production subclass is found.
"""

import importlib
import inspect
import typing
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import g1crm
from g1crm.shared.db.scoped import OrgRepository, ScopedRepository
from g1crm.shared.visibility import OrgScope, VisibilityScope

PRODUCTION_ROOT = Path(g1crm.__file__).resolve().parent
SCOPE_TYPES = (VisibilityScope, OrgScope)


def _import_repositories() -> None:
    for path in sorted(PRODUCTION_ROOT.rglob("*.py")):
        relative = path.relative_to(PRODUCTION_ROOT.parent).with_suffix("")
        if "repository" in relative.parts or relative.parts[-2:] == ("db", "scoped"):
            importlib.import_module(".".join(p for p in relative.parts if p != "__init__"))


def _subclasses(base: type) -> Iterator[type]:
    sub: type
    for sub in base.__subclasses__():
        yield sub
        yield from _subclasses(sub)


def signature_problems(cls: type) -> list[str]:
    problems: list[str] = []
    for name, member in inspect.getmembers(cls, inspect.iscoroutinefunction):
        if name.startswith("_"):
            continue
        parameters = list(inspect.signature(member).parameters.values())[1:]  # skip self
        hints = typing.get_type_hints(member)
        where = f"{cls.__module__}.{cls.__qualname__}.{name}"
        if not parameters or parameters[0].name != "scope":
            problems.append(f"{where}: first parameter is not 'scope'")
            continue
        first = parameters[0]
        if first.default is not inspect.Parameter.empty:
            problems.append(f"{where}: 'scope' has a default")
        if first.kind not in (first.POSITIONAL_ONLY, first.POSITIONAL_OR_KEYWORD):
            problems.append(f"{where}: 'scope' is not positional")
        if hints.get("scope") not in SCOPE_TYPES:
            problems.append(f"{where}: 'scope' is not VisibilityScope or OrgScope")
    return problems


def production_repositories() -> list[type]:
    _import_repositories()
    found: list[type] = [ScopedRepository, OrgRepository]
    for base in (ScopedRepository, OrgRepository):
        found += [c for c in _subclasses(base) if c.__module__.startswith("g1crm.")]
    return found


# ---------------------------------------------------------------- the checker itself


class _GoodRepo(ScopedRepository[Any]):
    async def find(self, scope: VisibilityScope, limit: int) -> list[Any]:
        return []

    async def duplicates(self, scope: OrgScope) -> list[Any]:
        return []

    async def _private(self, other: int) -> None:
        return None


class _BadRepo(OrgRepository[Any]):
    async def no_scope(self, item: int) -> None:
        return None

    async def defaulted(self, scope: OrgScope | None = None) -> None:
        return None

    async def wrong_type(self, scope: str) -> None:
        return None

    async def keyword_only(self, *, scope: OrgScope) -> None:
        return None


def test_checker_accepts_correct_signatures() -> None:
    assert signature_problems(_GoodRepo) == []


def test_checker_finds_each_violation() -> None:
    problems = " ".join(signature_problems(_BadRepo))

    assert "no_scope: first parameter is not 'scope'" in problems
    assert "defaulted: 'scope' has a default" in problems
    assert "wrong_type: 'scope' is not VisibilityScope or OrgScope" in problems
    assert "keyword_only: 'scope' is not positional" in problems


# ---------------------------------------------------------------- the production source


def test_the_bases_are_checked() -> None:
    repositories = production_repositories()

    assert ScopedRepository in repositories and OrgRepository in repositories
    assert _GoodRepo not in repositories  # test classes are excluded


@pytest.mark.parametrize("cls", production_repositories(), ids=lambda c: c.__qualname__)
def test_production_repository_signatures(cls: type) -> None:
    assert signature_problems(cls) == []
