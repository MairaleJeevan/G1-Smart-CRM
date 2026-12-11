"""Organization-module ORM models and the shared mixins. Needs NO PostgreSQL server.

Expected values below are copied from LLD v0.9 Section 2.3.1 (tables), 2.1.4 and 2.1.5
(keys and common columns), 2.1.6 and 2.1.7 (types, lengths, value sets) and 2.6.2
(indexes), plus the Step 3C decisions (B5, B6, the Lost index name, the two unstated
expressions, ``teams.created_by NOT NULL``, the enum location). DDL is only compiled for
the PostgreSQL dialect; nothing connects to a database.
"""

import uuid
from datetime import datetime
from enum import StrEnum

import pytest
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, MetaData, Table, Text, Uuid
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.schema import CreateIndex, CreateTable
from sqlalchemy.sql.elements import conv

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.repository import names
from g1crm.modules.organization.repository.models import Organization, PipelineStage, Team, User
from g1crm.shared.context import OrganizationStatus, Role, UserStatus, ViewerScope
from g1crm.shared.db.base import (
    NAMING_CONVENTION,
    ArchivableMixin,
    Base,
    TenantMixin,
    TimestampMixin,
    value_set_check,
)
from tests.test_db_base import naming_violations

DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
TS = "TIMESTAMP WITH TIME ZONE"

MODELS = {
    "organizations": Organization,
    "users": User,
    "teams": Team,
    "pipeline_stages": PipelineStage,
}

# LLD 2.1.5: tables whose definitions mark them append-only or insert-only. None of them
# is in the organization module; the rule is checked for every registered table.
APPEND_ONLY_TABLES = frozenset(
    {"audit_entries", "security_events", "platform_audit", "ai_score_records", "ai_log_tool_calls"}
)
# LLD 2.1.5: archive columns apply to CRM records only.
ARCHIVABLE_TABLES = frozenset(
    {"leads", "customers", "contacts", "opportunities", "tasks", "activities"}
)


def table(name: str) -> Table:
    return Base.metadata.tables[name]


def ddl(t: Table) -> str:
    statements = [str(CreateTable(t).compile(dialect=DIALECT))]
    statements += [str(CreateIndex(index).compile(dialect=DIALECT)) for index in t.indexes]
    return "\n".join(statements)


def explicit_model_names(t: Table) -> set[str]:
    """Constraint and index names that are not convention-generated (and not checks)."""
    found: set[str] = set()
    for constraint in t.constraints:
        if isinstance(constraint, CheckConstraint):
            continue
        if isinstance(constraint.name, str) and not isinstance(constraint.name, conv):
            found.add(str(constraint.name))
    found |= {str(index.name) for index in t.indexes}
    return found


def check_texts(t: Table) -> dict[str, str]:
    return {str(c.name): str(c.sqltext) for c in t.constraints if isinstance(c, CheckConstraint)}


def foreign_keys(t: Table) -> dict[str, tuple[object, ...]]:
    return {
        str(fk.name): (
            tuple(fk.column_keys),
            tuple(element.target_fullname for element in fk.elements),
            fk.ondelete,
            fk.deferrable,
            fk.initially,
            fk.use_alter,
        )
        for fk in t.constraints
        if isinstance(fk, ForeignKeyConstraint)
    }


# --------------------------------------------------------------------------- columns

# (type, nullable) per column, in LLD 2.3.1 order with common columns last.
EXPECTED_COLUMNS: dict[str, dict[str, tuple[str, bool]]] = {
    "organizations": {
        "id": ("UUID", False),
        "name": ("TEXT", False),
        "business_email": ("TEXT", False),
        "contact_number": ("TEXT", False),
        "default_country": ("TEXT", False),
        "currency": ("TEXT", False),
        "default_timezone": ("TEXT", False),
        "viewer_scope": ("TEXT", False),
        "ai_enabled": ("BOOLEAN", False),
        "ideal_customer_profile": ("TEXT", True),
        "status": ("TEXT", False),
        "status_reason": ("TEXT", True),
        "closure_requested_at": (TS, True),
        "closure_requested_by": ("UUID", True),
        "closure_due_at": (TS, True),
        "ai_monthly_token_limit": ("BIGINT", False),
        "created_at": (TS, False),
        "updated_at": (TS, False),
    },
    "users": {
        "organization_id": ("UUID", False),
        "id": ("UUID", False),
        "full_name": ("TEXT", False),
        "email": ("TEXT", False),
        "email_normalized": ("TEXT", False),
        "role": ("TEXT", False),
        "team_id": ("UUID", True),
        "timezone": ("TEXT", False),
        "status": ("TEXT", False),
        "invited_by": ("UUID", True),
        "activated_at": (TS, True),
        "deactivated_at": (TS, True),
        "created_at": (TS, False),
        "updated_at": (TS, False),
    },
    "teams": {
        "organization_id": ("UUID", False),
        "id": ("UUID", False),
        "name": ("TEXT", False),
        "name_normalized": ("TEXT", False),
        "manager_id": ("UUID", False),
        "created_at": (TS, False),
        "updated_at": (TS, False),
        "created_by": ("UUID", False),
    },
    "pipeline_stages": {
        "organization_id": ("UUID", False),
        "id": ("UUID", False),
        "name": ("TEXT", False),
        "name_normalized": ("TEXT", False),
        "position": ("INTEGER", False),
        "type": ("TEXT", False),
        "created_at": (TS, False),
        "updated_at": (TS, False),
    },
}


@pytest.mark.parametrize("name", sorted(EXPECTED_COLUMNS))
def test_columns_types_and_nullability_match_the_lld(name: str) -> None:
    t = table(name)
    actual = {c.name: (c.type.compile(dialect=DIALECT), c.nullable) for c in t.columns}

    assert actual == EXPECTED_COLUMNS[name]
    assert list(actual) == list(EXPECTED_COLUMNS[name])


@pytest.mark.parametrize(
    ("name", "fragment"),
    [
        ("organizations", "id UUID DEFAULT util.uuid_v7() NOT NULL"),
        ("organizations", "viewer_scope TEXT DEFAULT 'organization' NOT NULL"),
        ("organizations", "ai_enabled BOOLEAN DEFAULT true NOT NULL"),
        ("organizations", "status TEXT DEFAULT 'active' NOT NULL"),
        ("organizations", f"created_at {TS} DEFAULT now() NOT NULL"),
        ("organizations", f"updated_at {TS} DEFAULT now() NOT NULL"),
        ("users", "id UUID DEFAULT util.uuid_v7() NOT NULL"),
        ("users", "status TEXT DEFAULT 'invited' NOT NULL"),
        ("users", "email_normalized TEXT GENERATED ALWAYS AS (lower(btrim(email))) STORED"),
        ("teams", "name_normalized TEXT GENERATED ALWAYS AS (lower(btrim(name))) STORED"),
        ("pipeline_stages", "name_normalized TEXT GENERATED ALWAYS AS (lower(btrim(name))) STORED"),
    ],
)
def test_defaults_and_generated_columns_match_the_lld(name: str, fragment: str) -> None:
    assert fragment in ddl(table(name))


def test_columns_without_a_default_in_the_lld_have_none() -> None:
    with_default = {
        "organizations": {"id", "viewer_scope", "ai_enabled", "status", "created_at", "updated_at"},
        "users": {"id", "status", "created_at", "updated_at"},
        "teams": {"id", "created_at", "updated_at"},
        "pipeline_stages": {"id", "created_at", "updated_at"},
    }
    for name, expected in with_default.items():
        assert {c.name for c in table(name).columns if c.server_default is not None} == (
            expected | {c.name for c in table(name).columns if c.computed is not None}
        )


# --------------------------------------------------------------------------- keys


def test_primary_keys() -> None:
    assert [c.name for c in table("organizations").primary_key.columns] == ["id"]
    for name in ("users", "teams", "pipeline_stages"):
        assert [c.name for c in table(name).primary_key.columns] == ["organization_id", "id"]
        assert table(name).primary_key.name == f"pk_{name}"


EXPECTED_FOREIGN_KEYS: dict[str, dict[str, tuple[object, ...]]] = {
    "organizations": {},
    "users": {
        "fk_users__organization_id": (
            ("organization_id",),
            ("organizations.id",),
            "CASCADE",
            None,
            None,
            False,
        ),
        names.FK_USERS__TEAM_ID: (
            ("organization_id", "team_id"),
            ("teams.organization_id", "teams.id"),
            None,
            True,
            "DEFERRED",
            True,
        ),
        names.FK_USERS__INVITED_BY: (
            ("organization_id", "invited_by"),
            ("users.organization_id", "users.id"),
            None,
            None,
            None,
            False,
        ),
    },
    "teams": {
        "fk_teams__organization_id": (
            ("organization_id",),
            ("organizations.id",),
            "CASCADE",
            None,
            None,
            False,
        ),
        names.FK_TEAMS__MANAGER_MEMBERSHIP: (
            ("organization_id", "manager_id", "id"),
            ("users.organization_id", "users.id", "users.team_id"),
            None,
            True,
            "DEFERRED",
            True,
        ),
        names.FK_TEAMS__CREATED_BY: (
            ("organization_id", "created_by"),
            ("users.organization_id", "users.id"),
            None,
            None,
            None,
            False,
        ),
    },
    "pipeline_stages": {
        "fk_pipeline_stages__organization_id": (
            ("organization_id",),
            ("organizations.id",),
            "CASCADE",
            None,
            None,
            False,
        ),
    },
}


@pytest.mark.parametrize("name", sorted(EXPECTED_FOREIGN_KEYS))
def test_foreign_keys_match_the_lld(name: str) -> None:
    """LLD 2.1.4 (organization cascade, NO ACTION between rows) and 2.3.1, 2.8.2."""
    assert foreign_keys(table(name)) == EXPECTED_FOREIGN_KEYS[name]


def test_unique_constraints_and_indexes_match_the_lld() -> None:
    expected = {
        "organizations": [
            "CREATE INDEX ix_organizations__status_due ON organizations (closure_due_at) "
            "WHERE status = 'closing'",
        ],
        "users": [
            "CONSTRAINT uq_users__org_id_team UNIQUE (organization_id, id, team_id)",
            "CREATE INDEX ix_users__org_email ON users (organization_id, email_normalized)",
            "CREATE INDEX ix_users__org_team ON users (organization_id, team_id) "
            "WHERE team_id IS NOT NULL",
            "CREATE INDEX ix_users__org_role_status ON users (organization_id, role, status)",
        ],
        "teams": [
            "CONSTRAINT uq_teams__org_name UNIQUE (organization_id, name_normalized)",
            "CONSTRAINT uq_teams__org_manager UNIQUE (organization_id, manager_id)",
        ],
        "pipeline_stages": [
            "CONSTRAINT uq_pipeline_stages__org_name UNIQUE (organization_id, name_normalized)",
            "CONSTRAINT uq_pipeline_stages__org_position UNIQUE (organization_id, position) "
            "DEFERRABLE INITIALLY DEFERRED",
            "CONSTRAINT uq_pipeline_stages__org_id_type UNIQUE (organization_id, id, type)",
            "CREATE UNIQUE INDEX uq_pipeline_stages__org_won ON pipeline_stages "
            "(organization_id) WHERE type = 'won'",
            "CREATE UNIQUE INDEX uq_pipeline_stages__org_lost ON pipeline_stages "
            "(organization_id) WHERE type = 'lost'",
        ],
    }
    for name, fragments in expected.items():
        sql = ddl(table(name))
        for fragment in fragments:
            assert fragment in sql, f"{name}: {fragment}"


def test_cyclic_foreign_keys_are_left_to_alter_table() -> None:
    """LLD 2.8.2: the users/teams keys are added after both tables exist."""
    assert "fk_users__team_id" not in ddl(table("users"))
    assert "fk_teams__manager_membership" not in ddl(table("teams"))
    assert "CONSTRAINT fk_teams__created_by FOREIGN KEY" in ddl(table("teams"))


# --------------------------------------------------------------------------- names

# Copied from LLD Section 2.3.1 / 2.6.2: every explicit name of the organization tables.
LLD_EXPLICIT_NAMES = {
    "organizations": {"ix_organizations__status_due"},
    "users": {
        "uq_users__org_id_team",
        "ix_users__org_email",
        "ix_users__org_team",
        "ix_users__org_role_status",
    },
    "teams": {"uq_teams__org_name", "uq_teams__org_manager", "fk_teams__manager_membership"},
    "pipeline_stages": {
        "uq_pipeline_stages__org_name",
        "uq_pipeline_stages__org_position",
        "uq_pipeline_stages__org_id_type",
        "uq_pipeline_stages__org_won",
    },
}
IMPLIED_NAMES = {"pipeline_stages": {"uq_pipeline_stages__org_lost"}}
RULE_NAMES = {
    "users": {"fk_users__team_id", "fk_users__invited_by"},
    "teams": {"fk_teams__created_by"},
}


def test_registry_holds_exactly_the_lld_names() -> None:
    assert {k: set(v) for k, v in names.LLD_LITERAL.items()} == LLD_EXPLICIT_NAMES
    assert {k: set(v) for k, v in names.LLD_IMPLIED.items()} == IMPLIED_NAMES
    assert {k: set(v) for k, v in names.RULE_DERIVED.items()} == RULE_NAMES


@pytest.mark.parametrize("name", sorted(MODELS))
def test_models_use_exactly_the_registered_explicit_names(name: str) -> None:
    assert explicit_model_names(table(name)) == set(names.explicit_names(name))


EXPECTED_CHECKS = {
    "organizations": {
        "ck_organizations__name_length": "char_length(name) BETWEEN 2 AND 100",
        "ck_organizations__business_email_length": "char_length(business_email) <= 254",
        "ck_organizations__business_email_format": r"business_email ~ '^[^@\s]+@[^@\s]+$'",
        "ck_organizations__contact_number_length": "char_length(contact_number) BETWEEN 7 AND 20",
        "ck_organizations__default_country_format": "default_country ~ '^[A-Z]{2}$'",
        "ck_organizations__currency_format": "currency ~ '^[A-Z]{3}$'",
        "ck_organizations__viewer_scope": "viewer_scope IN ('organization', 'team')",
        "ck_organizations__ideal_customer_profile_length": (
            "char_length(ideal_customer_profile) <= 2000"
        ),
        "ck_organizations__status": "status IN ('active', 'suspended', 'closing', 'closed')",
        "ck_organizations__status_reason_length": "char_length(status_reason) <= 500",
        "ck_organizations__suspended_reason": "status <> 'suspended' OR status_reason IS NOT NULL",
        "ck_organizations__closing_due": "(status = 'closing') = (closure_due_at IS NOT NULL)",
        "ck_organizations__ai_monthly_token_limit_non_negative": "ai_monthly_token_limit >= 0",
    },
    "users": {
        "ck_users__full_name_length": "char_length(full_name) BETWEEN 2 AND 100",
        "ck_users__email_length": "char_length(email) <= 254",
        "ck_users__email_format": r"email ~ '^[^@\s]+@[^@\s]+$'",
        "ck_users__role": "role IN ('org_admin', 'sales_manager', 'sales_executive', 'viewer')",
        "ck_users__status": "status IN ('invited', 'active', 'deactivated')",
        "ck_users__org_admin_no_team": "role <> 'org_admin' OR team_id IS NULL",
        "ck_users__deactivated_at": "(status = 'deactivated') = (deactivated_at IS NOT NULL)",
    },
    "teams": {"ck_teams__name_length": "char_length(name) BETWEEN 2 AND 60"},
    "pipeline_stages": {
        "ck_pipeline_stages__name_length": "char_length(name) BETWEEN 1 AND 40",
        "ck_pipeline_stages__position_non_negative": "position >= 0",
        "ck_pipeline_stages__type": "type IN ('open', 'won', 'lost')",
    },
}


@pytest.mark.parametrize("name", sorted(EXPECTED_CHECKS))
def test_checks_have_the_lld_rules_and_b6_names(name: str) -> None:
    assert check_texts(table(name)) == EXPECTED_CHECKS[name]


def test_every_check_the_lld_names_exists() -> None:
    for name, expected in names.LLD_CHECKS.items():
        assert expected <= set(check_texts(table(name)))


def test_registered_models_follow_the_naming_rules() -> None:
    assert naming_violations(Base.metadata) == []


# --------------------------------------------------------------------------- enums


@pytest.mark.parametrize(
    ("enum", "values"),
    [
        (Role, ["org_admin", "sales_manager", "sales_executive", "viewer"]),
        (ViewerScope, ["organization", "team"]),
        (OrganizationStatus, ["active", "suspended", "closing", "closed"]),
        (UserStatus, ["invited", "active", "deactivated"]),
        (PipelineStageType, ["open", "won", "lost"]),
    ],
)
def test_enum_values_equal_the_lld_value_sets(enum: type[StrEnum], values: list[str]) -> None:
    assert [member.value for member in enum] == values


@pytest.mark.parametrize(
    ("name", "check", "enum"),
    [
        ("organizations", "ck_organizations__viewer_scope", ViewerScope),
        ("organizations", "ck_organizations__status", OrganizationStatus),
        ("users", "ck_users__role", Role),
        ("users", "ck_users__status", UserStatus),
        ("pipeline_stages", "ck_pipeline_stages__type", PipelineStageType),
    ],
)
def test_value_set_checks_are_built_from_their_enums(
    name: str, check: str, enum: type[StrEnum]
) -> None:
    """T-DB-10, metadata side: each value-set CHECK lists exactly its enum's values."""
    column = check.split("__", 1)[1]
    assert check_texts(table(name))[check] == value_set_check(column, enum)


def test_value_set_check_refuses_unsafe_values() -> None:
    class Bad(StrEnum):
        QUOTE = "x'; DROP TABLE users; --"

    class Empty(StrEnum):
        pass

    with pytest.raises(ValueError, match="unsafe"):
        value_set_check("status", Bad)
    with pytest.raises(ValueError, match="unsafe"):
        value_set_check("status", Empty)


# --------------------------------------------------------------------------- mixins


def test_mixins_are_applied_only_where_the_lld_lists_their_columns() -> None:
    assert not issubclass(Organization, TenantMixin)
    for tenant_model in (User, Team, PipelineStage):
        assert issubclass(tenant_model, TenantMixin)
    for model in MODELS.values():
        assert issubclass(model, TimestampMixin)  # all four tables are mutable
        assert not issubclass(model, ArchivableMixin)  # none is a CRM record


def test_organizations_has_no_organization_id() -> None:
    assert "organization_id" not in table("organizations").columns


def test_mutable_tables_have_updated_at_with_onupdate() -> None:
    for name in MODELS:
        column = table(name).columns["updated_at"]
        assert column.onupdate is not None
        assert column.server_default is not None


def test_append_only_tables_have_no_updated_at() -> None:
    """Vacuous until such a table is registered; it then guards LLD 2.1.5."""
    for name, t in Base.metadata.tables.items():
        if name in APPEND_ONLY_TABLES:
            assert "updated_at" not in t.columns, name


def test_archive_columns_only_on_crm_records() -> None:
    for name, t in Base.metadata.tables.items():
        has_archive = {"archived_at", "archived_by"} & set(t.columns.keys())
        assert not has_archive or name in ARCHIVABLE_TABLES, name
    for name in MODELS:
        assert "archived_at" not in table(name).columns
        assert "archived_by" not in table(name).columns


class ScratchBase(DeclarativeBase):
    """Separate metadata, so the mixin tests register nothing on ``Base``."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class _ScratchOrganization(ScratchBase):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)


class _ScratchRecord(TenantMixin, TimestampMixin, ArchivableMixin, ScratchBase):
    __tablename__ = "records"
    name: Mapped[str] = mapped_column(Text)


class _ScratchSecondRecord(TenantMixin, ArchivableMixin, ScratchBase):
    __tablename__ = "other_records"


class _ScratchAppendOnly(TenantMixin, ScratchBase):
    __tablename__ = "events"
    occurred_at: Mapped[datetime] = mapped_column()


def test_tenant_mixin_gives_the_composite_key_and_cascade() -> None:
    t: Table = _ScratchRecord.__table__  # type: ignore[assignment]
    sql = ddl(t)

    assert [c.name for c in t.primary_key.columns] == ["organization_id", "id"]
    assert "CONSTRAINT pk_records PRIMARY KEY (organization_id, id)" in sql
    assert (
        "CONSTRAINT fk_records__organization_id FOREIGN KEY(organization_id) "
        "REFERENCES organizations (id) ON DELETE CASCADE"
    ) in sql
    assert "id UUID DEFAULT util.uuid_v7() NOT NULL" in sql


def test_archivable_mixin_adds_both_columns_and_a_table_level_pair_check() -> None:
    for model, name in ((_ScratchRecord, "records"), (_ScratchSecondRecord, "other_records")):
        t = model.__table__
        assert isinstance(t, Table)
        assert t.columns["archived_at"].nullable
        assert t.columns["archived_by"].nullable
        assert check_texts(t) == {
            f"ck_{name}__archived_pair": "(archived_at IS NULL) = (archived_by IS NULL)"
        }
        assert not t.columns["archived_by"].foreign_keys  # open point B4


def test_common_columns_come_last() -> None:
    t: Table = _ScratchRecord.__table__  # type: ignore[assignment]
    assert list(t.columns.keys()) == [
        "organization_id",
        "id",
        "name",
        "created_at",
        "updated_at",
        "archived_at",
        "archived_by",
    ]


def test_a_table_without_timestamp_mixin_has_no_updated_at() -> None:
    t: Table = _ScratchAppendOnly.__table__  # type: ignore[assignment]
    assert "updated_at" not in t.columns
    assert "created_at" not in t.columns
    assert naming_violations(ScratchBase.metadata) == []


def test_no_index_is_created_from_column_flags() -> None:
    for t in Base.metadata.tables.values():
        assert all(not c.index and not c.unique for c in t.columns), t.name
        assert all(isinstance(i, Index) and i.name for i in t.indexes)
