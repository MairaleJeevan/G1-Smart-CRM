"""T-SEC-05 and T-ARCH-08 (LLD 1.17), by AST, and "services never commit" (LLD 1.8.4).

T-SEC-05 here is the scan of the source. Its other half, the database grants (no UPDATE or
DELETE on audit entries), is checked by ``tests/db/test_privileges.py``.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

import g1crm
from g1crm.shared.visibility import OrgScopePurpose

ROOT = Path(g1crm.__file__).resolve().parent
MODULES = ROOT / "modules"


def sources(root: Path = ROOT) -> Iterator[tuple[str, ast.Module]]:
    for path in sorted(root.rglob("*.py")):
        yield path.relative_to(ROOT).as_posix(), ast.parse(path.read_text(encoding="utf-8"))


def purposes_used(tree: ast.AST) -> set[str]:
    return {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "OrgScopePurpose"
    }


def names_used(tree: ast.AST) -> set[str]:
    return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }


def ends_transaction(tree: ast.AST) -> set[str]:
    return {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"commit", "rollback", "begin", "begin_nested"}
    }


# ---------------------------------------------------------------- the checkers themselves


def test_the_checkers_find_violations() -> None:
    tree = ast.parse(
        "from g1crm.modules.audit.repository.models import AuditEntry\n"
        "scope = policy.org_scope(ctx, OrgScopePurpose.SYSTEM_JOB)\n"
        "await session.commit()\n"
    )
    assert purposes_used(tree) == {"SYSTEM_JOB"}
    assert "AuditEntry" in names_used(tree)
    assert ends_transaction(tree) == {"commit"}


# ---------------------------------------------------------------- the production source

ALLOWED = {
    OrgScopePurpose.DUPLICATE_CHECK: {
        "modules/customers/repository/memory.py",
        "modules/customers/repository/sql.py",
        "modules/customers/service/impl.py",
        "modules/leads/repository/memory.py",
        "modules/leads/repository/sql.py",
        "modules/leads/service/impl.py",
    },
    OrgScopePurpose.SYSTEM_JOB: set(),  # only in jobs.py handlers, which F7 adds
    OrgScopePurpose.AUDIT_READ: {
        "modules/audit/repository/memory.py",
        "modules/audit/repository/port.py",
        "modules/audit/service/impl.py",
    },
    OrgScopePurpose.ORGANIZATION_CONFIG: {
        "modules/organization/repository/port.py",
        "modules/organization/service/impl.py",
    },
    OrgScopePurpose.USAGE_METERING: set(),
}


@pytest.mark.parametrize("purpose", list(OrgScopePurpose), ids=lambda p: p.value)
def test_t_arch_08_each_org_wide_purpose_is_used_only_where_justified(
    purpose: OrgScopePurpose,
) -> None:
    used = {path for path, tree in sources() if purpose.name in purposes_used(tree)}

    assert used <= ALLOWED[purpose], used - ALLOWED[purpose]


def test_t_sec_05_only_the_audit_module_touches_audit_entries() -> None:
    users = {path for path, tree in sources() if "AuditEntry" in names_used(tree)}

    assert users, "the scan found the model"
    assert {path for path in users if not path.startswith("modules/audit/")} == set()


def test_no_module_ends_or_begins_a_transaction() -> None:
    """One unit of work per request: only its owner commits or rolls back."""
    found = {path: calls for path, tree in sources(MODULES) if (calls := ends_transaction(tree))}

    assert found == {}


def test_no_service_or_handler_imports_the_database() -> None:
    """Services reach data only through repositories and ports."""
    for path, tree in sources(MODULES):
        if "/service/" not in path and not path.endswith("handlers.py"):
            continue
        imported = {
            name
            for node in ast.walk(tree)
            for name in (
                [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else []
            )
        }
        assert not {i for i in imported if i.split(".")[0] in {"sqlalchemy", "asyncpg"}}, path
