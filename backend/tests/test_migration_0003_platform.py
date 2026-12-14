"""Revision 0003_platform specifics (LLD 2.3.3, 2.5.3, 2.5.5). Needs NO PostgreSQL server.

The shared checks (frozen DDL, forced RLS, owner policy, grant/policy pairs) are in
``tests/test_migration_revisions.py``.
"""

import re

from tests.test_migration_revisions import load

TENANT_ROLES = {"crm_tenant", "crm_app", "crm_worker", "crm_scheduler", "crm_auth"}


def statements() -> list[str]:
    result: list[str] = load("0003_platform").upgrade_statements()
    return result


def test_no_tenant_or_runtime_role_other_than_crm_platform_gets_anything() -> None:
    for statement in statements():
        if statement.startswith(("GRANT", "CREATE POLICY")):
            roles = set(re.findall(r"\bcrm_\w+", statement))
            assert not roles & TENANT_ROLES, statement
            assert roles <= {"crm_platform", "crm_owner"}, statement


def test_crm_platform_grants_are_exactly_lld_2_5_5() -> None:
    grants = sorted(s for s in statements() if s.startswith("GRANT"))

    assert grants == sorted(
        [
            "GRANT SELECT ON platform.platform_users TO crm_platform",
            "GRANT UPDATE (full_name, status, updated_at) ON platform.platform_users "
            "TO crm_platform",
            "GRANT SELECT ON platform.platform_audit TO crm_platform",
            "GRANT INSERT ON platform.platform_audit TO crm_platform",
            "GRANT SELECT ON platform.platform_settings TO crm_platform",
            "GRANT SELECT ON platform.health_metrics TO crm_platform",
            "GRANT SELECT ON platform.organization_closures TO crm_platform",
        ]
    )


def test_platform_audit_is_append_only_for_crm_platform() -> None:
    audit = [s for s in statements() if "platform.platform_audit" in s and "crm_platform" in s]

    assert not any(re.search(r"\b(UPDATE|DELETE|FOR ALL)\b", s) for s in audit)


def test_platform_policies_use_true_not_an_organization_predicate() -> None:
    policies = [s for s in statements() if s.startswith("CREATE POLICY")]

    assert policies
    assert not any("current_org_id" in s for s in policies)


def test_the_settings_seed_is_one_placeholder_row_after_the_tables() -> None:
    module = load("0003_platform")
    all_statements = statements()
    seeds = [s for s in all_statements if s.startswith("INSERT INTO platform.platform_settings")]

    assert seeds == [module.SEED_SQL]
    assert all_statements[-1] == module.SEED_SQL
    assert "(true, 5000000, 50000000)" in module.SEED_SQL  # LLD 6.12.7 proposal; OQ6-6 open
