"""T-ARCH-01 (partial): every import-linter contract configured so far is kept (LLD 1.14, 1.17).

import-linter runs in a child process against ``backend/pyproject.toml``, without its cache,
so the result reflects the current source. It is not run in-process: it reconfigures the
logging module, which would silence the application loggers that other tests inspect.
"""

import subprocess
import sys
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"

EXPECTED_CONTRACT_NAMES = (
    "C4 (partial): shared is the kernel and imports no module and no composition root",
    "C3 (partial): the ai module never imports CRM repositories or ORM models",
    "C7 (partial): AI context builders reach data only through module services",
)

_RUN_LINT_IMPORTS = (
    "import sys\n"
    "from importlinter.cli import lint_imports\n"
    "sys.exit(lint_imports(config_filename=sys.argv[1], no_cache=True))\n"
)


def test_configured_contracts_are_present() -> None:
    text = PYPROJECT.read_text(encoding="utf-8")

    for name in EXPECTED_CONTRACT_NAMES:
        assert f'name = "{name}"' in text
    assert "include_external_packages = true" in text


def test_all_import_contracts_are_kept() -> None:
    result = subprocess.run(  # noqa: S603 - fixed arguments: this interpreter and our pyproject
        [sys.executable, "-c", _RUN_LINT_IMPORTS, str(PYPROJECT)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    for name in EXPECTED_CONTRACT_NAMES:
        assert " ".join(name.split()) in " ".join(result.stdout.split())
    assert "0 broken" in result.stdout
