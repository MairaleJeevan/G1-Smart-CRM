"""Engine for the ``crm_auth`` login role (LLD 1.2, 2.5.1, 2.5.4; R-10).

Only ``g1crm.modules.identity.repository`` may import this module (contract C8).
``crm_auth`` has no table rights: it executes the pre-authentication lookup functions only.
Engine construction only; the ``auth`` function wrappers are built in F5.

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


def create_auth_engine(settings: Settings, credentials: DatabaseCredentials) -> AsyncEngine:
    return create_identity_engine(
        build_identity_url(settings, credentials), DbIdentity.AUTH, settings
    )
