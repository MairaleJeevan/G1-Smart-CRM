import pytest
from scripts import seed_demo


def test_demo_password_accepts_configured_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("G1CRM_DEMO_PASSWORD", "placeholder-password-1")
    password, generated = seed_demo.demo_password()

    assert password == "placeholder-password-1"
    assert generated is False


@pytest.mark.parametrize(
    "password",
    [
        "short1A",
        "onlyletterslong",
        "12345678901",
    ],
)
def test_demo_password_rejects_invalid_password(
    monkeypatch: pytest.MonkeyPatch, password: str
) -> None:
    monkeypatch.setenv("G1CRM_DEMO_PASSWORD", password)

    with pytest.raises(SystemExit):
        seed_demo.demo_password()


def test_demo_password_generates_password_when_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("G1CRM_DEMO_PASSWORD", raising=False)

    password, generated = seed_demo.demo_password()

    assert generated is True
    assert len(password) >= 10
    assert any(character.isalpha() for character in password)
    assert any(character.isdigit() for character in password)


def test_demo_users_have_expected_emails_and_roles() -> None:
    from uuid import uuid4

    organization_id = uuid4()
    team_id = uuid4()

    users = seed_demo.users(organization_id, team_id)

    assert [user["email"] for user in users] == [
        "admin@lotuspeak.example",
        "manager@lotuspeak.example",
        "eshan@lotuspeak.example",
        "priya@lotuspeak.example",
        "viewer@lotuspeak.example",
    ]
    assert [user["role"] for user in users] == [
        "org_admin",
        "sales_manager",
        "sales_executive",
        "sales_executive",
        "viewer",
    ]
    assert all(user["organization_id"] == organization_id for user in users)
