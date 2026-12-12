"""Job types and the insert-only enqueue path (LLD 1.10, 2.3.11; R-7; T-DB-26 unit form)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

import g1crm.modules.organization.repository.models  # noqa: F401 - users/organizations for DDL
from g1crm.shared.jobs.api import JobOrganizationMismatch, JobTypeNotAllowed, SqlJobQueue
from g1crm.shared.jobs.models import Job
from g1crm.shared.jobs.types import JobPayload, JobStatus, JobType
from tests.factories import system_context, user_context
from tests.support.uuid7 import assert_uuid7

RESERVED = [t for t in JobType if t.value.startswith(("maintenance.", "platform."))]
TENANT = [t for t in JobType if t not in RESERVED]


class LeadPayload(JobPayload):
    lead_id: UUID


class BlobPayload(JobPayload):
    blob: str


@dataclass
class FakeSession:
    added: list[Any] = field(default_factory=list)

    def add(self, entity: Any) -> None:
        self.added.append(entity)


@dataclass
class FakeTransaction:
    organization_id: UUID
    fake: FakeSession = field(default_factory=FakeSession)

    @property
    def session(self) -> AsyncSession:
        return cast(AsyncSession, self.fake)


def queue_for(org: UUID) -> tuple[SqlJobQueue, FakeTransaction]:
    transaction = FakeTransaction(org)
    return SqlJobQueue(lambda: transaction), transaction


def test_job_types_are_the_approved_list() -> None:
    assert {t.value for t in JobType} == {
        "leads.score",
        "dataio.import",
        "dataio.export",
        "email.send",
        "maintenance.stuck_scoring",
        "maintenance.overdue_tasks",
        "maintenance.retention",
        "maintenance.expired_files",
        "maintenance.abandoned_ai_reservations",
        "platform.closure_purge",
        "platform.health_rollup",
    }
    assert {s.value for s in JobStatus} == {"queued", "running", "succeeded", "dead", "cancelled"}


@pytest.mark.parametrize("job_type", RESERVED, ids=str)
@pytest.mark.asyncio
async def test_reserved_job_types_are_refused_for_tenant_code(job_type: JobType) -> None:
    ctx = system_context()
    queue, transaction = queue_for(ctx.organization_id)

    with pytest.raises(JobTypeNotAllowed):
        await queue.enqueue(ctx, job_type, JobPayload())
    assert transaction.fake.added == []


@pytest.mark.asyncio
async def test_unknown_job_type_strings_are_refused() -> None:
    ctx = user_context()
    queue, _ = queue_for(ctx.organization_id)

    with pytest.raises(JobTypeNotAllowed):
        await queue.enqueue(ctx, "maintenance.retention", JobPayload())  # type: ignore[arg-type]


@pytest.mark.parametrize("job_type", TENANT, ids=str)
@pytest.mark.asyncio
async def test_tenant_job_is_inserted_with_context_values(job_type: JobType) -> None:
    ctx = user_context()
    queue, transaction = queue_for(ctx.organization_id)
    lead_id = uuid4()
    before = int(datetime.now(UTC).timestamp() * 1000)

    job_id = await queue.enqueue(ctx, job_type, LeadPayload(lead_id=lead_id))

    (job,) = transaction.fake.added
    assert isinstance(job, Job)
    assert job.id == job_id
    assert_uuid7(job_id, not_before_ms=before, not_after_ms=before + 60_000)
    assert job.organization_id == ctx.organization_id
    assert job.acting_user_id == ctx.user_id
    assert job.type == job_type.value
    assert job.is_ai is (job_type is JobType.LEADS_SCORE)
    assert job.payload == {"lead_id": str(lead_id)}
    assert job.status is None  # server default 'queued'
    assert job.dedupe_key is None


@pytest.mark.asyncio
async def test_system_context_jobs_have_no_acting_user() -> None:
    ctx = system_context()
    queue, transaction = queue_for(ctx.organization_id)

    await queue.enqueue(ctx, JobType.EMAIL_SEND, JobPayload())

    assert transaction.fake.added[0].acting_user_id is None


@pytest.mark.asyncio
async def test_context_of_another_organization_is_refused() -> None:
    ctx = user_context()
    queue, transaction = queue_for(uuid4())

    with pytest.raises(JobOrganizationMismatch):
        await queue.enqueue(ctx, JobType.LEADS_SCORE, JobPayload())
    assert transaction.fake.added == []


@pytest.mark.asyncio
async def test_dedupe_key_must_carry_the_organization_prefix() -> None:
    ctx = user_context()
    queue, transaction = queue_for(ctx.organization_id)

    for bad in ("plain", f"{uuid4()}:x", f"{ctx.organization_id}:", f"{ctx.organization_id}x"):
        with pytest.raises(ValueError):
            await queue.enqueue(ctx, JobType.DATAIO_EXPORT, JobPayload(), dedupe_key=bad)

    good = f"{ctx.organization_id}:export-1"
    await queue.enqueue(ctx, JobType.DATAIO_EXPORT, JobPayload(), dedupe_key=good)
    assert transaction.fake.added[-1].dedupe_key == good


@pytest.mark.asyncio
async def test_run_after_must_be_timezone_aware() -> None:
    ctx = user_context()
    queue, transaction = queue_for(ctx.organization_id)

    with pytest.raises(ValueError):
        await queue.enqueue(ctx, JobType.EMAIL_SEND, JobPayload(), run_after=datetime(2027, 1, 1))
    when = datetime(2027, 1, 1, tzinfo=UTC)
    await queue.enqueue(ctx, JobType.EMAIL_SEND, JobPayload(), run_after=when)
    assert transaction.fake.added[-1].run_after == when


@pytest.mark.asyncio
async def test_oversized_payload_is_refused() -> None:
    ctx = user_context()
    queue, transaction = queue_for(ctx.organization_id)

    with pytest.raises(ValueError):
        await queue.enqueue(ctx, JobType.EMAIL_SEND, BlobPayload(blob="x" * 9000))
    assert transaction.fake.added == []


@pytest.mark.asyncio
async def test_payload_must_be_a_job_payload() -> None:
    ctx = user_context()
    queue, _ = queue_for(ctx.organization_id)

    with pytest.raises(TypeError):
        await queue.enqueue(ctx, JobType.EMAIL_SEND, {"lead_id": "x"})  # type: ignore[arg-type]


def test_payloads_are_frozen_and_refuse_unknown_fields() -> None:
    payload = LeadPayload(lead_id=uuid4())

    with pytest.raises(ValidationError):
        LeadPayload(lead_id=uuid4(), email="jane@example.com")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        payload.lead_id = uuid4()  # type: ignore[misc]


def test_queue_never_updates_or_deletes() -> None:
    assert [name for name in vars(SqlJobQueue) if not name.startswith("_")] == ["enqueue"]
