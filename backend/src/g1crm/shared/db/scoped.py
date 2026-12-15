"""Scoped repository bases and scope application in SQL (LLD 1.7, 1.6; R-3).

Every query of a CRM record table starts from ``ScopedRepository._select(scope)``, which
always adds ``organization_id = scope.organization_id``, ``archived_at IS NULL`` (unless
asked), and the ``ScopeRule`` conditions for the scope. ``OrgRepository._select(scope)``
does the same for an ``OrgScope``. Row-level security filters again in the database
(defence in depth, HLD 6.1).

``visibility_condition`` is the SQL form of the predicates in ``g1crm.shared.visibility``:

- owned records: ``owner IN scope.owner_ids``, or an unassigned lead where the table's
  owner NULL means "unassigned lead" and the scope includes them (VIS-03 to VIS-05);
- tasks: path 1 (related record visible) or path 2 (``assignee_id = scope.assignee_id``);
- activities: path 3 (related record only; never through assignment).

The RB-03 / PD-7 case is refused exactly as in F1: building a task query for a scope of
kind ``NONE`` raises ``UndecidedVisibilityRule``. Whether the Viewer's assigned tasks are
included is undecided, so no query is built.

``OrgScopePurpose.LINKED_RECORD_LABEL`` and ``LINKED_RECORD_INTEGRITY`` never open a record
query: ``OrgRepository._select`` refuses them. They reach the database only through
``label_of`` (one ID, the declared ``label_columns``) and ``_holds`` (a yes or no).

Public methods take ``scope`` as the first parameter with no default (T-ARCH-07).
Repositories never commit.
"""

from collections.abc import Sequence
from typing import Any, ClassVar, Final
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, false, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from g1crm.shared.db.base import TenantMixin
from g1crm.shared.errors import PermissionDenied
from g1crm.shared.records import LinkedLabel
from g1crm.shared.visibility import (
    LEAD_RELATED_TYPE,
    LINKED_PURPOSES,
    RB03_PD7,
    OrgScope,
    OrgScopePurpose,
    ScopeKind,
    ScopeRule,
    UndecidedVisibilityRule,
    VisibilityScope,
)

_READ_ONLY_MESSAGE: Final = "This action is not allowed."


class ScopeViolation(RuntimeError):
    """An entity or scope that does not belong to the query (a programming error)."""


class ScopeRuleError(TypeError):
    """A ``ScopeRule`` that does not fit its model."""


def require_purpose(scope: OrgScope, purpose: OrgScopePurpose) -> None:
    """Refuse any scope but an ``OrgScope`` opened for exactly ``purpose``."""
    if not isinstance(scope, OrgScope) or scope.purpose is not purpose:
        raise ScopeViolation(f"This query needs OrgScopePurpose.{purpose.name}.")


def write_updated_at(row: Any) -> None:
    """Send ``updated_at`` with the UPDATE even if it did not change. Two changes in one clock
    tick have the same time; ``onupdate`` would then store the transaction time instead, and
    the ``expected_updated_at`` given to the client would be stale at once (LLD 3.9.1)."""
    flag_modified(row, "updated_at")


def _column(model: type[Any], name: str) -> ColumnElement[Any]:
    table = model.__table__
    if name not in table.columns:
        raise ScopeRuleError(f"{model.__name__} has no column {name!r}.")
    column: ColumnElement[Any] = getattr(model, name)
    return column


def check_rule(model: type[Any], rule: ScopeRule) -> None:
    """Refuse a rule that names missing columns or maps no visibility at all."""
    for name in (
        rule.owner_column,
        rule.related_owner_column,
        rule.related_type_column,
        rule.assignee_column,
    ):
        if name is not None:
            _column(model, name)
    if rule.owner_column is None and rule.related_owner_column is None:
        raise ScopeRuleError("A scope rule needs an owner or a related-owner column.")
    if (rule.related_owner_column is None) != (rule.related_type_column is None):
        raise ScopeRuleError("Related owner and related type columns go together.")
    if rule.unassigned_is_lead and rule.owner_column is None:
        raise ScopeRuleError("unassigned_is_lead needs an owner column.")


def _related_visible(model: type[Any], rule: ScopeRule, scope: VisibilityScope) -> Any:
    if rule.related_owner_column is None or rule.related_type_column is None:
        raise ScopeRuleError("Related owner and related type columns go together.")
    owner = _column(model, rule.related_owner_column)
    related_type = _column(model, rule.related_type_column)
    conditions: list[Any] = [owner.in_(sorted(scope.owner_ids))]
    if scope.include_unassigned_leads:
        conditions.append(and_(related_type == LEAD_RELATED_TYPE, owner.is_(None)))
    return or_(*conditions)


def visibility_condition(model: type[Any], rule: ScopeRule, scope: VisibilityScope) -> Any:
    """The record-visibility condition of ``rule`` under ``scope`` (no organization filter)."""
    check_rule(model, rule)
    if scope.kind is ScopeKind.ORGANIZATION:
        return true()
    if scope.kind is ScopeKind.NONE:
        if rule.assignee_column is not None:
            raise UndecidedVisibilityRule(RB03_PD7)
        return false()

    if rule.owner_column is not None:  # owned records (leads, customers, contacts, ...)
        owner = _column(model, rule.owner_column)
        conditions: list[Any] = [owner.in_(sorted(scope.owner_ids))]
        if rule.unassigned_is_lead and scope.include_unassigned_leads:
            conditions.append(owner.is_(None))
        return or_(*conditions)

    if rule.related_type_column is None:
        raise ScopeRuleError("A scope rule needs an owner or a related-owner column.")
    if rule.assignee_column is None:  # activities: path 3 only
        return _related_visible(model, rule, scope)

    related_type = _column(model, rule.related_type_column)  # tasks: paths 1 and 2
    paths: list[Any] = [and_(related_type.is_not(None), _related_visible(model, rule, scope))]
    if scope.assignee_id is not None:
        paths.append(_column(model, rule.assignee_column) == scope.assignee_id)
    return or_(*paths)


class ScopedRepository[ModelT: TenantMixin]:
    """Base for repositories of CRM record tables. Every read requires a VisibilityScope."""

    model: ClassVar[type[Any]]
    rule: ClassVar[ScopeRule]

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "model" in cls.__dict__ or "rule" in cls.__dict__:
            check_rule(cls.model, cls.rule)

    def _check_scope(self, scope: VisibilityScope) -> None:
        if not isinstance(scope, VisibilityScope):
            raise ScopeViolation("A record query needs a VisibilityScope.")

    def _select(
        self, scope: VisibilityScope, *, include_archived: bool = False
    ) -> Select[tuple[ModelT]]:
        """Organization, archive state and the ScopeRule conditions. Every query starts here."""
        self._check_scope(scope)
        model = self.model
        statement: Select[tuple[ModelT]] = select(model).where(
            model.organization_id == scope.organization_id
        )
        if not include_archived and "archived_at" in model.__table__.columns:
            statement = statement.where(model.archived_at.is_(None))
        return statement.where(visibility_condition(model, self.rule, scope))

    async def get(
        self,
        scope: VisibilityScope,
        id: UUID,
        *,
        include_archived: bool = False,
        for_update: bool = False,
        for_share: bool = False,
    ) -> ModelT | None:
        """``for_update`` locks a row that will change, ``for_share`` a row that is being linked:
        until commit, and re-read (LLD 2.7.1, 3.9.1)."""
        statement = self._select(scope, include_archived=include_archived).where(
            self.model.id == id
        )
        if for_update or for_share:
            statement = await self._locking(statement, share=not for_update)
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def _locking(
        self, statement: Select[tuple[ModelT]], *, share: bool = False
    ) -> Select[tuple[ModelT]]:
        """``FOR UPDATE`` or ``FOR SHARE`` over the newest row versions. Pending changes are
        sent first, so the re-read cannot overwrite them."""
        await self._session.flush()
        return statement.with_for_update(read=share).execution_options(populate_existing=True)

    async def lock_many(
        self, scope: VisibilityScope, ids: Sequence[UUID], *, include_archived: bool = False
    ) -> list[ModelT]:
        """Lock the visible rows among ``ids`` in one statement, in ascending ID order. A row
        that left the scope while this waited is not locked and not returned (LLD 3.8.7)."""
        wanted = sorted(set(ids))
        if not wanted:
            self._check_scope(scope)
            return []
        return await self.lock_where(
            scope, self.model.id.in_(wanted), include_archived=include_archived
        )

    async def lock_where(
        self,
        scope: VisibilityScope,
        *conditions: ColumnElement[bool],
        include_archived: bool = False,
    ) -> list[ModelT]:
        """``lock_many`` for the visible rows that meet every condition."""
        statement = await self._locking(
            self._select(scope, include_archived=include_archived)
            .where(*conditions)
            .order_by(self.model.id)
        )
        result = await self._session.execute(statement)
        return list(result.scalars().all())

    async def get_many(self, scope: VisibilityScope, ids: Sequence[UUID]) -> list[ModelT]:
        wanted = sorted(set(ids))
        if not wanted:
            self._check_scope(scope)
            return []
        result = await self._session.execute(self._select(scope).where(self.model.id.in_(wanted)))
        return list(result.scalars().all())

    async def exists(self, scope: VisibilityScope, id: UUID) -> bool:
        statement = select(self._select(scope).where(self.model.id == id).exists())
        result = await self._session.execute(statement)
        return bool(result.scalar())

    async def add(self, scope: VisibilityScope, entity: ModelT) -> ModelT:
        """Checks entity.organization_id == scope.organization_id; refuses read_only scopes."""
        self._check_scope(scope)
        if scope.read_only:
            raise PermissionDenied(_READ_ONLY_MESSAGE)
        if not isinstance(entity, self.model):
            raise ScopeViolation("The entity is not of this repository's model.")
        if entity.organization_id != scope.organization_id:
            raise ScopeViolation("The entity belongs to another organization.")
        self._session.add(entity)
        return entity


class OrgRepository[ModelT: TenantMixin]:
    """Base for organization-wide tables (config, audit, usage) and justified exceptions."""

    model: ClassVar[type[Any]]
    # The display name of a record, for ``label_of``. Empty: the table has no label lookup.
    label_columns: ClassVar[tuple[str, ...]] = ()

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _select(self, scope: OrgScope) -> Select[tuple[ModelT]]:
        if not isinstance(scope, OrgScope):
            raise ScopeViolation("An organization-wide query needs an OrgScope.")
        if scope.purpose in LINKED_PURPOSES:
            raise ScopeViolation("A linked-record purpose never returns records.")
        statement: Select[tuple[ModelT]] = select(self.model).where(
            self.model.organization_id == scope.organization_id
        )
        return statement

    async def label_of(self, scope: OrgScope, id: UUID) -> LinkedLabel | None:
        """VIS-09: the display name of one record, whoever may see it. Nothing else is read."""
        require_purpose(scope, OrgScopePurpose.LINKED_RECORD_LABEL)
        if not self.label_columns:
            raise ScopeViolation(f"{self.model.__name__} has no label lookup.")
        names = [_column(self.model, name) for name in self.label_columns]
        result = await self._session.execute(
            select(self.model.id, self.model.archived_at.is_not(None), *names).where(
                self.model.organization_id == scope.organization_id, self.model.id == id
            )
        )
        row = result.one_or_none()
        return LinkedLabel(row[0], " ".join(row[2:]), row[1]) if row is not None else None

    async def _holds(
        self, scope: OrgScope, *conditions: ColumnElement[bool], for_share: bool = False
    ) -> bool:
        """Whether a record of the organization meets every condition. Never which one.
        ``for_share`` locks that record, so that a yes stays true until commit; the conditions
        are evaluated again after a wait. Use it with a condition on the ID (LLD 3.9.1)."""
        require_purpose(scope, OrgScopePurpose.LINKED_RECORD_INTEGRITY)
        if not conditions:
            raise ScopeViolation("An integrity check needs a condition.")
        matching = select(self.model.id).where(
            self.model.organization_id == scope.organization_id, *conditions
        )
        if for_share:
            await self._session.flush()
            matching = matching.with_for_update(read=True)
        result = await self._session.execute(select(matching.exists()))
        return bool(result.scalar())
