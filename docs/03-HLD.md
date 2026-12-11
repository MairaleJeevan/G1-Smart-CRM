# G1 SMART CRM
# HIGH-LEVEL DESIGN DOCUMENT (HLD)

**Document Version:** 1.1  
**Project:** G1 Smart CRM  
**Reference Documents:** 01-BRD.md (v1.2), 02-FRD.md (v1.2)  
**Status:** Approved (2026-12-11)  
**Architecture Style:** Modular Monolith with a background worker  
**Backend:** Python 3.12 + FastAPI (async)  
**Frontend:** React + TypeScript  
**Database:** PostgreSQL 16+  
**AI Provider:** Anthropic Claude API

### Document History

| Version | Date | Summary |
|---|---|---|
| 1.0 | 2026-12-11 | Initial high-level design. |
| 1.1 | 2026-12-11 | Revised after architecture review: aligned with BRD v1.2 and FRD v1.2; added module ownership and boundary rules, request context and visibility policy, durable background jobs, database roles and row-level security details, refreshed data model, erasure design, authentication design, Claude client policy, tool registry and assistant loop, layered prompt-injection defence, write and approval policy, deployment topology, capacity and recovery design, and traceability. |
| 1.1 | 2026-12-11 | Approved. Section 18 items are carried into the Low-Level Design. |

---

# 1. Introduction

## 1.1 Purpose

This document describes the high-level architecture of G1 Smart CRM: its components and their responsibilities, how they interact, the technology choices, data flows, security architecture, AI integration, and deployment. It is the basis for the Low-Level Design (LLD) and the database design.

## 1.2 Scope

The architecture covers every Must requirement of FRD v1.2 and the non-functional targets of BRD v1.2 §7. Section 17 maps them to this document.

## 1.3 Architectural Goals

1. **Isolation by construction.** No code path can read or write another organization's data, or records outside the user's visibility, without passing through the same enforced checks.
2. **AI under backend control.** Claude never touches the database. All AI data access goes through backend services with the user's permissions, and all AI output is validated before use.
3. **No unapproved AI writes.** In v1 the AI cannot change CRM data; the single automatic write (AI scores) is explicit and labelled.
4. **Simple to run.** One codebase, one database, few moving parts, containerized.
5. **Testable and observable.** Security rules are covered by automated tests; failures are visible on the platform health page.

## 1.4 Mandatory Architecture Rules

These rules apply to every component. A design or code change that breaks one of them is rejected.

| ID | Rule | Enforced by |
|---|---|---|
| AR-1 | Claude never accesses PostgreSQL. It has no credentials, connection or query capability. | Section 9.1; the AI Gateway is the only component that calls Claude, and it has no database access of its own. |
| AR-2 | All AI tools execute through backend module services, never through direct table access. | Tool registry (9.6); module boundary rules (2.4). |
| AR-3 | Organization isolation is enforced on every request and job. | Request context (4.3), visibility policy (5), row-level security (6). |
| AR-4 | AI-generated output is validated before it is stored or shown. | Output validators (9.9). |
| AR-5 | AI write operations require explicit user approval. In v1 there is no AI write path at all; AI scores are the one documented automatic write. | Write policy (9.8). |

---

# 2. Architecture Overview

## 2.1 System Context

```mermaid
flowchart LR
    U[Organization users] --> APP[G1 Smart CRM]
    SA[Super Admins] --> APP
    APP --> CLAUDE[Anthropic Claude API]
    APP --> MAIL[Email delivery service]
    APP --> CAP[CAPTCHA service]
    OPS[System administrators] --> APP
```

## 2.2 Container View

```mermaid
flowchart TB
    subgraph Client
      BR[Browser: React SPA]
    end
    subgraph Host[Application host]
      NG[Nginx: TLS, static files, reverse proxy, rate limits]
      API[API service: FastAPI]
      WK[Worker: background jobs]
      SC[Scheduler: periodic jobs, single instance]
      FS[(Temporary file storage: imports and exports)]
    end
    DB[(PostgreSQL: data, job queue)]
    CL[Anthropic Claude API]
    EM[Email delivery service]

    BR --> NG
    NG --> API
    API --> DB
    WK --> DB
    SC --> DB
    API --> FS
    WK --> FS
    API --> CL
    WK --> CL
    WK --> EM
```

The API and worker run the same codebase and image with different entry points. Both reach Claude only through the AI Gateway (Section 9).

## 2.3 Layers

| Layer | Responsibility |
|---|---|
| Presentation (React SPA) | Screens, forms, safe display of AI output (AI-C10), assistant chat with streaming. |
| API (FastAPI routers) | Routing, request and response schemas, building the request context, mapping errors. No business logic. |
| Application (module services) | Business rules, permission and visibility checks, transactions, audit entries. |
| AI orchestration | Context building, prompts, the Claude client, tool registry, assistant loop, output validation, usage metering. |
| Data access (repositories) | SQLAlchemy queries; every query takes a mandatory scope (Section 5). |
| Infrastructure | Settings, logging, email, file storage, job queue, security utilities. |

## 2.4 Modules and Ownership

Each module owns its tables. Other modules use its **public service interface** only; they never import its repositories or ORM models.

| Module | Responsibilities | Owns tables | FRD |
|---|---|---|---|
| identity | Signup, login, tokens, sessions, MFA, invitations, verification, password reset | `auth.*` (Section 7.3) | AUTH |
| organization | Organization settings, users, teams, pipeline stages, AI settings, closure | organizations, users, teams, pipeline_stages | ORG |
| platform | Super Admin console, platform audit, health, global settings | platform_users, platform_audit, platform_settings | PLAT |
| leads | Leads, status lifecycle, conversion, bulk actions | leads | LEAD |
| customers | Customers, contacts, reassignment of linked records | customers, contacts | CUST |
| sales | Opportunities, stages, Kanban | opportunities | OPP |
| work | Tasks and activities | tasks, activities | TASK, ACT |
| reporting | Dashboard metrics and the sales performance report (read-only queries across CRM tables through a reporting read model) | none | DASH |
| dataio | CSV import and export | imports, exports | IMP |
| notifications | In-app notifications | notifications | NOTIF |
| audit | CRM audit trail, archiving rules, erasure | audit_entries | AUD |
| ai | Scoring, follow-ups, assistant, AI logs, usage limits | ai_score_records, ai_conversations, ai_messages, ai_logs, ai_usage | AI |
| shared | Request context, visibility policy, job queue, email, file storage, errors | jobs | — |

**Boundary rules (checked in CI with `import-linter`):**
- A module imports another module only through that module's `service` package.
- The `ai` module may import other modules' services, never their repositories or models.
- The `reporting` module reads CRM tables through dedicated read-only query functions that apply the visibility scope; it writes nothing.
- Only the `audit` module writes audit entries; other modules call its service.

---

# 3. Technology Stack

| Concern | Technology |
|---|---|
| Language | Python 3.12+ |
| Web framework | FastAPI (async), Uvicorn workers |
| Database | PostgreSQL 16+ with `pg_trgm` |
| Database access | SQLAlchemy 2.x (async) with asyncpg |
| Migrations | Alembic |
| Validation | Pydantic v2; settings with `pydantic-settings` |
| Background jobs | PostgreSQL-backed queue (`SELECT … FOR UPDATE SKIP LOCKED`); library choice (for example Procrastinate, or an in-house table) in the LLD |
| AI | Anthropic Python SDK (`anthropic`) |
| Password hashing | Argon2id |
| Tokens | JWT access tokens; opaque refresh tokens stored hashed |
| Super Admin MFA | TOTP (RFC 6238) |
| Email | SMTP adapter; provider to be selected |
| CAPTCHA | Provider to be selected |
| Frontend | React + TypeScript; markdown renderer with HTML and images disabled |
| Testing | Pytest, plus a tenant-isolation test suite and an AI evaluation suite |
| Architecture checks | `import-linter` |
| Containers | Docker; Docker Compose for development and the initial production host |
| Reverse proxy | Nginx |

---

# 4. Backend Application Architecture (FastAPI)

## 4.1 Concurrency Model

The backend is **fully asynchronous**: async FastAPI endpoints, async SQLAlchemy with asyncpg, and the async Anthropic client. AI calls can take up to 60 seconds and must not block other requests. Blocking libraries (for example CSV parsing of large files) run in the worker, not in request handlers.

## 4.2 Request Pipeline

```mermaid
flowchart LR
    R[Request] --> M1[Correlation ID]
    M1 --> M2[Security headers]
    M2 --> D1[Authenticate token]
    D1 --> D2[Load request context from database]
    D2 --> D3[Begin transaction and set organization]
    D3 --> H[Router handler]
    H --> S[Module service]
    S --> RP[Repository with scope]
    RP --> DB[(PostgreSQL with RLS)]
```

1. **Authenticate:** verify the access token's signature and expiry. The token carries only user ID, session ID and expiry.
2. **Load request context:** read the user's current role, team, status and organization status from the database on every request (FRD VIS-11). Deactivated users, revoked sessions and suspended or closing organizations are refused here.
3. **Begin transaction:** one transaction per request. The first statement is `SET LOCAL app.org_id = …` (Section 6.3).
4. **Handler → service → repository**, all receiving the request context.
5. **Commit or roll back**; map errors to the ERR-01 format.

## 4.3 Request Context

An immutable object built in step 2 and passed explicitly to every service call and job:

| Field | Purpose |
|---|---|
| user_id, organization_id | Identity and tenant. |
| role, team_id, managed_team_member_ids | Permissions and visibility. |
| viewer_scope | For Viewers. |
| time zone | Date ranges and display. |
| correlation_id | Logging and error reference IDs. |
| actor_type | User, Super Admin, or System (jobs). |

Code cannot create a request context from request input; only the authentication dependency and the job runner (Section 8) construct one.

## 4.4 Errors, Settings and API Documentation

- One exception handler maps domain errors to the ERR-01 format and status codes in FRD §16. Unexpected errors return 500 with the correlation ID only.
- Settings come from environment variables through `pydantic-settings`; secrets are never committed.
- OpenAPI is generated from the routers and published per environment (disabled publicly in production).

## 4.5 Streaming

The assistant streams its answer to the browser with server-sent events, so users see progress during answers that can take up to 60 seconds.

---

# 5. Authorization and Visibility

## 5.1 Two Checks on Every Operation

1. **Permission:** may this role perform this action? A permission map implements FRD §4.1.
2. **Visibility:** may this user see this record? The **visibility policy** turns the request context into a scope: a set of SQL conditions implementing FRD VIS-02 to VIS-07.

## 5.2 Scope Enforcement

- Every repository read method takes a scope argument; it has no default, so a query cannot be written without one.
- Lists, search, dashboards, reports, exports, notifications links and every AI tool use the same policy.
- A record outside the scope is reported as not found (VIS-08).
- Every record ID in a request body (customer, contact, owner, assignee, related record) is resolved through the scope before use (VIS-10).
- Writes check permission and visibility, then the audit service records the change in the same transaction.

## 5.3 Duplicate Checks

Duplicate checks (LEAD-07, CUST-04) are the one deliberate exception: they search the whole organization, and return only "possible duplicate exists" for matches outside the user's scope (FRD Decision D9).

---

# 6. Multi-Tenant Security

## 6.1 Defence in Depth

| Layer | Protection |
|---|---|
| 1. Request context | Organization comes from the authenticated user, never from input. |
| 2. Visibility policy | Every query is scoped to organization and visible records. |
| 3. Composite foreign keys | References use `(organization_id, id)`, so the database rejects links between organizations. |
| 4. Row-level security | PostgreSQL filters every tenant table by `app.org_id`, even if application code is wrong. |
| 5. Tests | The isolation test suite runs in CI on every change. |

## 6.2 Database Roles

| Role | Used by | Rights |
|---|---|---|
| `crm_owner` | Nobody at runtime | Owns all tables. |
| `crm_migrate` | Migration step only | Schema changes. |
| `crm_app` | API and worker | Read and write tenant tables under RLS. No `UPDATE` or `DELETE` on audit tables. Not owner, not superuser, no `BYPASSRLS`. |
| `crm_auth` | Login and token lookups (through functions only) | `EXECUTE` on the authentication lookup functions in Section 6.4. |
| `crm_platform` | Platform console | Platform tables and organization metadata; no CRM tables. |
| Function owners for erasure and purge | Called through `SECURITY DEFINER` functions | Section 7.5. |

## 6.3 Row-Level Security Rules

- Every tenant table has `organization_id`, RLS enabled, and `FORCE ROW LEVEL SECURITY`.
- Policy: `organization_id = current_setting('app.org_id')::uuid`, for both reading and writing.
- The organization is set with `SET LOCAL` inside the transaction, so it can never carry over to the next use of a pooled connection; this is also compatible with PgBouncer in transaction mode.
- If `app.org_id` is not set, every policy returns no rows.
- CI tests:
  - With no organization set, every tenant table returns zero rows.
  - A request authenticated as organization A, asking for an ID from organization B, gets 404.
  - The application's database role cannot update or delete audit entries.

## 6.4 Authentication Before the Organization Is Known

Login, refresh, password reset, verification and invitation acceptance happen before the organization is known. Instead of bypassing RLS, these use a small set of `SECURITY DEFINER` functions (for example "find login record by email", "find session by refresh token hash") owned by a role that can read only the `auth` schema. The functions return the minimum fields needed and cannot list or search.

## 6.5 Platform Separation

Super Admins are platform users in a separate table and use the `crm_platform` role. The platform module has no access to CRM tables (FRD PLAT-06). Health metrics are aggregates without CRM data.

## 6.6 Background Jobs and Files

- Each job stores its organization and, when relevant, the user who caused it. The job runner builds a request context of type System or that user before running, and sets `app.org_id` in the job's transaction (FRD VIS-12).
- Import and export files are stored under an organization-specific path, downloaded through short-lived signed links checked against the requesting user, and deleted by a purge job after 24 hours.

---

# 7. Database Architecture

## 7.1 Conventions

- IDs are UUIDv7: not guessable, and they keep indexes efficient.
- Every tenant table has `organization_id`, `created_at`, `updated_at`, `created_by`, and, where archiving applies, `archived_at`.
- Composite unique key `(organization_id, id)` on tenant tables; foreign keys reference it.
- Composite indexes start with `organization_id`. Partial indexes exclude archived rows for list and search queries.
- Money uses `numeric(14,2)`; times use `timestamptz` in UTC.
- Enumerations are PostgreSQL enum types or check constraints, documented in the LLD.

## 7.2 Table Catalogue

| Module | Tables |
|---|---|
| organization | organizations, users, teams, pipeline_stages |
| identity (`auth` schema) | credentials, sessions (refresh token hashes, token family, revoked flag), one_time_tokens (verification, reset, invitation, email change; stored hashed), mfa_secrets (Super Admins, encrypted), login_attempts |
| platform | platform_users, platform_audit, platform_settings |
| leads | leads |
| customers | customers, contacts |
| sales | opportunities |
| work | tasks, activities |
| dataio | imports, exports |
| notifications | notifications |
| audit | audit_entries, security_events |
| ai | ai_score_records, ai_conversations, ai_messages (including feedback), ai_logs, ai_usage (per organization per month, including reservations) |
| shared | jobs |

Each user has one role (a column on users). There are no separate role tables in v1.

## 7.3 Links to One of Several Record Types

Tasks and activities link to one lead, contact, customer or opportunity. They use four nullable composite foreign keys and a check constraint that exactly one (activities) or at most one (tasks) is set. This keeps database-enforced integrity and same-organization checks, which a generic "type + ID" pair cannot.

## 7.4 Search

Global search and list text filters use `pg_trgm` indexes on normalized name, email, company name and phone (E.164) columns. Duplicate checks use exact indexes on normalized email and phone.

## 7.5 Audit, Erasure and Closure

- `audit_entries` and `security_events` are append-only for `crm_app` (database privileges).
- **Erasure (FRD AUD-20, AUD-02 exception):** a `SECURITY DEFINER` function `erase_personal_data(record_type, record_id)`. It can only: replace personal fields on that lead or contact, clear the listed text fields, delete its AI score records, and remove personal values from that record's audit entries. It writes its own audit entry. The application role may execute it but cannot update audit tables itself.
- **Closure (FRD ORG-22):** a `SECURITY DEFINER` function `purge_organization(org_id)`, executed only by the scheduled closure job after the 30-day period, deletes all of the organization's rows and records a platform audit entry.

## 7.6 Retention

Scheduled jobs delete: AI logs and conversations after 12 months; security events after 24 months; notifications after 90 days; temporary files after 24 hours; expired one-time tokens and sessions daily.

## 7.7 Backups and Migrations

- Managed PostgreSQL with daily snapshots kept 30 days **and** continuous WAL archiving for point-in-time recovery. This meets the 24-hour recovery point objective with a large margin.
- Restores are rehearsed every quarter against the 4-hour recovery time objective.
- Alembic migrations run as a one-off step before a release, using `crm_migrate`. Migrations must be backward compatible with the previous release, so the application can roll back.

---

# 8. Background Jobs

## 8.1 Design

- Jobs are rows in the `jobs` table, claimed by workers with `SELECT … FOR UPDATE SKIP LOCKED`.
- Each job has type, organization, acting user, payload, attempt count, next run time and status.
- Jobs are idempotent (safe to run twice). Failed jobs retry with exponential backoff; after the maximum attempts they are marked Dead and shown on the platform health page.
- The scheduler runs as a single instance and only inserts periodic jobs; workers do the work.
- AI jobs respect a per-organization concurrency limit, so one organization cannot use all AI capacity.

## 8.2 Job Types

| Job | Trigger | FRD |
|---|---|---|
| Score lead | Lead created through the form; Re-analyse | AI-01 |
| Expire stuck scoring | Every minute | AI-10 |
| Import file | Import confirmed | IMP-02 |
| Build export file | Export requested | IMP-06 |
| Overdue task notifications | Every 5 minutes | NOTIF-02 |
| Send email | Signup, invitation, reset, email change, closure | AUTH, ORG-20 |
| Retention purge | Daily | AUD-05, AI-43, NOTIF-01 |
| Organization closure purge | Daily; closes organizations past 30 days | ORG-22 |
| Temporary file purge | Hourly | Section 6.6 |
| Health metrics rollup | Every 5 minutes | PLAT-08 |

---

# 9. AI Architecture

## 9.1 Principles

1. Claude receives only what a context builder deliberately sends, and only through the AI Gateway (AR-1).
2. Claude's only way to obtain more data is to request a registered tool, which the backend runs through module services with the user's request context (AR-2, AR-3).
3. Nothing Claude returns is trusted: structured output is validated, text is displayed safely, and tool requests are checked (AR-4).
4. No tool changes data in v1 (AR-5).

## 9.2 Components

```mermaid
flowchart TB
    subgraph ai[AI module]
      FS[Feature services: scoring, follow-up, assistant]
      CB[Context builders]
      PR[Prompt registry]
      TR[Tool registry]
      TE[Tool executor]
      LOOP[Assistant loop]
      GW[AI Gateway: Claude client]
      VAL[Output validators]
      UM[Usage meter]
      LOG[AI log writer]
    end
    SVC[Module services: leads, customers, sales, work, reporting]
    CL[Claude API]

    FS --> CB --> SVC
    FS --> PR
    FS --> GW
    LOOP --> GW
    LOOP --> TE --> TR
    TE --> SVC
    GW --> UM
    GW --> CL
    FS --> VAL
    LOOP --> VAL
    GW --> LOG
    TE --> LOG
```

| Component | Responsibility |
|---|---|
| Feature services | Run each AI feature; check the AI switch and permissions first. |
| Context builders | Fetch data **through module services** and produce a minimal input with only the fields the FRD lists (AI-03, AI-22). CRM text is wrapped and marked as untrusted data. |
| Prompt registry | Versioned system prompts, rubric and schemas per feature, stored in code. Each version has an ID recorded in AI logs and score records. |
| AI Gateway | The only component that calls Claude. Applies the client policy (9.3), usage limits, refusal and truncation handling, and logging. Has no database access except through the usage meter and log writer. |
| Tool registry and executor | Section 9.6. |
| Assistant loop | Section 9.6. |
| Output validators | Section 9.9. |
| Usage meter | Reserves estimated tokens before a call and records actual usage from the response (AI-50). |
| AI log writer | Writes AI-40 entries, referring to stored outputs rather than copying them (AI-41). |

## 9.3 Claude Client Policy

| Setting | Lead scoring (worker) | Follow-up (interactive) | Assistant (interactive) |
|---|---|---|---|
| Output method | Structured outputs with the scoring schema (SDK `messages.parse()` with a Pydantic model) | Structured outputs (subject, body, next action) | Text with strict read-only tools |
| Client timeout per call | 30 s | 30 s | 30 s; whole answer ≤ 60 s |
| SDK retries | 2 (background, within the 2-minute limit in AI-10) | 0 on timeouts; 1 on 429/529 if time remains | 0 on timeouts; 1 on 429/529 if time remains |
| Schema retry | Once (AI-C4) | Once | Not applicable |
| Streaming | No | No | Yes, to the browser |

- **SDK defaults must not be used.** The Anthropic Python SDK defaults to a 10-minute timeout and 2 retries, and it retries timeouts, so the defaults cannot meet the FRD time limits. Every client is created with explicit settings.
- **Model and effort** are configuration per feature: model ID, `effort` level, prompt version and rubric version are stored together. Initial model: `claude-opus-5-5`. On that model `effort` defaults to `medium`, so it is always set explicitly. Initial values are tuned with the evaluation suite (9.11); the cost estimate for the AI limits is part of the LLD.
- **Forced tool choice is not used.** Current Opus models reject forced `tool_choice`; structured outputs are used where a fixed JSON shape is needed.
- **Response checks before use:** a `refusal` stop reason is treated as a failed request with the message "The AI could not process this request"; a response that stopped at `max_tokens` is invalid. Both are logged with their outcome. The LLD decides whether to use the API's server-side fallback on refusals.
- **Error mapping:** Anthropic 429 → our 429 (or "Limit reached" for background scoring retries); 529 and 5xx → 503; timeouts → 503 with a retry option.
- **Prompt caching:** the system prompt, rubric and tool definitions are fixed and placed first; per-request data comes after them. The assistant resends its tool definitions on every turn, so this significantly reduces cost.
- **Data handling:** a data processing agreement with Anthropic is a go-live condition. Whether to request zero data retention, and which features remain available under it, is decided before go-live.
- **Credentials:** one Anthropic API key per environment, held in the secrets store, used only by the AI Gateway. Outbound traffic from the host to Anthropic is allowed explicitly.

## 9.4 Lead Scoring Flow

```mermaid
sequenceDiagram
    actor User
    participant API as API service
    participant Q as Job queue
    participant W as Worker
    participant FSV as Scoring service
    participant LS as Lead service
    participant GW as AI Gateway
    participant C as Claude API

    User->>API: Create lead
    API->>LS: Save lead (transaction)
    LS->>Q: Enqueue "score lead" (same transaction)
    API-->>User: Lead saved, status Scoring
    W->>Q: Claim job, build request context
    W->>FSV: Run scoring
    FSV->>FSV: Check AI switch and usage limit
    FSV->>LS: Get scoring input (allowed fields only)
    FSV->>GW: Score request (prompt + rubric version)
    GW->>C: Structured output request
    C-->>GW: JSON result
    GW-->>FSV: Parsed result
    FSV->>FSV: Validate, derive category, check criteria
    FSV->>LS: Save score record and update lead
```

If validation fails after one retry, or the call fails, the lead keeps its previous valid score and shows Failed (AI-06).

## 9.5 Follow-up Flow

The follow-up service builds its context through the lead and work services (AI-22), calls the gateway, validates the result (9.9) and returns a draft. **Nothing is stored.** Saving a draft note is a separate, normal call to the activities API made by the user's explicit action (AI-26); the AI module cannot call it.

## 9.6 Assistant: Tool Registry and Loop

**Tool registry.** Each tool is one registry entry:

| Attribute | Purpose |
|---|---|
| name, description | Shown to Claude. |
| input schema | JSON Schema with `strict: true` and no extra properties. No organization or user identity parameters. |
| allowed roles | For example, `get_team_performance` is for Org Admins and Managers only. |
| access mode | `read_only` for every v1 tool. The executor refuses any tool not marked `read_only`. |
| service function | The module service called, for example `LeadService.search(ctx, filters)`. |
| output fields | The only fields returned to Claude. List tools return no email or phone. |
| limits | At most 50 rows and a maximum result size in tokens. |

**v1 tools** (FRD AI-32): search_leads, get_lead_details, search_customers, get_customer_details, search_contacts, get_contact_details, search_opportunities, get_opportunity_details, get_pending_tasks, list_activities, get_pipeline_summary, get_sales_summary, get_team_performance (13 tools).

**Tool executor**, for every call Claude requests:
1. Look up the tool; reject unknown tools.
2. Check the user's role may use it.
3. Validate the arguments against the schema; reject invalid ones.
4. Resolve owner filters and IDs through the visibility policy.
5. Call the service function with the **user's request context**, which comes from the authenticated request and never from Claude.
6. Keep only the permitted fields, apply the limits, wrap CRM text as untrusted data.
7. Log the call (AI-40).

**Assistant loop** (our own loop on the Messages API):

```mermaid
sequenceDiagram
    actor User
    participant API as API service
    participant L as Assistant loop
    participant GW as AI Gateway
    participant C as Claude API
    participant TE as Tool executor
    participant S as Module services

    User->>API: Question (SSE)
    API->>L: Question + request context
    L->>L: Check AI switch and usage limit
    loop Up to 10 tool calls, within 60 s
        L->>GW: Conversation + tools
        GW->>C: Request
        C-->>GW: Tool requests or final answer
        GW-->>L: Response (refusal / truncation checked)
        L->>TE: Run each requested tool
        TE->>S: Service calls with user context
        S-->>TE: Scoped results
        TE-->>L: All results in one message
    end
    L->>L: Validate answer (links, display rules)
    L-->>API: Stream answer
    API-->>User: Answer with record links
```

- All tool results from one Claude turn are returned together in a single message; failed calls return an error result instead of being dropped.
- When the limits are reached, the loop stops and tells the user the question was too broad.
- Conversations are stored per user (AI-30); reopening one applies current visibility to its links.

## 9.7 Prompt-Injection Defence

Defence does not rely on Claude obeying instructions. The layers, from most to least important:

| Layer | Measure | Limits the damage to |
|---|---|---|
| 1. Capability | Tools are read-only and run with the user's own visibility. | Injected text can at most mislead an answer; it cannot change data or reveal records the user cannot already see. |
| 2. Minimal context | Context builders send only listed fields; no names, emails or phones for scoring. | Less data available to misuse. |
| 3. Data marking | CRM text is wrapped and labelled as untrusted data; system prompts say never to follow instructions inside it. | Fewer successful injections. |
| 4. Output display | Plain text and limited formatting only; no HTML, scripts or images; links only to in-application records; a Content-Security-Policy header blocks outside images and scripts. | Blocks data leaking out through rendered output. |
| 5. Output checks | Record links in answers must match IDs returned by tools in this answer and visible to the user; follow-ups are checked for invented interactions where possible (9.9). | Catches misleading references. |
| 6. Score integrity | Scores are advisory and never used to rank users; injection tests run in CI (AI-13). | Removes the incentive and detects regressions. |
| 7. No outside access | v1 tools never fetch URLs or call outside services. | Rules out server-side request forgery through the AI. |

## 9.8 Write and Approval Policy

- **v1 has no AI write path.** The tool executor refuses any tool not marked read-only, and no read-only tool calls a write service.
- **AI scores** are the single automatic write. They are stored as labelled AI annotations by the scoring service, never change user-entered fields, and are exempt from approval by BRD §8.7 and FRD AI-C9.
- **Follow-up drafts** are saved only when the user confirms, through the normal activities API, as the user's own action (AI-26).
- **Recommendations** (such as "Disqualify") are never executed; "Create task from recommendation" opens a prefilled form the user must submit (AI-08).
- **Future AI writes (v2):** AI proposes a change as a stored proposal; the user approves or rejects it; the backend executes the approved change through the normal service with the user's context. The AI log's approval status field (AI-44) is reserved for this.

## 9.9 Output Validation

| Feature | Validation before storing or showing |
|---|---|
| Lead scoring | Schema parse (Pydantic); score 0–100; a rating for each of the six criteria; field lengths; category derived by the backend; invalid → one retry → Failed; never overwrites a valid score. |
| Follow-up | Schema parse; length limits; no HTML; a check that it does not claim meetings or calls when the lead has no such activities. |
| Assistant | Refusal and truncation checks; display rules (9.7 layer 4); record links checked against tool results and visibility; length limit. |
| All | Labelled "AI-generated" in the interface (AI-C7). |

## 9.10 Usage Limits and Switch

- Before each call: the AI switch (ORG-09) is checked, then the usage meter reserves an estimated number of tokens. If the reservation would exceed the monthly limit, the call is refused ("Limit reached").
- After each call: the reservation is replaced with the actual tokens from the response.
- 80% and 100% notifications are sent once per month (AI-52).

## 9.11 Evaluation and Model Changes

- An evaluation suite runs in CI whenever a prompt, rubric, schema or model changes:
  - Scoring consistency on a fixed set of leads.
  - Score-manipulation tests (AI-13: at least 20 leads).
  - Assistant visibility and injection tests (AI-37 criteria).
  - Follow-ups for leads without activities.
- A model change requires a new prompt/rubric version and a passing evaluation run.

---

# 10. Security Architecture

## 10.1 Authentication

- Access token: JWT, 15 minutes, held in memory by the SPA. Contains user ID, session ID, expiry only.
- Refresh token: opaque, 7 days, in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie scoped to the refresh endpoint; stored hashed with a token family ID. Reuse of an old token revokes the family (AUTH-06).
- The refresh and logout endpoints require a CSRF token.
- Super Admins: password + TOTP; 8-hour sessions (AUTH-12).
- Lockout per account and throttling per IP (AUTH-05); signup protected by CAPTCHA and rate limits (AUTH-01b); identical responses for existing and new emails (AUTH-01a, AUTH-08, AUTH-09).

## 10.2 Web Security

- HTTPS only, with HSTS. Nginx terminates TLS.
- Content-Security-Policy: scripts and images from the application's own origin only; no inline scripts.
- Other headers: `X-Content-Type-Options`, `Referrer-Policy`, frame protection.
- CORS: only the application's own origin.
- CSV exports escape formula characters (IMP-08). Uploads are limited in size and type and parsed only in the worker.

## 10.3 Rate Limiting

- Nginx `limit_req` per IP for signup, login, password reset and AI endpoints.
- Application limits per user and per organization (AI requests, exports, re-analyse once per minute) stored in PostgreSQL, which works with more than one API instance.

## 10.4 Secrets and Logging

- Secrets (database credentials, Anthropic key, JWT signing key, SMTP and CAPTCHA keys, MFA encryption key) come from a secrets store or protected environment files on the host; never from the repository or images.
- Structured JSON logs with a correlation ID. A logging filter blanks known sensitive fields (passwords, tokens, authorization headers, email and phone values). AI logs follow AI-41.

---

# 11. API Architecture

- REST under `/api/v1`, documented with OpenAPI. Endpoint groups follow FRD §15: `/auth`, `/organization`, `/users`, `/teams`, `/leads`, `/customers`, `/contacts`, `/opportunities`, `/tasks`, `/activities`, `/dashboard`, `/reports`, `/imports`, `/exports`, `/notifications`, `/audit-log`, `/ai`, `/platform`.
- Platform endpoints are served under `/platform` and accept only Super Admin sessions.
- Lists use page-based pagination (25 by default, up to 100), sorting and filters as defined per module in the FRD.
- Updates include the record's last-updated time; a mismatch returns 409 (UI-06).
- Long operations (import, export, scoring) return immediately with a job or status reference.
- The assistant endpoint streams with server-sent events.

---

# 12. Deployment Architecture

## 12.1 Environments

| Environment | Purpose | Database |
|---|---|---|
| Development | Local work | PostgreSQL container; a local mail catcher instead of real email |
| Staging | Release testing, evaluation suite, restore rehearsals | Managed PostgreSQL (small) |
| Production | Customers | Managed PostgreSQL with point-in-time recovery |

## 12.2 Production Topology (initial)

```mermaid
flowchart TB
    USERS[Users] --> NG
    subgraph Host[Application host: Docker Compose]
      NG[nginx: TLS, SPA files, proxy, rate limits]
      API1[api x2]
      WK[worker x2]
      SCH[scheduler x1]
      VOL[(Temporary file volume)]
    end
    NG --> API1
    API1 --> PG[(Managed PostgreSQL + PITR)]
    WK --> PG
    SCH --> PG
    API1 --> VOL
    WK --> VOL
    API1 --> CL[Claude API]
    WK --> CL
    WK --> EM[Email service]
```

| Container | Image | Notes |
|---|---|---|
| nginx | Nginx with the built React app | Serves static files; no separate frontend container. |
| api | Backend image, API entry point | Two instances for rolling restarts. |
| worker | Backend image, worker entry point | Two instances. |
| scheduler | Backend image, scheduler entry point | Exactly one instance. |
| migrate | Backend image, migration entry point | Runs once before each release, then exits. |

## 12.3 Container Standards

- Images run as a non-root user, with pinned base image versions and dependency lock files.
- Every service has a health check; Compose restarts failed containers.
- The database is not reachable from the internet; only Nginx exposes ports (443, and 80 redirecting to 443).
- Releases: build images in CI → run the migration step → replace api and worker instances one at a time.

---

# 13. Capacity, Scalability and Reliability

## 13.1 Capacity Estimate (to be confirmed by load testing)

| Target (BRD §7) | Design estimate |
|---|---|
| 100 organizations × 50 concurrent users | Up to 5,000 concurrent users. At one request every 20–30 seconds per active user: about 170–250 requests per second at peak. |
| API | 2 api containers × 4 Uvicorn workers (async) on an 8-vCPU host. |
| Database | Managed PostgreSQL, 4 vCPU / 16 GB to start; connection pool sized to stay well under its connection limit. |
| Data | 100k leads and 100k contacts per organization (up to 10M each platform-wide) is well within one PostgreSQL instance with the indexes in 7.1 and 7.4. |
| AI | Bounded by the Anthropic account's rate limits, shared by all organizations; protected by per-organization concurrency limits (8.1) and usage limits (9.10). |

## 13.2 Availability and Recovery

- Target 99.5% per month, excluding AI features.
- The managed database provides automatic failover (if the HA option is chosen) and point-in-time recovery.
- The application host is stateless apart from temporary files; it can be rebuilt from images and configuration within about an hour, which is within the 4-hour recovery time objective.
- A single host is the main availability risk. If monitoring shows it cannot hold 99.5%, add a second host behind a load balancer; the design already allows it (stateless API, database-backed jobs and rate limits).

## 13.3 Degradation Behaviour

| Failure | Behaviour |
|---|---|
| Claude unavailable or slow | CRM works normally; AI features show a clear error; scoring jobs retry, then mark Failed. |
| Usage limit reached | AI features refuse with "Limit reached"; nothing else is affected. |
| Email service down | Email jobs retry with backoff; users can request emails again. |
| Worker down | Jobs wait in the queue; scoring shows Scoring, then Failed after 2 minutes, and can be retried. |

## 13.4 Scaling Path

More api and worker instances → a second host behind a load balancer → database read replica for reporting → caching only where measurements show a need. Module boundaries allow a module to be extracted into a separate service later if it needs to scale independently.

---

# 14. Observability

- Structured JSON logs with correlation IDs, shipped to central storage.
- Metrics: request rate, latency and errors per endpoint; job queue depth, age and dead jobs; AI calls, latency, errors, refusals and tokens per feature; database connections.
- The platform health page (PLAT-08) reads aggregated metrics only.
- Alerts: error rate, p95 latency above 500 ms, queue age, dead jobs, failed backups, AI error rate, disk space.

---

# 15. Architecture Decisions

| ID | Decision | Alternatives considered | Reason |
|---|---|---|---|
| ADR-01 | Modular monolith with enforced boundaries | Microservices | Simpler to build and run for an MVP; boundaries keep later extraction possible. |
| ADR-02 | Async FastAPI and async SQLAlchemy | Sync endpoints in a thread pool | AI calls are long; async avoids blocking workers. |
| ADR-03 | Shared database with `organization_id`, RLS and composite foreign keys | Schema or database per organization | Lowest cost and simplest operations at 100 organizations; three layers of isolation. |
| ADR-04 | Visibility policy with mandatory scope in repositories | Visibility checks in each endpoint | One implementation used everywhere, including AI tools. |
| ADR-05 | PostgreSQL-backed job queue | Redis with Celery or RQ | No extra infrastructure; jobs can be queued in the same transaction as the data change. |
| ADR-06 | Own assistant loop on the Messages API | SDK tool runner; hosted agent services | Needs per-call authorization, logging and limits in our backend; tools must run inside our service with the user's context. |
| ADR-07 | Structured outputs for scoring and follow-ups | Parsing free text; forced tool calls | Schema-valid JSON from the API; forced tool choice is rejected by current Opus models. |
| ADR-08 | Refresh token in an HttpOnly cookie; access token in memory | Tokens in local storage | Protects tokens from cross-site scripting. |
| ADR-09 | Erasure and purge through `SECURITY DEFINER` functions | Giving the application update rights on audit tables | Keeps audit append-only for normal code. |
| ADR-10 | Docker Compose on one host with managed PostgreSQL | Kubernetes | Enough for the initial capacity; lower operating cost. |

---

# 16. Risks and Mitigation

| Risk | Mitigation |
|---|---|
| Row-level security misconfigured | Database roles and rules in 6.2–6.3; CI isolation tests. |
| Code bypasses visibility | Mandatory scope in repositories; import rules; tests per role. |
| AI module reads CRM tables directly | Boundary rules in CI; context builders use services only. |
| Prompt injection | Layered defence (9.7); evaluation suite in CI. |
| Score manipulation | AI-13 safeguards; scores not used to assess users. |
| AI hallucination | Structured outputs, validation, answers based only on tool results, record link checks. |
| Personal data sent to Anthropic | Minimal context; DPA; retention decision before go-live; AI switch per organization. |
| AI cost or rate limits | Usage limits with reservations; per-organization concurrency; prompt caching. |
| AI outage | Timeouts, graceful failure, retries for background jobs. |
| Signup abuse | CAPTCHA, rate limits, trial AI limits. |
| Background job failure | Retries, dead-job alerts, idempotent jobs. |
| Single application host | Stateless design, rebuild procedure, option of a second host. |
| Data loss | Point-in-time recovery, quarterly restore rehearsal. |

---

# 17. Traceability

## 17.1 FRD Modules

| FRD | HLD |
|---|---|
| Section 4 (permissions, visibility VIS-01–12) | 4.2, 4.3, 5, 6 |
| AUTH | 2.4 (identity), 6.4, 7.2, 10.1 |
| ORG | 2.4 (organization), 7.5 (closure), 8.2, 9.10 |
| PLAT | 2.4 (platform), 6.5, 14 |
| LEAD, CUST, OPP, TASK, ACT | 2.4, 5, 7.1–7.4 |
| DASH | 2.4 (reporting), 5.2 |
| IMP | 2.4 (dataio), 6.6, 8.2, 10.2 |
| NOTIF | 2.4, 8.2 |
| AUD | 2.4 (audit), 7.5, 7.6 |
| AI-C1–C10 | 1.4, 9.1–9.3, 9.7–9.9 |
| AI-01–13 (scoring) | 8.2, 9.3, 9.4, 9.9, 9.11 |
| AI-20–28 (follow-up) | 9.5, 9.9 |
| AI-30–38 (assistant) | 4.5, 9.6, 9.7, 9.9 |
| AI-40–44 (logging) | 9.2, 9.8 |
| AI-50–52 (limits) | 9.10 |
| ERR, UI-06 | 4.4, 11 |

## 17.2 BRD Non-Functional Requirements

| BRD §7 | HLD |
|---|---|
| Performance | 4.1, 7.1, 7.4, 13.1 |
| Capacity | 13.1 |
| Availability and recovery | 7.7, 13.2 |
| Security | 6, 10 |
| Data protection | 7.5, 7.6, 9.3, 9.7 |
| Scalability | 13.4 |
| Reliability | 8, 13.3 |
| Maintainability | 2.4, 15 |
| Usability | 4.5 (streaming); WCAG in the frontend LLD |

---

# 18. Items for the Low-Level Design

1. Job queue library or in-house implementation.
2. Exact RLS policies, database functions and grants.
3. Tool schemas and output fields for each assistant tool.
4. Prompt, rubric and schema texts with version IDs; initial effort per feature; whether to use server-side refusal fallback.
5. AI cost estimate, and the trial and default monthly token limits (FRD open question 4).
6. Email and CAPTCHA providers; hosting provider and region.
7. Whether to request zero data retention from Anthropic.
8. Load test plan to confirm 13.1.

---

# 19. Architecture Approval

**Document:** G1 Smart CRM – High-Level Design  
**Version:** 1.1  
**Status:** Approved (2026-12-11)

| Role | Name | Decision | Date |
|---|---|---|---|
| Project Owner (sole approving authority) | – | Approved (v1.1) | 2026-12-11 |
| Principal Architect | – | Not applicable: no separate approver (sole approving authority: Project Owner) | – |
| Technical Lead | – | Not applicable: no separate approver (sole approving authority: Project Owner) | – |
| Security Reviewer | – | Not applicable: no separate approver (sole approving authority: Project Owner) | – |
| Product Owner / Sponsor | – | Not applicable: no separate approver (sole approving authority: Project Owner) | – |

**Approval authority (2026-12-11):** the Project Owner is the sole approving authority for this project; there are no separate mandatory approvers or reviewers. The other roles below are therefore not applicable. This records the approval authority only; the content of this document is unchanged. LLD AD-1 (separate API, worker and scheduler database identities), approved with LLD Section 2, still needs the HLD 6.2 text amended; until then LLD Section 2.5.1 applies.

Approval requires BRD v1.2 and FRD v1.2 to be approved first. Approval of this document authorizes the Low-Level Design and database design.
