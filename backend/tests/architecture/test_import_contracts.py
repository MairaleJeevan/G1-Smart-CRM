"""T-ARCH-01 (partial): every import-linter contract configured so far is kept (LLD 1.14, 1.17).

The contracts are configured in ``backend/pyproject.toml`` (``[tool.importlinter]``), the
single import-linter configuration source (LLD 1.14, clarification CL1-1).

import-linter runs in a child process, without its cache, so the result reflects the current
source. It is not run in-process: it reconfigures the logging module, which would silence
the application loggers that other tests inspect. ``PYTHONPATH`` is set to this checkout's
``backend/src``, so the child analyses this source tree and not whatever ``g1crm`` the
environment happens to have installed.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
PYPROJECT = BACKEND / "pyproject.toml"
SOURCE_ROOT = BACKEND / "src"

EXPECTED_CONTRACT_NAMES = (
    "C4 (partial): shared is the kernel and imports no module and no composition root",
    "C3 (partial): the ai module never imports CRM repositories or ORM models",
    # Complete CRM demo: module layers and public packages.
    "C1 (partial): module layers",
    "C2 (partial): modules import other modules only through their service package",
    "C2 (partial): upper modules never reach into leads, sales or work internals",
    "C7 (partial): AI context builders reach data only through module services",
    # AI build (LLD 6.2.4): the gateway boundary and pure validation and prompts.
    "C5: only ai.gateway imports anthropic",
    "C6 and C11: the gateway has no data access",
    "C12: AI validation and prompts are pure",
    # F1 (R-8, mandatory): the ContextFactory boundary.
    "R-8: only api.deps and worker.runner import the ContextFactory module",
    # F2a (R-10): the privileged engines.
    "C8 (partial): only identity uses the auth engine; only platform uses the platform engine",
    # F4a: modules never import the HTTP composition root.
    "C9 (partial): modules never import composition roots",
    # Demo build: layers inside the leads module.
    "C10 (partial): inside a module: api, service, repository, domain",
)

# import-linter's summary line, for example "Contracts: 3 kept, 0 broken."
SUMMARY = re.compile(r"^Contracts: (?P<kept>\d+) kept, (?P<broken>\d+) broken\.$", re.MULTILINE)

_RUN_LINT_IMPORTS = (
    "import sys\n"
    "from importlinter.cli import lint_imports\n"
    "sys.exit(lint_imports(config_filename=sys.argv[1], no_cache=True))\n"
)


def run_lint_imports() -> subprocess.CompletedProcess[str]:
    # The child writes UTF-8 and the parent decodes UTF-8, whatever the shell's code page or
    # PYTHONIOENCODING (import-linter prints a Unicode banner in some terminals).
    environment = {**os.environ, "PYTHONPATH": str(SOURCE_ROOT), "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(  # noqa: S603 - fixed arguments: this interpreter and our pyproject
        [sys.executable, "-c", _RUN_LINT_IMPORTS, str(PYPROJECT)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
        cwd=BACKEND,
        env=environment,
    )


def test_configured_contracts_are_present() -> None:
    text = PYPROJECT.read_text(encoding="utf-8")

    for name in EXPECTED_CONTRACT_NAMES:
        assert f'name = "{name}"' in text
    assert "include_external_packages = true" in text
    assert not (BACKEND / ".importlinter").exists(), "pyproject.toml is the only configuration"


def test_all_import_contracts_are_kept() -> None:
    result = run_lint_imports()
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    summaries = SUMMARY.findall(result.stdout)
    assert summaries == [(str(len(EXPECTED_CONTRACT_NAMES)), "0")], output
    flattened = " ".join(result.stdout.split())
    for name in EXPECTED_CONTRACT_NAMES:
        assert f"{' '.join(name.split())} KEPT" in flattened, output
