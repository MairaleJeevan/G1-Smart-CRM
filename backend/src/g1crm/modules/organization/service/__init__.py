"""Public package of the organization module (LLD 1.2): the only one other modules may import."""

from g1crm.modules.organization.service.dtos import (
    AssignPurpose,
    OrganizationSummary,
    OrganizationView,
    PipelineStageType,
    StageView,
    TeamDetail,
    TeamView,
    UserSummary,
    UserView,
)
from g1crm.modules.organization.service.interface import (
    OrganizationService,
    PipelineService,
    TeamService,
    UserDirectory,
)
from g1crm.modules.organization.service.ownership import resolve_creation_owner

__all__ = [
    "AssignPurpose",
    "OrganizationService",
    "OrganizationSummary",
    "OrganizationView",
    "PipelineService",
    "PipelineStageType",
    "StageView",
    "TeamDetail",
    "TeamService",
    "TeamView",
    "UserDirectory",
    "UserSummary",
    "UserView",
    "resolve_creation_owner",
]
