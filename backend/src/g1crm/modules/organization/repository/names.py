"""Explicit constraint and index names of the organization tables (LLD v0.9).

Every composite foreign key, unique constraint, unique index and index is created with
exactly one of these names (LLD Section 2.1.2, 2.11.5: N-1 to N-3). The models use these
constants, and ``tests/test_organization_models.py`` compares them with the LLD text and
with the model metadata.

Sources:

- ``LLD_LITERAL``: written out in LLD Section 2.3.1 or 2.6.2.
- ``LLD_IMPLIED``: ``uq_pipeline_stages__org_lost``. Section 2.3.1 names the Won index
  and says "the same for ``lost``"; the name follows the 2.1.2 rule (decision of the
  Step 3C review). Report it if the LLD is revised.
- ``RULE_DERIVED``: composite foreign keys that Section 2.3.1 does not name; the 2.1.2
  rule gives ``fk_<table>__<referencing columns other than organization_id>``.

Checks are named by their rule (``CheckConstraint(..., name="<rule>")``); the full names
the LLD lists are in ``LLD_CHECKS``.
"""

from collections.abc import Mapping
from typing import Final

# organizations (LLD 2.3.1, 2.6.1, 2.6.2)
IX_ORGANIZATIONS__STATUS_DUE: Final = "ix_organizations__status_due"

# users (LLD 2.3.1)
UQ_USERS__ORG_ID_TEAM: Final = "uq_users__org_id_team"
IX_USERS__ORG_EMAIL: Final = "ix_users__org_email"
IX_USERS__ORG_TEAM: Final = "ix_users__org_team"
IX_USERS__ORG_ROLE_STATUS: Final = "ix_users__org_role_status"
FK_USERS__TEAM_ID: Final = "fk_users__team_id"
FK_USERS__INVITED_BY: Final = "fk_users__invited_by"

# teams (LLD 2.3.1)
UQ_TEAMS__ORG_NAME: Final = "uq_teams__org_name"
UQ_TEAMS__ORG_MANAGER: Final = "uq_teams__org_manager"
FK_TEAMS__MANAGER_MEMBERSHIP: Final = "fk_teams__manager_membership"
FK_TEAMS__CREATED_BY: Final = "fk_teams__created_by"

# pipeline_stages (LLD 2.3.1)
UQ_PIPELINE_STAGES__ORG_NAME: Final = "uq_pipeline_stages__org_name"
UQ_PIPELINE_STAGES__ORG_POSITION: Final = "uq_pipeline_stages__org_position"
UQ_PIPELINE_STAGES__ORG_ID_TYPE: Final = "uq_pipeline_stages__org_id_type"
UQ_PIPELINE_STAGES__ORG_WON: Final = "uq_pipeline_stages__org_won"
UQ_PIPELINE_STAGES__ORG_LOST: Final = "uq_pipeline_stages__org_lost"

LLD_LITERAL: Final[Mapping[str, frozenset[str]]] = {
    "organizations": frozenset({IX_ORGANIZATIONS__STATUS_DUE}),
    "users": frozenset(
        {UQ_USERS__ORG_ID_TEAM, IX_USERS__ORG_EMAIL, IX_USERS__ORG_TEAM, IX_USERS__ORG_ROLE_STATUS}
    ),
    "teams": frozenset({UQ_TEAMS__ORG_NAME, UQ_TEAMS__ORG_MANAGER, FK_TEAMS__MANAGER_MEMBERSHIP}),
    "pipeline_stages": frozenset(
        {
            UQ_PIPELINE_STAGES__ORG_NAME,
            UQ_PIPELINE_STAGES__ORG_POSITION,
            UQ_PIPELINE_STAGES__ORG_ID_TYPE,
            UQ_PIPELINE_STAGES__ORG_WON,
        }
    ),
}

LLD_IMPLIED: Final[Mapping[str, frozenset[str]]] = {
    "pipeline_stages": frozenset({UQ_PIPELINE_STAGES__ORG_LOST}),
}

RULE_DERIVED: Final[Mapping[str, frozenset[str]]] = {
    "users": frozenset({FK_USERS__TEAM_ID, FK_USERS__INVITED_BY}),
    "teams": frozenset({FK_TEAMS__CREATED_BY}),
}

# Check names written out in LLD Section 2.3.1.
LLD_CHECKS: Final[Mapping[str, frozenset[str]]] = {
    "organizations": frozenset(
        {"ck_organizations__suspended_reason", "ck_organizations__closing_due"}
    ),
    "users": frozenset({"ck_users__org_admin_no_team", "ck_users__deactivated_at"}),
}


def explicit_names(table: str) -> frozenset[str]:
    """Every explicit (non-generated) constraint and index name of ``table``."""
    return (
        LLD_LITERAL.get(table, frozenset())
        | LLD_IMPLIED.get(table, frozenset())
        | RULE_DERIVED.get(table, frozenset())
    )
