"""Organization-module value sets not used by the shared contexts (LLD Section 2.1.7).

``Role``, ``ViewerScope``, ``OrganizationStatus`` and ``UserStatus`` are in
``g1crm.shared.context`` (LLD Section 1.4).
"""

from enum import StrEnum


class PipelineStageType(StrEnum):
    """``pipeline_stages.type`` (LLD 2.3.1). Never updated after creation (OPP-02)."""

    OPEN = "open"
    WON = "won"
    LOST = "lost"
