"""Scope application in SQL (LLD 1.7, 1.6; R-3; roadmap 4.2.7).

Compiled-statement inspection with the PostgreSQL dialect: no database and no mocked
database. The models use a scratch ``MetaData``, so nothing is registered on ``Base``.
"""

import uuid
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import DateTime, MetaData, Text, Uuid
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from g1crm.shared.db.base import NAMING_CONVENTION, TenantMixin
from g1crm.shared.db.scoped import (
    OrgRepository,
    ScopedRepository,
    ScopeRuleError,
    ScopeViolation,
    visibility_condition,
)
from g1crm.shared.errors import G1Error, PermissionDenied
from g1crm.shared.logging import render_exception
from g1crm.shared.visibility import (
    OrgScope,
    OrgScopePurpose,
    ScopeKind,
    ScopeRule,
    UndecidedVisibilityRule,
    VisibilityScope,
)

DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
ORG = uuid4()
ME = uuid4()
TEAMMATE = uuid4()


class ScratchBase(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Lead(TenantMixin, ScratchBase):
    __tablename__ = "leads"
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Customer(TenantMixin, ScratchBase):
    __tablename__ = "customers"
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Task(TenantMixin, ScratchBase):
    __tablename__ = "tasks"
    related_type: Mapped[str | None] = mapped_column(Text)
    related_owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)


class Activity(TenantMixin, ScratchBase):
    __tablename__ = "activities"
    related_type: Mapped[str | None] = mapped_column(Text)
    related_owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)


class Setting(TenantMixin, ScratchBase):
    __tablename__ = "settings"
    name: Mapped[str] = mapped_column(Text)


LEAD_RULE = ScopeRule("owner_id", True, None, None, None)
OWNED_RULE = ScopeRule("owner_id", False, None, None, None)
TASK_RULE = ScopeRule(None, False, "related_owner_id", "related_type", "assignee_id")
ACTIVITY_RULE = ScopeRule(None, False, "related_owner_id", "related_type", None)


class LeadRepository(ScopedRepository[Lead]):
    model = Lead
    rule = LEAD_RULE


class CustomerRepository(ScopedRepository[Customer]):
    model = Customer
    rule = OWNED_RULE


class TaskRepository(ScopedRepository[Task]):
    model = Task
    rule = TASK_RULE


class ActivityRepository(ScopedRepository[Activity]):
    model = Activity
    rule = ACTIVITY_RULE


class SettingRepository(OrgRepository[Setting]):
    model = Setting


class FakeSession:
    """Records statements and added objects; never executes anything."""

    def __init__(self, scalar: Any = None) -> None:
        self.statements: list[Any] = []
        self.added: list[Any] = []
        self._scalar = scalar

    async def execute(self, statement: Any, *args: Any) -> Any:
        self.statements.append(statement)
        scalar = self._scalar

        class Result:
            def scalar_one_or_none(self) -> Any:
                return scalar

            def scalar(self) -> Any:
                return scalar

            def scalars(self) -> Any:
                class Scalars:
                    def all(self) -> list[Any]:
                        return []

                return Scalars()

        return Result()

    def add(self, entity: Any) -> None:
        self.added.append(entity)


def scope(
    kind: ScopeKind,
    owners: frozenset[UUID] = frozenset(),
    *,
    unassigned: bool = False,
    read_only: bool = False,
    organization_id: UUID = ORG,
) -> VisibilityScope:
    return VisibilityScope(
        organization_id=organization_id,
        kind=kind,
        owner_ids=owners,
        include_unassigned_leads=unassigned,
        assignee_id=ME,
        read_only=read_only,
    )


def sql(statement: Any) -> str:
    return " ".join(
        str(statement.compile(dialect=DIALECT, compile_kwargs={"literal_binds": True})).split()
    )


def where(statement: Any) -> str:
    """The WHERE clause only (the SELECT list names every column)."""
    return sql(statement).split(" WHERE ", 1)[1]


def repo[R](cls: type[R], session: FakeSession | None = None) -> R:
    return cls(session or FakeSession())  # type: ignore[call-arg]


EXECUTIVE = scope(ScopeKind.OWNERS, frozenset({ME}), unassigned=True)
MANAGER = scope(ScopeKind.OWNERS, frozenset({ME, TEAMMATE}), unassigned=True)
TEAM_VIEWER = scope(ScopeKind.OWNERS, frozenset({TEAMMATE}), read_only=True)
ORG_SCOPE = scope(ScopeKind.ORGANIZATION)
EMPTY_VIEWER = scope(ScopeKind.NONE, read_only=True)


# ---------------------------------------------------------------- every query


@pytest.mark.parametrize(
    "repository", [LeadRepository, CustomerRepository, TaskRepository, ActivityRepository]
)
def test_every_select_filters_the_scope_organization(repository: type[Any]) -> None:
    text = sql(repo(repository)._select(ORG_SCOPE))

    assert f"organization_id = '{ORG}'" in text


def test_archived_rows_are_excluded_unless_asked() -> None:
    assert "archived_at IS NULL" in sql(repo(LeadRepository)._select(ORG_SCOPE))
    assert "archived_at" not in where(
        repo(LeadRepository)._select(ORG_SCOPE, include_archived=True)
    )


def test_organization_scope_adds_no_owner_condition() -> None:
    text = where(repo(LeadRepository)._select(ORG_SCOPE))

    assert "owner_id" not in text


# ---------------------------------------------------------------- owned records


def test_executive_sees_own_and_unassigned_leads() -> None:
    text = sql(repo(LeadRepository)._select(EXECUTIVE))

    assert f"leads.owner_id IN ('{ME}')" in text
    assert "leads.owner_id IS NULL" in text


def test_unassigned_is_only_for_lead_tables() -> None:
    text = sql(repo(CustomerRepository)._select(EXECUTIVE))

    assert f"customers.owner_id IN ('{ME}')" in text
    assert "IS NULL" not in text.replace("archived_at IS NULL", "")


def test_manager_sees_the_team() -> None:
    text = sql(repo(LeadRepository)._select(MANAGER))

    assert str(ME) in text and str(TEAMMATE) in text


def test_team_viewer_sees_no_unassigned_leads() -> None:
    text = sql(repo(LeadRepository)._select(TEAM_VIEWER))

    assert f"leads.owner_id IN ('{TEAMMATE}')" in text
    assert "leads.owner_id IS NULL" not in text


def test_empty_viewer_scope_matches_nothing_for_records() -> None:
    assert "false" in sql(repo(LeadRepository)._select(EMPTY_VIEWER))
    assert "false" in sql(repo(ActivityRepository)._select(EMPTY_VIEWER))


# ---------------------------------------------------------------- tasks and activities


def test_task_paths_1_and_2() -> None:
    text = sql(repo(TaskRepository)._select(EXECUTIVE))

    assert "tasks.related_type IS NOT NULL" in text
    assert f"tasks.related_owner_id IN ('{ME}')" in text
    assert "tasks.related_type = 'lead' AND tasks.related_owner_id IS NULL" in text
    assert f"tasks.assignee_id = '{ME}'" in text


def test_activities_never_use_assignment() -> None:
    text = sql(repo(ActivityRepository)._select(EXECUTIVE))

    assert "assignee" not in text
    assert f"activities.related_owner_id IN ('{ME}')" in text


def test_tasks_on_unassigned_leads_need_the_unassigned_flag() -> None:
    text = sql(repo(TaskRepository)._select(TEAM_VIEWER))

    assert "related_type = 'lead'" not in text


def test_rb03_pd7_task_query_for_an_empty_viewer_scope_is_refused() -> None:
    """RB-03/PD-7: same fail-closed refusal as F1; no query is built."""
    with pytest.raises(UndecidedVisibilityRule) as raised:
        repo(TaskRepository)._select(EMPTY_VIEWER)

    assert raised.value.decision == "RB-03/PD-7"


# ---------------------------------------------------------------- repository methods


@pytest.mark.asyncio
async def test_get_filters_scope_and_id() -> None:
    session = FakeSession()
    record_id = uuid4()

    await repo(LeadRepository, session).get(EXECUTIVE, record_id)

    text = sql(session.statements[0])
    assert f"leads.id = '{record_id}'" in text
    assert f"organization_id = '{ORG}'" in text


@pytest.mark.asyncio
async def test_exists_is_built_from_the_scoped_select() -> None:
    session = FakeSession(scalar=True)

    assert await repo(LeadRepository, session).exists(EXECUTIVE, uuid4()) is True
    assert "EXISTS" in sql(session.statements[0])
    assert f"leads.owner_id IN ('{ME}')" in sql(session.statements[0])


@pytest.mark.asyncio
async def test_get_many_without_ids_runs_no_query() -> None:
    session = FakeSession()

    assert await repo(LeadRepository, session).get_many(EXECUTIVE, []) == []
    assert session.statements == []


@pytest.mark.asyncio
async def test_add_accepts_an_entity_of_the_scope_organization() -> None:
    session = FakeSession()
    lead = Lead(organization_id=ORG, owner_id=ME)

    assert await repo(LeadRepository, session).add(EXECUTIVE, lead) is lead
    assert session.added == [lead]


@pytest.mark.asyncio
async def test_add_refuses_an_entity_of_another_organization() -> None:
    session = FakeSession()

    with pytest.raises(ScopeViolation):
        await repo(LeadRepository, session).add(EXECUTIVE, Lead(organization_id=uuid4()))
    with pytest.raises(ScopeViolation):
        await repo(LeadRepository, session).add(EXECUTIVE, Lead(organization_id=None))
    assert session.added == []


@pytest.mark.asyncio
async def test_a_cross_organization_add_reveals_no_entity_data() -> None:
    """Refused before ``session.add``; the error and its log form carry no record data."""
    session = FakeSession()
    other_org, owner = uuid4(), uuid4()
    lead = Lead(organization_id=other_org, owner_id=owner)

    with pytest.raises(ScopeViolation) as raised:
        await repo(LeadRepository, session).add(EXECUTIVE, lead)

    assert session.added == []
    error = raised.value
    assert not isinstance(error, G1Error)  # unexpected error: generic 500, no message to client
    assert error.args == ("The entity belongs to another organization.",)
    rendered = render_exception(error)
    assert rendered is not None
    as_text = repr(rendered.as_dict()) + str(error)
    for value in (other_org, owner, ORG, ME):
        assert str(value) not in as_text
    assert rendered.type == "ScopeViolation" and rendered.code is None


@pytest.mark.asyncio
async def test_add_refuses_a_read_only_scope() -> None:
    session = FakeSession()

    with pytest.raises(PermissionDenied):
        await repo(LeadRepository, session).add(TEAM_VIEWER, Lead(organization_id=ORG))
    assert session.added == []


@pytest.mark.asyncio
async def test_add_refuses_an_entity_of_another_model() -> None:
    with pytest.raises(ScopeViolation):
        await repo(LeadRepository).add(EXECUTIVE, Customer(organization_id=ORG))  # type: ignore[arg-type]


def test_record_queries_refuse_an_org_scope_and_org_queries_a_visibility_scope() -> None:
    org_scope = OrgScope(ORG, OrgScopePurpose.ORGANIZATION_CONFIG)

    with pytest.raises(ScopeViolation):
        repo(LeadRepository)._select(org_scope)  # type: ignore[arg-type]
    with pytest.raises(ScopeViolation):
        repo(SettingRepository)._select(EXECUTIVE)  # type: ignore[arg-type]
    assert f"settings.organization_id = '{ORG}'" in sql(repo(SettingRepository)._select(org_scope))


# ---------------------------------------------------------------- rule checks


def test_a_rule_naming_a_missing_column_is_refused_at_class_creation() -> None:
    with pytest.raises(ScopeRuleError):

        class Broken(ScopedRepository[Setting]):
            model = Setting
            rule = OWNED_RULE  # settings has no owner_id


def test_a_rule_mapping_no_visibility_is_refused() -> None:
    with pytest.raises(ScopeRuleError):
        visibility_condition(Setting, ScopeRule(None, False, None, None, None), EXECUTIVE)


def test_repositories_take_a_session_and_never_commit() -> None:
    assert not hasattr(ScopedRepository, "commit")
    assert not hasattr(OrgRepository, "commit")
    session: Any = FakeSession()
    assert repo(LeadRepository, session)._session is session
    assert isinstance(AsyncSession, type)
