"""Per-role database login settings (RB-02, approved 2026-12-14). Needs NO PostgreSQL server.

Six user/password pairs, one per LLD 2.5.1 login role, next to the unchanged local
development pair. Nothing here connects; values are placeholders.
"""

from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from g1crm.shared.settings import DB_IDENTITY_SETTING_PREFIXES, Environment, Settings
from tests.conftest import FAKE_DB_SETTINGS, make_settings

# The exact approved names (RB-02). Role -> (user setting, password setting).
APPROVED: dict[str, tuple[str, str]] = {
    "crm_migrate": ("G1CRM_DB_MIGRATE_USER", "G1CRM_DB_MIGRATE_PASSWORD"),
    "crm_app": ("G1CRM_DB_APP_USER", "G1CRM_DB_APP_PASSWORD"),
    "crm_auth": ("G1CRM_DB_AUTH_USER", "G1CRM_DB_AUTH_PASSWORD"),
    "crm_platform": ("G1CRM_DB_PLATFORM_USER", "G1CRM_DB_PLATFORM_PASSWORD"),
    "crm_worker": ("G1CRM_DB_WORKER_USER", "G1CRM_DB_WORKER_PASSWORD"),
    "crm_scheduler": ("G1CRM_DB_SCHEDULER_USER", "G1CRM_DB_SCHEDULER_PASSWORD"),
}
ROLES = list(APPROVED)
SECRET = "fake-role-password-do-not-echo"
SERVER: dict[str, Any] = {"db_host": "db.invalid", "db_name": "g1crm_throwaway_test"}


def pair(
    role: str, user: str | None = "login_user", password: str | None = SECRET
) -> dict[str, Any]:
    prefix = DB_IDENTITY_SETTING_PREFIXES[role]
    values: dict[str, Any] = {}
    if user is not None:
        values[f"{prefix}_user"] = user
    if password is not None:
        values[f"{prefix}_password"] = password
    return values


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """No G1CRM_DB_* variable from the developer's shell."""
    import os

    for name in list(os.environ):
        if name.upper().startswith("G1CRM_DB_"):
            monkeypatch.delenv(name)
    return monkeypatch


# --------------------------------------------------------------------------- names


def test_exactly_the_six_approved_roles_have_settings() -> None:
    assert set(DB_IDENTITY_SETTING_PREFIXES) == set(APPROVED)


def test_no_other_database_credential_settings_exist() -> None:
    """Only the six approved pairs plus the unchanged development pair."""
    credential_fields = {
        name
        for name in Settings.model_fields
        if name.startswith("db_") and name.endswith(("_user", "_password"))
    }
    expected = {"db_user", "db_password"} | {
        f"{prefix}_{part}"
        for prefix in DB_IDENTITY_SETTING_PREFIXES.values()
        for part in ("user", "password")
    }
    assert credential_fields == expected
    assert len(expected) == 14


@pytest.mark.parametrize("role", ROLES)
def test_each_pair_is_read_from_its_approved_environment_variables(
    clean_env: pytest.MonkeyPatch, role: str
) -> None:
    user_var, password_var = APPROVED[role]
    clean_env.setenv("G1CRM_DB_HOST", "db.invalid")
    clean_env.setenv("G1CRM_DB_NAME", "g1crm_throwaway_test")
    clean_env.setenv(user_var, f"{role}_login")
    clean_env.setenv(password_var, SECRET)

    settings = Settings(_env_file=None, environment=Environment.TEST)

    login = settings.db_login(role)
    assert login is not None
    assert login[0] == f"{role}_login"
    assert isinstance(login[1], SecretStr)
    assert login[1].get_secret_value() == SECRET
    others = [other for other in ROLES if other != role]
    assert all(settings.db_login(other) is None for other in others)


# --------------------------------------------------------------------------- defaults


def test_defaults_configure_no_login() -> None:
    settings = make_settings()

    assert all(settings.db_login(role) is None for role in ROLES)
    assert settings.migration_role_configured is False
    assert settings.database_configured is False


def test_an_unknown_role_is_a_programming_error() -> None:
    with pytest.raises(KeyError):
        make_settings().db_login("crm_owner")


# --------------------------------------------------------------------------- valid


@pytest.mark.parametrize("role", ROLES)
def test_one_role_pair_with_the_shared_server_settings_is_valid(role: str) -> None:
    settings = make_settings(**SERVER, **pair(role))

    assert settings.db_login(role) is not None
    # A per-role-only configuration is not the API's development connection.
    assert settings.database_configured is False
    assert settings.migration_role_configured is (role == "crm_migrate")


def test_all_pairs_and_the_development_pair_can_coexist() -> None:
    values: dict[str, Any] = {**FAKE_DB_SETTINGS}
    for role in ROLES:
        values.update(pair(role, user=f"{role}_login"))

    settings = make_settings(**values)

    assert settings.database_configured is True
    assert settings.migration_role_configured is True
    for role in ROLES:
        login = settings.db_login(role)
        assert login is not None and login[0] == f"{role}_login"


def test_development_configuration_behaves_as_before() -> None:
    settings = make_settings(**FAKE_DB_SETTINGS)

    assert settings.database_configured is True
    assert settings.migration_role_configured is False
    assert all(settings.db_login(role) is None for role in ROLES)


# --------------------------------------------------------------------------- invalid


@pytest.mark.parametrize("role", ROLES)
def test_a_user_without_its_password_is_refused(role: str) -> None:
    with pytest.raises(ValidationError) as info:
        make_settings(**SERVER, **pair(role, password=None))

    assert APPROVED[role][1] in str(info.value)


@pytest.mark.parametrize("role", ROLES)
def test_a_password_without_its_user_is_refused_without_echoing_it(role: str) -> None:
    with pytest.raises(ValidationError) as info:
        make_settings(**SERVER, **pair(role, user=None))

    message = str(info.value)
    assert APPROVED[role][0] in message
    assert SECRET not in message


@pytest.mark.parametrize("role", ROLES)
def test_a_pair_needs_the_shared_host_and_name(role: str) -> None:
    with pytest.raises(ValidationError) as info:
        make_settings(**pair(role))

    message = str(info.value)
    assert "G1CRM_DB_HOST" in message
    assert "G1CRM_DB_NAME" in message
    assert SECRET not in message


def test_host_and_name_without_any_login_still_name_the_development_pair() -> None:
    with pytest.raises(ValidationError) as info:
        make_settings(**SERVER)

    message = str(info.value)
    assert "G1CRM_DB_USER" in message
    assert "G1CRM_DB_PASSWORD" in message


@pytest.mark.parametrize("role", ROLES)
def test_an_empty_password_is_refused(role: str) -> None:
    with pytest.raises(ValidationError, match=APPROVED[role][1]):
        make_settings(**SERVER, **pair(role, password=""))


@pytest.mark.parametrize("role", ROLES)
def test_an_empty_user_is_refused(role: str) -> None:
    with pytest.raises(ValidationError) as info:
        make_settings(**SERVER, **pair(role, user=""))

    assert SECRET not in str(info.value)


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("user", ["postgres", "ROOT", "rdsadmin"])
def test_an_administrative_account_is_refused(role: str, user: str) -> None:
    with pytest.raises(ValidationError, match="dedicated application account") as info:
        make_settings(**SERVER, **pair(role, user=user))

    assert APPROVED[role][0] in str(info.value)


@pytest.mark.parametrize("role", ROLES)
def test_a_wrong_type_is_refused_without_echoing_it(role: str) -> None:
    with pytest.raises(ValidationError) as info:
        make_settings(**SERVER, **pair(role, user=["not", "a", "string"]))  # type: ignore[arg-type]

    assert APPROVED[role][0].removeprefix("G1CRM_").lower() in str(info.value)
    assert SECRET not in str(info.value)


# --------------------------------------------------------------------------- secrecy


def test_no_password_appears_in_repr_or_str() -> None:
    values: dict[str, Any] = {**SERVER}
    for role in ROLES:
        values.update(pair(role))

    settings = make_settings(**values)

    assert SECRET not in repr(settings)
    assert SECRET not in str(settings)
    assert SECRET not in str(settings.model_dump())
