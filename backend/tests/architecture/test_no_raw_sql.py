"""T-ARCH-13 and the F2a static database checks (LLD 1.17, 2.5.2; roadmap 4.2.5, 4.2.7).

1. T-ARCH-13: ``text(`` appears only in repository packages and ``shared/db`` (migrations
   are outside ``src``). Imports of ``text`` from SQLAlchemy count, aliased or not.
2. No session-level ``SET`` in ``shared/db``: tenant settings use ``set_config(..., true)``
   only; ``SET <name>`` (other than ``SET LOCAL``) and ``set_config(..., false)`` are refused.
3. Every ``create_async_engine`` call in ``src/g1crm`` passes ``hide_parameters=True`` and
   ``echo=False`` as literals.

Docstrings are skipped; comments are not in the syntax tree.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import g1crm

PRODUCTION_ROOT = Path(g1crm.__file__).resolve().parent
SQLALCHEMY_MODULES = ("sqlalchemy", "sqlalchemy.sql", "sqlalchemy.sql.expression")
SESSION_SET = re.compile(r"(?i)\bSET\s+(?!LOCAL\b)(SESSION\s+)?[A-Za-z_][\w.]*\s*(=|\bTO\b)")
SET_CONFIG_SESSION = re.compile(r"(?i)set_config\s*\([^)]*,\s*false\s*\)")

_DOCSTRING_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _docstrings(tree: ast.AST) -> set[int]:
    found: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, _DOCSTRING_OWNERS) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(id(first.value))
    return found


def raw_sql_lines(source: str) -> list[int]:
    """Lines that import or call SQLAlchemy's ``text``."""
    tree = ast.parse(source)
    text_names = {"text"}
    lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in SQLALCHEMY_MODULES:
            for alias in node.names:
                if alias.name == "text":
                    lines.add(node.lineno)
                    text_names.add(alias.asname or "text")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        match node.func:
            case ast.Name(id=name) if name in text_names:
                lines.add(node.lineno)
            case ast.Attribute(attr="text", value=ast.Name(id=module)) if module in {
                "sa",
                "sqlalchemy",
            }:
                lines.add(node.lineno)
    return sorted(lines)


def session_set_lines(source: str) -> list[int]:
    tree = ast.parse(source)
    docstrings = _docstrings(tree)
    return sorted(
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
        and (SESSION_SET.search(node.value) or SET_CONFIG_SESSION.search(node.value))
    )


def engine_flag_problems(source: str) -> list[int]:
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if name != "create_async_engine":
            continue
        keywords = {k.arg: k.value for k in node.keywords}
        hide = keywords.get("hide_parameters")
        echo = keywords.get("echo")
        if not (
            isinstance(hide, ast.Constant)
            and hide.value is True
            and isinstance(echo, ast.Constant)
            and echo.value is False
        ):
            lines.append(node.lineno)
    return lines


def raw_sql_allowed(relative: Path) -> bool:
    return "repository" in relative.parts or relative.parts[:2] == ("shared", "db")


def production_files() -> Iterator[tuple[Path, str]]:
    for path in sorted(PRODUCTION_ROOT.rglob("*.py")):
        yield path.relative_to(PRODUCTION_ROOT), path.read_text(encoding="utf-8")


# ---------------------------------------------------------------- the scanners themselves


def test_raw_sql_scanner_finds_every_form() -> None:
    source = (
        "from sqlalchemy import text\n"
        "from sqlalchemy import text as t\n"
        "import sqlalchemy as sa\n"
        "a = text('SELECT 1')\n"
        "b = t('SELECT 2')\n"
        "c = sa.text('SELECT 3')\n"
        "d = document.text\n"
    )

    assert raw_sql_lines(source) == [1, 2, 4, 5, 6]


def test_session_set_scanner() -> None:
    source = (
        '"""Docstring: SET app.org_id = 1 is described here."""\n'
        "a = \"SET app.org_id = '1'\"\n"
        "b = 'SET SESSION app.user_id TO x'\n"
        "c = 'SET LOCAL app.org_id = 1'\n"
        "d = \"SELECT set_config('app.org_id', :o, false)\"\n"
        "e = \"SELECT set_config('app.org_id', :o, true)\"\n"
        "f = 'UPDATE jobs SET status = 1'\n"
    )

    assert session_set_lines(source) == [2, 3, 5, 7]


def test_engine_flag_scanner() -> None:
    source = (
        "e1 = create_async_engine(u, hide_parameters=True, echo=False)\n"
        "e2 = create_async_engine(u, hide_parameters=True)\n"
        "e3 = sqlalchemy.ext.asyncio.create_async_engine(u, echo=True, hide_parameters=True)\n"
        "e4 = create_async_engine(u, hide_parameters=flag, echo=False)\n"
    )

    assert engine_flag_problems(source) == [2, 3, 4]


# ---------------------------------------------------------------- the production source


def test_t_arch_13_text_only_in_repositories_and_shared_db() -> None:
    offenders = [
        f"{relative.as_posix()}:{line}"
        for relative, source in production_files()
        if not raw_sql_allowed(relative)
        for line in raw_sql_lines(source)
    ]

    assert offenders == [], f"raw SQL outside repositories and shared/db: {offenders}"


def test_no_session_level_set_in_shared_db() -> None:
    offenders = [
        f"{relative.as_posix()}:{line}"
        for relative, source in production_files()
        if relative.parts[:2] == ("shared", "db")
        for line in session_set_lines(source)
    ]

    assert offenders == [], f"session-level SET in shared/db: {offenders}"


def test_every_engine_hides_parameters_and_never_echoes() -> None:
    calls = 0
    offenders: list[str] = []
    for relative, source in production_files():
        calls += source.count("create_async_engine(")
        offenders += [f"{relative.as_posix()}:{line}" for line in engine_flag_problems(source)]

    assert offenders == [], f"engines without hide_parameters=True, echo=False: {offenders}"
    assert calls >= 1  # positive control: the engine builder is scanned


def test_the_uow_uses_transaction_local_set_config() -> None:
    """Positive control: the scan reads the module that sets the tenant context."""
    source = (PRODUCTION_ROOT / "shared" / "db" / "uow.py").read_text(encoding="utf-8")

    assert "set_config('app.org_id', :org_id, true)" in source
    assert session_set_lines(source) == []
