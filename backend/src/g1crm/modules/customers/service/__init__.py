"""Public package of the customers module (LLD 1.2): the only one other modules may import."""

from g1crm.modules.customers.domain.records import CompanySize
from g1crm.modules.customers.service.dtos import (
    CONTACT_SORTS,
    CUSTOMER_SORTS,
    ContactAssign,
    ContactCreate,
    ContactFilter,
    ContactPoint,
    ContactSummary,
    ContactUpdate,
    ContactView,
    CustomerAssign,
    CustomerCreate,
    CustomerDuplicateCheck,
    CustomerFilter,
    CustomerSummary,
    CustomerUpdate,
    CustomerView,
    DuplicateCheck,
)
from g1crm.modules.customers.service.events import ContactOwnerChanged, CustomerOwnerChanged
from g1crm.modules.customers.service.interface import (
    ContactService,
    CustomerService,
    LeadDuplicatePort,
    OpenOpportunityPort,
)

__all__ = [
    "CONTACT_SORTS",
    "CUSTOMER_SORTS",
    "CompanySize",
    "ContactAssign",
    "ContactCreate",
    "ContactFilter",
    "ContactOwnerChanged",
    "ContactPoint",
    "ContactService",
    "ContactSummary",
    "ContactUpdate",
    "ContactView",
    "CustomerAssign",
    "CustomerCreate",
    "CustomerDuplicateCheck",
    "CustomerFilter",
    "CustomerOwnerChanged",
    "CustomerService",
    "CustomerSummary",
    "CustomerUpdate",
    "CustomerView",
    "DuplicateCheck",
    "LeadDuplicatePort",
    "OpenOpportunityPort",
]
