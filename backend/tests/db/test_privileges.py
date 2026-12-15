"""Table privileges and their policies (LLD 2.5.3, 2.5.5): T-DB-04, 08, 09, 20 and 31.

The expected matrix is written out from LLD 2.5.5, not read from the migrations. The actual
one comes from the catalogue's access lists (``aclexplode``), which show every grantee;
``information_schema`` hides grants between other roles.
"""

from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from tests.db.support import (
    ALL_TABLES,
    LOGINS,
    MODEL_TABLES,
    PLATFORM_TABLES,
    TENANT_LOGINS,
    EngineFor,
    Tenants,
    model_table,
    new_row,
    rows,
)
from tests.integration.shared.db.support import (
    PERMISSION_DENIED,
    REAL_POSTGRES,
    T0,
    TENANT_TABLES,
    as_owner,
    refused,
    set_tenant,
    sqlstate,
    table,
)

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

type Grants = dict[tuple[str, str, str], set[str]]  # (table, role, command) -> columns

ARCHIVE = "archived_at archived_by updated_at"
PERSON = "first_name last_name email phone_raw phone_e164 notes"

# LLD 2.5.5: the UPDATE columns of crm_tenant. Absent: no UPDATE.
TENANT_UPDATE = {
    "organizations": "name business_email contact_number default_country currency "
    "default_timezone viewer_scope ai_enabled ideal_customer_profile updated_at",
    "users": "full_name email role team_id timezone status activated_at deactivated_at updated_at",
    "teams": "name manager_id updated_at",
    "pipeline_stages": "name position updated_at",
    "leads": f"{PERSON} customer_id company_name job_title source industry company_size "
    "estimated_budget requirements timeline decision_maker owner_id status lost_reason "
    "ai_score_status ai_scoring_started_at ai_score_stale converted_customer_id "
    f"converted_contact_id converted_opportunity_id converted_at converted_by {ARCHIVE}",
    "customers": "name industry website website_domain business_email phone_raw phone_e164 "
    f"address company_size notes owner_id {ARCHIVE}",
    "contacts": f"{PERSON} designation customer_id owner_id {ARCHIVE}",
    "opportunities": "name customer_id primary_contact_id associated_lead_id value "
    "expected_close_date stage_id stage_type owner_id lost_reason closed_at "
    f"owner_at_close_id {ARCHIVE}",
    "tasks": "title description due_at priority status assignee_id lead_id contact_id "
    f"customer_id opportunity_id related_owner_id completed_at overdue_notified_for {ARCHIVE}",
    "activities": f"type subject body occurred_at duration_minutes related_owner_id {ARCHIVE}",
    "imports": "status total_rows valid_rows invalid_rows duplicate_rows imported_rows "
    "skipped_rows storage_key skipped_report_key files_expire_at completed_at column_mapping "
    "duplicate_policy owner_id failure_code updated_at",
    "exports": "status row_count storage_key file_expires_at completed_at updated_at",
    "notifications": "read_at",
    "ai_conversations": "title last_message_at",
    "ai_messages": "feedback feedback_comment feedback_at",
    "ai_logs": "duration_ms input_tokens output_tokens cache_read_tokens attempts "
    "reserved_tokens outcome error_code error_detail score_record_id message_id "
    "draft_activity_id followup_decision followup_edit_percent",
    "ai_usage": "tokens_used tokens_reserved requests errors notified_80_at notified_100_at "
    "updated_at",
}
TENANT_DELETE = {"notifications", "pipeline_stages", "teams", "users"}
# INSERT: every non-generated column, except these controlled ones (rule 2) ...
NOT_INSERTABLE = {
    "leads": {"erased_at", "erased_by", "ai_score", "ai_scored_at"},
    "contacts": {"erased_at", "erased_by"},
    "ai_logs": {"approval_status"},
}
# ... or only these. For ``jobs``, the queue state keeps its defaults (2.5.5, jobs.status row).
INSERT_ONLY = {
    "organizations": set[str](),
    "ai_usage": {"organization_id", "month"},
    "jobs": {
        *("id", "organization_id", "acting_user_id", "type", "is_ai"),
        *("payload", "run_after", "dedupe_key"),
    },
}
PLATFORM_ORGANIZATION = {
    *("id", "name", "status", "status_reason", "created_at", "ai_monthly_token_limit"),
}
CRM_RECORDS = ["activities", "contacts", "customers", "leads", "opportunities", "tasks"]


def all_columns(qualified: str) -> set[str]:
    return set(model_table(qualified).columns.keys())


def expected_grants() -> Grants:
    grants: Grants = {}
    for name in TENANT_TABLES:
        key = f"public.{name}", "crm_tenant"
        columns = all_columns(key[0])
        generated = {c.name for c in table(name).columns if c.computed is not None}
        grants[*key, "SELECT"] = columns
        grants[*key, "INSERT"] = INSERT_ONLY.get(
            name, columns - generated - NOT_INSERTABLE.get(name, set())
        )
        grants[*key, "UPDATE"] = set(TENANT_UPDATE.get(name, "").split())
        grants[*key, "DELETE"] = columns if name in TENANT_DELETE else set()
    grants["public.organizations", "crm_platform", "SELECT"] = PLATFORM_ORGANIZATION
    for name in PLATFORM_TABLES:
        grants[f"platform.{name}", "crm_platform", "SELECT"] = all_columns(f"platform.{name}")
    audit = "platform.platform_audit"
    grants[audit, "crm_platform", "INSERT"] = all_columns(audit)
    grants["platform.platform_users", "crm_platform", "UPDATE"] = {
        "full_name",
        "status",
        "updated_at",
    }
    return {key: columns for key, columns in grants.items() if columns}


async def actual_grants(connection: AsyncConnection) -> Grants:
    """Every privilege of every role except the owner's own, ``PUBLIC`` included."""
    found = await rows(
        connection,
        "WITH relations AS (SELECT c.oid, n.nspname || '.' || c.relname AS name, c.relowner, "
        "  coalesce(c.relacl, acldefault('r', c.relowner)) AS acl FROM pg_class c "
        "  JOIN pg_namespace n ON n.oid = c.relnamespace "
        "  WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') "
        "  AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')), "
        "entries AS (SELECT r.name, r.relowner, NULL AS column_name, (aclexplode(r.acl)).* "
        "  FROM relations r UNION ALL "
        "  SELECT r.name, r.relowner, a.attname::text, (aclexplode(a.attacl)).* "
        "  FROM relations r JOIN pg_attribute a ON a.attrelid = r.oid AND a.attnum > 0) "
        "SELECT name, CASE grantee WHEN 0 THEN 'PUBLIC' ELSE grantee::regrole::text END, "
        "privilege_type, column_name, is_grantable FROM entries WHERE grantee <> relowner",
    )
    grants: Grants = {}
    for name, role, command, column, grantable in found:
        assert grantable is False, (name, role, command)
        columns = {column} if column is not None else all_columns(name)
        grants.setdefault((name, role, command), set()).update(columns)
    return grants


# ---------------------------------------------------------------- T-DB-20


async def test_t_db_20_the_privilege_matrix_equals_lld_2_5_5(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        actual = await actual_grants(connection)
    expected = expected_grants()
    assert set(actual) == set(expected)
    for key, columns in expected.items():
        assert actual[key] == columns, key


async def test_t_db_20_no_update_grant_reaches_a_fixed_column(app_engine: AsyncEngine) -> None:
    """Rule 1 of 2.5.5, without the table above."""
    fixed = {"id", "organization_id", "created_at", "created_by", "erased_at", "erased_by"}
    async with app_engine.connect() as connection:
        actual = await actual_grants(connection)
    for (name, role, command), columns in actual.items():
        if command == "UPDATE":
            generated = {c.name for c in model_table(name).columns if c.computed is not None}
            assert not columns & (fixed | generated), (name, role)


@pytest.mark.parametrize("role", TENANT_LOGINS)
async def test_t_db_20_controlled_columns_are_refused(
    engine_for: EngineFor, tenants: Tenants, role: str
) -> None:
    mine = tenants[0]
    organizations, leads = table("organizations"), table("leads")
    statements = [
        insert(organizations).values(**new_row(mine, "organizations")),
        update(organizations).values(status="suspended", status_reason="x"),
        update(organizations).values(ai_monthly_token_limit=10**9),
        update(organizations).values(closure_due_at=T0),
        update(leads).values(erased_at=T0),
        update(leads).values(ai_score=99),
        update(leads).values(ai_scored_at=T0),
        update(table("contacts")).values(erased_by=mine.admin),
        update(table("pipeline_stages")).values(type="open"),
        update(table("activities")).values(source="ai_followup_draft"),
        insert(leads).values(**new_row(mine, "leads", ai_score=99)),
        insert(leads).values(**new_row(mine, "leads", erased_at=T0, erased_by=mine.admin)),
        update(table("jobs")).values(status="succeeded"),
        insert(table("jobs")).values(**new_row(mine, "jobs", status="running")),
    ]
    async with engine_for(role).connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        for statement in statements:
            error = await refused(connection, statement)
            assert sqlstate(error) == PERMISSION_DENIED, str(statement)
        # The same rows without the controlled columns are accepted.
        for name in ("leads", "jobs"):
            await connection.execute(insert(table(name)).values(**new_row(mine, name)))
        await connection.rollback()


@pytest.mark.parametrize("login", LOGINS)
async def test_t_db_20_no_login_can_use_the_version_table(
    engine_for: EngineFor, owner_engine: AsyncEngine, login: str
) -> None:
    """``crm_migrate`` is included, without ``SET ROLE``: an error, never an empty result."""
    engine = owner_engine if login == "crm_migrate" else engine_for(login)
    async with engine.connect() as connection:
        assert await rows(connection, "SELECT current_user::text") == [(login,)]
        for statement in (
            "SELECT version_num FROM public.alembic_version",
            "INSERT INTO public.alembic_version VALUES ('x')",
            "UPDATE public.alembic_version SET version_num = 'x'",
            "DELETE FROM public.alembic_version",
        ):
            error = await refused(connection, text(statement))
            assert sqlstate(error) == PERMISSION_DENIED, statement


# ---------------------------------------------------------------- T-DB-04, 08, 09


@pytest.mark.parametrize("role", TENANT_LOGINS)
async def test_t_db_04_audit_and_security_rows_are_append_only(
    engine_for: EngineFor, tenants: Tenants, role: str
) -> None:
    mine = tenants[0]
    async with engine_for(role).connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        for name, column in (("audit_entries", "occurred_at"), ("security_events", "occurred_at")):
            # The row is visible and may be added to: only changing it is refused.
            count = select(func.count()).select_from(table(name))
            assert (await connection.execute(count)).scalar_one() == 1
            for statement in (
                update(table(name)).values(**{column: T0}),
                delete(table(name)),
            ):
                error = await refused(connection, statement)
                assert sqlstate(error) == PERMISSION_DENIED, str(statement)
                assert "permission denied" in str(error)


async def test_t_db_08_delete_exists_on_four_tables_only(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT r, n.nspname || '.' || c.relname FROM pg_class c "
            # Joined, not cast to ``regclass``: that needs USAGE on the table's schema.
            "JOIN pg_namespace n ON n.oid = c.relnamespace, unnest(CAST(:roles AS text[])) r "
            "WHERE c.relkind IN ('r', 'p') AND n.nspname IN ('public', 'auth', 'platform') "
            "AND (has_table_privilege(r, c.oid, 'DELETE') "
            "OR has_table_privilege(r, c.oid, 'TRUNCATE'))",
            roles=LOGINS,
        )
    assert sorted(found) == sorted(
        (role, f"public.{name}") for role in TENANT_LOGINS for name in TENANT_DELETE
    )
    assert not TENANT_DELETE & set(CRM_RECORDS)


async def test_t_db_08_only_an_invited_user_can_be_deleted(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine = tenants[0]
    users = table("users")
    invited = new_row(mine, "users", status="invited")
    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        await connection.execute(insert(users).values(**invited))
        assert (await connection.execute(delete(users))).rowcount == 1
        left = (await connection.execute(select(users.c.id))).scalars().all()
        assert invited["id"] not in left and len(left) == 5
        await connection.rollback()


async def test_t_db_09_auth_and_scheduler_have_no_table_privilege(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT r, n.nspname || '.' || c.relname, p FROM pg_class c "
            # Joined, not cast to ``regclass``: that needs USAGE on the table's schema.
            "JOIN pg_namespace n ON n.oid = c.relnamespace, "
            "unnest(ARRAY['crm_auth', 'crm_scheduler', 'crm_platform']) r, "
            "unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'REFERENCES']) p "
            "WHERE c.relkind IN ('r', 'p') AND n.nspname IN ('public', 'auth', 'platform') "
            "AND has_any_column_privilege(r, c.oid, p)",
        )
    crm = [row for row in found if row[1].startswith("public.")]
    assert {role for role, _, _ in found} == {"crm_platform"}
    assert crm == [("crm_platform", "public.organizations", "SELECT")]


async def test_t_db_09_crm_platform_reads_only_the_listed_organization_columns(
    engine_for: EngineFor, tenants: Tenants
) -> None:
    organizations = table("organizations")
    async with engine_for("crm_platform").connect() as connection:
        for column in organizations.columns:
            query = select(column).where(organizations.c.id == tenants[0].id)
            if column.name in PLATFORM_ORGANIZATION:
                assert len((await connection.execute(query)).all()) == 1, column.name
            else:
                error = await refused(connection, query)
                assert sqlstate(error) == PERMISSION_DENIED, column.name


# ---------------------------------------------------------------- T-DB-31

POLICIES_SQL = (
    "SELECT schemaname || '.' || tablename, policyname::text, permissive = 'PERMISSIVE', "
    "roles::text[], cmd, coalesce(qual, ''), coalesce(with_check, '') FROM pg_policies "
    "WHERE schemaname IN ('public', 'auth', 'platform')"
)


async def test_t_db_31_every_grant_has_a_policy(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        grants = await actual_grants(connection)
        policies = await rows(connection, POLICIES_SQL)
    covered = {
        (name, role, command)
        for name, _, permissive, roles, cmd, _, _ in policies
        for role in roles
        for command in (["SELECT", "INSERT", "UPDATE", "DELETE"] if cmd == "ALL" else [cmd])
        if permissive
    }
    assert grants and not set(grants) - covered
    assert {name for name, role, _ in covered if role == "crm_owner"} == set(ALL_TABLES)


async def test_every_tenant_policy_is_bound_to_the_organization(app_engine: AsyncEngine) -> None:
    """Checklist 2.13 item 1: each permissive crm_tenant policy compares the organization."""
    async with app_engine.connect() as connection:
        policies = await rows(connection, POLICIES_SQL)
    tenant = [p for p in policies if "crm_tenant" in p[3] and p[2]]
    assert {p[0] for p in tenant} == {f"public.{name}" for name in TENANT_TABLES}
    for name, policy, _, roles, cmd, using, check in tenant:
        assert roles == ["crm_tenant"], policy
        column = "id" if name == "public.organizations" else "organization_id"
        expressions = [e for e in (using, check) if e]
        assert len(expressions) == (2 if cmd in ("ALL", "UPDATE") else 1), policy
        for expression in expressions:
            assert f"({column} = ( SELECT util.current_org_id()" in expression, policy
            assert " OR " not in expression, policy


@pytest_asyncio.fixture
async def platform_rows(owner_engine: AsyncEngine) -> AsyncIterator[dict[str, dict[str, Any]]]:
    """One row in each platform table that the migrations leave empty; removed afterwards."""
    user, closed = uuid4(), uuid4()
    seeded: dict[str, dict[str, Any]] = {
        "platform_users": {"id": user, "full_name": "Pia", "email": f"{user}@example.com"},
        "platform_audit": {"id": uuid4(), "actor_kind": "system", "action": "organization_purged"},
        "health_metrics": {"bucket_start": T0},
        "organization_closures": {
            "organization_id": closed,
            "organization_name": "Closed",
            "closed_at": T0,
        },
    }
    async with owner_engine.begin() as connection:
        await as_owner(connection)
        for name, values in seeded.items():
            await connection.execute(insert(model_table(f"platform.{name}")).values(**values))
    yield seeded
    async with owner_engine.begin() as connection:
        await as_owner(connection)
        for name, values in seeded.items():
            target = model_table(f"platform.{name}")
            key = next(iter(values))
            await connection.execute(delete(target).where(target.c[key] == values[key]))


async def test_t_db_31_the_platform_read_paths_return_rows(
    engine_for: EngineFor, tenants: Tenants, platform_rows: dict[str, dict[str, Any]]
) -> None:
    async with engine_for("crm_platform").connect() as connection:
        listed = select(table("organizations").c.id, table("organizations").c.name)
        assert {t.id for t in tenants} <= {r.id for r in await connection.execute(listed)}
        for name in PLATFORM_TABLES:
            seen = (await connection.execute(select(model_table(f"platform.{name}")))).all()
            assert seen, name
        settings_row = await rows(
            connection,
            "SELECT trial_ai_monthly_token_limit, default_ai_monthly_token_limit "
            "FROM platform.platform_settings",
        )
        assert settings_row == [(5_000_000, 50_000_000)]  # the seed of revision 0003


async def test_t_db_31_roles_that_lock_rows_can_lock_them(
    engine_for: EngineFor, tenants: Tenants, platform_rows: dict[str, dict[str, Any]]
) -> None:
    mine = tenants[0]
    for role in TENANT_LOGINS:
        async with engine_for(role).connect() as connection:
            await set_tenant(connection, mine.id, mine.admin)
            for name, expected in (("organizations", 1), ("users", 5)):
                locked = await connection.execute(select(table(name).c.id).with_for_update())
                assert len(locked.all()) == expected, (role, name)
    async with engine_for("crm_platform").connect() as connection:
        users = model_table("platform.platform_users")
        locked = await connection.execute(select(users.c.id).with_for_update(read=True))
        assert platform_rows["platform_users"]["id"] in locked.scalars().all()


async def test_crm_platform_changes_nothing_beyond_its_grants(
    engine_for: EngineFor, tenants: Tenants, platform_rows: dict[str, dict[str, Any]]
) -> None:
    users, audit = model_table("platform.platform_users"), model_table("platform.platform_audit")
    platform_settings = model_table("platform.platform_settings")
    statements = [
        update(table("organizations")).values(status="suspended", status_reason="x"),
        update(table("organizations")).values(name="Taken"),
        update(users).values(email="taken@example.com"),
        insert(users).values(full_name="New", email="new@example.com"),
        delete(users),
        update(audit).values(reason="x"),
        delete(audit),
        update(platform_settings).values(default_ai_monthly_token_limit=1),
        insert(model_table("platform.organization_closures")).values(
            organization_id=uuid4(), organization_name="X"
        ),
    ]
    async with engine_for("crm_platform").connect() as connection:
        for statement in statements:
            error = await refused(connection, statement)
            assert sqlstate(error) == PERMISSION_DENIED, str(statement)
        # What it may do: append to the audit, and rename a platform user.
        entry = {"actor_kind": "system", "action": "login"}
        await connection.execute(insert(audit).values(**entry))
        assert (await connection.execute(update(users).values(full_name="Pia B"))).rowcount >= 1
        await connection.rollback()


async def test_tenant_logins_have_nothing_on_platform_tables(
    engine_for: EngineFor, platform_rows: dict[str, dict[str, Any]]
) -> None:
    for role in ("crm_app", "crm_worker", "crm_scheduler", "crm_auth"):
        async with engine_for(role).connect() as connection:
            for name in MODEL_TABLES:
                if name.startswith("platform."):
                    error = await refused(connection, select(model_table(name)))
                    assert sqlstate(error) == PERMISSION_DENIED, (role, name)
