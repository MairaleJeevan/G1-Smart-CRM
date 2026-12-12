"""T-ARCH-09 (LLD 1.17; refinement R-8): contexts are built only by ContextFactory.

Mandatory architecture control, together with the import-linter contract "R-8: only api.deps
and worker.runner import the ContextFactory module". Scans the production source under
``src/g1crm`` only; ``tests/factories`` (the test-only route of LLD 1.16) is outside it.

Rules:

(a) ``RequestContext(...)`` and ``PlatformContext(...)`` are called only in
    ``shared/context_factory.py``.
(b) ``ContextFactory`` and the module ``context_factory`` are referenced only in
    ``shared/context_factory.py``, ``api/deps.py`` and ``worker/runner.py``: imports, aliased
    imports, names, attribute access, and string literals (``importlib`` / ``__import__``).
(c) The guard token ``_FACTORY_GUARD`` is referenced only in ``shared/context.py`` and
    ``shared/context_factory.py``. The guard is an accident safeguard, not a security
    boundary (R-8); (a) and (b) are the boundary.

Docstrings are skipped; comments are not part of the syntax tree.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import g1crm

PRODUCTION_ROOT = Path(g1crm.__file__).resolve().parent

FACTORY_MODULE = Path("shared/context_factory.py")
CONTEXT_MODULE = Path("shared/context.py")
CONSTRUCTION_ALLOWED = frozenset({FACTORY_MODULE})
FACTORY_ALLOWED = frozenset({FACTORY_MODULE, Path("api/deps.py"), Path("worker/runner.py")})
GUARD_ALLOWED = frozenset({CONTEXT_MODULE, FACTORY_MODULE})

CONTEXT_CLASSES = frozenset({"RequestContext", "PlatformContext"})
FACTORY_NAMES = frozenset({"ContextFactory", "context_factory"})
GUARD_NAME = "_FACTORY_GUARD"
FACTORY_STRING = re.compile(r"\b(ContextFactory|context_factory)\b")
GUARD_STRING = re.compile(r"\b_FACTORY_GUARD\b")

_DOCSTRING_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    nodes: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, _DOCSTRING_OWNERS) and node.body:
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                nodes.add(id(first.value))
    return nodes


def _referenced_names(node: ast.AST) -> set[str]:
    """Identifiers a node refers to: names, attributes, and imported module/alias parts."""
    match node:
        case ast.Name(id=name):
            return {name}
        case ast.Attribute(attr=attr):
            return {attr}
        case ast.ImportFrom(module=module, names=aliases):
            parts = set((module or "").split("."))
            for alias in aliases:
                parts.add(alias.name)
                if alias.asname:
                    parts.add(alias.asname)
            return parts
        case ast.Import(names=aliases):
            parts = set()
            for alias in aliases:
                parts.update(alias.name.split("."))
            return parts
        case _:
            return set()


def _called_class(call: ast.Call) -> str | None:
    match call.func:
        case ast.Name(id=name):
            return name
        case ast.Attribute(attr=attr):
            return attr
        case _:
            return None


def violations(source: str, filename: str = "<source>") -> dict[str, list[int]]:
    """Line numbers per rule ("construct", "factory", "guard") found in ``source``."""
    tree = ast.parse(source, filename=filename)
    docstrings = _docstring_nodes(tree)
    found: dict[str, set[int]] = {"construct": set(), "factory": set(), "guard": set()}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _called_class(node) in CONTEXT_CLASSES:
            found["construct"].add(node.lineno)
        names = _referenced_names(node)
        if names & FACTORY_NAMES:
            found["factory"].add(getattr(node, "lineno", 0))
        if GUARD_NAME in names:
            found["guard"].add(getattr(node, "lineno", 0))
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
        ):
            if FACTORY_STRING.search(node.value):
                found["factory"].add(node.lineno)
            if GUARD_STRING.search(node.value):
                found["guard"].add(node.lineno)
    return {rule: sorted(lines) for rule, lines in found.items()}


def production_files() -> Iterator[Path]:
    yield from sorted(PRODUCTION_ROOT.rglob("*.py"))


def offenders() -> list[str]:
    allowed = {
        "construct": CONSTRUCTION_ALLOWED,
        "factory": FACTORY_ALLOWED,
        "guard": GUARD_ALLOWED,
    }
    found: list[str] = []
    for path in production_files():
        relative = path.relative_to(PRODUCTION_ROOT)
        for rule, lines in violations(path.read_text(encoding="utf-8"), str(path)).items():
            if lines and relative not in allowed[rule]:
                found.extend(f"{rule}: {relative.as_posix()}:{line}" for line in lines)
    return found


# ---------------------------------------------------------------- the scanner itself


def test_scanner_finds_direct_and_qualified_context_construction() -> None:
    source = (
        "from g1crm.shared.context import RequestContext\n"
        "import g1crm.shared.context as c\n"
        "a = RequestContext(organization_id=1)\n"
        "b = c.PlatformContext(platform_user_id=1)\n"
        "def f(ctx: RequestContext) -> RequestContext:\n"
        "    return ctx\n"
    )

    assert violations(source)["construct"] == [3, 4]


def test_scanner_finds_every_form_of_factory_reference() -> None:
    source = (
        "from g1crm.shared.context_factory import ContextFactory\n"
        "from g1crm.shared.context_factory import ContextFactory as F\n"
        "from g1crm.shared import context_factory\n"
        "import g1crm.shared.context_factory\n"
        "import g1crm.shared.context_factory as cf\n"
        "x = g1crm.shared.context_factory.ContextFactory()\n"
        "import importlib\n"
        "m = importlib.import_module('g1crm.shared.context_factory')\n"
        "n = __import__('g1crm.shared' + '.context_factory')\n"
        "factory_class = getattr(m, 'ContextFactory')\n"
    )

    assert violations(source)["factory"] == [1, 2, 3, 4, 5, 6, 8, 9, 10]


def test_scanner_finds_guard_references() -> None:
    source = (
        "from g1crm.shared.context import _FACTORY_GUARD\n"
        "from g1crm.shared import context\n"
        "token = context._FACTORY_GUARD\n"
        "other = getattr(context, '_FACTORY_GUARD')\n"
    )

    assert violations(source)["guard"] == [1, 3, 4]


def test_scanner_ignores_docstrings_comments_and_type_annotations() -> None:
    source = (
        '"""Built by ContextFactory in context_factory; see _FACTORY_GUARD."""\n'
        "# ContextFactory() and RequestContext(...) in a comment\n"
        "from g1crm.shared.context import RequestContext\n"
        "def f(ctx: RequestContext) -> None:\n"
        '    """Takes a RequestContext built by ContextFactory."""\n'
        "    return None\n"
    )

    assert violations(source) == {"construct": [], "factory": [], "guard": []}


# ---------------------------------------------------------------- the production source


def test_scan_covers_the_production_package_and_the_factory() -> None:
    files = {path.relative_to(PRODUCTION_ROOT) for path in production_files()}

    assert {FACTORY_MODULE, CONTEXT_MODULE} <= files
    assert not any(part == "tests" for path in files for part in path.parts)


def test_contexts_are_built_only_by_the_factory_and_the_factory_used_only_by_roots() -> None:
    found = offenders()

    assert found == [], f"T-ARCH-09 violations (R-8): {found}"


def test_the_factory_is_where_contexts_are_built() -> None:
    """Positive control: the scan would notice if the factory stopped matching."""
    result = violations((PRODUCTION_ROOT / FACTORY_MODULE).read_text(encoding="utf-8"))

    assert result["construct"] != []
    assert result["guard"] != []
