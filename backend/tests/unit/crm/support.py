"""Shared fixtures for the CRM service tests: the real demo wiring and seed data, a fixed
clock and contexts for each role (built through ContextFactory, ``tests.factories``)."""

from datetime import UTC, datetime
from uuid import UUID

from g1crm.api.demo import DemoServices, build_demo_services
from g1crm.api.demo_data import (
    ADMIN,
    FATIMA,
    KARAN,
    ORG,
    PRIYA,
    RAHUL,
    SNEHA,
    TEAM_NORTH,
    TEAM_WEST,
    VIKRAM,
)
from g1crm.shared.context import RequestContext, Role, ViewerScope
from tests.factories import user_context

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
NORTH = frozenset({VIKRAM, PRIYA, RAHUL})
WEST = frozenset({SNEHA, KARAN, FATIMA})


class FixedClock:
    def __init__(self, now: datetime = NOW) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


def services(now: datetime = NOW) -> DemoServices:
    return build_demo_services(FixedClock(now))


def ctx(
    role: Role, user: UUID, team: UUID | None = None, members: frozenset[UUID] = frozenset()
) -> RequestContext:
    return user_context(
        role,
        user_id=user,
        organization_id=ORG,
        team_id=team,
        team_member_ids=members,
        viewer_scope=ViewerScope.ORGANIZATION if role is Role.VIEWER else None,
    )


ADMIN_CTX = ctx(Role.ORG_ADMIN, ADMIN)
MANAGER_CTX = ctx(Role.SALES_MANAGER, VIKRAM, TEAM_NORTH, NORTH)
WEST_MANAGER_CTX = ctx(Role.SALES_MANAGER, SNEHA, TEAM_WEST, WEST)
PRIYA_CTX = ctx(Role.SALES_EXECUTIVE, PRIYA, TEAM_NORTH)
RAHUL_CTX = ctx(Role.SALES_EXECUTIVE, RAHUL, TEAM_NORTH)
VIEWER_CTX = ctx(Role.VIEWER, UUID("00000000-0000-4000-8000-0000000000aa"))
