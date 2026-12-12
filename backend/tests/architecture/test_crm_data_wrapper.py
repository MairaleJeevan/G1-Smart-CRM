"""T-AI-49: only the encoder builds the ``crm_data`` wrapper (D6-11; LLD 6.10.2).

Scans the production Python source under ``src/g1crm`` only. Tests, prompt templates and
documentation are not scanned, and docstrings are skipped, so describing the wrapper in
prose is never a false positive. Comments are not part of the syntax tree.

A string literal (including each literal part of an f-string, and bytes) that contains a
``crm_data`` opening or closing tag may appear only in ``untrusted.py``.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import g1crm

PRODUCTION_ROOT = Path(g1crm.__file__).resolve().parent
ALLOWED = frozenset({Path("modules/ai/context_builders/untrusted.py")})
WRAPPER_TAG = re.compile(r"</?crm_data\b")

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


def wrapper_literals(source: str, filename: str = "<source>") -> list[int]:
    """Line numbers of string literals that contain a ``crm_data`` tag, docstrings excluded."""
    tree = ast.parse(source, filename=filename)
    docstrings = _docstring_nodes(tree)
    lines: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or id(node) in docstrings:
            continue
        value = node.value
        if isinstance(value, bytes):
            value = value.decode("utf-8", errors="replace")
        if isinstance(value, str) and WRAPPER_TAG.search(value):
            lines.append(node.lineno)
    return sorted(lines)


def production_files() -> Iterator[Path]:
    yield from sorted(PRODUCTION_ROOT.rglob("*.py"))


# ---------------------------------------------------------------- the scanner itself


def test_scanner_finds_plain_f_string_and_bytes_literals() -> None:
    source = (
        "a = '<crm_data kind=\"x\">'\n"
        "b = f'{a}</crm_data>'\n"
        "c = b'<crm_data>'\n"
        "d = '<crm_data_other>'\n"
    )

    assert wrapper_literals(source) == [1, 2, 3]


def test_scanner_ignores_docstrings_comments_and_unrelated_text() -> None:
    source = (
        '"""Module docstring mentioning <crm_data> and </crm_data>."""\n'
        "# a comment with <crm_data>\n"
        "class C:\n"
        '    """Class docstring: <crm_data kind="tool_result">."""\n'
        "    def f(self) -> str:\n"
        '        """Method docstring: </crm_data>."""\n'
        "        return 'crm_data is a word here'\n"
        "async def g() -> None:\n"
        '    """<crm_data>"""\n'
    )

    assert wrapper_literals(source) == []


def test_scanner_still_flags_a_string_that_is_not_the_first_statement() -> None:
    source = 'def f() -> None:\n    x = 1\n    "</crm_data>"\n'

    assert wrapper_literals(source) == [3]


# ---------------------------------------------------------------- the production source


def test_scan_covers_the_production_package_and_the_encoder() -> None:
    files = {path.relative_to(PRODUCTION_ROOT) for path in production_files()}

    assert ALLOWED <= files
    assert not any(part == "tests" for path in files for part in path.parts)


def test_only_the_encoder_builds_the_crm_data_wrapper() -> None:
    offenders: list[str] = []
    for path in production_files():
        relative = path.relative_to(PRODUCTION_ROOT)
        lines = wrapper_literals(path.read_text(encoding="utf-8"), filename=str(path))
        if lines and relative not in ALLOWED:
            offenders.extend(f"{relative.as_posix()}:{line}" for line in lines)

    assert offenders == [], f"crm_data wrapper built outside the encoder: {offenders}"


def test_the_encoder_is_where_the_wrapper_is_built() -> None:
    """Positive control: the scan would notice if the encoder stopped matching."""
    (encoder,) = (PRODUCTION_ROOT / path for path in ALLOWED)

    assert wrapper_literals(encoder.read_text(encoding="utf-8")) != []
