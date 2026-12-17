# G1 SMART CRM
# AI IMPLEMENTATION: PROPOSED DEVIATIONS FROM LLD SECTION 6

**Status:** **Proposed, not approved.** Every item below needs a Project Owner decision (sole approving authority).
**Baseline:** `04-LLD.md` v1.10, Section 6 v0.3 (approved 2026-12-12). **The approved LLD is not edited by this document.** If an item is approved, it is folded into Section 6 as a new version, the decision is added to 6.21 and 6.21.1, and this entry is marked with that version.
**Date:** 2026-12-13
**Source:** first AI implementation (backend `modules/ai`, frontend AI Copilot), its first live tests, and the AI validation of 2026-12-13.

| ID | Subject | LLD text affected | Implemented now | Decision needed |
|---|---|---|---|---|
| PDV-1 | Strict tool schemas within the Anthropic per-request limits | 6.3.3 (request assembly, row 1), 6.3.6 (features used, "Strict tools"), 6.8.6 (`definitions_for`), 6.14.3 assistant sequence | Yes (needed to make the assistant work) | Accept, or choose another option in PDV-1.7 |
| PDV-2 | Reporting tool outputs state the period each figure covers | 6.8.2 (`get_sales_summary`, `get_team_performance`, "Returns" column) | Yes (defect fix, see PDV-2.2) | Accept the output shape; decide on gap PDV-2.5 |
| PDV-3 | Gateway logs the API's error type and message on a rejected request | 6.3.5 (error mapping), 6.17 (failure handling and observability) | Yes | Accept, or remove the message field |

---

## PDV-1 Strict tool schemas within the Anthropic per-request limits

### PDV-1.1 Approved design

- 6.3.3, request assembly, row 1: "tool definitions from `ToolRegistry.definitions_for(ctx)`, sorted by name, each with `strict: true` and `additionalProperties: false`".
- 6.3.6, Claude API features used: "Strict tools (`strict: true`) — Assistant — HLD 9.6".
- 6.8.6: "`definitions_for(ctx)` returns the role-filtered definitions sorted by name, each with `strict: true`, so the cached prefix is stable per role group (6.3.3)."

### PDV-1.2 Problem found in live testing

Every Sales Intelligence and Reporting question failed with the generic "AI service is not available" error. Lead Intelligence and the Follow-up Assistant worked.

Cause: Anthropic limits the complexity of strict schemas in one request, counted across all strict tools and any output schema together:

| Limit | Value |
|---|---|
| Strict tools | 20 |
| Optional parameters (not listed in `required`) | 24 |
| Parameters with a union type (`anyOf`, or a type array such as `["string", "null"]`) | 16 |

A request over a limit is rejected with HTTP 400 ("Schema is too complex for compilation"). These values come from Anthropic's structured-outputs documentation; they were read from a summary of the page, so the exact wording should be confirmed against the live page before this item is folded into the LLD.

Following 6.6.1, every argument is required and optional arguments are nullable. Each nullable argument is a union (`anyOf` with `null`). The 13 `tools-v1` tools have **40** such arguments, so every assistant request with all tools strict exceeded the limit of 16 and was rejected before Claude ran. The scoring and follow-up output schemas have 0 and 1 union parameters, which is why they worked.

The backend could not show the reason: the gateway maps every 4xx to `ai_unavailable` and did not log the API's message (see PDV-3).

### PDV-1.3 Implemented change

`ClaudeGateway` assembles the tool list with `tool_params()` (`backend/src/g1crm/modules/ai/gateway/client.py`):

1. Tools are sorted by name (unchanged; the cached prefix stays stable per role group).
2. Each tool's schema is built exactly as before (`strict_schema`: every property required, nullable where optional, `additionalProperties: false` on every object).
3. In that order, a tool gets `strict: true` while the running totals stay within all three limits (20 strict tools, 24 optional parameters, 16 union parameters). A tool that would exceed a limit is sent with `strict: false` and the **same schema**.
4. The counts follow the API's rules: every property of every object, `$defs` included (`schema_complexity()`).

Result with the current catalogue:

| Tool set | Strict | Sent without `strict` | Union parameters used |
|---|---|---|---|
| Org Admin, Sales Manager (13 tools) | `get_contact_details`, `get_customer_details`, `get_lead_details`, `get_opportunity_details`, `get_pending_tasks`, `get_pipeline_summary`, `get_sales_summary`, `get_team_performance`, `list_activities` | `search_contacts`, `search_customers`, `search_leads`, `search_opportunities` | 14 of 16 |
| Sales Executive, Viewer (12 tools) | the same, without `get_team_performance`, plus `search_contacts` | `search_customers`, `search_leads`, `search_opportunities` | 16 of 16 |

The assignment is deterministic for a given tool set, so the two cached prefixes of 6.3.3 are unchanged in number.

### PDV-1.4 Security controls (unchanged, and now the only argument guarantee for non-strict tools)

`strict` only constrains what the model generates. It was never a security control: the executor validates every call itself, and this is unchanged.

| Control | Where | Applies to |
|---|---|---|
| Argument model is strict Pydantic: `extra="forbid"`, `strict=True`, no coercion; lengths, ranges and enums checked | `ToolExecutor.execute` step 3 (`model_validate_json`), registry rule 6.8.6 | Every call, strict or not |
| A rejected call returns `Invalid arguments: <fields>` to the model and runs nothing | executor | Every call |
| No identity-like argument (`*_id`, `org*`, `user*`, `tenant*`, …) can be declared | `ToolRegistry.register` (T-AI-07) | Every tool |
| Records are referenced only by per-answer handles; raw IDs are refused | `HandleTable` (6.8.3) | Every tool |
| Only declared `@read_only` service methods are reachable (restricted service view) | registry and `ServiceView` (R-28) | Every tool |
| Organization, user and role come from the server request context, never from the model | executor, services | Every tool |
| Role filtering of definitions and a second role check at execution | `definitions_for`, executor step 2 | Every tool |
| At most 10 tool calls per answer; row and size caps per result | `AssistantLoop`, `shape()` (6.8.5) | Every answer |

Verified by tests (see PDV-1.6): every one of the 13 tools rejects an unknown field, wrong types and a non-object input **before any service is reached**; every declared service method, and its demo implementation, is `@read_only`.

### PDV-1.5 Consequences

- For the non-strict search tools, Claude can produce arguments that fail validation. The model then receives `Invalid arguments: …` and may retry, which costs a turn and counts toward the 10-call limit. No incorrect query runs.
- Adding a tool or a nullable argument can move other tools to non-strict. The guard test fails if a request would exceed any limit.
- The evaluation suite (6.16) has not been run; the rate of invalid arguments from non-strict tools is not yet measured.

### PDV-1.6 Tests

- `tests/ai/unit/test_gateway.py`: union counting; the full catalogue exceeds the limit (why "all strict" failed); every role's tool set stays within the limits; the old "all strict" request is rejected; the rejection log carries the API message and nothing from the request.
- `tests/api/test_demo_ai.py`: reproduction (all strict leads to a 400, then the `ai_unavailable` event); a Sales Intelligence question (`search_opportunities`, non-strict) and a Reporting question (`get_sales_summary`, strict) answer end to end; a non-strict tool rejects an `organization_id` argument.
- `tests/ai/unit/test_reporting_accuracy.py`: all 13 tools validate strictly before any service call; read-only audit of every declared service call.
- The test fake Anthropic client now enforces the same limits, independently counted, so a future over-limit request fails in tests.

### PDV-1.7 Options for decision

| Option | Description | Assessment |
|---|---|---|
| **(a) Accept the strict budget (implemented)** | Strict where the limits allow; the executor validates everything | Works today; no security change; some tools lose generation-time constraints. **Recommended** |
| (b) Redesign tool arguments to fit, then make all tools strict | Fewer nullable filters, for example one `filters` object, or empty string or empty list instead of `null` | Needs a `tools-v2` catalogue, prompt-lock update and a new evaluation run; may reduce what the model can express |
| (c) No strict tools | Same executor validation | Simplest, but loses strict generation for every tool |

Proposed LLD wording if (a) is approved:

- 6.3.3 row 1 and 6.8.6: "… sorted by name; `strict: true` is set on each tool in that order while the request stays within the API's strict-schema limits (20 strict tools, 24 optional parameters, 16 union-typed parameters per request); later tools are sent with the same schema and `strict: false`. The executor validates every call against the tool's strict argument model in either case."
- 6.3.6: "Strict tools (`strict: true`), within the API's per-request schema limits — Assistant".
- New test T-AI-50: no assistant request exceeds the strict-schema limits for any role's tool set.

---

## PDV-2 Reporting tool outputs state the period each figure covers

### PDV-2.1 Approved design

6.8.2, "Returns": `get_sales_summary` returns "The FRD §9.1 metrics the dashboard returns for the caller's role"; `get_team_performance` returns "Per user row of the FRD §9.2 report: `user{ref, name}` and the report columns". Output field names are not specified, and output shapes are not part of the `tools-v1` fingerprint (names, descriptions, argument schemas and roles).

### PDV-2.2 Defect found (confirmed)

The figures were correct: they equal the CRM dashboard and report endpoints and an independent recount of the records. Their **meaning** was not visible to the model.

- FRD §9.1 lead figures are a **cohort**: leads *created* in the range, counted by their status *now*. The tool returned an unlabelled `lead_conversion_rate`. In the live demo, for "this month" it returned 0.0 while one lead *was* converted that month (it was created the month before). "Last month" showed 2 conversions in the cohort, while 1 conversion happened that month. An answer such as "no leads converted this month" would have been wrong.
- Open pipeline, active deals and upcoming closes are a **snapshot of today**, whatever the range; won and lost are deals **closed in** the range. Nothing in the output said so.
- In `get_team_performance`, `leads_owned` actually means "leads created in the range, by their current owner". Rows cover active non-viewer users only, so in the demo the rows add up to 21 leads against the dashboard's 24 (three leads are unassigned), with nothing to explain the difference.

### PDV-2.3 Implemented change

Field names now carry the period, and each result carries fixed `notes` that the model can quote. Tool names, descriptions and argument schemas are unchanged, so `tools-v1` and `prompts/versions.lock` are unchanged.

| Before | Now |
|---|---|
| `total_leads` | `leads_created_in_range` |
| `qualified_leads` | `of_those_now_qualified_or_converted` |
| (not returned) | `of_those_now_converted` |
| `lead_conversion_rate` | `of_those_conversion_rate` |
| `active_opportunities`, `pipeline_by_stage` | `open_pipeline_now`, `open_pipeline_by_stage_now` |
| `won`, `lost`, `win_rate` | `won_closed_in_range`, `lost_closed_in_range`, `win_rate_closed_in_range` |
| `upcoming_closes` | `open_closing_next_30_days` |
| `pending_tasks`, `overdue_follow_ups` | `pending_tasks_now`, `overdue_follow_ups_now` |
| `leads_by_source[].created / converted` | `created_in_range / of_those_now_converted` |
| team row `leads_owned`, `leads_converted`, `won_count`, `lost_count`, `win_rate`, `tasks_completed`, `tasks_on_time_ratio` | `leads_created_in_range`, `of_those_now_converted`, `won_closed_in_range`, `lost_closed_in_range`, `win_rate_closed_in_range`, `tasks_completed_in_range`, `on_time_ratio` |

The notes state: lead figures are a cohort and not conversions during the range; the tool cannot report conversions during a range and the model must say so if asked; pipeline figures are as of today; win rate is by count; team rows omit records owned by nobody, viewers or inactive users, so their totals can be lower than the summary; if `truncated` is true the rows must not be totalled.

### PDV-2.4 Tests

`tests/ai/unit/test_reporting_accuracy.py`: for this month, last month, this quarter, this year and a custom range, every `get_sales_summary` figure equals an independent recount of the records (time-zone aware); the summary equals the dashboard of the caller's scope (Org Admin, Sales Manager); team rows equal the report, won and lost reconcile with the summary, and the lead difference equals the leads with no row owner; pipeline stages equal the open deals; the cohort test finds a range where the cohort differs from conversions in the range and checks the labels.

### PDV-2.5 Gap for decision: conversions during a range

No service reports how many leads were **converted during** a range: `LeadService.metrics` (FRD §9.1) counts the cohort only, and no tool filters on `converted_at`. The assistant now says it cannot answer such a question instead of answering wrongly.

| Option | Description |
|---|---|
| (a) Accept the limitation (current behaviour) | No change to the CRM modules |
| (b) Add a period-conversion count | `LeadMetrics.converted_in_period` (by `converted_at`), shown on the dashboard and in `get_sales_summary`. Changes the leads module, LLD 3.8.13 and possibly FRD §9.1 wording |

Recommendation: (b), with an FRD decision on the dashboard wording, because "conversions this month" is a common sales question.

---

## PDV-3 Gateway logs the API's error type and message

**Approved design:** 6.3.5 maps API errors to `error_code` values; AI logs record references and counts only.

**Implemented:** when the API rejects a request (any HTTP status error), the gateway logs one warning, `Anthropic request rejected`, with `ai_error_code`, `http_status`, `anthropic_error_type`, `anthropic_error_message` (cut to 300 characters) and `anthropic_request_id`. It never logs the request, prompt, tool data, CRM data or the API key. The browser still receives only the generic error and the reference ID.

**Reason:** the PDV-1 failure could not be diagnosed from the logs, because `request_400` alone does not say why.

**Risk:** the API message is provider text. For validation errors it describes the request structure; it is not expected to contain CRM data, but this is not guaranteed. Option: log only `anthropic_error_type` and `anthropic_request_id`.

---

## Other implementation deviations already reported (for the same decision round)

These were reported when the AI platform was implemented. They are listed here so they can be decided together; details are in the implementation report.

| ID | Deviation |
|---|---|
| PDV-4 | Structured outputs use `messages.create` with `output_config.format` and validate after the stop-reason check, instead of `messages.parse` (6.3.1); behaviour of 6.3.4 kept |
| PDV-5 | Tool date arguments are named `from_date` and `to_date` instead of `from` and `to` (6.8.2) |
| PDV-6 | Added `GET /ai/status` (not in the 3.8 catalogue), so the UI can show the disabled and not-configured states without an AI call; it never returns the key |
| PDV-7 | Scoring is synchronous and not stored (no worker, no `ai_score_records`); usage, conversations and AI logs are in memory (demo build only) |
| PDV-8 | UI capability names (Lead Intelligence, Follow-up Assistant, Sales Intelligence, Reporting) map onto the LLD features scoring, follow-up and assistant |
| PDV-9 | In demo mode the demo organization's AI switch follows `G1CRM_AI_ENABLED` |
| PDV-10 | Not implemented: follow-up outcome recording (AIFU-API-02) and answer feedback (AIAS-API-04); `ideal_customer_profile` and `organization_name` are always null (G6-4) |
| PDV-11 | Deal tools return a `deal_scope` (what the user can see, and the open-deal totals of that scope and of the user's own deals), and a rule after 6.11.4 (`validation/deals.py`) puts those facts above an answer about deal totals and drops model text that contradicts them. `owner: "unassigned"` is refused for deals. Tool names, descriptions, arguments and prompts are unchanged, so `assistant-v1+tools-v1` is too |
