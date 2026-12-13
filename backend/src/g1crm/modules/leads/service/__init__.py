"""Public package of the leads module: the only one other modules may import (LLD 1.2).

``impl`` is not re-exported: it is imported only by composition roots.
"""

from g1crm.modules.leads.domain.status import DecisionMaker, LeadSource, LeadStatus, LeadTimeline
from g1crm.modules.leads.service.dtos import (
    LEAD_SORTS,
    Assignment,
    ContactAction,
    ConversionContact,
    ConversionCustomer,
    ConversionOpportunity,
    ConversionRequest,
    ConversionResult,
    CustomerAction,
    LeadCreate,
    LeadDuplicateCheck,
    LeadFilter,
    LeadMetrics,
    LeadStatusCounts,
    LeadSummary,
    LeadUpdate,
    LeadView,
    SourceRow,
    StatusChange,
)
from g1crm.modules.leads.service.interface import LeadService
from g1crm.shared.records import UserRef

__all__ = [
    "LEAD_SORTS",
    "Assignment",
    "ContactAction",
    "ConversionContact",
    "ConversionCustomer",
    "ConversionOpportunity",
    "ConversionRequest",
    "ConversionResult",
    "CustomerAction",
    "DecisionMaker",
    "LeadCreate",
    "LeadDuplicateCheck",
    "LeadFilter",
    "LeadMetrics",
    "LeadService",
    "LeadSource",
    "LeadStatus",
    "LeadStatusCounts",
    "LeadSummary",
    "LeadTimeline",
    "LeadUpdate",
    "LeadView",
    "SourceRow",
    "StatusChange",
    "UserRef",
]
