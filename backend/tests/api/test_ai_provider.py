"""Choosing the AI provider: settings, the shared construction, and the Copilot over a mocked
local Ollama server. No network, no Ollama server, no API key, no database."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Any, cast

import httpx
import httpx2
import pytest
from pydantic import SecretStr, ValidationError

from g1crm.api.ai_wiring import build_api_ai
from g1crm.api.app import create_app
from g1crm.api.demo import build_demo_ai, build_demo_services
from g1crm.api.demo_data import DEMO_ADMIN, DEMO_ORG_SETTINGS, DEMO_ORGANIZATION_ID
from g1crm.api.events_wiring import build_event_bus
from g1crm.modules.ai.gateway.client import ClaudeGateway, build_client
from g1crm.modules.ai.gateway.ollama import OllamaGateway
from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.service.dtos import ChatRequest
from g1crm.modules.ai.service.impl import AIOrchestrator
from g1crm.shared.clock import SystemClock
from g1crm.shared.context import Role
from g1crm.shared.db.engine import Database
from g1crm.shared.errors import AIDisabled
from g1crm.shared.settings import Environment, Settings
from tests.ai.fakes import scoring_output
from tests.api.support import assert_err01, client_for
from tests.conftest import make_settings
from tests.factories import user_context

API = "/demo/api/v1"
KEY = SecretStr("sk-test-not-real")
SECRET = "the-hidden-reasoning"
OLLAMA: dict[str, Any] = {"ai_enabled": True, "ai_provider": "ollama"}
Reply = dict[str, Any] | Exception


class FakeOllama:
    def __init__(self, *messages: Reply) -> None:
        self.messages = list(messages)
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        message = self.messages.pop(0)
        if isinstance(message, Exception):
            raise message
        return httpx2.Response(
            200,
            json={
                "model": "qwen3:4b",
                "message": {"role": "assistant", "content": "", "thinking": SECRET, **message},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 100,
                "eval_count": 50,
            },
        )

    def client(self, settings: Settings) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            transport=httpx2.MockTransport(self), base_url=settings.ollama_base_url
        )


def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {"tool_calls": [{"function": {"name": name, "arguments": arguments}}]}


def no_claude(_: Settings) -> Any:
    raise AssertionError("the Claude client must not be built")


def no_ollama(_: Settings) -> Any:
    raise AssertionError("Ollama must not be contacted")


# ---------------------------------------------------------------- settings


def test_the_defaults_are_claude_and_off(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("G1CRM_AI_ENABLED", "G1CRM_AI_PROVIDER", "G1CRM_AI_MODEL"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.ai_enabled is False and settings.ai_configured is False
    assert settings.ai_provider == "claude"
    assert settings.active_ai_model == settings.ai_model == "claude-opus-5-5"


def test_each_provider_needs_only_its_own_configuration() -> None:
    assert make_settings(**OLLAMA).ai_configured
    assert make_settings(**OLLAMA).active_ai_model == "qwen3:4b"
    assert make_settings(ai_enabled=True, anthropic_api_key=KEY).ai_configured
    assert not make_settings(ai_enabled=True).ai_configured
    assert not make_settings(ai_provider="ollama").ai_configured  # still off


@pytest.mark.parametrize("provider", ["", "openai", "Ollama", "auto"])
def test_an_unknown_provider_is_refused(provider: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(ai_provider=provider)


@pytest.mark.parametrize("provider", ["claude", "ollama"])
@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://ollama.example.com:11434",
        "http://192.168.1.20:11434",
        "http://0.0.0.0:11434",
        "http://127.0.0.1.example.com",
        "http://127.0.0.1:11434@example.com",
        "http://127.0.0.1@example.com:11434",
        "http://127.0.0.1\\@example.com",
        "http://127.0.0.1:11434/proxy?to=example.com",
        "http://127.0.0.1:11434\n",
        "http://127.0.0.1:99999",
        "http://localhost:11434",  # a name can be pointed elsewhere
        "https://127.0.0.1:11434",
        "file:///127.0.0.1",
    ],
)
def test_only_a_loopback_address_is_accepted(url: str, provider: str) -> None:
    with pytest.raises(ValidationError, match="G1CRM_OLLAMA_BASE_URL"):
        make_settings(ai_provider=provider, ollama_base_url=url)


@pytest.mark.parametrize("url", ["http://127.0.0.1:11434", "http://127.0.0.1/", "http://[::1]:80"])
def test_loopback_addresses_are_accepted(url: str) -> None:
    assert make_settings(ollama_base_url=url).ollama_base_url == url


@pytest.mark.parametrize(
    "model", ["", "a b", "qwen3:4b\n", "gpt-oss:120b-cloud", "glm-5:cloud", "x:CLOUD"]
)
def test_invalid_and_cloud_models_are_refused(model: str) -> None:
    with pytest.raises(ValidationError, match="G1CRM_OLLAMA_MODEL"):
        make_settings(ollama_model=model)


@pytest.mark.parametrize("ai_enabled", [True, False])
def test_ollama_is_refused_in_production(ai_enabled: bool) -> None:
    production = {"environment": Environment.PRODUCTION, "ai_enabled": ai_enabled}
    with pytest.raises(ValidationError, match="G1CRM_AI_PROVIDER"):
        make_settings(**production, ai_provider="ollama")

    assert make_settings(**production, anthropic_api_key=KEY).ai_provider == "claude"


def test_the_claude_allow_list_holds_whichever_provider_is_chosen() -> None:
    for provider in ("claude", "ollama"):
        with pytest.raises(ValidationError, match="G1CRM_AI_MODEL"):
            make_settings(ai_provider=provider, ai_model="qwen3:4b")


# ---------------------------------------------------------------- construction


def both(settings: Settings, claude: Any, ollama: Any) -> list[AIOrchestrator]:
    """Demo mode and the authenticated API. The database is never touched by construction."""
    database = cast(Database, None)
    return [
        build_demo_ai(build_demo_services(), settings, claude, ollama),
        build_api_ai(settings, database, build_event_bus(), claude, ollama, SystemClock()),
    ]


def test_both_apis_build_claude() -> None:
    settings = make_settings(ai_enabled=True, anthropic_api_key=KEY)
    for ai in both(settings, build_client, no_ollama):
        assert isinstance(ai._gateway, ClaudeGateway)
        assert ai._gateway.policy(AIFeature.SCORING).model == "claude-opus-5-5"


def test_both_apis_build_ollama_even_with_a_claude_key() -> None:
    for settings in (make_settings(**OLLAMA), make_settings(**OLLAMA, anthropic_api_key=KEY)):
        for ai in both(settings, no_claude, no_ollama):  # nothing is contacted to build it
            assert isinstance(ai._gateway, OllamaGateway)
            assert ai._gateway.policy(AIFeature.SCORING).model == "qwen3:4b"


@pytest.mark.parametrize("provider", ["claude", "ollama"])
def test_no_gateway_exists_with_ai_off(provider: str) -> None:
    settings = make_settings(ai_provider=provider, anthropic_api_key=KEY)
    for ai in both(settings, no_claude, no_ollama):
        assert ai._gateway is None


def test_claude_without_a_key_does_not_fall_back_to_ollama() -> None:
    for ai in both(make_settings(ai_enabled=True), build_client, no_ollama):
        assert ai._gateway is None


# ---------------------------------------------------------------- the Copilot over Ollama


@asynccontextmanager
async def copilot(fake: FakeOllama, **settings: Any) -> AsyncIterator[httpx.AsyncClient]:
    values = {"demo_mode": True, **OLLAMA, **settings}
    app = create_app(
        make_settings(**values), ai_client_factory=no_claude, ollama_client_factory=fake.client
    )
    async with client_for(app) as client:
        yield client


async def open_lead(client: httpx.AsyncClient) -> str:
    leads = (await client.get(f"{API}/leads", params={"page_size": 100})).json()["data"]
    return str(next(lead["id"] for lead in leads if lead["status"] != "converted"))


@pytest.mark.asyncio
@pytest.mark.parametrize("key", [None, KEY])
async def test_status_names_the_provider_and_hides_its_address(key: SecretStr | None) -> None:
    async with copilot(FakeOllama(), anthropic_api_key=key) as client:
        response = await client.get(f"{API}/ai/status")

    status = response.json()["data"]
    assert (status["state"], status["provider"]) == ("ready", "ollama")
    assert status["model"] == "qwen3:4b"
    assert status["key_configured"] is (key is not None)  # still the truth about Claude
    assert "127.0.0.1" not in response.text and "sk-test" not in response.text


@pytest.mark.asyncio
async def test_ai_off_never_calls_ollama() -> None:
    fake = FakeOllama()
    async with copilot(fake, ai_enabled=False) as client:
        response = await client.post(f"{API}/ai/leads/{await open_lead(client)}/score")

    assert_err01(response, 403, "ai_disabled")
    assert fake.requests == []


@pytest.mark.asyncio
async def test_score_a_lead() -> None:
    fake = FakeOllama({"content": json.dumps(scoring_output())})
    async with copilot(fake) as client:
        response = await client.post(f"{API}/ai/leads/{await open_lead(client)}/score")

    assert response.status_code == 200, response.text
    assert response.json()["data"]["model"] == "qwen3:4b"
    assert SECRET not in response.text


@pytest.mark.asyncio
async def test_a_stopped_server_gives_the_generic_error() -> None:
    fake = FakeOllama(httpx2.ConnectError("connect to 127.0.0.1:11434 refused"))
    async with copilot(fake) as client:
        response = await client.post(f"{API}/ai/leads/{await open_lead(client)}/score")

    assert_err01(response, 503, "ai_unavailable")
    assert "11434" not in response.text and "llama" not in response.text.lower()
    assert len(fake.requests) == 1


@pytest.mark.asyncio
async def test_chat_runs_a_tool_and_never_stores_reasoning() -> None:
    fake = FakeOllama(
        call("search_leads", {"limit": 3}),
        {"content": f"{SECRET}</think>The newest lead is [[L1]]."},
    )
    async with copilot(fake) as client:
        stream = await client.post(f"{API}/ai/chat", json={"question": "Newest lead?"})
        listed = (await client.get(f"{API}/ai/conversations")).json()["data"]
        stored = await client.get(f"{API}/ai/conversations/{listed[0]['id']}")

    assert '"content": "The newest lead is [[1]]."' in stream.text
    assert stored.json()["data"]["messages"][1]["content"] == "The newest lead is [[1]]."
    assert SECRET not in stream.text + stored.text + json.dumps(fake.requests)
    result = fake.requests[1]["messages"][-1]
    assert result["role"] == "tool" and result["content"].startswith("<crm_data")


# ---------------------------------------------------------------- permissions


async def ask(fake: FakeOllama, role: Role, *, organization_on: bool = True) -> str:
    ai = build_demo_ai(build_demo_services(), make_settings(**OLLAMA), no_claude, fake.client)
    ctx = user_context(
        role,
        user_id=DEMO_ADMIN.id,
        organization_id=DEMO_ORGANIZATION_ID,
        org=replace(DEMO_ORG_SETTINGS, ai_enabled=organization_on),
    )
    prepared = await ai.prepare_answer(ctx, ChatRequest(question="Team performance?"))
    return json.dumps([event async for event in ai.answer(ctx, prepared)], default=str)


@pytest.mark.asyncio
async def test_an_organization_with_ai_off_never_reaches_ollama() -> None:
    fake = FakeOllama()
    with pytest.raises(AIDisabled):
        await ask(fake, Role.ORG_ADMIN, organization_on=False)

    assert fake.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "arguments", "message"),
    [
        ("get_team_performance", {"range": "this_month"}, "This tool is not available to you"),
        ("delete_lead", {"lead": "L1"}, "Unknown tool"),
        ("search_leads", {"limit": 5000}, "Invalid arguments: limit"),
        ("search_leads", {"organization_id": "x"}, "Invalid arguments: organization_id"),
    ],
)
async def test_the_executor_still_decides_what_runs(
    name: str, arguments: dict[str, Any], message: str
) -> None:
    fake = FakeOllama(call(name, arguments), {"content": "I cannot answer that."})

    await ask(fake, Role.SALES_EXECUTIVE)

    offered = {tool["function"]["name"] for tool in fake.requests[0]["tools"]}
    assert "get_team_performance" not in offered and len(offered) == 12
    assert fake.requests[1]["messages"][-1]["content"] == f"Error: {message}"
