"""Rules of single records that PostgreSQL enforces, as the restricted roles.

T-DB-14 (privacy), T-DB-15, T-DB-16, T-DB-18 and the tenant half of T-DB-26. The functions of
T-DB-14 and T-DB-26 come with revision 0012.
"""

from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.db.support import (
    CHECK_VIOLATION,
    NOT_NULL_VIOLATION,
    TENANT_LOGINS,
    EngineFor,
    Tenants,
    new_row,
    rejected,
)
from tests.integration.shared.db.support import (
    FOREIGN_KEY_VIOLATION,
    PERMISSION_DENIED,
    REAL_POSTGRES,
    T0,
    as_owner,
    refused,
    set_tenant,
    sqlstate,
    table,
)

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]

RELATED = {
    "lead": "lead_id",
    "contact": "contact_id",
    "customer": "customer_id",
    "opportunity": "opportunity_id",
}


async def test_t_db_14_two_users_never_see_each_others_conversations(
    app_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine = tenants[0]
    conversations, messages = table("ai_conversations"), table("ai_messages")
    admins = mine.row("ai_conversations")["id"], mine.row("ai_messages")["id"]
    managers = uuid4(), uuid4()
    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, mine.manager)
        conversation = new_row(mine, "ai_conversations", id=managers[0], user_id=mine.manager)
        await connection.execute(insert(conversations).values(**conversation))
        message = new_row(
            mine,
            "ai_messages",
            id=managers[1],
            conversation_id=managers[0],
            user_id=mine.manager,
        )
        await connection.execute(insert(messages).values(**message))

        for user, own, others in (
            (mine.manager, managers, admins),
            (mine.admin, admins, managers),
        ):
            await set_tenant(connection, mine.id, user)
            assert (await connection.execute(select(conversations.c.id))).scalars().all() == [
                own[0]
            ]
            assert (await connection.execute(select(messages.c.id))).scalars().all() == [own[1]]
            rename = update(conversations).where(conversations.c.id == others[0])
            assert (await connection.execute(rename.values(title="Taken"))).rowcount == 0
            # Neither under one's own name nor under the other's can a message be added.
            intruder = message | {"id": uuid4(), "conversation_id": others[0], "user_id": user}
            await rejected(
                connection,
                insert(messages).values(**intruder),
                FOREIGN_KEY_VIOLATION,
                "fk_ai_messages__conversation_user",
            )
            other_user = mine.admin if user == mine.manager else mine.manager
            error = await refused(
                connection, insert(messages).values(**(intruder | {"user_id": other_user}))
            )
            assert sqlstate(error) == PERMISSION_DENIED
        await connection.rollback()


async def test_t_db_15_opportunity_rules(app_engine: AsyncEngine, tenants: Tenants) -> None:
    mine = tenants[0]
    opportunities = table("opportunities")
    second, contact, lost_stage = uuid4(), uuid4(), uuid4()
    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        for name, row in (
            ("customers", new_row(mine, "customers", id=second, name="Second Ltd")),
            ("contacts", new_row(mine, "contacts", id=contact, customer_id=second)),
            (
                "pipeline_stages",
                new_row(
                    mine, "pipeline_stages", id=lost_stage, name="Lost", position=2, type="lost"
                ),
            ),
        ):
            await connection.execute(insert(table(name)).values(**row))

        closed = {"closed_at": T0, "owner_at_close_id": mine.executive}
        lost = {"stage_id": lost_stage, "stage_type": "lost"} | closed
        valid: list[dict[str, Any]] = [
            {"customer_id": second, "primary_contact_id": contact},
            {"customer_id": None, "primary_contact_id": contact},
            lost | {"lost_reason": "price"},
        ]
        for changes in valid:
            row = new_row(mine, "opportunities", **changes)
            await connection.execute(insert(opportunities).values(**row))

        for changes, state, constraint in (
            (  # OPP-12: the contact belongs to another customer
                {"customer_id": mine.customer, "primary_contact_id": contact},
                FOREIGN_KEY_VIOLATION,
                "fk_opportunities__contact_of_customer",
            ),
            ({"customer_id": None}, CHECK_VIOLATION, "ck_opportunities__buyer"),
            (lost, CHECK_VIOLATION, "ck_opportunities__lost_reason"),
            ({"closed_at": T0}, CHECK_VIOLATION, "ck_opportunities__closed"),
            (closed, CHECK_VIOLATION, "ck_opportunities__closed"),
            ({"lost_reason": "price"}, CHECK_VIOLATION, "ck_opportunities__open_no_reason"),
            (  # the stored type must be the stage's type
                {"stage_id": mine.open_stage, "stage_type": "won"} | closed,
                FOREIGN_KEY_VIOLATION,
                "fk_opportunities__stage",
            ),
        ):
            row = new_row(mine, "opportunities", **changes)
            await rejected(connection, insert(opportunities).values(**row), state, constraint)
            change = update(opportunities).where(
                opportunities.c.id == mine.row("opportunities")["id"]
            )
            await rejected(connection, change.values(**changes), state, constraint)
        await connection.rollback()


async def test_t_db_16_approval_status_cannot_be_set(
    engine_for: EngineFor, owner_engine: AsyncEngine, tenants: Tenants
) -> None:
    mine = tenants[0]
    logs = table("ai_logs")
    for role in TENANT_LOGINS:
        async with engine_for(role).connect() as connection:
            await set_tenant(connection, mine.id, mine.admin)
            for statement in (
                update(logs).values(approval_status="approved"),
                insert(logs).values(**new_row(mine, "ai_logs", approval_status="approved")),
            ):
                error = await refused(connection, statement)
                assert sqlstate(error) == PERMISSION_DENIED, role
    # The second barrier holds even for the owner, who needs no grant.
    async with owner_engine.connect() as connection:
        await as_owner(connection)
        for value in ("approved", "pending", ""):
            change = update(logs).where(logs.c.organization_id == mine.id)
            await rejected(
                connection,
                change.values(approval_status=value),
                CHECK_VIOLATION,
                "ck_ai_logs__approval_unused",
            )
        await connection.rollback()


async def test_t_db_18_related_records(app_engine: AsyncEngine, tenants: Tenants) -> None:
    mine = tenants[0]
    nothing = dict.fromkeys(RELATED.values())
    ids = {
        "lead_id": mine.lead,
        "contact_id": mine.row("contacts")["id"],
        "customer_id": mine.customer,
        "opportunity_id": mine.row("opportunities")["id"],
    }
    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        for name in ("tasks", "activities"):
            target = table(name)
            for kind, column in RELATED.items():
                row = new_row(mine, name, **(nothing | {column: ids[column]}))
                created = insert(target).values(**row).returning(target.c.related_type)
                assert (await connection.execute(created)).scalar_one() == kind
            for first in ids:
                for second in ids:
                    if first < second:
                        pair = {first: ids[first], second: ids[second]}
                        row = new_row(mine, name, **(nothing | pair))
                        await rejected(
                            connection,
                            insert(target).values(**row),
                            CHECK_VIOLATION,
                            f"ck_{name}__one_related",
                        )
        # A task may stand alone; an activity may not.
        tasks, activities = table("tasks"), table("activities")
        alone = insert(tasks).values(**new_row(mine, "tasks", **nothing))
        created = alone.returning(tasks.c.related_type)
        assert (await connection.execute(created)).scalar_one() is None
        # PostgreSQL checks NOT NULL first: the generated ``related_type`` has no value.
        statement = insert(activities).values(**new_row(mine, "activities", **nothing))
        error = await refused(connection, statement)
        assert sqlstate(error) == NOT_NULL_VIOLATION
        assert '"related_type"' in str(error)
        await connection.rollback()


@pytest.mark.parametrize("role", TENANT_LOGINS)
async def test_t_db_26_tenant_code_cannot_enqueue_reserved_jobs(
    engine_for: EngineFor, tenants: Tenants, role: str
) -> None:
    mine = tenants[0]
    jobs = table("jobs")
    async with engine_for(role).connect() as connection:
        await set_tenant(connection, mine.id, mine.admin)
        without_organization = {"organization_id": None, "acting_user_id": None}
        for changes in (
            {"type": "maintenance.ai_log_retention"},
            {"type": "platform.health_rollup"} | without_organization,
            {"type": "leads.score"} | without_organization,
        ):
            statement = insert(jobs).values(**new_row(mine, "jobs", **changes))
            error = await refused(connection, statement)
            assert sqlstate(error) == PERMISSION_DENIED, changes
            assert "row-level security policy" in str(error), changes
        own = new_row(mine, "jobs", type="platform.health_rollup")
        await rejected(
            connection, insert(jobs).values(**own), CHECK_VIOLATION, "ck_jobs__platform_type"
        )
        await connection.execute(insert(jobs).values(**new_row(mine, "jobs")))
        await connection.rollback()
