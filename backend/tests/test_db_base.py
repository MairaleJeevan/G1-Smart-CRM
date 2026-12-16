"""Declarative base and constraint and index names. Needs NO PostgreSQL server.

LLD Section 2.1.2 and 2.11.5 (v0.6, decisions N-1 to N-3):

- The ``MetaData`` naming convention generates only primary-key, single-column
  foreign-key and check names (the fallback).
- Composite foreign keys, unique constraints, unique indexes and indexes are always named
  explicitly with their LLD Section 2.3 or 2.6.2 name.
- No name is longer than PostgreSQL's 63 bytes.

``naming_violations`` enforces these rules on ``Base.metadata``. It is also tested here on
scratch ``MetaData`` objects, so ``Base.metadata`` stays free of test tables. The scratch
tables are not models: they only carry names copied from LLD Sections 2.3 and 2.6.2.
"""

import importlib
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.schema import CreateIndex, CreateTable
from sqlalchemy.sql.elements import conv

import g1crm.modules.organization.repository.models  # noqa: F401  (registers the tables)
from g1crm.shared.db.base import NAMING_CONVENTION, POSTGRES_MAX_IDENTIFIER_BYTES, Base

# --------------------------------------------------------------------------- helpers


def identifier_names(metadata: MetaData) -> Iterator[str]:
    """Every table, constraint and index name, as declared (before any truncation)."""
    for table in metadata.tables.values():
        yield table.name
        for constraint in table.constraints:
            if isinstance(constraint.name, str):
                yield str(constraint.name)
        for index in table.indexes:
            if isinstance(index.name, str):
                yield str(index.name)


def too_long_names(metadata: MetaData) -> list[str]:
    return [
        name
        for name in identifier_names(metadata)
        if len(name.encode()) > POSTGRES_MAX_IDENTIFIER_BYTES
    ]


def naming_violations(metadata: MetaData) -> list[str]:
    """Names that break LLD Section 2.1.2 (v0.6). Empty when every name is allowed.

    A convention-generated name is a ``conv`` instance; an explicit name is a plain string.
    """
    problems: list[str] = []
    for table in metadata.tables.values():
        t = table.name
        for constraint in table.constraints:
            name = constraint.name
            if isinstance(constraint, PrimaryKeyConstraint):
                if constraint.columns and name != f"pk_{t}":
                    problems.append(f"{t}: primary key {name!r} is not pk_{t}")
                continue
            if not isinstance(name, str):
                problems.append(f"{t}: unnamed {type(constraint).__name__}")
                continue
            generated = isinstance(name, conv)
            if isinstance(constraint, ForeignKeyConstraint):
                if not name.startswith(f"fk_{t}__"):
                    problems.append(f"{t}: foreign key {name!r} lacks prefix fk_{t}__")
                if len(constraint.column_keys) > 1:
                    if generated:
                        problems.append(f"{t}: composite foreign key {name!r} is generated")
                    elif "organization_id" in name.removeprefix(f"fk_{t}__"):
                        problems.append(f"{t}: foreign key {name!r} names organization_id")
            elif isinstance(constraint, UniqueConstraint):
                if generated:
                    problems.append(f"{t}: unique constraint {name!r} is generated")
                if not name.startswith(f"uq_{t}__"):
                    problems.append(f"{t}: unique constraint {name!r} lacks prefix uq_{t}__")
            elif isinstance(constraint, CheckConstraint):
                if not name.startswith(f"ck_{t}__") or name.startswith(f"ck_{t}__ck_"):
                    problems.append(f"{t}: check {name!r} is not ck_{t}__<rule>")
        for index in table.indexes:
            name = index.name
            prefix = f"uq_{t}__" if index.unique else f"ix_{t}__"
            if not isinstance(name, str) or isinstance(name, conv):
                problems.append(f"{t}: index {name!r} is generated")
            elif not name.startswith(prefix):
                problems.append(f"{t}: index {name!r} lacks prefix {prefix}")
    problems += [f"longer than 63 bytes: {name!r}" for name in too_long_names(metadata)]
    return problems


def ddl(table: Table) -> str:
    dialect = postgresql.dialect()  # type: ignore[no-untyped-call]
    statements = [str(CreateTable(table).compile(dialect=dialect))]
    statements += [str(CreateIndex(index).compile(dialect=dialect)) for index in table.indexes]
    return "\n".join(statements)


def tenant_key() -> list[Column[int]]:
    return [
        Column("organization_id", Integer, primary_key=True),
        Column("id", Integer, primary_key=True),
    ]


def scratch_metadata() -> MetaData:
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    Table("users", metadata, *tenant_key())
    return metadata


def lld_named_tables() -> MetaData:
    """Scratch tables carrying names copied from LLD Sections 2.3 and 2.6.2 (not models)."""
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    Table(
        "organizations",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("status", Text),
        Column("closure_due_at", Integer),
        Index(
            "ix_organizations__status_due",
            "closure_due_at",
            postgresql_where=text("status = 'closing'"),
        ),
    )
    Table(
        "users",
        metadata,
        *tenant_key(),
        Column("team_id", Integer),
        UniqueConstraint("organization_id", "id", "team_id", name="uq_users__org_id_team"),
    )
    Table(
        "teams",
        metadata,
        *tenant_key(),
        Column("name_normalized", Text),
        Column("manager_id", Integer),
        UniqueConstraint("organization_id", "name_normalized", name="uq_teams__org_name"),
        UniqueConstraint("organization_id", "manager_id", name="uq_teams__org_manager"),
        ForeignKeyConstraint(
            ["organization_id", "manager_id", "id"],
            ["users.organization_id", "users.id", "users.team_id"],
            name="fk_teams__manager_membership",
        ),
    )
    Table(
        "pipeline_stages",
        metadata,
        *tenant_key(),
        Column("type", Text),
        Index(
            "uq_pipeline_stages__org_won",
            "organization_id",
            unique=True,
            postgresql_where=text("type = 'won'"),
        ),
    )
    Table(
        "contacts",
        metadata,
        *tenant_key(),
        Column("customer_id", Integer),
        UniqueConstraint(
            "organization_id", "customer_id", "id", name="uq_contacts__org_customer_id"
        ),
    )
    Table(
        "leads",
        metadata,
        *tenant_key(),
        Column("owner_id", Integer),
        Column("created_at", Integer),
        Column("archived_at", Integer),
        Column("email", Text),
        Column("phone_raw", Text),
        ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        ForeignKeyConstraint(
            ["organization_id", "owner_id"],
            ["users.organization_id", "users.id"],
            name="fk_leads__owner_id",
        ),
        CheckConstraint("email IS NOT NULL OR phone_raw IS NOT NULL", name="email_or_phone"),
        Index(
            "ix_leads__org_owner_created_active",
            "organization_id",
            "owner_id",
            "created_at",
            postgresql_where=text("archived_at IS NULL"),
        ),
    )
    Table(
        "opportunities",
        metadata,
        *tenant_key(),
        Column("customer_id", Integer),
        Column("primary_contact_id", Integer),
        ForeignKeyConstraint(
            ["organization_id", "customer_id", "primary_contact_id"],
            ["contacts.organization_id", "contacts.customer_id", "contacts.id"],
            name="fk_opportunities__contact_of_customer",
        ),
        CheckConstraint("num_nonnulls(customer_id, primary_contact_id) >= 1", name="buyer"),
    )
    return metadata


# --------------------------------------------------------------------------- base


def test_base_is_a_sqlalchemy_2_declarative_base_with_async_attributes() -> None:
    assert issubclass(Base, DeclarativeBase)
    assert issubclass(Base, AsyncAttrs)
    assert Base.registry.metadata is Base.metadata


def test_base_metadata_uses_the_lld_naming_convention() -> None:
    assert dict(Base.metadata.naming_convention) == NAMING_CONVENTION
    assert NAMING_CONVENTION == {
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s__%(column_0_N_name)s",
        "uq": "uq_%(table_name)s__%(column_0_N_name)s",
        "ck": "ck_%(table_name)s__%(constraint_name)s",
        "ix": "ix_%(table_name)s__%(column_0_N_name)s",
    }


def test_base_metadata_has_no_default_schema() -> None:
    assert Base.metadata.schema is None


def test_only_the_lld_tables_are_registered() -> None:
    """Every models module of ``migrations/env.py`` is imported, so the result does not
    depend on test order. The ``auth`` tables (LLD 2.3.2) came with RB-04 (2026-12-16)."""
    for module in (
        "g1crm.modules.organization.repository.models",
        "g1crm.modules.platform.repository.models",
        "g1crm.modules.identity.repository.models",
        "g1crm.modules.customers.repository.models",
        "g1crm.modules.leads.repository.models",
        "g1crm.modules.sales.repository.models",
        "g1crm.modules.work.repository.models",
        "g1crm.modules.dataio.repository.models",
        "g1crm.modules.notifications.repository.models",
        "g1crm.modules.audit.repository.models",
        "g1crm.modules.ai.repository.models",
        "g1crm.shared.jobs.models",
    ):
        importlib.import_module(module)
    assert set(Base.metadata.tables) == {
        "organizations",
        "users",
        "teams",
        "pipeline_stages",
        "platform.platform_users",
        "platform.platform_audit",
        "platform.platform_settings",
        "platform.health_metrics",
        "platform.organization_closures",
        "auth.credentials",
        "auth.sessions",
        "auth.refresh_tokens",
        "auth.one_time_tokens",
        "auth.mfa_secrets",
        "auth.login_attempts",
        "customers",
        "contacts",
        "leads",
        "opportunities",
        "tasks",
        "activities",
        "imports",
        "exports",
        "notifications",
        "audit_entries",
        "security_events",
        "ai_score_records",
        "ai_conversations",
        "ai_messages",
        "ai_logs",
        "ai_log_tool_calls",
        "ai_usage",
        "jobs",
    }


# ------------------------------------------------- generated names (the fallback)


def test_convention_generates_primary_key_single_column_fk_and_check_names() -> None:
    """The only names the LLD lets the convention generate (Section 2.1.2, v0.6)."""
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    Table("organizations", metadata, Column("id", Integer, primary_key=True))
    leads = Table(
        "leads",
        metadata,
        *tenant_key(),
        Column("email", Text),
        ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        CheckConstraint("email IS NOT NULL", name="email_or_phone"),
    )

    sql = ddl(leads)

    assert "CONSTRAINT pk_leads PRIMARY KEY (organization_id, id)" in sql
    assert "CONSTRAINT fk_leads__organization_id FOREIGN KEY(organization_id)" in sql
    assert "CONSTRAINT ck_leads__email_or_phone CHECK" in sql
    assert naming_violations(metadata) == []


def test_convention_names_for_composite_keys_unique_and_indexes_are_rejected() -> None:
    """N-1 to N-3: the convention's all-column names are not the LLD names."""
    metadata = scratch_metadata()
    leads = Table(
        "leads",
        metadata,
        *tenant_key(),
        Column("owner_id", Integer),
        Column("email", Text, index=True),
        Column("name_normalized", Text),
        ForeignKeyConstraint(
            ["organization_id", "owner_id"], ["users.organization_id", "users.id"]
        ),
        UniqueConstraint("organization_id", "name_normalized"),
    )

    sql = ddl(leads)

    # What the convention would generate...
    assert "CONSTRAINT fk_leads__organization_id_owner_id FOREIGN KEY" in sql
    assert "CONSTRAINT uq_leads__organization_id_name_normalized UNIQUE" in sql
    assert "CREATE INDEX ix_leads__email ON leads (email)" in sql
    # ...is refused by the rule check, so models must name these explicitly.
    assert sorted(naming_violations(metadata)) == sorted(
        [
            "leads: composite foreign key 'fk_leads__organization_id_owner_id' is generated",
            "leads: unique constraint 'uq_leads__organization_id_name_normalized' is generated",
            "leads: index 'ix_leads__email' is generated",
        ]
    )


def test_unnamed_check_constraint_is_refused_when_the_table_is_defined() -> None:
    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    with pytest.raises(InvalidRequestError, match="constraint_name"):
        Table("leads", metadata, Column("score", Integer), CheckConstraint("score >= 0"))


# -------------------------------------------------------- explicit LLD names


def test_explicit_composite_foreign_key_names_are_kept() -> None:
    metadata = lld_named_tables()

    leads = ddl(metadata.tables["leads"])
    opportunities = ddl(metadata.tables["opportunities"])
    teams = ddl(metadata.tables["teams"])

    assert "CONSTRAINT fk_leads__owner_id FOREIGN KEY(organization_id, owner_id)" in leads
    assert "CONSTRAINT fk_leads__organization_id FOREIGN KEY(organization_id)" in leads
    assert (
        "CONSTRAINT fk_opportunities__contact_of_customer "
        "FOREIGN KEY(organization_id, customer_id, primary_contact_id)"
    ) in opportunities
    assert "CONSTRAINT fk_teams__manager_membership FOREIGN KEY" in teams


def test_explicit_unique_names_are_kept() -> None:
    metadata = lld_named_tables()

    teams = ddl(metadata.tables["teams"])
    stages = ddl(metadata.tables["pipeline_stages"])

    assert "CONSTRAINT uq_teams__org_name UNIQUE (organization_id, name_normalized)" in teams
    assert "CONSTRAINT uq_teams__org_manager UNIQUE (organization_id, manager_id)" in teams
    assert (
        "CREATE UNIQUE INDEX uq_pipeline_stages__org_won ON pipeline_stages "
        "(organization_id) WHERE type = 'won'"
    ) in stages


def test_check_names_are_built_from_the_rule_name() -> None:
    metadata = lld_named_tables()

    assert "CONSTRAINT ck_leads__email_or_phone CHECK" in ddl(metadata.tables["leads"])
    assert "CONSTRAINT ck_opportunities__buyer CHECK" in ddl(metadata.tables["opportunities"])


def test_explicit_index_names_are_kept() -> None:
    metadata = lld_named_tables()

    assert (
        "CREATE INDEX ix_leads__org_owner_created_active ON leads "
        "(organization_id, owner_id, created_at) WHERE archived_at IS NULL"
    ) in ddl(metadata.tables["leads"])
    assert (
        "CREATE INDEX ix_organizations__status_due ON organizations (closure_due_at) "
        "WHERE status = 'closing'"
    ) in ddl(metadata.tables["organizations"])


def test_lld_names_pass_the_rule_check() -> None:
    assert naming_violations(lld_named_tables()) == []


# ----------------------------------------------------------- rule-check failures

LONG_INDEX = "ix_leads__" + "x" * 54  # 64 bytes


@pytest.mark.parametrize(
    ("build", "expected"),
    [
        pytest.param(
            lambda m: Table("leads", m, *tenant_key(), Column("email", Text, unique=True)),
            "leads: unique constraint 'uq_leads__email' is generated",
            id="column-unique",
        ),
        pytest.param(
            lambda m: Table(
                "leads",
                m,
                *tenant_key(),
                Column("owner_id", Integer),
                ForeignKeyConstraint(
                    ["organization_id", "owner_id"],
                    ["users.organization_id", "users.id"],
                    name="leads_owner_fk",
                ),
            ),
            "leads: foreign key 'leads_owner_fk' lacks prefix fk_leads__",
            id="fk-wrong-prefix",
        ),
        pytest.param(
            lambda m: Table(
                "leads",
                m,
                *tenant_key(),
                Column("owner_id", Integer),
                ForeignKeyConstraint(
                    ["organization_id", "owner_id"],
                    ["users.organization_id", "users.id"],
                    name="fk_leads__organization_id_owner_id",
                ),
            ),
            "leads: foreign key 'fk_leads__organization_id_owner_id' names organization_id",
            id="fk-names-organization-id",
        ),
        pytest.param(
            lambda m: Table(
                "teams",
                m,
                *tenant_key(),
                Column("name", Text),
                UniqueConstraint("organization_id", "name", name="teams_name_key"),
            ),
            "teams: unique constraint 'teams_name_key' lacks prefix uq_teams__",
            id="unique-wrong-prefix",
        ),
        pytest.param(
            lambda m: Table(
                "leads",
                m,
                *tenant_key(),
                Column("email", Text),
                CheckConstraint("email <> ''", name="ck_leads__email_set"),
            ),
            "leads: check 'ck_leads__ck_leads__email_set' is not ck_leads__<rule>",
            id="check-prefixed-twice",
        ),
        pytest.param(
            lambda m: Table(
                "leads",
                m,
                Column("organization_id", Integer),
                Column("id", Integer),
                PrimaryKeyConstraint("organization_id", "id", name="leads_pkey"),
            ),
            "leads: primary key 'leads_pkey' is not pk_leads",
            id="primary-key-name",
        ),
        pytest.param(
            lambda m: Table(
                "leads",
                m,
                *tenant_key(),
                Column("email", Text),
                Index("leads__email", "organization_id", "email"),
            ),
            "leads: index 'leads__email' lacks prefix ix_leads__",
            id="index-wrong-prefix",
        ),
        pytest.param(
            lambda m: Table(
                "leads",
                m,
                *tenant_key(),
                Column("email", Text),
                Index("ix_leads__org_email", "organization_id", "email", unique=True),
            ),
            "leads: index 'ix_leads__org_email' lacks prefix uq_leads__",
            id="unique-index-prefix",
        ),
        pytest.param(
            lambda m: Table(
                "leads", m, *tenant_key(), Column("email", Text), Index(LONG_INDEX, "email")
            ),
            f"longer than 63 bytes: {LONG_INDEX!r}",
            id="too-long",
        ),
    ],
)
def test_rule_check_reports_each_violation(
    build: Callable[[MetaData], Table], expected: str
) -> None:
    metadata = scratch_metadata()
    build(metadata)

    assert naming_violations(metadata) == [expected]


def test_long_name_guard_sees_the_name_before_sqlalchemy_truncates_it() -> None:
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    column = "a_column_name_long_enough_to_push_the_unique_name_over_the_limit"
    table = Table("leads", metadata, Column(column, Integer, unique=True))

    # SQLAlchemy would silently shorten it with a hash suffix in the DDL...
    assert f"uq_leads__{column}" not in ddl(table)
    # ...so the guard checks the declared name instead.
    assert too_long_names(metadata) == [f"uq_leads__{column}"]


# ------------------------------------------------------------- registered models


def test_registered_names_fit_postgres_identifier_limit() -> None:
    """Applies to every model on ``Base`` (see also tests/test_migrations_env.py)."""
    assert too_long_names(Base.metadata) == []


def test_registered_models_follow_the_lld_naming_rules() -> None:
    """LLD Section 2.1.2 (v0.6): no generated name where an explicit one is required."""
    assert naming_violations(Base.metadata) == []
