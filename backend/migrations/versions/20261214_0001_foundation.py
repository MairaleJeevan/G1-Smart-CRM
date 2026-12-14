"""foundation: extensions, schemas, util functions, privileges, version-table RLS.

LLD Section 2.8.2, revision 0001 (depends on the bootstrap, Section 2.8.1):

- extensions ``pg_trgm`` and ``btree_gin`` (``gen_random_uuid`` is built in);
- schemas ``util``, ``auth``, ``platform`` and ``sec``, with ``CREATE`` revoked from
  ``PUBLIC``; ``PUBLIC`` keeps no privilege on any schema (2.1.1), including ``public``;
- the ``util`` functions of Section 2.5.2, verbatim;
- default privileges: nothing for ``PUBLIC`` on objects ``crm_owner`` creates;
- ``USAGE`` on schemas for the roles of Section 2.5.1 (see ``SCHEMA_USAGE``);
- ``CREATE`` on application schemas only for ``crm_owner`` (it owns them; nobody else
  receives ``CREATE`` here);
- RLS, ``FORCE``, the owner policy and ``REVOKE … FROM PUBLIC`` on
  ``public.alembic_version``, which Alembic created earlier in this same transaction
  (Section 2.3.12, D2-27).

Runs as ``crm_owner``: ``migrations/env.py`` switches role before Alembic touches its
version table (Section 2.8.4). Every statement is fixed text; nothing comes from
configuration. Not yet executed against a database (RB-01: each run needs the Project
Owner's go-ahead); UUIDv7 is unverified until T-DB-19 passes (Section 2.1.3).

Revision ID: 0001_foundation
Revises:
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_foundation"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APPLICATION_SCHEMAS = ("util", "auth", "platform", "sec")

FUNCTION_OWNER_ROLES = (
    "crm_fn_auth",
    "crm_fn_org",
    "crm_fn_score",
    "crm_fn_erasure",
    "crm_fn_queue",
    "crm_fn_purge",
    "crm_fn_maint",
    "crm_fn_platform",
)

# USAGE on schemas, derived from Sections 2.1.1 and 2.5.1 (the LLD gives no single list):
# - public:   crm_tenant (tenant tables; inherited by crm_app and crm_worker), crm_platform
#             (listed organizations columns, T-DB-09) and the function owners whose rights
#             in 2.5.1 include public tables.
# - util:     "all application roles" (2.1.1). crm_app and crm_worker inherit crm_tenant.
# - auth:     the roles that EXECUTE auth functions (2.1.1) and crm_fn_auth (auth tables).
# - platform: crm_platform and the function owners whose rights include platform tables.
# - sec:      the roles that EXECUTE sec functions (2.1.1, 2.5.1); EXECUTE itself is
#             granted per function in revision 0012.
SCHEMA_USAGE: dict[str, tuple[str, ...]] = {
    "public": (
        "crm_tenant",
        "crm_platform",
        "crm_fn_org",
        "crm_fn_score",
        "crm_fn_erasure",
        "crm_fn_queue",
        "crm_fn_purge",
        "crm_fn_maint",
        "crm_fn_platform",
    ),
    "util": ("crm_tenant", "crm_scheduler", "crm_auth", "crm_platform", *FUNCTION_OWNER_ROLES),
    "auth": ("crm_auth", "crm_app", "crm_worker", "crm_platform", "crm_fn_auth"),
    "platform": ("crm_platform", "crm_fn_org", "crm_fn_purge", "crm_fn_maint", "crm_fn_platform"),
    "sec": ("crm_app", "crm_worker", "crm_scheduler", "crm_platform"),
}

# EXECUTE on util functions. 2.5.2: uuid_v7 to "the tenant, worker and function-owner
# roles" (crm_worker inherits crm_tenant). 2.1.1: util is EXECUTE for "all application
# roles", and crm_platform inserts platform.platform_audit rows (2.5.5), whose id default
# is util.uuid_v7(), so it is included. crm_auth and crm_scheduler hold no table privilege
# (2.5.5) and never insert. The context helpers go to all roles with USAGE on util.
UUID_V7_EXECUTE = ("crm_tenant", "crm_platform", *FUNCTION_OWNER_ROLES)
CONTEXT_FUNCTION_EXECUTE = SCHEMA_USAGE["util"]

# Section 2.5.2, verbatim.
UTIL_FUNCTIONS_SQL = (
    """
CREATE FUNCTION util.current_org_id() RETURNS uuid
  LANGUAGE sql STABLE PARALLEL SAFE
  AS $$ SELECT nullif(current_setting('app.org_id', true), '')::uuid $$
""",
    """
CREATE FUNCTION util.current_user_id() RETURNS uuid
  LANGUAGE sql STABLE PARALLEL SAFE
  AS $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$
""",
    """
CREATE FUNCTION util.uuid_v7() RETURNS uuid
  LANGUAGE plpgsql VOLATILE PARALLEL SAFE
  SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
  v_ms bigint := floor(extract(epoch FROM clock_timestamp()) * 1000);
  v    bytea  := uuid_send(gen_random_uuid());              -- 16 bytes from a CSPRNG
BEGIN
  -- Bytes 0..5: unix_ts_ms, 48-bit big-endian. int8send gives 8 big-endian bytes;
  -- bytes 3..8 (1-based) are the low 48 bits.
  v := overlay(v PLACING substring(int8send(v_ms) FROM 3 FOR 6) FROM 1 FOR 6);
  -- Byte 6: high nibble = version 0111 (0x70); low nibble kept random (rand_a, 4 bits).
  v := set_byte(v, 6, (get_byte(v, 6) & 15) | 112);
  -- Byte 7: untouched random (rand_a, 8 bits).
  -- Byte 8: top two bits = variant 10 (0x80); low 6 bits kept random (rand_b).
  v := set_byte(v, 8, (get_byte(v, 8) & 63) | 128);
  -- Bytes 9..15: untouched random (rand_b, 56 bits).  Total random: 4 + 8 + 6 + 56 = 74 bits.
  RETURN encode(v, 'hex')::uuid;
END
$$
""",
)

UTIL_FUNCTION_SIGNATURES = (
    "util.current_org_id()",
    "util.current_user_id()",
    "util.uuid_v7()",
)

# Section 2.3.12, verbatim.
VERSION_TABLE_RLS_SQL = (
    "ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.alembic_version FORCE ROW LEVEL SECURITY",
    "CREATE POLICY alembic_version__crm_owner__maintenance ON public.alembic_version "
    "FOR ALL TO crm_owner USING (true) WITH CHECK (true)",
    "REVOKE ALL ON public.alembic_version FROM PUBLIC",
)

DEFAULT_PRIVILEGE_KINDS = ("TABLES", "SEQUENCES", "FUNCTIONS", "TYPES")


def upgrade_statements() -> list[str]:
    """Every statement of the upgrade, in order. Fixed text only."""
    statements: list[str] = [
        "CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public",
        "CREATE EXTENSION IF NOT EXISTS btree_gin WITH SCHEMA public",
        # PUBLIC keeps no privilege on any schema (2.1.1); public's CREATE is already gone
        # in PostgreSQL 15+, USAGE is removed here.
        "REVOKE ALL ON SCHEMA public FROM PUBLIC",
    ]
    for schema in APPLICATION_SCHEMAS:
        statements += [
            f"CREATE SCHEMA {schema} AUTHORIZATION crm_owner",
            f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC",
        ]
    statements += [sql.strip() for sql in UTIL_FUNCTIONS_SQL]
    for signature in UTIL_FUNCTION_SIGNATURES:
        statements.append(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
    statements.append(f"GRANT EXECUTE ON FUNCTION util.uuid_v7() TO {', '.join(UUID_V7_EXECUTE)}")
    for signature in ("util.current_org_id()", "util.current_user_id()"):
        statements.append(
            f"GRANT EXECUTE ON FUNCTION {signature} TO {', '.join(CONTEXT_FUNCTION_EXECUTE)}"
        )
    for kind in DEFAULT_PRIVILEGE_KINDS:
        statements.append(
            f"ALTER DEFAULT PRIVILEGES FOR ROLE crm_owner REVOKE ALL ON {kind} FROM PUBLIC"
        )
    for schema, roles in SCHEMA_USAGE.items():
        statements.append(f"GRANT USAGE ON SCHEMA {schema} TO {', '.join(roles)}")
    statements += list(VERSION_TABLE_RLS_SQL)
    return statements


def downgrade_statements() -> list[str]:
    """Reverse of the upgrade. Development databases only (Section 2.8.3)."""
    statements: list[str] = [
        "DROP POLICY alembic_version__crm_owner__maintenance ON public.alembic_version",
        "ALTER TABLE public.alembic_version NO FORCE ROW LEVEL SECURITY",
        "ALTER TABLE public.alembic_version DISABLE ROW LEVEL SECURITY",
    ]
    for schema, roles in SCHEMA_USAGE.items():
        if schema == "public":
            statements.append(f"REVOKE USAGE ON SCHEMA public FROM {', '.join(roles)}")
    for kind in DEFAULT_PRIVILEGE_KINDS:
        if kind in ("FUNCTIONS", "TYPES"):  # the PostgreSQL defaults for PUBLIC
            statements.append(
                f"ALTER DEFAULT PRIVILEGES FOR ROLE crm_owner GRANT "
                f"{'EXECUTE' if kind == 'FUNCTIONS' else 'USAGE'} ON {kind} TO PUBLIC"
            )
    # RESTRICT: fails if a later revision left objects behind, instead of dropping them.
    for schema in reversed(APPLICATION_SCHEMAS):
        if schema == "util":
            statements += [f"DROP FUNCTION {sig}" for sig in reversed(UTIL_FUNCTION_SIGNATURES)]
        statements.append(f"DROP SCHEMA {schema} RESTRICT")
    statements += [
        "GRANT USAGE ON SCHEMA public TO PUBLIC",
        "DROP EXTENSION IF EXISTS btree_gin",
        "DROP EXTENSION IF EXISTS pg_trgm",
    ]
    return statements


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
