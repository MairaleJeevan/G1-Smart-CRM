"""The public CRM services the AI module reads through (C3, C7): never a repository."""

from dataclasses import dataclass

from g1crm.modules.customers.service import ContactService, CustomerService
from g1crm.modules.leads.service import LeadService
from g1crm.modules.organization.service import PipelineService, UserDirectory
from g1crm.modules.reporting.service import ReportingService
from g1crm.modules.sales.service import OpportunityService
from g1crm.modules.work.service import ActivityService, TaskService


@dataclass(frozen=True, slots=True)
class CrmServices:
    leads: LeadService
    customers: CustomerService
    contacts: ContactService
    opportunities: OpportunityService
    tasks: TaskService
    activities: ActivityService
    reporting: ReportingService
    directory: UserDirectory
    pipeline: PipelineService
