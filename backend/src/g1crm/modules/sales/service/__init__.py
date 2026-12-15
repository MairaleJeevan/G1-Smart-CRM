"""Public package of the sales module (LLD 1.2): the only one other modules may import.

UI "Deals" are LLD opportunities.
"""

from g1crm.modules.sales.service.dtos import (
    OPPORTUNITY_SORTS,
    CountValue,
    DealStatus,
    OpportunityAssign,
    OpportunityCreate,
    OpportunityFilter,
    OpportunitySummary,
    OpportunityUpdate,
    OpportunityView,
    OwnerSales,
    PipelineColumn,
    PipelineSummary,
    SalesMetrics,
    StageMove,
)
from g1crm.modules.sales.service.events import OpportunityOwnerChanged
from g1crm.modules.sales.service.interface import LeadReferencePort, OpportunityService

__all__ = [
    "OPPORTUNITY_SORTS",
    "CountValue",
    "DealStatus",
    "LeadReferencePort",
    "OpportunityAssign",
    "OpportunityCreate",
    "OpportunityFilter",
    "OpportunityOwnerChanged",
    "OpportunityService",
    "OpportunitySummary",
    "OpportunityUpdate",
    "OpportunityView",
    "OwnerSales",
    "PipelineColumn",
    "PipelineSummary",
    "SalesMetrics",
    "StageMove",
]
