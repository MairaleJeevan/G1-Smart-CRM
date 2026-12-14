"""Security specifics of revisions 0005-0011 (LLD 2.5.3, 2.5.5). Needs NO PostgreSQL server.

The shared checks (frozen DDL, forced RLS, owner policy, grant/policy pairs, rule 1) are in
``tests/test_migration_revisions.py``. These pin the variants and column exclusions that
the LLD calls out as database-enforced.
"""

import re

import pytest

from tests.test_migration_revisions import _GRANT, load

TENANT_REVISIONS = (
    "0005_customers",
    "0006_leads_sales",
    "0007_work",
    "0008_dataio_notifications",
    "0009_audit",
    "0010_ai",
    "0011_jobs",
)


def grants(revision_id: str) -> dict[tuple[str, str], set[str] | None]:
    """(table, privilege) -> granted columns, or None for a table-wide grant."""
    result: dict[tuple[str, str], set[str] | None] = {}
    for statement in load(revision_id).upgrade_statements():
        if m := _GRANT.match(statement):
            columns = set(m["columns"].split(", ")) if m["columns"] else None
            result[(m["table"], m["privilege"])] = columns
    return result


def policies(revision_id: str) -> list[str]:
    return [s for s in load(revision_id).upgrade_statements() if s.startswith("CREATE POLICY")]


@pytest.mark.parametrize("revision_id", TENANT_REVISIONS)
def test_only_crm_tenant_is_granted_and_never_delete_except_notifications(
    revision_id: str,
) -> None:
    for statement in load(revision_id).upgrade_statements():
        if m := _GRANT.match(statement):
            assert m["roles"] == "crm_tenant", statement
            if m["privilege"] == "DELETE":
                assert m["table"] == "public.notifications", statement


def test_erasure_and_score_columns_are_never_granted() -> None:
    """LLD 2.5.5: erased_* (sec.erase_personal_data) and ai_score/ai_scored_at
    (sec.apply_ai_score) are excluded from every grant."""
    protected = {"erased_at", "erased_by", "ai_score", "ai_scored_at"}
    for revision_id in ("0005_customers", "0006_leads_sales"):
        for (table, privilege), columns in grants(revision_id).items():
            if privilege in ("INSERT", "UPDATE"):
                assert columns is not None, (table, privilege)
                assert not columns & protected, (table, privilege)


def test_pipeline_type_source_and_related_links_are_not_updatable() -> None:
    work = grants("0007_work")
    activity_update = work[("public.activities", "UPDATE")]
    assert activity_update is not None
    assert "source" not in activity_update
    assert not activity_update & {"lead_id", "contact_id", "customer_id", "opportunity_id"}


def test_audit_tables_are_append_only() -> None:
    audit = grants("0009_audit")
    for table in ("public.audit_entries", "public.security_events"):
        assert set(p for t, p in audit if t == table) == {"SELECT", "INSERT"}
    for statement in policies("0009_audit"):
        if "crm_tenant" in statement:
            assert re.search(r"FOR (SELECT|INSERT) TO", statement), statement


def test_score_records_and_tool_calls_are_never_updated() -> None:
    ai = grants("0010_ai")
    assert ("public.ai_score_records", "UPDATE") not in ai
    assert ("public.ai_log_tool_calls", "UPDATE") not in ai


def test_ai_logs_approval_status_is_never_written() -> None:
    ai = grants("0010_ai")
    for privilege in ("INSERT", "UPDATE"):
        columns = ai[("public.ai_logs", privilege)]
        assert columns is not None
        assert "approval_status" not in columns
    assert not any("ai_logs__crm_tenant" in p and "FOR ALL" in p for p in policies("0010_ai"))


@pytest.mark.parametrize("table", ["ai_conversations", "ai_messages"])
def test_conversations_and_messages_are_private_to_their_user(table: str) -> None:
    expected = (
        f"CREATE POLICY {table}__crm_tenant__owner ON public.{table} AS RESTRICTIVE "
        "FOR ALL TO crm_tenant USING (user_id = (SELECT util.current_user_id())) "
        "WITH CHECK (user_id = (SELECT util.current_user_id()))"
    )
    assert expected in policies("0010_ai")


def test_jobs_tenant_access_is_read_and_ordinary_enqueue_only() -> None:
    jobs = grants("0011_jobs")
    assert set(p for _, p in jobs) == {"SELECT", "INSERT"}
    insert = jobs[("public.jobs", "INSERT")]
    assert insert is not None
    assert not insert & {"status", "attempts", "max_attempts", "locked_by", "lease_expires_at"}
    tenant = [p for p in policies("0011_jobs") if "crm_tenant" in p]
    assert len(tenant) == 2
    assert any("FOR SELECT" in p for p in tenant)
    enqueue = next(p for p in tenant if "FOR INSERT" in p)
    assert "NOT starts_with(type, 'maintenance.')" in enqueue
    assert "organization_id = (SELECT util.current_org_id())" in enqueue


def test_leads_converted_opportunity_fk_is_added_after_opportunities() -> None:
    statements = load("0006_leads_sales").upgrade_statements()
    create_opps = next(
        i for i, s in enumerate(statements) if "CREATE TABLE public.opportunities" in s
    )
    add_fk = next(i for i, s in enumerate(statements) if "fk_leads__converted_opportunity_id" in s)
    assert add_fk > create_opps
    down = load("0006_leads_sales").downgrade_statements()
    assert "fk_leads__converted_opportunity_id" in down[0]
