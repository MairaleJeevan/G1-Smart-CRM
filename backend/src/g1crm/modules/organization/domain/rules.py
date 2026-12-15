"""Rules for users, teams and pipeline stages (FRD §3.2, §3.4, ORG-02 to ORG-06, OPP-02).

Pure: no I/O. The services load and lock the records, then ask these functions.
"""

from collections.abc import Iterable, Sequence
from dataclasses import replace
from typing import Final
from uuid import UUID

from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.domain.records import StageRecord, TeamRecord, UserRecord
from g1crm.shared.context import Role, UserStatus
from g1crm.shared.errors import (
    DuplicateName,
    ErrorDetail,
    LastOrgAdmin,
    ManagesTeam,
    ProtectedStage,
    ValidationFailed,
)

TEAM_FIELD: Final = "body.team_id"


def invalid(field: str, code: str, message: str) -> ValidationFailed:
    return ValidationFailed(message, details=[ErrorDetail(field, code, message)])


def normalized(name: str) -> str:
    """As the generated ``name_normalized`` columns: ``lower(btrim(name))``."""
    return name.strip().lower()


def require_unique_name(
    name: str, others: Iterable[TeamRecord | StageRecord], *, exclude: UUID | None = None
) -> None:
    if any(o.id != exclude and normalized(o.name) == normalized(name) for o in others):
        raise DuplicateName(
            "This name is already used.",
            details=[ErrorDetail("body.name", "duplicate_name", "This name is already used.")],
        )


def require_other_active_admin(user: UserRecord, users: Iterable[UserRecord]) -> None:
    """ORG-03: the last active Org Admin is neither deactivated nor given another role."""
    if user.role is not Role.ORG_ADMIN or user.status is not UserStatus.ACTIVE:
        return
    if not any(
        u.id != user.id and u.role is Role.ORG_ADMIN and u.status is UserStatus.ACTIVE
        for u in users
    ):
        raise LastOrgAdmin("The organization needs at least one active Org Admin.")


def resolve_team(
    user: UserRecord,
    new_role: Role,
    *,
    team_sent: bool,
    team_id: UUID | None,
    managed: TeamRecord | None,
) -> UUID | None:
    """The user's team after an update (FRD §3.2).

    Org Admins have none. A Sales Manager's team is the one they manage, which only creating
    a team can give them. A new role that does not allow the current team clears it, unless
    the request itself asks for a team the role cannot have.
    """
    wanted = team_id if team_sent else user.team_id
    if managed is not None:
        if new_role is not Role.SALES_MANAGER or wanted != managed.id:
            raise ManagesTeam("This user manages a team.")
        return managed.id
    if new_role in (Role.ORG_ADMIN, Role.SALES_MANAGER):
        if team_sent and team_id is not None:
            raise invalid(TEAM_FIELD, "team_not_allowed", "This role cannot be given a team.")
        return None
    return wanted


def require_open_stage(stage: StageRecord) -> None:
    """OPP-02: Won and Lost are never removed."""
    if stage.type is not PipelineStageType.OPEN:
        raise ProtectedStage("The Won and Lost stages cannot be removed.")


def insert_stage(
    stages: Sequence[StageRecord], new: StageRecord, position: int | None
) -> list[StageRecord]:
    """Every stage in order with ``new`` at index ``position``, or just before Won."""
    if position is None:
        before_won = (i for i, s in enumerate(stages) if s.type is PipelineStageType.WON)
        position = next(before_won, len(stages))
    if position > len(stages):
        raise invalid("body.position", "out_of_range", "There is no such position.")
    return [*stages[:position], new, *stages[position:]]


def reordered(stages: Sequence[StageRecord], stage_ids: Sequence[UUID]) -> list[StageRecord]:
    """ORG-06: ``stage_ids`` must list every stage exactly once."""
    by_id = {s.id: s for s in stages}
    if len(stage_ids) != len(stages) or set(stage_ids) != set(by_id):
        raise invalid("body.stage_ids", "incomplete_order", "List every stage exactly once.")
    return [by_id[i] for i in stage_ids]


def renumbered(stages: Sequence[StageRecord]) -> list[StageRecord]:
    """Positions 0, 1, 2 and so on, in the given order."""
    return [replace(s, position=i) for i, s in enumerate(stages)]
