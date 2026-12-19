# AI provider setup

The AI Copilot runs on one provider at a time, chosen by the operator:

| Provider | Use | Needs |
|---|---|---|
| `claude` (default) | The evaluated provider, for production | Your own Anthropic API key |
| `ollama` | Local demonstrations on your own computer only | Ollama and a local model; no key |

AI is **off** until `G1CRM_AI_ENABLED=true`. The two providers never fall back to each other: if the chosen one fails, the request fails with a generic error.

## Architecture

```
AIOrchestrator (permissions, AI switch, usage limit, validation, storage)
    |
AIGateway contract (modules/ai/gateway/port.py)
    |
    +-- ClaudeGateway (gateway/client.py)
    +-- OllamaGateway (gateway/ollama.py)
```

- `api/ai_gateway.py` makes the choice, for both the signed-in API and Demo Mode.
- A gateway has no access to the database, the CRM services or the tools. The model can only *ask* for a tool. The existing `ToolExecutor` checks the user's role, validates the arguments and runs read-only tools with the user's own visibility.
- No database transaction is open during a model call.

## Settings

Set these in the server's environment. Never put a real key in documentation or source code.

| Variable | Default | Notes |
|---|---|---|
| `G1CRM_AI_ENABLED` | `false` | The master switch. Each organization also has its own AI switch. |
| `G1CRM_AI_PROVIDER` | `claude` | `claude` or `ollama`. Anything else stops start-up. |
| `G1CRM_ANTHROPIC_API_KEY` | none | Claude only |
| `G1CRM_AI_MODEL` | `claude-opus-5-5` | Claude only; limited to evaluated models |
| `G1CRM_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | `http://127.0.0.1` or `http://[::1]`, with any port. `localhost` is refused because a name can be pointed elsewhere. |
| `G1CRM_OLLAMA_MODEL` | `qwen3:4b` | A local model with the `tools` and `thinking` capabilities (`ollama show <model>`) |

## Run the Ollama demonstration

This uses Demo Mode: fictional data in memory, no database and no sign-in. The commands start in `backend\src` because that folder has no `.env`, so nothing is read from `backend\.env`.

1. Check that Ollama is running and the model is installed:

   ```powershell
   ollama list
   ```

2. Stop any API or frontend that is already running (`Ctrl+C` in its window). A frontend started with `start-local-frontend.ps1` uses real sign-in and sends the browser to `/api/v1/auth/login`, which Demo Mode does not serve (404).

3. **Window 1, from `backend`:** start the demo API with Ollama. It checks the port, Ollama and the model first, and stops with a message if one is missing.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-demo-api.ps1
   ```

4. **Window 2, from `frontend`:** start the frontend in Demo Mode, then open http://127.0.0.1:5173. There is no sign-in page.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-demo-frontend.ps1
   ```

5. Optional check, in a third window. Expect `state` = `ready` and `provider` = `ollama`:

   ```powershell
   (Invoke-RestMethod http://127.0.0.1:8000/demo/api/v1/ai/status).data
   ```

The first request also loads the model, so it is the slowest.

`scripts/start-local-api.ps1` (real sign-in) starts with AI off. Add `-OllamaAI` for this local model, or `-ClaudeAI` for Claude, which asks for the Anthropic key at a hidden prompt (see `backend/README.md`). With real sign-in, an Org Admin must also switch AI on for the organization (`PATCH /api/v1/organization/ai-settings`).

## Switch provider, or turn AI off

Settings are read once, at start-up: stop the API, change the variables and start it again.

- **Turn AI off:** set `G1CRM_AI_ENABLED=false`, or remove it. No provider is created or contacted.
- **Reconnect Claude:** set `G1CRM_AI_PROVIDER=claude` (or remove it), `G1CRM_ANTHROPIC_API_KEY` to your key and `G1CRM_AI_ENABLED=true`. No code change is needed. Claude calls are paid.

`GET /ai/status` shows the selected `provider`. `key_configured` is only about the Claude key, so it can be `false` while Ollama is `ready`.

## Limitations of the local demonstration

**`qwen3:4b` is not suitable for real decisions.** The integration is tested; the quality of the model's answers is not. In a trial on the demo data (2026-12-16):

- Asked for the number of open deals and the pipeline value, it answered **0 deals and 0 INR**. The correct answer was 9 deals worth INR 6,575,000. It had asked the tool only for the user's own deals. It still does that, but the server now states the scope and the CRM's own totals above the answer, and drops an answer whose deal figures contradict them.
- A follow-up draft mentioned an earlier discussion that the lead's data did not contain.

The server checks deal counts and money amounts only. Check everything else against the CRM before you show it.

| Request | Time in that trial |
|---|---|
| Follow-up draft | 14 s |
| Lead score | 68 s |
| Chat question with one tool call | 189 s |

- Some questions time out because the model thinks for too long: "How many open deals are there and what is their value?" did so 3 times out of 3, while "How many open deals do we have and what is the pipeline value?" was answered in 206 s.
- One attempt may take up to 4 minutes, and a whole chat answer up to 7 minutes.
- A request too long for the model's context (16,384 tokens) is refused instead of being cut. Ask a narrower question.
- The text in the team settings still says that data is sent to Anthropic. With Ollama it stays on this computer.

### If it fails

The browser shows only a generic message. The API window shows the reason:

| Log message | What to do |
|---|---|
| `The local Ollama server cannot be reached` | Start Ollama |
| `The configured Ollama model is not installed` | `ollama pull qwen3:4b` |
| `The local Ollama server did not answer in time` | Try again once the model is loaded, or ask something simpler |
| `The local Ollama server rejected a request` with status 400 | The model probably lacks the `tools` or `thinking` capability |

## Safety rules

- `G1CRM_ENVIRONMENT=production` with `G1CRM_AI_PROVIDER=ollama` stops start-up, even when AI is off. **Every deployment must set `G1CRM_ENVIRONMENT=production`**: the default is `development`.
- Only loopback addresses are accepted. Proxy settings are ignored and redirects are not followed.
- Ollama "cloud" models run on its vendor's servers. Their names (`...-cloud`, `...:cloud`) are refused at start-up. A renamed copy is detected only from its first reply, after that request was sent, so do not create one.
- Model reasoning is never shown, stored or logged. `think: false` is not enough: `qwen3:4b` then returns its reasoning as the answer, without tags. Chat therefore asks Ollama to separate the reasoning and discards it. An answer with an unclosed reasoning block is refused.
- Every structured answer is checked against its Pydantic schema and the existing business rules.

## Tests

From `backend`. They use mocked replies: no Ollama, API key, network or database.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ai/unit/test_ollama_gateway.py tests/api/test_ai_provider.py
.\.venv\Scripts\python.exe -m pytest
```
