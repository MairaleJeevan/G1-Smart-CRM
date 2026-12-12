"""Engines per identity (LLD 1.2; R-10; roadmap 4.2). Engines are created, never connected."""

from typing import Any

import pytest
from pydantic import SecretStr

from g1crm.shared.db import engine as engine_module
from g1crm.shared.db.auth_engine import create_auth_engine
from g1crm.shared.db.engine import (
    APPLICATION_NAMES,
    DatabaseCredentials,
    DatabaseNotConfiguredError,
    DbIdentity,
    build_identity_url,
    create_engine,
)
from g1crm.shared.db.platform_engine import create_platform_engine
from tests.conftest import FAKE_DB_PASSWORD, FAKE_DB_SETTINGS, make_settings

CREDENTIAL_PASSWORD = "fake-identity-password-for-tests"


def credentials(user: str) -> DatabaseCredentials:
    return DatabaseCredentials(user=user, password=SecretStr(CREDENTIAL_PASSWORD))


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, dict[str, Any]]]:
    calls: list[tuple[Any, dict[str, Any]]] = []

    def fake_create_async_engine(url: Any, **kwargs: Any) -> object:
        calls.append((url, kwargs))
        return object()

    monkeypatch.setattr(engine_module, "create_async_engine", fake_create_async_engine)
    return calls


def test_identities_and_application_names() -> None:
    assert {i.value for i in DbIdentity} == {"crm_app", "crm_auth", "crm_platform"}
    assert APPLICATION_NAMES == {
        DbIdentity.APP: "g1crm-api",  # unchanged from F1
        DbIdentity.AUTH: "g1crm-api-auth",
        DbIdentity.PLATFORM: "g1crm-api-platform",
    }


@pytest.mark.parametrize(
    ("build", "identity", "user"),
    [
        (lambda s: create_engine(s), DbIdentity.APP, FAKE_DB_SETTINGS["db_user"]),
        (lambda s: create_auth_engine(s, credentials("crm_auth")), DbIdentity.AUTH, "crm_auth"),
        (
            lambda s: create_platform_engine(s, credentials("crm_platform")),
            DbIdentity.PLATFORM,
            "crm_platform",
        ),
    ],
)
def test_every_engine_hides_parameters_never_echoes_and_names_its_identity(
    captured: list[tuple[Any, dict[str, Any]]], build: Any, identity: DbIdentity, user: str
) -> None:
    build(make_settings(**FAKE_DB_SETTINGS))

    ((url, kwargs),) = captured
    assert kwargs["hide_parameters"] is True
    assert kwargs["echo"] is False
    assert (
        kwargs["connect_args"]["server_settings"]["application_name"]
        == (APPLICATION_NAMES[identity])
    )
    assert url.username == user
    assert url.host == FAKE_DB_SETTINGS["db_host"]


def test_identity_url_hides_the_password() -> None:
    url = build_identity_url(make_settings(**FAKE_DB_SETTINGS), credentials("crm_auth"))

    assert CREDENTIAL_PASSWORD not in str(url)
    assert FAKE_DB_PASSWORD not in str(url)
    assert url.drivername == "postgresql+asyncpg"


def test_identity_engine_needs_a_configured_server() -> None:
    with pytest.raises(DatabaseNotConfiguredError):
        build_identity_url(make_settings(), credentials("crm_auth"))


@pytest.mark.parametrize("user", ["postgres", "ROOT", "admin", "rdsadmin", "azure_superuser"])
def test_administrative_accounts_are_refused_for_every_identity(user: str) -> None:
    with pytest.raises(ValueError):
        credentials(user)


def test_empty_credentials_are_refused() -> None:
    with pytest.raises(ValueError):
        DatabaseCredentials(user="", password=SecretStr("x"))
    with pytest.raises(ValueError):
        DatabaseCredentials(user="crm_auth", password=SecretStr(""))


def test_credentials_repr_hides_the_password() -> None:
    assert CREDENTIAL_PASSWORD not in repr(credentials("crm_platform"))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("build", "user"),
    [
        (lambda s: create_engine(s), FAKE_DB_SETTINGS["db_user"]),
        (lambda s: create_auth_engine(s, credentials("crm_auth")), "crm_auth"),
        (lambda s: create_platform_engine(s, credentials("crm_platform")), "crm_platform"),
    ],
)
async def test_real_engines_are_created_without_connecting(build: Any, user: str) -> None:
    """application_name is checked on the captured arguments above (not readable here)."""
    engine = build(make_settings(**FAKE_DB_SETTINGS))
    try:
        assert engine.sync_engine.hide_parameters is True
        assert engine.sync_engine.echo is False
        assert engine.pool.checkedout() == 0  # nothing was connected
        assert engine.url.username == user
    finally:
        await engine.dispose()
