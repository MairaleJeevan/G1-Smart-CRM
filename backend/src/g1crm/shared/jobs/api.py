"""``JobQueue``: the insert-only enqueue path used by services (LLD 1.10, 2.3.11; R-5).

A job is inserted in the caller's current transaction, so it exists only if the change
commits (R-5). Claiming, completing and failing jobs, and inserting ``platform.*`` and
``maintenance.*`` jobs, belong to the ``sec`` queue functions (LLD 2.5.6), not to this path.

The queue reaches the transaction through ``TransactionSource`` (the ``UnitOfWork``). The
composition root wires the two, for example::

    queue = SqlJobQueue(lambda: uow)
    uow = UnitOfWork(engine, event_bus, queue)
"""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.shared.context import RequestContext
from g1crm.shared.ids import new_id
from g1crm.shared.jobs.models import MAX_PAYLOAD_BYTES, Job
from g1crm.shared.jobs.types import JobPayload, JobType

DEDUPE_SEPARATOR: Final = ":"


class JobQueue(Protocol):
    async def enqueue(
        self,
        ctx: RequestContext,
        job_type: JobType,
        payload: JobPayload,
        *,
        run_after: datetime | None = None,
        dedupe_key: str | None = None,
    ) -> UUID:
        """Stores organization_id and acting_user_id from ctx; inserted in the current
        transaction."""
        ...


class TransactionSource(Protocol):
    """The open transaction a job is inserted into (implemented by ``UnitOfWork``)."""

    @property
    def session(self) -> AsyncSession: ...

    @property
    def organization_id(self) -> UUID: ...


class JobTypeNotAllowed(RuntimeError):
    """Tenant code tried to enqueue a reserved (``maintenance.*``/``platform.*``) job type."""


class JobOrganizationMismatch(RuntimeError):
    """The context's organization is not the organization of the open transaction."""


class SqlJobQueue:
    """Inserts one ``jobs`` row in the current transaction. Never updates or deletes."""

    def __init__(self, transaction: Callable[[], TransactionSource]) -> None:
        self._transaction = transaction

    async def enqueue(
        self,
        ctx: RequestContext,
        job_type: JobType,
        payload: JobPayload,
        *,
        run_after: datetime | None = None,
        dedupe_key: str | None = None,
    ) -> UUID:
        if not isinstance(job_type, JobType):
            raise JobTypeNotAllowed("Unknown job type.")
        if not job_type.tenant_may_enqueue:
            raise JobTypeNotAllowed("Reserved job types are enqueued by the scheduler only.")
        if not isinstance(payload, JobPayload):
            raise TypeError("A job payload must be a JobPayload.")
        transaction = self._transaction()
        if ctx.organization_id != transaction.organization_id:
            raise JobOrganizationMismatch("Job organization differs from the transaction.")
        if run_after is not None and (run_after.tzinfo is None or run_after.utcoffset() is None):
            raise ValueError("run_after must be timezone-aware.")
        prefix = f"{ctx.organization_id}{DEDUPE_SEPARATOR}"
        if dedupe_key is not None and (
            not dedupe_key.startswith(prefix) or len(dedupe_key) == len(prefix)
        ):
            raise ValueError("dedupe_key must start with the organization ID and ':'.")

        body = payload.model_dump(mode="json")
        encoded = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        if len(encoded) > MAX_PAYLOAD_BYTES:  # early refusal; the CHECK is authoritative
            raise ValueError("Job payload is too large.")

        job_id = new_id()
        job = Job(
            id=job_id,
            organization_id=ctx.organization_id,
            acting_user_id=ctx.actor.user_id,
            type=job_type.value,
            is_ai=job_type.is_ai,
            payload=body,
            dedupe_key=dedupe_key,
        )
        if run_after is not None:
            job.run_after = run_after
        transaction.session.add(job)
        return job_id
