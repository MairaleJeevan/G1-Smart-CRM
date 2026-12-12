"""The ``jobs`` table metadata against LLD 2.3.11 and 2.6.2. DDL compiled only."""

import pytest
from sqlalchemy import Table
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

import g1crm.modules.organization.repository.models  # noqa: F401 - FK targets
from g1crm.shared.db.base import Base
from g1crm.shared.jobs.models import Job
from tests.test_db_base import naming_violations

DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
TABLE: Table = Job.__table__  # type: ignore[assignment]


def ddl() -> str:
    return " ".join(str(CreateTable(TABLE).compile(dialect=DIALECT)).split())


@pytest.mark.parametrize(
    "fragment",
    [
        "id UUID DEFAULT util.uuid_v7() NOT NULL",
        "organization_id UUID,",
        "acting_user_id UUID,",
        "type TEXT NOT NULL",
        "is_ai BOOLEAN DEFAULT false NOT NULL",
        "payload JSONB DEFAULT '{}' NOT NULL",
        "status TEXT DEFAULT 'queued' NOT NULL",
        "attempts SMALLINT DEFAULT '0' NOT NULL",
        "max_attempts SMALLINT DEFAULT '5' NOT NULL",
        "run_after TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL",
        "locked_by TEXT,",
        "lease_expires_at TIMESTAMP WITH TIME ZONE,",
        "last_error TEXT,",
        "dedupe_key TEXT,",
        "created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL",
        "finished_at TIMESTAMP WITH TIME ZONE NOT NULL,",  # 2.3.11 table; PO decision open
        "CONSTRAINT pk_jobs PRIMARY KEY (id)",
        "CONSTRAINT fk_jobs__organization_id FOREIGN KEY(organization_id) "
        "REFERENCES organizations (id) ON DELETE CASCADE",
        "CONSTRAINT fk_jobs__acting_user_id FOREIGN KEY(organization_id, acting_user_id) "
        "REFERENCES users (organization_id, id)",
        r"CONSTRAINT ck_jobs__type_format CHECK (type ~ '^[a-z_]+\.[a-z_]+$')",
        "CONSTRAINT ck_jobs__status CHECK "
        "(status IN ('queued', 'running', 'succeeded', 'dead', 'cancelled'))",
        "CONSTRAINT ck_jobs__payload_size CHECK (pg_column_size(payload) <= 8192)",
        "CONSTRAINT ck_jobs__last_error_length CHECK (char_length(last_error) <= 2000)",
        "CONSTRAINT ck_jobs__dedupe_scoped CHECK (dedupe_key IS NULL OR organization_id IS NULL"
        " OR starts_with(dedupe_key, organization_id::text || ':'))",
        "CONSTRAINT ck_jobs__platform_type CHECK "
        "((organization_id IS NULL) = starts_with(type, 'platform.'))",
    ],
)
def test_jobs_ddl_matches_lld_2_3_11(fragment: str) -> None:
    assert fragment in ddl()


def test_jobs_indexes_match_lld_2_6_2() -> None:
    rendered = {
        index.name: " ".join(str(CreateIndex(index).compile(dialect=DIALECT)).split())
        for index in TABLE.indexes
    }

    assert rendered == {
        "ix_jobs__claimable": "CREATE INDEX ix_jobs__claimable ON jobs (run_after) "
        "WHERE status = 'queued'",
        "ix_jobs__lease": "CREATE INDEX ix_jobs__lease ON jobs (lease_expires_at) "
        "WHERE status = 'running'",
        "ix_jobs__org_running_ai": "CREATE INDEX ix_jobs__org_running_ai ON jobs "
        "(organization_id) WHERE status = 'running' AND is_ai",
        "uq_jobs__type_dedupe": "CREATE UNIQUE INDEX uq_jobs__type_dedupe ON jobs "
        "(type, dedupe_key) WHERE dedupe_key IS NOT NULL",
        "ix_jobs__finished": "CREATE INDEX ix_jobs__finished ON jobs (finished_at) "
        "WHERE status IN ('succeeded', 'dead', 'cancelled')",
    }


def test_jobs_follows_the_naming_rules_with_the_rest_of_the_metadata() -> None:
    assert "jobs" in Base.metadata.tables
    assert naming_violations(Base.metadata) == []


def test_jobs_has_no_updated_at_and_no_archive_columns() -> None:
    assert not {"updated_at", "archived_at", "archived_by"} & set(TABLE.columns.keys())
