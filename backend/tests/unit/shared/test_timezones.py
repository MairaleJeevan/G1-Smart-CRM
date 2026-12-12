"""IANA time-zone data is available (the approved ``tzdata`` dependency; LLD 1.4 ZoneInfo)."""

import importlib.util
import zoneinfo

from g1crm.shared.context import Role
from tests.factories import CORRELATION_ID, FACTORY, org_snapshot, principal


def test_tzdata_is_installed_and_zones_resolve() -> None:
    assert importlib.util.find_spec("tzdata") is not None
    assert len(zoneinfo.available_timezones()) > 400
    assert str(zoneinfo.ZoneInfo("Asia/Kolkata")) == "Asia/Kolkata"


def test_the_factory_builds_real_named_zones() -> None:
    user = FACTORY.for_user(
        principal(Role.ORG_ADMIN, timezone="Asia/Kolkata"),
        frozenset(),
        None,
        org_snapshot(),
        CORRELATION_ID,
    )
    system = FACTORY.for_system_job(user.organization_id, org_snapshot(), frozenset(), "c")

    assert user.timezone == zoneinfo.ZoneInfo("Asia/Kolkata")
    assert system.timezone == zoneinfo.ZoneInfo("UTC")
