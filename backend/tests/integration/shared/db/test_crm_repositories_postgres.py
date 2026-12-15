"""Create, read and update through every CRM repository on real PostgreSQL, as ``crm_app``.

The INSERT and UPDATE grants are column lists (LLD 2.5.5), so these writes show that each
repository sends only columns the runtime role may write.
"""

from dataclasses import replace
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from g1crm.modules.customers.repository.sql import SqlContactRepository, SqlCustomerRepository
from g1crm.modules.leads.repository.sql import SqlLeadRepository
from g1crm.modules.sales.repository.sql import SqlOpportunityRepository
from g1crm.modules.work.repository.sql import SqlActivityRepository, SqlTaskRepository
from g1crm.shared.context import Role
from g1crm.shared.records import RecordKey, RecordType
from g1crm.shared.visibility import VisibilityPolicy
from tests.factories import user_context
from tests.integration.shared.db.support import REAL_POSTGRES, Tenant, make_uow
from tests.test_customers_sql_repository import contact, customer
from tests.test_leads_sql_repository import lead
from tests.test_sales_sql_repository import deal
from tests.test_work_sql_repository import activity, task

pytestmark = REAL_POSTGRES


def case(kind: str, t: Tenant, session: AsyncSession) -> tuple[Any, Any, dict[str, Any], Any]:
    """Repository, new record, extra ``add``/``save`` arguments, and a change to save."""
    key: dict[str, Any] = {"organization_id": t.id, "id": uuid4(), "created_by": t.admin}
    owned = key | {"owner_id": t.executive}
    related = {"related": RecordKey(RecordType.LEAD, t.lead)}
    match kind:
        case "lead":
            return SqlLeadRepository(session), lead(**owned), {}, {"first_name": "Changed"}
        case "customer":
            return SqlCustomerRepository(session), customer(**owned), {}, {"name": "Changed"}
        case "contact":
            return SqlContactRepository(session), contact(**owned), {}, {"first_name": "Changed"}
        case "opportunity":
            record = deal(**owned, customer_id=t.customer, stage_id=t.open_stage)
            return SqlOpportunityRepository(session), record, {}, {"name": "Changed"}
        case "task":
            record = task(**key, assignee_id=t.executive, **related)
            extra = {"related_owner_id": t.executive}
            return SqlTaskRepository(session), record, extra, {"title": "Changed"}
        case _:
            extra = {"related_owner_id": t.executive}
            record = activity(**key, **related)
            return SqlActivityRepository(session), record, extra, {"subject": "Changed"}


@pytest.mark.parametrize("kind", ["lead", "customer", "contact", "opportunity", "task", "activity"])
@pytest.mark.asyncio
async def test_create_read_and_update(
    app_engine: AsyncEngine, tenants: tuple[Tenant, Tenant], kind: str
) -> None:
    mine, other = tenants
    scope, other_scope = (
        VisibilityPolicy().scope_for(
            user_context(Role.ORG_ADMIN, user_id=t.admin, organization_id=t.id)
        )
        for t in tenants
    )

    uow = make_uow(app_engine)
    await uow.begin(mine.id, mine.admin)
    repo, record, extra, change = case(kind, mine, uow.session)
    await repo.add(scope, record, **extra)
    await uow.commit()

    uow = make_uow(app_engine)
    await uow.begin(mine.id, mine.admin)
    repo, *_ = case(kind, mine, uow.session)
    assert await repo.get(scope, record.id) == record
    changed = replace(record, updated_at=record.updated_at + timedelta(minutes=1), **change)
    await repo.save(scope, changed, **extra)
    await uow.commit()

    uow = make_uow(app_engine)
    await uow.begin(mine.id, mine.admin)
    repo, *_ = case(kind, mine, uow.session)
    assert await repo.get(scope, record.id) == changed
    await uow.rollback()

    uow = make_uow(app_engine)
    await uow.begin(other.id, other.admin)
    repo, *_ = case(kind, other, uow.session)
    assert await repo.get(other_scope, record.id) is None
    assert await repo.get(scope, record.id) is None  # wrong scope: RLS alone stops it
    await uow.rollback()
