"""The AI Copilot end to end through the real application (demo mode). Claude is a fake
client: no network, no API key, no paid call. Covers the disabled and not-configured states,
Lead Intelligence, the Follow-up Assistant and the assistant tool loop (Sales Intelligence,
Reporting) with its event stream, handles and record links."""

import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from g1crm.api.app import create_app
from tests.ai.fakes import FakeAnthropic, json_text, scoring_output, text, tool_use
from tests.api.support import assert_err01, client_for
from tests.conftest import make_settings

API = "/demo/api/v1"
UUID_TEXT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@asynccontextmanager
async def ai_client(
    fake: FakeAnthropic | None = None, **settings: Any
) -> AsyncIterator[httpx.AsyncClient]:
    values: dict[str, Any] = {"demo_mode": True, **settings}
    factory: Callable[..., Any] = lambda _settings: fake  # noqa: E731
    app = create_app(make_settings(**values), ai_client_factory=factory)
    async with client_for(app) as client:
        yield client


def enabled(fake: FakeAnthropic) -> Any:
    return ai_client(fake, ai_enabled=True, anthropic_api_key=SecretStr("sk-test-not-real"))


async def a_lead(client: httpx.AsyncClient) -> dict[str, Any]:
    leads = (await client.get(f"{API}/leads", params={"page_size": 100})).json()["data"]
    return next(lead for lead in leads if lead["status"] not in ("converted",))


def events(body: str) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        out.append((lines["event"], json.loads(lines["data"])))
    return out


# ---------------------------------------------------------------- off by default


@pytest.mark.asyncio
async def test_ai_is_disabled_by_default() -> None:
    async with ai_client() as client:
        status = (await client.get(f"{API}/ai/status")).json()["data"]
        lead = await a_lead(client)
        score = await client.post(f"{API}/ai/leads/{lead['id']}/score")
        chat = await client.post(f"{API}/ai/chat", json={"question": "How is my pipeline?"})

    assert status["state"] == "disabled"
    assert status["deployment_enabled"] is False and status["key_configured"] is False
    assert_err01(score, 403, "ai_disabled")
    assert_err01(chat, 403, "ai_disabled")


@pytest.mark.asyncio
async def test_enabled_without_a_key_is_not_configured() -> None:
    async with ai_client(None, ai_enabled=True) as client:
        status = (await client.get(f"{API}/ai/status")).json()["data"]
        lead = await a_lead(client)
        response = await client.post(f"{API}/ai/leads/{lead['id']}/score")

    assert status["state"] == "not_configured"
    error = assert_err01(response, 503, "ai_unavailable")
    assert error["details"][0]["code"] == "not_configured"
    assert "G1CRM_ANTHROPIC_API_KEY" in error["details"][0]["message"]


@pytest.mark.asyncio
async def test_status_never_contains_the_key() -> None:
    async with enabled(FakeAnthropic()) as client:
        response = await client.get(f"{API}/ai/status")

    body = response.json()["data"]
    assert body["state"] == "ready" and body["model"] == "claude-opus-5-5"
    assert "sk-test-not-real" not in response.text
    assert "lead_intelligence" in body["features"] and len(body["tools"]) == 13


@pytest.mark.asyncio
async def test_ai_routes_are_absent_without_demo_mode() -> None:
    app = create_app(make_settings(ai_enabled=True))
    async with client_for(app) as client:
        response = await client.get(f"{API}/ai/status")

    assert response.status_code == 404


# ---------------------------------------------------------------- Lead Intelligence


@pytest.mark.asyncio
async def test_score_a_lead() -> None:
    fake = FakeAnthropic(json_text(scoring_output()))
    async with enabled(fake) as client:
        lead = await a_lead(client)
        response = await client.post(f"{API}/ai/leads/{lead['id']}/score")
        usage = (await client.get(f"{API}/ai/status")).json()["data"]["usage"]

    result = response.json()["data"]
    assert response.status_code == 200, response.text
    assert result["score"] == 72 and result["category"] == "high"
    assert [c["criterion"] for c in result["criteria"]] == [
        "budget",
        "authority",
        "need",
        "timeline",
        "fit",
        "engagement",
    ]
    assert result["ai_generated"] is True and result["prompt_version"] == "scoring-v1"
    assert usage["tokens_used"] == 150
    sent = fake.requests[0]["messages"][0]["content"]
    assert '<crm_data kind="scoring_input">' in sent
    for key in ('"first_name":', '"last_name":', '"email":', '"phone":', '"owner":'):  # AI-03
        assert key not in sent
    if lead["email"]:
        assert lead["email"] not in sent
    assert not UUID_TEXT.search(sent)


@pytest.mark.asyncio
async def test_an_inconsistent_score_is_retried_once_then_refused() -> None:
    bad = json_text(scoring_output(score=3))
    fake = FakeAnthropic(bad, json_text(scoring_output(score=4)))
    async with enabled(fake) as client:
        lead = await a_lead(client)
        response = await client.post(f"{API}/ai/leads/{lead['id']}/score")

    assert_err01(response, 502, "ai_invalid_response")
    assert len(fake.requests) == 2


@pytest.mark.asyncio
async def test_scoring_a_converted_lead_is_refused_before_any_call() -> None:
    fake = FakeAnthropic()
    async with enabled(fake) as client:
        leads = (await client.get(f"{API}/leads", params={"status": "converted"})).json()["data"]
        response = await client.post(f"{API}/ai/leads/{leads[0]['id']}/score")

    assert_err01(response, 409, "record_read_only")
    assert fake.requests == []


# ---------------------------------------------------------------- Follow-up Assistant


@pytest.mark.asyncio
async def test_generate_a_follow_up_draft() -> None:
    draft = {
        "subject": "Next steps",
        "body": "Hi there,\n\nI wanted to follow up on your requirements.\n\nBest regards",
        "next_action": "Call on Monday.",
        "referenced_activities": [],
    }
    fake = FakeAnthropic(json_text(draft))
    async with enabled(fake) as client:
        lead = await a_lead(client)
        before = (await client.get(f"{API}/leads/{lead['id']}/history")).json()["data"]
        response = await client.post(
            f"{API}/ai/leads/{lead['id']}/follow-up",
            json={
                "channel": "email",
                "purpose": "custom",
                "tone": "friendly",
                "extra_instructions": "Mention the <b>demo</b>",
            },
        )
        after = (await client.get(f"{API}/leads/{lead['id']}/history")).json()["data"]

    body = response.json()["data"]
    assert response.status_code == 200, response.text
    assert body["subject"] == "Next steps" and body["ai_generated"] is True
    sent = fake.requests[0]["messages"][0]["content"]
    assert '<crm_data kind="followup_input">' in sent
    assert '<extra_instructions>"Mention the \\u003cb\\u003edemo\\u003c/b\\u003e"' in sent
    assert f'"first_name":"{lead["first_name"]}"' in sent
    for key in ('"last_name":', '"email":', '"phone":', '"owner":'):  # AI-22
        assert key not in sent
    assert after == before  # a draft only: nothing is written to the lead (AIP4)


@pytest.mark.asyncio
async def test_custom_purpose_needs_instructions() -> None:
    async with enabled(FakeAnthropic()) as client:
        lead = await a_lead(client)
        response = await client.post(
            f"{API}/ai/leads/{lead['id']}/follow-up",
            json={"channel": "email", "purpose": "custom", "tone": "formal"},
        )

    assert response.status_code == 422


# ---------------------------------------------------------------- assistant loop


@pytest.mark.asyncio
async def test_chat_runs_read_only_tools_and_links_records() -> None:
    def answer(request: dict[str, Any]) -> Any:
        result = request["messages"][-1]["content"][0]
        assert result["type"] == "tool_result" and result["tool_use_id"] == "toolu_1"
        assert result["content"].startswith('<crm_data kind="tool_result">')
        return text("Your newest lead is **hot** [[L1]]. Unknown [[L99]].")

    fake = FakeAnthropic(tool_use("search_leads", {"limit": 3}), answer)
    async with enabled(fake) as client:
        response = await client.post(f"{API}/ai/chat", json={"question": "Newest leads?"})
        stream = events(response.text)
        conversation_id = stream[0][1]["conversation_id"]
        listed = (await client.get(f"{API}/ai/conversations")).json()["data"]
        reopened = (await client.get(f"{API}/ai/conversations/{conversation_id}")).json()["data"]

    assert response.headers["content-type"].startswith("text/event-stream")
    names = [name for name, _ in stream]
    assert names == ["conversation", "progress", "progress", "progress", "answer", "done"]
    assert stream[2][1] == {"stage": "tool", "tool": "search_leads", "tool_calls_used": 1}
    answer_event = stream[4][1]
    assert answer_event["content"] == "Your newest lead is **hot** [[1]]. Unknown."
    assert len(answer_event["record_links"]) == 1
    assert answer_event["record_links"][0]["type"] == "lead"
    assert answer_event["record_links"][0]["visible"] is True
    first = fake.requests[0]
    opening = first["messages"][0]["content"][0]["text"]
    assert opening.startswith("Today's date:") and "User role: Org Admin" in opening
    assert '<question>"Newest leads?"</question>' in opening
    assert "tool_choice" not in first
    assert fake.requests[1]["messages"][1]["role"] == "assistant"  # turn kept unchanged
    assert listed[0]["id"] == conversation_id
    assert [m["role"] for m in reopened["messages"]] == ["user", "assistant"]
    assert reopened["messages"][1]["record_links"][0]["visible"] is True


@pytest.mark.asyncio
async def test_follow_up_question_gets_history_with_fresh_handles() -> None:
    fake = FakeAnthropic(
        tool_use("search_leads", {"limit": 1}),
        text("The lead is [[L1]]."),
        text("It is still open."),
    )
    async with enabled(fake) as client:
        first = events((await client.post(f"{API}/ai/chat", json={"question": "Q1"})).text)
        conversation_id = first[0][1]["conversation_id"]
        second = events(
            (
                await client.post(
                    f"{API}/ai/chat", json={"question": "Q2", "conversation_id": conversation_id}
                )
            ).text
        )

    assert second[-2][0] == "answer"
    history = fake.requests[2]["messages"]
    assert [m["role"] for m in history] == ["user", "assistant", "user"]
    assert history[1]["content"] == "The lead is [[L1]]."


@pytest.mark.asyncio
async def test_too_many_tool_calls_end_with_question_too_broad() -> None:
    turns = [tool_use("get_pipeline_summary", {}, f"toolu_{i}") for i in range(11)]
    fake = FakeAnthropic(*turns)
    async with enabled(fake) as client:
        stream = events((await client.post(f"{API}/ai/chat", json={"question": "All?"})).text)

    assert stream[-2] == (
        "error",
        {
            "code": "question_too_broad",
            "message": "The question needs too many steps. Please ask something narrower.",
            "reference_id": stream[-2][1]["reference_id"],
        },
    )
    assert stream[-1] == ("done", {})


@pytest.mark.asyncio
async def test_refusal_becomes_an_error_event_and_no_answer_is_stored() -> None:
    from tests.ai.fakes import message

    fake = FakeAnthropic(
        message([], "refusal", stop_details={"type": "refusal", "category": "bio"})
    )
    async with enabled(fake) as client:
        stream = events((await client.post(f"{API}/ai/chat", json={"question": "x"})).text)
        conversation_id = stream[0][1]["conversation_id"]
        view = (await client.get(f"{API}/ai/conversations/{conversation_id}")).json()["data"]

    assert stream[-2][1]["code"] == "ai_refused"
    assert [m["role"] for m in view["messages"]] == ["user"]


@pytest.mark.asyncio
async def test_another_users_conversation_is_not_found() -> None:
    async with enabled(FakeAnthropic()) as client:
        response = await client.post(
            f"{API}/ai/chat",
            json={"question": "x", "conversation_id": "00000000-0000-4000-8000-000000000001"},
        )

    assert_err01(response, 404, "not_found")


@pytest.mark.asyncio
async def test_chat_request_rejects_identity_fields_and_long_questions() -> None:
    async with enabled(FakeAnthropic()) as client:
        extra = await client.post(
            f"{API}/ai/chat", json={"question": "x", "organization_id": "anything"}
        )
        long = await client.post(f"{API}/ai/chat", json={"question": "x" * 1001})

    assert extra.status_code == 422 and long.status_code == 422


# ---------------------------------------------------------------- strict schema limits
# Regression: every tool was sent with ``strict: true``. The 13 tools carry 40 nullable
# (union-typed) parameters, over the API's per-request limit of 16, so every assistant
# request was rejected with 400 "Schema is too complex for compilation." and the chat
# showed the generic ai_unavailable error. Scoring and follow-up were unaffected (one
# structured schema each, 0 and 1 union parameters).


def _answer_after(tool: str) -> Callable[[dict[str, Any]], Any]:
    def answer(request: dict[str, Any]) -> Any:
        result = request["messages"][-1]["content"][0]
        assert result["type"] == "tool_result" and not result.get("is_error")
        return text(f"Answered after {tool}.")

    return answer


@pytest.mark.asyncio
async def test_all_strict_tools_reproduce_the_too_complex_rejection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from g1crm.modules.ai.gateway import client as gateway_client

    original = gateway_client.tool_params

    def all_strict(tools: Any) -> list[dict[str, Any]]:  # the behaviour before the fix
        return [{**param, "strict": True} for param in original(tools)]

    monkeypatch.setattr(gateway_client, "tool_params", all_strict)
    fake = FakeAnthropic(text("never used"))
    async with enabled(fake) as client:
        response = await client.post(f"{API}/ai/chat", json={"question": "Open deals?"})

    stream = events(response.text)
    assert [name for name, _ in stream] == ["conversation", "progress", "error", "done"]
    assert stream[2][1]["code"] == "ai_unavailable"
    assert len(fake.requests) == 1 and fake.replies  # rejected before any reply


@pytest.mark.asyncio
async def test_sales_intelligence_question_runs_a_search_tool() -> None:
    fake = FakeAnthropic(
        tool_use("search_opportunities", {"status": "open", "limit": 5}),
        _answer_after("search_opportunities"),
    )
    async with enabled(fake) as client:
        response = await client.post(
            f"{API}/ai/chat", json={"question": "Which open deals close this month?"}
        )

    stream = events(response.text)
    assert [name for name, _ in stream][-2:] == ["answer", "done"]
    assert stream[-2][1]["content"] == "Answered after search_opportunities."
    tools = {t["name"]: t for t in fake.requests[0]["tools"]}
    assert len(tools) == 13
    assert tools["search_opportunities"]["strict"] is False  # validated by the executor
    assert tools["get_lead_details"]["strict"] is True


@pytest.mark.asyncio
async def test_reporting_question_runs_the_sales_summary_tool() -> None:
    fake = FakeAnthropic(
        tool_use("get_sales_summary", {"range": "this_quarter"}), _answer_after("get_sales_summary")
    )
    async with enabled(fake) as client:
        response = await client.post(
            f"{API}/ai/chat", json={"question": "Summarise sales this quarter."}
        )

    stream = events(response.text)
    assert stream[-2] == (
        "answer",
        {**stream[-2][1], "content": "Answered after get_sales_summary."},
    )
    assert ("progress", {"stage": "tool", "tool": "get_sales_summary", "tool_calls_used": 1}) in [
        (name, data) for name, data in stream
    ]


@pytest.mark.asyncio
async def test_a_non_strict_tool_still_rejects_identity_and_unknown_arguments() -> None:
    def answer(request: dict[str, Any]) -> Any:
        result = request["messages"][-1]["content"][0]
        assert result["is_error"] is True
        assert "Invalid arguments" in json.dumps(result["content"])
        return text("I could not run that search.")

    fake = FakeAnthropic(
        tool_use(
            "search_opportunities",
            {"organization_id": "00000000-0000-0000-0000-000000000001", "limit": 5},
        ),
        answer,
    )
    async with enabled(fake) as client:
        response = await client.post(f"{API}/ai/chat", json={"question": "Other org deals?"})

    assert events(response.text)[-2][1]["content"] == "I could not run that search."
