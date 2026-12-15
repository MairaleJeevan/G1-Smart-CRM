"""UnitOfWork on real PostgreSQL: transaction-local context, pool reuse, commit, rollback.

T-DB-05; LLD 1.9, 2.5.2, R-5; roadmap 4.2.7. The pool holds one connection, so "the next
transaction" is always the same server session (checked by its backend PID).
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from g1crm.modules.customers.repository.models import Customer
from g1crm.modules.organization.repository.models import PipelineStage, Team
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.db.scoped import ScopedRepository
from g1crm.shared.events import DomainEvent, EventBus, ServiceContainerProtocol
from g1crm.shared.jobs.models import Job
from g1crm.shared.jobs.types import JobPayload, JobType
from g1crm.shared.visibility import ScopeRule, VisibilityPolicy
from tests.factories import user_context
from tests.integration.shared.db.support import (
    PERMISSION_DENIED,
    REAL_POSTGRES,
    Tenant,
    make_uow,
    sqlstate,
)

pytestmark = REAL_POSTGRES

type Tenants = tuple[Tenant, Tenant]
type EngineFor = Callable[[str], AsyncEngine]

CONTEXT = text(
    "SELECT pg_backend_pid(), coalesce(current_setting('app.org_id', true), ''), "
    "coalesce(current_setting('app.user_id', true), '')"
)


async def context_of(connection: Any) -> tuple[int, str, str]:
    row = (await connection.execute(CONTEXT)).one()
    return row[0], row[1], row[2]


async def next_transaction(engine: AsyncEngine) -> tuple[int, str, str]:
    """What a new transaction sees before anyone sets a tenant."""
    connection: AsyncConnection
    async with engine.connect() as connection:
        return await context_of(connection)


def admin_context(tenant: Tenant) -> RequestContext:
    return user_context(Role.ORG_ADMIN, user_id=tenant.admin, organization_id=tenant.id)


def new_stage(tenant: Tenant, name: str = "Extra") -> PipelineStage:
    return PipelineStage(organization_id=tenant.id, id=uuid4(), name=name, position=50, type="open")


# ---------------------------------------------------------------- identities


@pytest.mark.parametrize("role", ["crm_app", "crm_auth", "crm_platform"])
@pytest.mark.asyncio
async def test_each_engine_is_its_own_restricted_role(engine_for: EngineFor, role: str) -> None:
    query = text(
        "SELECT current_user::text, session_user::text, rolsuper, rolbypassrls, rolcreaterole, "
        "rolcreatedb, rolreplication FROM pg_roles WHERE rolname = current_user"
    )
    async with engine_for(role).connect() as connection:
        row = (await connection.execute(query)).one()
    assert tuple(row) == (role, role, False, False, False, False, False)


# ---------------------------------------------------------------- T-DB-05


@pytest.mark.parametrize("ending", ["commit", "rollback", "database error", "never finished"])
@pytest.mark.asyncio
async def test_t_db_05_no_context_survives_on_the_pooled_connection(
    app_engine: AsyncEngine, ending: str
) -> None:
    organization, user = uuid4(), uuid4()
    pid, *before = await next_transaction(app_engine)
    assert before == ["", ""]

    uow = make_uow(app_engine)
    await uow.begin(organization, user)
    inside = await context_of(uow.session)
    assert inside == (pid, str(organization), str(user))  # same connection, context set

    if ending == "commit":
        await uow.commit()
    elif ending == "database error":
        with pytest.raises(DBAPIError):
            await uow.session.execute(text("SELECT 1 / 0"))
        await uow.rollback()
    elif ending == "rollback":
        await uow.rollback()
    else:  # closed without commit or rollback, as after a cancelled request
        await uow.session.close()

    assert await next_transaction(app_engine) == (pid, "", "")


@pytest.mark.asyncio
async def test_consecutive_tenants_on_one_connection_never_mix(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    pids = set()
    for tenant in (*tenants, *tenants):
        uow = make_uow(app_engine)
        await uow.begin(tenant.id, tenant.admin)
        pid, organization, user = await context_of(uow.session)
        pids.add(pid)
        assert (organization, user) == (str(tenant.id), str(tenant.admin))
        seen = set((await uow.session.execute(select(Team.organization_id))).scalars())
        assert seen == {tenant.id}
        await uow.commit()
    assert len(pids) == 1


@pytest.mark.asyncio
async def test_a_system_transaction_has_an_empty_user_after_a_user_transaction(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    tenant = tenants[0]
    first = make_uow(app_engine)
    await first.begin(tenant.id, tenant.admin)
    await first.commit()

    system = make_uow(app_engine)
    await system.begin(tenant.id)
    assert (await context_of(system.session))[1:] == (str(tenant.id), "")
    await system.rollback()


# ---------------------------------------------------------------- commit and rollback


async def stage_exists(engine: AsyncEngine, tenant: Tenant, stage_id: UUID) -> bool:
    uow = make_uow(engine)
    await uow.begin(tenant.id, tenant.admin)
    found = await uow.session.get(PipelineStage, (tenant.id, stage_id))
    await uow.rollback()
    return found is not None


@pytest.mark.asyncio
async def test_commit_keeps_a_change_and_rollback_discards_it(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    tenant = tenants[0]
    kept, discarded = new_stage(tenant), new_stage(tenant)

    uow = make_uow(app_engine)
    await uow.begin(tenant.id, tenant.admin)
    uow.session.add(discarded)
    await uow.session.flush()  # the INSERT reached PostgreSQL
    await uow.rollback()

    uow = make_uow(app_engine)
    await uow.begin(tenant.id, tenant.admin)
    uow.session.add(kept)
    await uow.commit()

    assert await stage_exists(app_engine, tenant, kept.id)
    assert not await stage_exists(app_engine, tenant, discarded.id)


class StageAdded(DomainEvent):
    """A test event."""


@pytest.mark.parametrize("handler_fails", [False, True])
@pytest.mark.asyncio
async def test_a_handlers_job_exists_only_if_the_transaction_commits(
    app_engine: AsyncEngine, tenants: Tenants, handler_fails: bool
) -> None:
    tenant, stage = tenants[0], new_stage(tenants[0])
    bus = EventBus()
    uow = make_uow(app_engine, bus)
    job_ids: list[UUID] = []

    async def enqueue(
        ctx: RequestContext, container: ServiceContainerProtocol, event: StageAdded
    ) -> None:
        job_ids.append(await uow.jobs.enqueue(ctx, JobType.LEADS_SCORE, JobPayload()))
        await uow.session.flush()  # the job row reached PostgreSQL before any failure
        if handler_fails:
            raise RuntimeError("handler failed")

    bus.subscribe(StageAdded, enqueue)
    await uow.begin(tenant.id, tenant.admin)
    uow.bind(admin_context(tenant), object())  # type: ignore[arg-type]
    uow.session.add(stage)
    uow.publish(
        StageAdded(
            organization_id=tenant.id, occurred_at=datetime.now(UTC), actor_user_id=tenant.admin
        )
    )
    if handler_fails:
        with pytest.raises(RuntimeError, match="handler failed"):
            await uow.commit()
    else:
        await uow.commit()

    check = make_uow(app_engine)
    await check.begin(tenant.id, tenant.admin)
    jobs = (await check.session.execute(select(Job.id).where(Job.id.in_(job_ids)))).scalars().all()
    await check.rollback()
    assert len(job_ids) == 1
    assert list(jobs) == ([] if handler_fails else job_ids)
    assert await stage_exists(app_engine, tenant, stage.id) is not handler_fails


# ---------------------------------------------------------------- writes under RLS


class _Customers(ScopedRepository[Customer]):
    model = Customer
    rule = ScopeRule("owner_id", False, None, None, None)


@pytest.mark.parametrize("tampered", [False, True])
@pytest.mark.asyncio
async def test_an_organization_changed_after_add_is_rejected_by_rls(
    app_engine: AsyncEngine, tenants: Tenants, tampered: bool
) -> None:
    mine, other = tenants
    scope = VisibilityPolicy().scope_for(admin_context(mine))
    customer = Customer(
        organization_id=mine.id, id=uuid4(), name="New", owner_id=mine.admin, created_by=mine.admin
    )
    uow = make_uow(app_engine)
    await uow.begin(mine.id, mine.admin)
    await _Customers(uow.session).add(scope, customer)
    if not tampered:
        await uow.commit()  # the control: the same row without tampering is accepted
        return

    customer.organization_id = other.id
    with pytest.raises(DBAPIError) as caught:
        await uow.commit()
    assert sqlstate(caught.value) == PERMISSION_DENIED
    assert "row-level security policy" in str(caught.value)


@pytest.mark.asyncio
async def test_a_logged_integrity_error_contains_no_bound_value(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    """The standard formatter's full text, without the application's own redaction."""
    tenant = tenants[0]
    private = "Private Stage Name"
    broken = [
        new_stage(tenant, private),  # unique name, used twice
        Team(
            organization_id=tenant.id,
            id=uuid4(),
            name=private,
            manager_id=tenant.admin,
            created_by=uuid4(),  # no such user
        ),
        PipelineStage(
            organization_id=tenant.id, id=uuid4(), name=private, position=51, type="private-type"
        ),
    ]
    for entity in broken:
        uow = make_uow(app_engine)
        await uow.begin(tenant.id, tenant.admin)
        if entity is broken[0]:
            uow.session.add(new_stage(tenant, private))
            await uow.session.flush()
        uow.session.add(entity)
        with pytest.raises(IntegrityError) as caught:
            await uow.commit()
        logged = logging.Formatter().formatException((caught.type, caught.value, caught.tb))
        assert "IntegrityError" in logged
        for value in (private, "private-type", str(entity.id), str(tenant.id)):
            assert value.lower() not in logged.lower()
