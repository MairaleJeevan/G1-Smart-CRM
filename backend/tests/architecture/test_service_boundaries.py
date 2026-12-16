"""T-SEC-05 and T-ARCH-08 (LLD 1.17), by AST, and "services never commit" (LLD 1.8.4).

T-SEC-05 here is the scan of the source. Its other half, the database grants (no UPDATE or
DELETE on audit entries), is checked by ``tests/db/test_privileges.py``.
"""

import ast
import dataclasses
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

import g1crm
from g1crm.shared.db.scoped import OrgRepository, ScopeViolation
from g1crm.shared.records import LinkedLabel
from g1crm.shared.visibility import LINKED_PURPOSES, OrgScope, OrgScopePurpose
from tests.architecture.test_repository_signatures import production_repositories

ROOT = Path(g1crm.__file__).resolve().parent
MODULES = ROOT / "modules"


def production_org_repositories() -> list[Any]:
    found = [c for c in production_repositories() if issubclass(c, OrgRepository)]
    return [c for c in found if c is not OrgRepository]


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
    # VIS-09 names (F6 Part 2): asked for by the owning service's ``link`` only.
    OrgScopePurpose.LINKED_RECORD_LABEL: {
        "shared/visibility.py",  # ``LINKED_PURPOSES``
        "shared/db/scoped.py",
        "modules/customers/repository/memory.py",
        "modules/customers/service/impl.py",
        "modules/leads/repository/memory.py",
        "modules/leads/service/impl.py",
        "modules/sales/repository/memory.py",
        "modules/sales/service/impl.py",
    },
    # AUD-11, OQ-3 and the contact-of-customer rule. Leads have no such check. Extended
    # 2026-12-16 (Project Owner): the work module's owner-consistency check (L1-2).
    OrgScopePurpose.LINKED_RECORD_INTEGRITY: {
        "shared/visibility.py",  # ``LINKED_PURPOSES``
        "shared/db/scoped.py",
        "modules/customers/repository/memory.py",
        "modules/customers/service/impl.py",
        "modules/sales/repository/memory.py",
        "modules/sales/service/impl.py",
        "modules/work/repository/memory.py",
        "modules/work/service/impl.py",
    },
}


@pytest.mark.parametrize("purpose", list(OrgScopePurpose), ids=lambda p: p.value)
def test_t_arch_08_each_org_wide_purpose_is_used_only_where_justified(
    purpose: OrgScopePurpose,
) -> None:
    used = {path for path, tree in sources() if purpose.name in purposes_used(tree)}

    assert used <= ALLOWED[purpose], used - ALLOWED[purpose]


PURPOSE_METHODS = {
    "LINKED_RECORD_LABEL": {"link"},
    "LINKED_RECORD_INTEGRITY": {"_integrity_scope", "belongs_to_customer"},
}


@pytest.mark.parametrize("purpose", sorted(PURPOSE_METHODS))
def test_t_arch_08_a_linked_purpose_is_opened_by_named_service_methods_only(purpose: str) -> None:
    opened = {
        node.name
        for path, tree in sources(MODULES)
        if path.endswith("service/impl.py")
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef)
        and purpose in purposes_used(node)
    }
    assert opened == PURPOSE_METHODS[purpose]


def test_t_arch_08_integrity_scopes_serve_the_approved_yes_or_no_checks_only() -> None:
    callers = {
        node.name
        for _, tree in sources(MODULES)
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef)
        and any(
            isinstance(n, ast.Attribute) and n.attr == "_integrity_scope" for n in ast.walk(node)
        )
    }
    assert callers == {
        "has_open_for_customer",
        "contact_used_with_other_customer",
        "sync_related_owner",  # work: owner consistency after an owner change (2026-12-16)
    }


def test_vis_09_the_label_columns_are_the_display_names() -> None:
    labelled = {c.__qualname__: c.label_columns for c in production_org_repositories()}
    assert {name: columns for name, columns in labelled.items() if columns} == {
        "_CustomerOrgRows": ("name",),
        "_ContactOrgRows": ("first_name", "last_name"),
        "_LeadOrgRows": ("first_name", "last_name"),
        "_OpportunityOrgRows": ("name",),
    }
    assert [f.name for f in dataclasses.fields(LinkedLabel)] == ["id", "label", "archived"]


@pytest.mark.parametrize("purpose", sorted(LINKED_PURPOSES))
def test_t_arch_08_no_repository_lists_records_for_a_linked_purpose(
    purpose: OrgScopePurpose,
) -> None:
    for repository in production_org_repositories():
        with pytest.raises(ScopeViolation, match="never returns records"):
            repository(None)._select(OrgScope(uuid4(), purpose))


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
