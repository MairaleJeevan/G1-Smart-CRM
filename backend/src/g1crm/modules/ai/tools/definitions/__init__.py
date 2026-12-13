"""The ``tools-v1`` catalogue (LLD 6.8.2): 13 read-only tools. Changing a name, description
or argument schema is a new tool-set version (6.5.2, 6.8.6)."""

from g1crm.modules.ai.tools.definitions import customers, leads, reporting, sales, work
from g1crm.modules.ai.tools.registry import ToolRegistry

TOOLS_VERSION = "tools-v1"


def build_registry() -> ToolRegistry:
    return ToolRegistry(
        (*leads.TOOLS, *customers.TOOLS, *sales.TOOLS, *work.TOOLS, *reporting.TOOLS)
    )
