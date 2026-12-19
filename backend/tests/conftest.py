"""Shared test helpers.

Test layout:
- ``tests/test_*.py``: run everywhere, need no PostgreSQL server. Database behaviour is
  tested with mocks, or with the real driver against a closed port (no server).
- ``tests/integration/``: real PostgreSQL. Skipped unless ``G1CRM_RUN_DB_TESTS=1``.
"""

from typing import Any

from g1crm.shared.settings import Environment, Settings

# Placeholder values for mocked tests. No server is ever contacted with these.
FAKE_DB_PASSWORD = "fake-password-for-tests-only"
FAKE_DB_SETTINGS: dict[str, Any] = {
    "db_host": "db.invalid",
    "db_name": "g1crm_test",
    "db_user": "g1crm_test",
    "db_password": FAKE_DB_PASSWORD,
}


def make_settings(**overrides: Any) -> Settings:
    """Settings for unit tests: ignores the developer's .env file."""
    values: dict[str, Any] = {
        "environment": Environment.TEST,
        "demo_mode": False,
        "ai_enabled": False,
        **overrides,
    }
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]
