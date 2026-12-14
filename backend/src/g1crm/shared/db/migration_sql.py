"""SQL builders for migration revisions: RLS, policies and grants (LLD 2.5.3, 2.5.5, 2.8.2).

LLD 2.5.3 names one migration helper, ``enable_tenant_rls(table, …)``, which every tenant
table's creating revision runs. This module provides it and the few variants the LLD
lists. Every function **returns statements**; revisions execute them with ``op.execute``,
and static tests read them without a database.

Safety: every identifier is checked against ``^[a-z_][a-z0-9_]*$`` (schema-qualified table
names as ``schema.table``) and no value from configuration is ever used. Predicates are
fixed text written in the revision.

Policy names follow LLD 2.1.2: ``<table>__<role>__<purpose>``.
"""

import re
from collections.abc import Iterable, Sequence
from typing import Final

_IDENTIFIER: Final = re.compile(r"^[a-z_][a-z0-9_]*$")
_COMMANDS: Final = frozenset({"ALL", "SELECT", "INSERT", "UPDATE", "DELETE"})

# The tenant predicate of LLD 2.5.3: evaluated once per statement (an InitPlan).
TENANT_PREDICATE: Final = "organization_id = (SELECT util.current_org_id())"
CURRENT_USER_PREDICATE: Final = "user_id = (SELECT util.current_user_id())"


def _identifier(name: str) -> str:
    if not _IDENTIFIER.match(name):
        raise ValueError(f"unsafe SQL identifier: {name!r}")
    return name


def _table(qualified: str) -> tuple[str, str]:
    """``schema.table`` -> (qualified, bare table name)."""
    schema, _, table = qualified.partition(".")
    if not table:
        raise ValueError(f"table must be schema-qualified: {qualified!r}")
    return f"{_identifier(schema)}.{_identifier(table)}", table


def _roles(roles: Iterable[str]) -> str:
    names = [_identifier(role) for role in roles]
    if not names:
        raise ValueError("at least one role is required")
    return ", ".join(names)


def enable_rls(table: str) -> list[str]:
    """ENABLE and FORCE RLS, and the ``crm_owner`` maintenance policy (LLD 2.5.1 item 3)."""
    qualified, bare = _table(table)
    return [
        f"ALTER TABLE {qualified} ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {qualified} FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY {bare}__crm_owner__maintenance ON {qualified} "
        "FOR ALL TO crm_owner USING (true) WITH CHECK (true)",
    ]


def policy(
    table: str,
    role: str,
    purpose: str,
    command: str,
    *,
    using: str | None = None,
    with_check: str | None = None,
    restrictive: bool = False,
) -> str:
    """One ``CREATE POLICY`` statement. ``using``/``with_check`` are fixed predicates."""
    qualified, bare = _table(table)
    if command not in _COMMANDS:
        raise ValueError(f"unknown policy command: {command!r}")
    if command == "INSERT" and using is not None:
        raise ValueError("an INSERT policy has no USING clause")
    if command in ("SELECT", "DELETE") and with_check is not None:
        raise ValueError(f"a {command} policy has no WITH CHECK clause")
    if using is None and with_check is None:
        raise ValueError("a policy needs USING or WITH CHECK")
    parts = [f"CREATE POLICY {bare}__{_identifier(role)}__{_identifier(purpose)} ON {qualified}"]
    if restrictive:
        parts.append("AS RESTRICTIVE")
    parts.append(f"FOR {command} TO {_identifier(role)}")
    if using is not None:
        parts.append(f"USING ({using})")
    if with_check is not None:
        parts.append(f"WITH CHECK ({with_check})")
    return " ".join(parts)


def enable_tenant_rls(table: str) -> list[str]:
    """LLD 2.5.3 template: RLS, FORCE, the ``crm_tenant`` FOR ALL policy, owner policy."""
    statements = enable_rls(table)
    statements.insert(
        2,
        policy(
            table,
            "crm_tenant",
            "tenant",
            "ALL",
            using=TENANT_PREDICATE,
            with_check=TENANT_PREDICATE,
        ),
    )
    return statements


def grant(
    privilege: str, table: str, roles: Iterable[str], columns: Sequence[str] | None = None
) -> str:
    """``GRANT <privilege> [(<columns>)] ON <table> TO <roles>``. Never ``ALL``."""
    if privilege not in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        raise ValueError(f"unsupported privilege: {privilege!r}")
    if privilege == "DELETE" and columns:
        raise ValueError("DELETE has no column list")
    if privilege == "UPDATE" and not columns:
        raise ValueError("every UPDATE grant is a column list (LLD 2.5.5 rule 1)")
    qualified, _ = _table(table)
    column_list = f" ({', '.join(_identifier(c) for c in columns)})" if columns else ""
    return f"GRANT {privilege}{column_list} ON {qualified} TO {_roles(roles)}"


def drop_table(table: str) -> str:
    """Downgrade only (development databases, LLD 2.8.3). No CASCADE."""
    qualified, _ = _table(table)
    return f"DROP TABLE {qualified}"
