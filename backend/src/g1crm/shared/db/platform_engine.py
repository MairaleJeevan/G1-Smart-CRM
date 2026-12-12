"""Engine for the ``crm_platform`` login role (LLD 1.2, 2.5.1; R-10).

Only ``g1crm.modules.platform.repository`` may import this module (contract C8; X-6: the
composition root builds the platform port with a ``crm_platform`` unit of work).
``crm_platform`` has platform-schema rights only and no CRM tables (PLAT-06).

Credentials are passed in by the composition root. The settings that hold them are not
named yet (RB-02), so none is read here.
"""

from sqlalchemy.ext.asyncio import AsyncEngine

from g1crm.shared.db.engine import (
    DatabaseCredentials,
    DbIdentity,
    build_identity_url,
    create_identity_engine,
)
from g1crm.shared.settings import Settings


def create_platform_engine(settings: Settings, credentials: DatabaseCredentials) -> AsyncEngine:
    return create_identity_engine(
        build_identity_url(settings, credentials), DbIdentity.PLATFORM, settings
    )
