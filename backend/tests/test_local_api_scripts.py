"""The local start-up scripts: ``start-local-api.ps1``, ``check_local_api.py`` and
``verify_local_api.py``. No database and no running API is contacted.

The launcher runs for real in Windows PowerShell, from a temporary copy of ``scripts`` beside a
``.env`` full of values that must never arrive, and with the same kind of values in the parent
environment. The driver dot-sources it and replaces only the password prompt, the port check
and what the two child processes run: they record their environment instead of connecting.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

import httpx
import pytest
from scripts import check_local_api, verify_local_api

from g1crm.shared.settings import Environment
from tests.conftest import make_settings

SCRIPTS: Final = Path(__file__).resolve().parents[1] / "scripts"
LAUNCHER: Final = SCRIPTS / "start-local-api.ps1"
POWERSHELL: Final = shutil.which("powershell.exe")
THROWAWAY: Final = "g1crm_f3a_throwaway_20261214"
DEVELOPMENT: Final = "g1_smart_crm_dev"
APP_PASSWORD: Final = "fake app pass\"word' $x `n é"  # quoting must not matter
AUTH_PASSWORD: Final = "fake-auth-password"
CLAUDE_KEY: Final = "fake-claude-key-$x `n"  # quoting must not matter
REFUSED: Final = {
    "G1CRM_DB_NAME": DEVELOPMENT,
    "G1CRM_DB_USER": "g1crm_dev",
    "G1CRM_DB_PASSWORD": "inherited-development-secret",
    "G1CRM_DB_MIGRATE_USER": "crm_migrate",
    "G1CRM_DB_MIGRATE_PASSWORD": "inherited-migration-secret",
    "G1CRM_DEMO_MODE": "true",
    "G1CRM_AI_ENABLED": "true",
    "G1CRM_ANTHROPIC_API_KEY": "inherited-ai-secret",
}
windows_only = pytest.mark.skipif(POWERSHELL is None, reason="needs Windows PowerShell 5.1")

# argv: output file, exit code. Reads the settings exactly as the API would.
RECORDER: Final = """
import json, os, sys
from g1crm.shared.settings import Settings
s = Settings()
json.dump({"env": dict(os.environ), "argv": sys.argv, "name": s.db_name, "user": s.db_user,
           "migrate": s.db_login("crm_migrate") is not None, "ai": s.ai_enabled,
           "demo": s.demo_mode, "provider": s.ai_provider,
           "ollama": s.ollama_base_url}, open(sys.argv[1], "w"))
sys.exit(int(sys.argv[2]))
"""

DRIVER: Final = """
. "$PSScriptRoot\\backend\\scripts\\start-local-api.ps1"
$PythonPath = $env:TEST_PYTHON
$out = $PSScriptRoot
function Read-Host {
    param([string]$Prompt, [switch]$AsSecureString)
    if (-not $AsSecureString) { throw 'the prompt is not hidden' }
    $value = if ($Prompt -match 'crm_auth') { $env:TEST_AUTH }
        elseif ($Prompt -match 'Anthropic') { $env:TEST_KEY } else { $env:TEST_APP }
    if ($value -eq 'NULL') { return $null }
    $secure = New-Object System.Security.SecureString
    if ($value) { foreach ($c in $value.ToCharArray()) { $secure.AppendChar($c) } }
    return $secure
}
function Test-PortInUse { param([int]$Port) return $false }
function Get-OllamaProblem { return $null }
function Get-CheckArguments { return "`"$out\\recorder.py`" `"$out\\check.json`" $env:TEST_CHECK" }
function Get-ApiArguments { return "`"$out\\recorder.py`" `"$out\\api.json`" 7" }
__OVERRIDES__
try { $code = Start-LocalApi } catch { Write-Host "ERROR: $($_.Exception.Message)"; exit 1 }
if ($env:G1CRM_DB_PASSWORD -ne 'inherited-development-secret') { Write-Host 'PARENT CHANGED' }
exit $code
"""


class Launcher:
    def __init__(self, root: Path) -> None:
        self.root = root / "folder with spaces"
        (self.root / "backend" / "src").mkdir(parents=True)
        (self.root / "backend" / "scripts").mkdir()
        for name in ("start-local-api.ps1", "check_local_api.py"):
            shutil.copy(SCRIPTS / name, self.root / "backend" / "scripts")
        self.dotenv = self.root / "backend" / ".env"
        self.dotenv.write_text("".join(f"{k}={v}\n" for k, v in REFUSED.items()))
        (self.root / "recorder.py").write_text(RECORDER)

    def run(
        self,
        app: str = APP_PASSWORD,
        auth: str = AUTH_PASSWORD,
        *,
        check_exit: int = 0,
        overrides: str = "",
        key: str = CLAUDE_KEY,
    ) -> "subprocess.CompletedProcess[str]":
        driver = self.root / "driver.ps1"
        driver.write_text(DRIVER.replace("__OVERRIDES__", overrides), encoding="ascii")
        environment = {
            **os.environ,
            **REFUSED,
            "PGPASSWORD": "inherited-pg-secret",
            "UVICORN_ENV_FILE": str(self.dotenv),
            "TEST_PYTHON": sys.executable,
            "TEST_APP": app,
            "TEST_AUTH": auth,
            "TEST_KEY": key,
            "ANTHROPIC_API_KEY": "inherited-anthropic-secret",
            "ANTHROPIC_BASE_URL": "http://inherited.example",
            "TEST_CHECK": str(check_exit),
        }
        assert POWERSHELL is not None
        return subprocess.run(  # noqa: S603 - a fixed program and a file of this test
            [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(driver)],
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=120,
            check=False,
        )

    def recorded(self, name: str) -> dict[str, Any] | None:
        path = self.root / f"{name}.json"
        return json.loads(path.read_text()) if path.exists() else None


@pytest.fixture
def launcher(tmp_path: Path) -> Launcher:
    return Launcher(tmp_path)


# ------------------------------------------------------------------------- the launcher


@windows_only
def test_the_api_gets_only_its_own_settings_and_its_exit_code_is_kept(launcher: Launcher) -> None:
    before = launcher.dotenv.read_bytes()

    result = launcher.run()

    assert result.returncode == 7, result.stdout + result.stderr
    api, check = launcher.recorded("api"), launcher.recorded("check")
    assert api is not None and check is not None
    given = {k: v for k, v in api["env"].items() if k.startswith(("G1CRM_", "PG", "UVICORN_"))}
    key = given.pop("G1CRM_JWT_SIGNING_KEY")
    assert given == {
        "G1CRM_ENVIRONMENT": "development",
        "G1CRM_DEBUG": "false",
        "G1CRM_DEMO_MODE": "false",
        "G1CRM_AI_ENABLED": "false",
        "G1CRM_DB_HOST": "127.0.0.1",
        "G1CRM_DB_PORT": "5432",
        "G1CRM_DB_NAME": THROWAWAY,
        "G1CRM_DB_USER": "crm_app",
        "G1CRM_DB_PASSWORD": APP_PASSWORD,
        "G1CRM_DB_AUTH_USER": "crm_auth",
        "G1CRM_DB_AUTH_PASSWORD": AUTH_PASSWORD,
    }
    assert len(key) == 64
    assert check["env"]["G1CRM_JWT_SIGNING_KEY"] == key  # what was checked is what runs
    # As the application reads them: neither .env nor the parent environment got through.
    assert (api["name"], api["user"]) == (THROWAWAY, "crm_app")
    assert (api["migrate"], api["ai"], api["demo"]) == (False, False, False)

    output = result.stdout + result.stderr
    for secret in (APP_PASSWORD, AUTH_PASSWORD, key, *REFUSED.values()):
        if secret not in ("true", "crm_migrate"):
            assert secret not in output
            assert secret not in " ".join(api["argv"])
    assert "PARENT CHANGED" not in output
    assert launcher.dotenv.read_bytes() == before


@windows_only
def test_ollama_ai_adds_only_the_local_provider(launcher: Launcher) -> None:
    result = launcher.run(overrides="$OllamaAI = $true")

    assert result.returncode == 7, result.stdout + result.stderr
    api = launcher.recorded("api")
    assert api is not None
    given = {k: v for k, v in api["env"].items() if k.startswith(("G1CRM_AI", "G1CRM_OLLAMA"))}
    assert given == {
        "G1CRM_AI_ENABLED": "true",
        "G1CRM_AI_PROVIDER": "ollama",
        "G1CRM_OLLAMA_BASE_URL": "http://127.0.0.1:11434",
        "G1CRM_OLLAMA_MODEL": "qwen3:4b",
    }
    assert (api["ai"], api["provider"], api["demo"]) == (True, "ollama", False)
    assert (api["name"], api["user"], api["migrate"]) == (THROWAWAY, "crm_app", False)
    assert "ANTHROPIC_API_KEY" not in api["env"] and "G1CRM_ANTHROPIC_API_KEY" not in api["env"]
    assert "AI on: local Ollama qwen3:4b" in result.stdout


@windows_only
def test_claude_ai_puts_the_prompted_key_only_into_the_child_environment(
    launcher: Launcher,
) -> None:
    result = launcher.run(overrides="$ClaudeAI = $true")

    assert result.returncode == 7, result.stdout + result.stderr
    api, check = launcher.recorded("api"), launcher.recorded("check")
    assert api is not None and check is not None
    given = {k: v for k, v in api["env"].items() if k.startswith(("G1CRM_AI", "G1CRM_OLLAMA"))}
    assert given == {"G1CRM_AI_ENABLED": "true", "G1CRM_AI_PROVIDER": "claude"}
    assert api["env"]["G1CRM_ANTHROPIC_API_KEY"] == CLAUDE_KEY  # not the inherited one
    assert check["env"]["G1CRM_ANTHROPIC_API_KEY"] == CLAUDE_KEY
    assert not [name for name in api["env"] if name.startswith("ANTHROPIC_")]
    assert (api["ai"], api["provider"], api["demo"]) == (True, "claude", False)
    assert (api["name"], api["user"], api["migrate"]) == (THROWAWAY, "crm_app", False)
    output = result.stdout + result.stderr
    assert CLAUDE_KEY not in output
    assert CLAUDE_KEY not in " ".join(api["argv"]) + " ".join(check["argv"])
    assert "AI on: Claude" in result.stdout
    assert "PARENT CHANGED" not in output


@windows_only
@pytest.mark.parametrize(
    ("key", "message"),
    [("", "No API key was entered for Claude"), ("\x16", "Claude contains a control character")],
)
def test_claude_ai_without_a_usable_key_stops_the_start(
    launcher: Launcher, key: str, message: str
) -> None:
    result = launcher.run(overrides="$ClaudeAI = $true", key=key)

    assert result.returncode == 1
    assert message in result.stdout
    assert launcher.recorded("check") is None and launcher.recorded("api") is None


@windows_only
def test_claude_and_ollama_together_stop_before_any_prompt(launcher: Launcher) -> None:
    result = launcher.run("", "", overrides="$ClaudeAI = $true\n$OllamaAI = $true", key="")

    assert result.returncode == 1
    assert "Choose -ClaudeAI or -OllamaAI, not both" in result.stdout
    assert launcher.recorded("check") is None and launcher.recorded("api") is None


@windows_only
@pytest.mark.parametrize(
    ("switches", "mode"),
    [("", "off"), ("$OllamaAI = $true", "ollama"), ("$ClaudeAI = $true", "claude")],
)
def test_the_check_is_told_which_ai_mode_to_expect(
    tmp_path: Path, switches: str, mode: str
) -> None:
    probe = tmp_path / "probe.ps1"
    probe.write_text(
        f'. "{LAUNCHER}"\n{switches}\nWrite-Output (Get-CheckArguments)', encoding="ascii"
    )
    assert POWERSHELL is not None
    result = subprocess.run(  # noqa: S603 - a fixed program and a file of this test
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(probe)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().endswith(f'check_local_api.py" --ai {mode}')


@windows_only
def test_ollama_ai_stops_before_any_prompt_without_the_model(launcher: Launcher) -> None:
    missing = "function Get-OllamaProblem { return 'The Ollama model qwen3:4b is not installed.' }"

    result = launcher.run("", "", overrides=f"$OllamaAI = $true\n{missing}")

    assert result.returncode == 1
    assert "qwen3:4b is not installed" in result.stdout
    assert launcher.recorded("check") is None and launcher.recorded("api") is None


@windows_only
def test_without_ollama_ai_ollama_is_never_contacted(launcher: Launcher) -> None:
    result = launcher.run(overrides="function Get-OllamaProblem { throw 'contacted' }")

    assert result.returncode == 7, result.stdout + result.stderr
    api = launcher.recorded("api")
    assert api is not None and api["ai"] is False
    assert "AI off, demo mode off" in result.stdout


@windows_only
@pytest.mark.parametrize(
    ("app", "auth", "message"),
    [
        ("", AUTH_PASSWORD, "No password was entered for crm_app"),
        ("NULL", AUTH_PASSWORD, "No password was entered for crm_app"),
        (APP_PASSWORD, "", "No password was entered for crm_auth"),
        ("\x16", AUTH_PASSWORD, "crm_app contains a control character"),
    ],
)
def test_a_missing_or_mispasted_password_stops_the_start(
    launcher: Launcher, app: str, auth: str, message: str
) -> None:
    result = launcher.run(app, auth)

    assert result.returncode == 1
    assert message in result.stdout
    assert launcher.recorded("check") is None and launcher.recorded("api") is None


@windows_only
def test_a_failed_key_generation_stops_the_start(launcher: Launcher) -> None:
    broken = "$PythonPath = Join-Path $env:SystemRoot 'System32\\where.exe'"

    result = launcher.run(overrides=broken)

    assert result.returncode == 1
    assert "signing key could not be generated" in result.stdout
    assert launcher.recorded("check") is None and launcher.recorded("api") is None


@windows_only
def test_a_failed_check_stops_the_start(launcher: Launcher) -> None:
    result = launcher.run(check_exit=1)

    assert result.returncode == 1
    assert "The checks failed" in result.stdout
    assert launcher.recorded("check") is not None and launcher.recorded("api") is None


@windows_only
def test_check_only_never_starts_the_api(launcher: Launcher) -> None:
    result = launcher.run(overrides="$CheckOnly = $true")

    assert result.returncode == 0
    assert launcher.recorded("check") is not None and launcher.recorded("api") is None


@windows_only
@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ("function Test-PortInUse { param([int]$Port) return $true }", "Port 8000 is already"),
        ("Set-Content (Join-Path $SourceRoot '.env') 'X=1'", "There is a .env file"),
        ("$PythonPath = 'C:\\missing\\python.exe'", "Python was not found"),
    ],
)
def test_a_missing_prerequisite_stops_before_any_prompt(
    launcher: Launcher, overrides: str, message: str
) -> None:
    result = launcher.run("", "", overrides=overrides)

    assert result.returncode == 1
    assert message in result.stdout


def test_the_launcher_starts_the_real_factory_on_the_loopback_address_only() -> None:
    source = LAUNCHER.read_bytes().decode("ascii")  # PowerShell 5.1 misreads UTF-8 without BOM

    assert "-m uvicorn --factory g1crm.api.app:create_app --host $ApiHost --port $ApiPort" in source
    assert "$ApiHost = '127.0.0.1'" in source and "$ApiPort = 8000" in source
    assert f"$DatabaseName = '{THROWAWAY}'" in source
    assert DEVELOPMENT not in source and "G1CRM_DB_MIGRATE" not in source


# ------------------------------------------------------------------ the settings check

GOOD: Final[dict[str, Any]] = {
    "environment": Environment.DEVELOPMENT,
    "db_host": "127.0.0.1",
    "db_name": THROWAWAY,
    "db_user": "crm_app",
    "db_password": "fake",
    "db_auth_user": "crm_auth",
    "db_auth_password": "fake",
    "jwt_signing_key": "placeholder-signing-key-of-at-least-32-chars",
}


def test_the_launchers_settings_are_accepted() -> None:
    assert check_local_api.APPROVED_DATABASE == THROWAWAY
    assert check_local_api.settings_problems(make_settings(**GOOD)) == []


def test_local_ollama_ai_is_accepted() -> None:
    ollama = make_settings(**GOOD, ai_enabled=True, ai_provider="ollama")

    assert check_local_api.settings_problems(ollama, "ollama") == []


def test_claude_ai_is_accepted_only_with_a_key_and_when_asked_for() -> None:
    claude = make_settings(**GOOD, ai_enabled=True, ai_provider="claude", anthropic_api_key="k")

    assert check_local_api.settings_problems(claude, "claude") == []
    assert check_local_api.settings_problems(claude, "off") != []
    assert check_local_api.settings_problems(claude, "ollama") != []


@pytest.mark.parametrize(
    ("mode", "change"),
    [
        ("off", {"ai_enabled": True, "ai_provider": "ollama"}),
        ("ollama", {}),
        ("ollama", {"ai_enabled": True, "ai_provider": "claude"}),
        ("ollama", {"ai_enabled": True, "ai_provider": "ollama", "anthropic_api_key": "k"}),
        ("claude", {}),
        ("claude", {"ai_enabled": True, "ai_provider": "claude"}),
        ("claude", {"ai_enabled": True, "ai_provider": "ollama", "anthropic_api_key": "k"}),
        ("claude", {"ai_provider": "claude", "anthropic_api_key": "k"}),
    ],
)
def test_ai_settings_must_match_the_requested_mode(
    mode: str, change: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def connect(*_: object) -> list[str]:
        raise AssertionError("refused settings must never reach a connection")

    monkeypatch.setattr(check_local_api, "Settings", lambda: make_settings(**{**GOOD, **change}))
    monkeypatch.setattr(check_local_api, "login_problems", connect)

    assert check_local_api.main(["--ai", mode]) == 1


def test_an_unknown_ai_mode_is_refused() -> None:
    with pytest.raises(SystemExit):
        check_local_api.main(["--ai", "openai"])


@pytest.mark.parametrize(
    "change",
    [
        {"db_name": DEVELOPMENT},
        {"db_host": "db.example.com"},
        {"db_port": 6432},
        {"db_user": "crm_migrate"},
        {"db_auth_user": "crm_app"},
        {"db_auth_user": None, "db_auth_password": None},
        {"db_migrate_user": "crm_migrate", "db_migrate_password": "fake"},
        {"jwt_signing_key": None},
        {"ai_enabled": True},
        {"ai_enabled": True, "ai_provider": "claude"},
        {"ai_enabled": True, "ai_provider": "ollama", "anthropic_api_key": "fake"},
        {"anthropic_api_key": "fake"},
        {"demo_mode": True},
        {"environment": Environment.PRODUCTION},
    ],
)
def test_any_other_setting_is_refused_without_connecting(
    change: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def connect(*_: object) -> list[str]:
        raise AssertionError("refused settings must never reach a connection")

    monkeypatch.setattr(check_local_api, "Settings", lambda: make_settings(**{**GOOD, **change}))
    monkeypatch.setattr(check_local_api, "login_problems", connect)

    assert check_local_api.main() == 1
    assert "CHECK FAILED" in capsys.readouterr().out


class _Result:
    def __init__(self, value: Any) -> None:
        self.value = value

    def scalar_one(self) -> Any:
        return self.value

    def one(self) -> Any:
        return self.value


class _Engine:
    """Answers the two fixed reads, or fails to connect."""

    def __init__(self, user: str, database: str, comment: str | None, error: Any = None) -> None:
        self.answers = [_Result(user), _Result((database, comment))]
        self.error, self.disposed = error, False

    def connect(self) -> "_Engine":
        return self

    async def __aenter__(self) -> "_Engine":
        if self.error is not None:
            raise self.error
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def execute(self, _: object) -> _Result:
        return self.answers.pop(0)

    async def dispose(self) -> None:
        self.disposed = True


class _RefusedPassword(Exception):
    sqlstate = "28P01"


MARKER: Final = "g1crm-bootstrap v1: created by ops/db/bootstrap_roles.sql"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("engine", "expected"),
    [
        (_Engine("crm_app", THROWAWAY, MARKER), None),
        (_Engine("postgres", THROWAWAY, MARKER), "unexpected login"),
        (_Engine("crm_app", "another_database", MARKER), "unexpected login or database"),
        (_Engine("crm_app", THROWAWAY, None), "provenance marker"),
        (_Engine("crm_app", DEVELOPMENT, MARKER), "development or system database"),
        (_Engine("", "", None, _RefusedPassword("secret detail")), "refused the password"),
        (_Engine("", "", None, ConnectionRefusedError("secret detail")), "not reachable"),
    ],
)
async def test_each_login_must_reach_the_marked_database(
    engine: _Engine, expected: str | None
) -> None:
    problem = await check_local_api.login_problem(engine, "crm_app")  # type: ignore[arg-type]

    assert engine.disposed
    if expected is None:
        assert problem is None
    else:
        assert problem is not None and expected in problem and "secret detail" not in problem


# ----------------------------------------------------------------- the account checks


class FakeApi:
    """The answers the real API gives, from its route tests."""

    def __init__(self, *, open_reports: bool = False, accepts: str = "right") -> None:
        self.open_reports, self.accepts = open_reports, accepts
        self.role: str | None = None
        self.sign_ins = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, headers = request.url.path, request.headers
        if path in ("/health", "/health/db"):
            return httpx.Response(200)
        if path.startswith("/demo"):
            return httpx.Response(404)
        if path == "/api/v1/auth/login":
            self.sign_ins += 1
            body = json.loads(request.content)
            if body["password"] != self.accepts:
                return httpx.Response(401)
            self.role = dict(verify_local_api.ACCOUNTS)[body["email"]]
            return self._session()
        if path == "/api/v1/auth/refresh":
            sent = headers.get("cookie", "")
            if headers.get("x-csrf-token") != "csrf" or "__Secure-g1_refresh=r" not in sent:
                return httpx.Response(403)
            return self._session()
        if headers.get("authorization") != "Bearer token" or self.role is None:
            return httpx.Response(401)
        if path == "/api/v1/auth/logout":
            self.role = None
            return httpx.Response(204)
        allowed = verify_local_api.ROLE_ROUTES.get(path)
        if allowed is not None and self.role not in allowed and not self.open_reports:
            return httpx.Response(403)
        return httpx.Response(200, json={"data": {"role": self.role}})

    @staticmethod
    def _session() -> httpx.Response:
        cookies = [
            ("set-cookie", f"{n}={v}; Secure; Path=/")
            for n, v in (("__Secure-g1_refresh", "r"), ("__Host-g1_csrf", "csrf"))
        ]
        return httpx.Response(200, headers=cookies, json={"data": {"access_token": "token"}})


def verify(api: FakeApi, entered: str = "right") -> int:
    with httpx.Client(transport=httpx.MockTransport(api), base_url="http://127.0.0.1") as client:
        return verify_local_api.run(client, entered)


def test_all_five_accounts_are_checked() -> None:
    api = FakeApi()
    assert verify(api) == 0
    assert api.sign_ins == 5


def test_a_missing_role_check_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    assert verify(FakeApi(open_reports=True)) == 4  # two executives; the viewer on both routes
    assert "FAIL  viewer@lotuspeak.example" in capsys.readouterr().out


def test_a_wrong_password_is_tried_once_and_not_printed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    api = FakeApi()
    assert verify(api, "wrong-demo-secret") == 1
    assert api.sign_ins == 1
    assert "wrong-demo-secret" not in capsys.readouterr().out
