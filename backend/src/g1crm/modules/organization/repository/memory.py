"""In-memory user directory, teams and pipeline stages. **Demo only**.

Read-only in the demo: user and team management needs authentication (invitations,
sessions; FRD AUTH-09, ORG-02), which is blocked until F4b/F5.
"""

from collections.abc import Iterable

from g1crm.modules.organization.domain.records import StageRecord, TeamRecord, UserRecord
from g1crm.shared.inmemory import InMemoryTable


class OrganizationTables:
    def __init__(
        self,
        users: Iterable[UserRecord],
        teams: Iterable[TeamRecord],
        stages: Iterable[StageRecord],
    ) -> None:
        self.users = InMemoryTable(users)
        self.teams = InMemoryTable(teams)
        self.stages = InMemoryTable(stages)
