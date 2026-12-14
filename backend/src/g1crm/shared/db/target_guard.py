"""Guards against using the wrong database (F3a hardening H1, Project Owner approved 2026-12-14).

The migration login and the PostgreSQL integration tests may only use a database created by
``ops/db/bootstrap_roles.sql``: never the local development database (RB-01) and never a
PostgreSQL system database. Two independent checks:

- **By name, before connecting:** the configured database name is refused if it is one of
  ``PROTECTED_DATABASE_NAMES`` (compared case-insensitively, which refuses more, never less).
- **By provenance, after connecting:** the server reports the current database and its
  comment; the comment must equal the bootstrap marker exactly (ops/db/README.md).

These functions only compare values. They never build SQL from configuration: the one query,
``DATABASE_PROVENANCE_SQL``, is a fixed text without parameters. The caller runs it.
"""

from typing import Final

# Development databases named by the backend README and ops/db/README.md, and the system
# databases. The bootstrap script refuses the same names.
DEVELOPMENT_DATABASE_NAMES: Final = frozenset({"g1_smart_crm_dev", "g1crm_dev"})
SYSTEM_DATABASE_NAMES: Final = frozenset({"postgres", "template0", "template1"})
PROTECTED_DATABASE_NAMES: Final = DEVELOPMENT_DATABASE_NAMES | SYSTEM_DATABASE_NAMES

# Written by Part 2 of ops/db/bootstrap_roles.sql; must match it character for character.
BOOTSTRAP_PROVENANCE_MARKER: Final = "g1crm-bootstrap v1: created by ops/db/bootstrap_roles.sql"

# Fixed text, no parameters: the current database's name and its comment.
DATABASE_PROVENANCE_SQL: Final = (
    "SELECT current_database(), shobj_description(d.oid, 'pg_database') "
    "FROM pg_database AS d WHERE d.datname = current_database()"
)


class UnsafeDatabaseTargetError(RuntimeError):
    """The database is protected or was not created by the bootstrap script. Never retried."""


def refuse_protected_database(name: str | None) -> None:
    """Stop unless ``name`` is a database name that is not protected."""
    if name is None or not name.strip():
        raise UnsafeDatabaseTargetError("No database name is configured")
    if name.strip().casefold() in PROTECTED_DATABASE_NAMES:
        raise UnsafeDatabaseTargetError(
            "Refusing a development or system database: only a database created by "
            "ops/db/bootstrap_roles.sql may be used here"
        )


def check_database_provenance(current_database: str | None, comment: str | None) -> None:
    """Stop unless the server-reported database is unprotected and carries the marker.

    The messages never repeat the comment that was found.
    """
    refuse_protected_database(current_database)
    if comment != BOOTSTRAP_PROVENANCE_MARKER:
        raise UnsafeDatabaseTargetError(
            "The database does not carry the bootstrap provenance marker (missing or "
            "different): it was not created by ops/db/bootstrap_roles.sql"
        )
