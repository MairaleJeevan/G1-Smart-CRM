"""Public package of the leads module: the only one other modules may import (LLD 1.2).

``impl`` is not re-exported: it is imported only by composition roots.
"""

from g1crm.modules.leads.domain.status import LeadSource, LeadStatus
from g1crm.modules.leads.service.dtos import (
    Assignment,
    LeadCreate,
    LeadFilter,
    LeadStatusCounts,
    LeadSummary,
    LeadView,
    StatusChange,
    UserRef,
)
from g1crm.modules.leads.service.interface import LeadService, OwnerDirectory

__all__ = [
    "Assignment",
    "LeadCreate",
    "LeadFilter",
    "LeadService",
    "LeadSource",
    "LeadStatus",
    "LeadStatusCounts",
    "LeadSummary",
    "LeadView",
    "OwnerDirectory",
    "StatusChange",
    "UserRef",
]
