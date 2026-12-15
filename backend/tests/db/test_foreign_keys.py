"""T-DB-03: no composite foreign key can point at a row of another organization.

Every composite key of every tenant table, inserted and updated as ``crm_app``. The row is
otherwise valid, and the error must name the key, so no other rule can pass the test for it.
"""

from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import ForeignKeyConstraint, Table, insert, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from tests.db.support import Tenants, new_row, rows
from tests.integration.shared.db.support import (
    FOREIGN_KEY_VIOLATION,
    PERMISSION_DENIED,
    REAL_POSTGRES,
    T0,
    TENANT_TABLES,
    Tenant,
    set_tenant,
    sqlstate,
    table,
)

pytestmark = [*REAL_POSTGRES, pytest.mark.asyncio]


def composite_keys() -> dict[str, ForeignKeyConstraint]:
    return {
        str(constraint.name): constraint
        for name in TENANT_TABLES
        for constraint in table(name).foreign_key_constraints
        if len(constraint.elements) > 1
    }


KEYS = composite_keys()


def reference(constraint: ForeignKeyConstraint) -> str:
    """The referencing column that names the other row."""
    return next(c for c in constraint.column_keys if c not in ("organization_id", "id"))


def siblings(constraint: ForeignKeyConstraint) -> set[str]:
    """Keys of the same table over the same reference: PostgreSQL may report any of them."""
    return {
        name
        for name, other in KEYS.items()
        if other.table is constraint.table and reference(constraint) in other.column_keys
    }


def foreign_id(target: Table, other: Tenant) -> UUID:
    """The other tenant's row: users are the manager, whom every user rule accepts."""
    value: UUID = other.manager if target.name == "users" else other.row(target.name)["id"]
    if target.name == "pipeline_stages":
        value = other.open_stage
    return value


def other_rules(name: str, mine: Tenant) -> dict[str, Any]:
    """Values the table's CHECK constraints need for this key to be reached."""
    closed = {"stage_id": mine.won_stage, "stage_type": "won", "closed_at": T0}
    values: dict[str, dict[str, Any]] = {
        "fk_users__team_id": {"role": "sales_executive"},
        "fk_tasks__related_owner_id": {"lead_id": mine.lead},
        "fk_activities__contact_id": {"lead_id": None},
        "fk_activities__customer_id": {"lead_id": None},
        "fk_activities__opportunity_id": {"lead_id": None},
        "fk_opportunities__owner_at_close_id": closed,
    }
    return values.get(name, {})


async def attempt(connection: AsyncConnection, statement: Any) -> DBAPIError:
    """Run ``statement`` and its deferred checks in a savepoint; it must fail."""
    with pytest.raises(DBAPIError) as caught:
        async with connection.begin_nested():
            await connection.execute(statement)
            await connection.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    return caught.value


async def test_the_list_is_every_composite_key_of_the_database(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as connection:
        found = await rows(
            connection,
            "SELECT conname::text, cardinality(conkey) > 1, confrelid::regclass::text "
            "FROM pg_constraint WHERE contype = 'f' "
            "AND connamespace = 'public'::regnamespace",
        )
    assert {name for name, composite, _ in found if composite} == set(KEYS)
    # Checklist 2.13 item 3: the only single-column keys are those to the organization.
    assert {target for _, composite, target in found if not composite} == {"organizations"}


@pytest.mark.parametrize("name", sorted(KEYS))
async def test_t_db_03_a_key_cannot_cross_organizations(
    app_engine: AsyncEngine, tenants: Tenants, name: str
) -> None:
    mine, other = tenants
    constraint = KEYS[name]
    target = constraint.table
    column = reference(constraint)
    values = other_rules(name, mine) | {
        column: foreign_id(constraint.elements[0].column.table, other)
    }
    unique = {"name": "South", "manager_id": mine.executive} if target.name == "teams" else {}
    # A conversation may only be written by its user; let the foreign user be that user.
    user = values[column] if target.name == "ai_conversations" else mine.admin

    async with app_engine.connect() as connection:
        await set_tenant(connection, mine.id, user)
        row = new_row(mine, target.name, **(unique | values))
        error = await attempt(connection, insert(target).values(**row))
        assert sqlstate(error) == FOREIGN_KEY_VIOLATION, str(error)
        assert any(f'"{key}"' in str(error) for key in siblings(constraint)), str(error)

        await set_tenant(connection, mine.id, mine.admin)
        [(updatable,)] = await rows(
            connection,
            "SELECT has_column_privilege(CAST(:target AS text), CAST(:column AS text), 'UPDATE')",
            target=f"public.{target.name}",
            column=column,
        )
        statement = (
            update(target).values(**values).where(target.c.id == mine.row(target.name)["id"])
        )
        error = await attempt(connection, statement)
        if updatable:
            assert sqlstate(error) == FOREIGN_KEY_VIOLATION, str(error)
            assert any(f'"{key}"' in str(error) for key in siblings(constraint)), str(error)
        else:
            assert sqlstate(error) == PERMISSION_DENIED, str(error)
