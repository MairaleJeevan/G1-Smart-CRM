"""Public package of the reporting module (LLD 1.2). Read-only: no repository (R-6)."""

from g1crm.modules.reporting.service.dtos import (
    PERFORMANCE_SORTS,
    DashboardView,
    LeadReport,
    OwnershipSummary,
    PerformanceReport,
    PerformanceRow,
    PipelineReport,
    RangeName,
)
from g1crm.modules.reporting.service.interface import ReportingService

__all__ = [
    "PERFORMANCE_SORTS",
    "DashboardView",
    "LeadReport",
    "OwnershipSummary",
    "PerformanceReport",
    "PerformanceRow",
    "PipelineReport",
    "RangeName",
    "ReportingService",
]
