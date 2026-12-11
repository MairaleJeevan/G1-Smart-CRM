# G1 SMART CRM
# LOW-LEVEL DESIGN DOCUMENT (LLD)

**Document Version:** 1.6  
**Project:** G1 Smart CRM  
**Reference Documents:** 01-BRD.md (v1.2), 02-FRD.md (v1.2), 03-HLD.md (v1.1)  
**Approval authority:** the Project Owner, sole approving authority (see "Approval Authority" below)  
**Status:** Section 2 (v0.6) and Section 3 (v0.8) **Approved by the Project Owner on 2026-12-11**, subject to the open decision requests listed in Sections 2.14.1 and 3.13.1. Section 1 **Approved by the Project Owner on 2026-12-11**, with refinements R-1 to R-15 and X-1 to X-6 taking precedence until they are folded in. Section 4 (v0.1), Section 5 (v0.1) and Section 7 (v0.4): **drafts, proposed for Project Owner review, not approved**. Sections 6 and 8: not started.

### Document History

| Version | Date | Summary |
|---|---|---|
| 0.1 | 2026-12-11 | Section 1: backend package architecture. |
| 0.2 | 2026-12-11 | Section 2: detailed database design. Section 1 content unchanged; refinements to it are proposed in Section 2.15. |
| 0.3 | 2026-12-11 | Section 2 corrected after the v0.2 technical review (C1–C9): explicit RFC 9562 UUIDv7 function and test; column-level privileges and controlled functions for organization status, AI quota, erasure and AI score fields; separate API, worker and scheduler database identities (pending an HLD decision); erasure aligned with FRD AUD-20; task and activity visibility aligned with FRD VIS-02/03/06; RLS bypass model; index and checklist exceptions; login sequence; consolidated Section 1 refinements. See Section 2.0. Section 1 content still unchanged. |
| 0.4 | 2026-12-11 | C6 follow-up: RLS consistency across `public`, `auth` and `platform`. Forced RLS and owner policy on every table; policy coverage for every granted role; platform table policies; no `CREATE` left with function owners; view rules; T-DB-01 and T-DB-06 tightened; T-DB-31 and T-DB-32 added; checklist and traceability updated. See Section 2.0.3. No other design change. |
| 0.5 | 2026-12-11 | Section 3: API contracts (conventions, errors, authentication, tenant context, endpoint catalogue, concurrency, rate limits, acceptance tests, traceability, decisions D3-1 to D3-35, open questions and Section 2 gaps). Sections 1 and 2 unchanged. |
| 0.6 | 2026-12-11 | Section 3 technical correction pass (Section 3 only; see Section 3.0.3). Mandatory correction: T-API-41 now expects no activity, an empty follow-up outcome and no automatic `discarded` when the editor or browser is closed without a decision; an explicit Discard is still recorded (T-API-56). The difference from the FRD §13.3 acceptance wording is proposed FRD change FC-3, pending the Product Owner. Cross-section review corrections K2–K20 (module-layer dependencies, service mappings, concurrency, bulk updates without savepoints, platform grants, error codes, export and AI concurrency limits, CORS wording). New pending decisions D3-36 to D3-42; OQ3-11; Section 2 gaps G3-6 to G3-9; R-11 traceability table; ports R-15; Section 1 and 2 inconsistencies X-1 to X-4. All D3 decisions remain pending; D3-27 still needs Principal Architect approval. Sections 1 and 2 unchanged. |
| 0.7 | 2026-12-11 | Section 3 focused correction pass (Section 3 only; see Section 3.0.2). Gap G3-9 withdrawn: the existing function `sec.platform_org_overview()` (Section 2.5.6) supplies the PLAT-02 user count and monthly AI usage, so PLAT-API-01 no longer returns `null`; `ai_monthly_token_limit` comes from the `crm_platform` column grant (Section 2.5.5). Bulk lead actions (LEAD-API-09) now lock the caller's and target user rows and the visible lead rows in a fixed order and validate under those locks (D3-38 revised; new pending D3-43; lock-order rule in 3.9.1; tests T-API-64 and T-API-65). Gaps G3-1, G3-6, G3-7 and G3-8 reviewed: exact limitation, affected API and service, minimum proposed Section 2 change and approver; G3-7 widened to email verification. New Section 1 and 2 observations X-5 and X-6; OQ3-12. All decisions remain pending. Sections 1 and 2 unchanged. |
| 0.8 | 2026-12-11 | Section 2 v0.5: Alembic version table (proposed decision D2-27). `public.alembic_version` is migration metadata, not tenant data: RLS enabled and forced, one `crm_owner` maintenance policy, no privilege for any other role. Migrations reach it only as `crm_owner`; `SET ROLE crm_owner` moves from the start of each revision to `migrations/env.py`, before Alembic reads or creates the table. New Sections 2.3.12 and 2.8.4; T-DB-01, T-DB-11, T-DB-20, T-DB-27 and T-DB-32 updated; T-DB-33 added; checklist item 1c; traceability. Naming inconsistencies N-1 to N-3 recorded with proposed decisions, not resolved (Section 2.11.5). See Section 2.0.2. Sections 1 and 3 unchanged. |
| 0.9 | 2026-12-11 | Finalization review of Sections 2 and 3 on the project owner's instruction. Technical recommendations are recorded as **Project Owner Accepted**; no sign-off by the Principal Architect, Principal Database Architect (Database Owner), Technical Lead, Security Reviewer, Product Owner or Privacy / Legal is assumed. Section 2 v0.6: decision status register (2.14.1); D2-27, AD-1, AD-2, R-1 to R-10 accepted; naming items N-1 to N-3 resolved with explicit names for composite foreign keys, unique constraints and indexes (2.1.2 rule and examples, 2.3, 2.6.2 and T-DB-11 reconciled); Section 3 gaps G3-1, G3-3, G3-6, G3-7 and G3-8 and observation X-5 applied to the schema and functions; `ix_organizations__status_due` added to the index allow-list; `imports` column grant completed; T-DB-34 added. Section 3 v0.8: decision status register (3.13.1); D3-27 changed to the HLD 10.2 option (the worker reads the CSV header); EXP-API-01, IMP-API-01/02 and the AUTH flows updated for the resolved gaps; T-API-66 to T-API-68 added. Product decisions (PD-1 to PD-7, FC-1 to FC-3, D3-20, D3-24, the partial-success part of D3-38, OQ-4, OQ3-3, OQ3-4) remain decision requests with interim defaults. See Sections 2.0.1 and 3.0.1. Section 1 unchanged. |
| 1.0 | 2026-12-11 | **Governance and approval.** Project governance decision: the Project Owner is the sole approving authority; there are no separate mandatory external approvers or reviewers. Section 2 (v0.6) and Section 3 (v0.8) are approved by the Project Owner on 2026-12-11, subject to the open decision requests in Sections 2.14.1 and 3.13.1. The external reviewer sign-offs in Sections 1.19, 2.16 and 3.16 are marked **Not applicable**. Status and approval tables (2.14.1, 2.16, 3.13.1, 3.16) and the current-status statements are updated to match. No reviewer names or signatures are recorded. **No technical content changed:** architecture, database design, RLS, roles, grants, functions, API contracts, security requirements, tests and open decision requests are unchanged; every open decision request stays open, now decided by the Project Owner. Section 1 is also approved by the Project Owner on 2026-12-11; its content is unchanged and the approved refinements R-1 to R-15 and X-1 to X-6 (Sections 2.15 and 3.15) take precedence over it until they are folded in. Section version numbers (Section 2 v0.6, Section 3 v0.8) are unchanged. |
| 1.1 | 2026-12-11 | **Section 4 draft (v0.1): authentication and session design**, proposed for Project Owner review; **not approved**. Sections 1 to 3 unchanged. Section 4 records the gaps (G4-1 to G4-8), proposed Section 1 refinements (R-16 to R-19) and inconsistencies (Y-1 to Y-12) it finds in the approved sections, without applying them. |
| 1.2 | 2026-12-12 | **Section 7 draft (v0.1): frontend architecture**, proposed for Project Owner review; **not approved**. It is based on the UI Step 1 foundation in `frontend/`, and treats Section 4 as a draft throughout. It records principles FE1 to FE12, decisions D7-1 to D7-26, open questions OQ7-1 to OQ7-12, gaps G7-1 to G7-7 in approved documents (not applied), risks RK7-1 to RK7-10 and the test design T-UI-01 to T-UI-34. It also records the investigation of the HydrateFallback test warning and the bundle-size warning, with fixes proposed but not applied. Placed after Section 4, because Sections 5 and 6 are not written yet. Sections 1 to 4 unchanged. |
| 1.3 | 2026-12-12 | **Section 7 draft (v0.2): review corrections**, proposed for Project Owner review; **not approved**. Three corrections from the Project Owner's review of v0.1: organization membership is recorded as provisional, because FRD open question 5 has no recorded decision (7.9.1, D7-27, G7-8); the CSRF wording distinguishes the browser-managed cookie from JavaScript storage (FE4, 7.8.6, 7.12.2, D7-15); cross-tab principal and session changes are specified (7.7.4, 7.8.3, 7.8.5, new 7.8.7, D7-28, RK7-11, T-UI-35, T-UI-36). Sections 1 to 4 unchanged. |
| 1.4 | 2026-12-12 | **Section 7 draft (v0.3): same-principal session changes**, proposed for Project Owner review; **not approved**. The approved contracts cannot distinguish two sessions of the same principal, so 7.8.7 no longer claims to detect every session change. It lists the cases that are detected and those that are not, and sets an interim behaviour (D7-29). The gap and the decision needed are G7-9 and OQ7-13, with new risk RK7-12 and test T-UI-37. Sections 1 to 4 unchanged. |
| 1.5 | 2026-12-12 | **Section 7 draft (v0.4): detection timing**, proposed for Project Owner review; **not approved**. 7.8.7 now says when a change of principal is detected: at the tab's next relevant message or at its next refresh, which is not immediate if messages are missed. It states the maximum delay for an active tab that misses messages, based on the 15-minute access-token lifetime. The detection table, residual case, RK7-11 and T-UI-35 are aligned. Sections 1 to 4 unchanged. |
| 1.6 | 2026-12-12 | **Section 5 draft (v0.1): background jobs**, proposed for Project Owner review; **not approved**. Covers the queue, worker and scheduler; job types, payload contracts and versioning; enqueueing, claiming, lifecycle, retries, idempotency, leases and dead jobs; periodic jobs; tenant and acting-user context; transactions and roles; AI, email, notification, import and export jobs; operator controls, observability, security, tests and traceability. Records decisions D5-1 to D5-24, open questions OQ5-1 to OQ5-9, gaps G5-1 to G5-16, proposed Section 1 refinements R-20 to R-23 (not applied), risks RK5-1 to RK5-14 and tests T-JOB-01 to T-JOB-40. Sections 1 to 4 and Section 7 unchanged. |

### Approval Authority (v1.0)

| Item | Record |
|---|---|
| Approving authority | **The Project Owner**, sole approving authority for this project. |
| Basis | Project governance decision confirmed by the Project Owner on 2026-12-11. |
| External reviewers | None mandatory. The roles named in earlier versions as approvers (Principal Architect, Principal Database Architect / Database Owner, Technical Lead, Security Reviewer, Product Owner, Privacy / Legal) are **not approval authorities**; their sign-off rows are marked Not applicable. |
| Reading earlier text | Where text written before v1.0 names one of those roles as an approver, or describes a decision as pending with one of them, the decision belongs to the Project Owner. Change-log entries before v1.0 (Document History rows 0.1–0.9, Sections 2.0 and 3.0) are kept unchanged as history. |
| What did not change | The technical and security concerns those roles were meant to review remain requirements of this design: RLS, database roles and grants, security functions, tests (T-DB, T-API, T-ARCH, T-ISO) and the security checklist (Section 2.13). An approval does not waive a test; each test must still pass before the feature it covers is accepted. |
| Open decision requests | Stay open until the Project Owner decides each one explicitly. They are listed in Sections 2.14.1 and 3.13.1. |
| Approval history | 2026-12-11: Project Owner approves Section 2 (v0.6) and Section 3 (v0.8), subject to the open decision requests. 2026-12-11: Project Owner approves Section 1, with refinements R-1 to R-15 and X-1 to X-6 taking precedence until they are folded in. |

### Planned Sections

| # | Section | Status |
|---|---|---|
| 1 | Backend package architecture | **Approved** by the Project Owner, 2026-12-11; refinements R-1 to R-15 and X-1 to X-6 take precedence until folded in |
| 2 | Database schema, row-level security, roles and functions | **Approved (v0.6)** by the Project Owner, 2026-12-11; open decision requests in 2.14.1 |
| 3 | API contracts | **Approved (v0.8)** by the Project Owner, 2026-12-11; open decision requests in 3.13.1 |
| 4 | Authentication and session design | **Draft (v0.1)**, proposed; pending Project Owner review |
| 5 | Background jobs | **Draft (v0.1)**, proposed; pending Project Owner review |
| 6 | AI: prompts, schemas, tools, client policy, evaluation | Not started |
| 7 | Frontend architecture | **Draft (v0.4)**, proposed; pending Project Owner review |
| 8 | Deployment, configuration and operations | Not started |

Sections appear in numerical order of those written: Section 7 follows Section 5 until Section 6 is added.

The code in this document defines **interfaces and data shapes only**. Method bodies are `...`; no application code is written in this phase.

---

# 1. Backend Package Architecture

## 1.1 Design Principles

| # | Principle | Source |
|---|---|---|
| P1 | One Python package, `g1crm`, containing independent modules with enforced boundaries. | HLD 2.4, ADR-01 |
| P2 | Fully async: FastAPI, SQLAlchemy 2.x async with asyncpg, async Anthropic client. | HLD 4.1, ADR-02 |
| P3 | Every service method receives a `RequestContext` (or `PlatformContext`) as its first argument. Nothing reads identity from global state. | HLD 4.3 |
| P4 | Every repository method requires a scope argument with no default. | HLD 5.2, ADR-04 |
| P5 | A module's tables, ORM models and repositories are private to it. Other modules use only its `service` package. | HLD 2.4 |
| P6 | Cross-module reactions (notifications, AI scoring trigger, denormalized owner fields) use in-process domain events dispatched inside the same transaction. | Sections 1.9, 1.10 |
| P7 | The composition roots (`g1crm.api`, `g1crm.worker`, `g1crm.scheduler`) are the only packages that wire modules together. | Section 1.8 |
| P8 | Rules that tools can check are checked in CI (`import-linter` plus architecture tests), not left to code review. | Section 1.15 |

## 1.2 Complete Folder Structure

```text
backend/
├── pyproject.toml                  # dependencies, tool config (ruff, mypy, pytest, import-linter)
├── .importlinter                   # boundary contracts (Section 1.14)
├── alembic.ini
├── Dockerfile                      # one image; entry point chosen per container
├── migrations/                     # Alembic (outside the src package graph)
│   ├── env.py                      # imports every module's models for metadata only
│   └── versions/
├── src/
│   └── g1crm/
│       ├── __init__.py
│       │
│       ├── shared/                 # kernel: imported by everyone, imports no module
│       │   ├── __init__.py
│       │   ├── settings.py         # pydantic-settings: Settings, per-environment
│       │   ├── context.py          # RequestContext, PlatformContext, Actor, Role, Permission
│       │   ├── context_factory.py  # the only constructor of contexts (Section 1.5)
│       │   ├── permissions.py      # role → permission map (FRD §4.1)
│       │   ├── visibility.py       # VisibilityScope, OrgScope, VisibilityPolicy, ScopeRule
│       │   ├── errors.py           # G1Error hierarchy (Section 1.12)
│       │   ├── events.py           # DomainEvent, EventBus
│       │   ├── pagination.py       # PageRequest, Page[T], SortSpec
│       │   ├── ids.py              # UUIDv7 generation
│       │   ├── clock.py            # Clock protocol (testable time)
│       │   ├── logging.py          # structured logging, redaction filter
│       │   ├── readonly.py         # @read_only marker for service methods
│       │   ├── db/
│       │   │   ├── base.py         # DeclarativeBase, TenantMixin, TimestampMixin, ArchivableMixin
│       │   │   ├── engine.py       # app engine (role crm_app)
│       │   │   ├── uow.py          # UnitOfWork: transaction + SET LOCAL app.org_id + events
│       │   │   ├── scoped.py       # ScopedRepository base, scope application
│       │   │   ├── auth_engine.py  # engine for role crm_auth (identity module only)
│       │   │   └── platform_engine.py  # engine for role crm_platform (platform module only)
│       │   ├── jobs/
│       │   │   ├── api.py          # JobQueue.enqueue(...) used by services
│       │   │   ├── models.py       # jobs table
│       │   │   └── types.py        # JobType enum, JobPayload base
│       │   ├── email/
│       │   │   └── sender.py       # EmailSender protocol + SMTP adapter
│       │   └── storage/
│       │       └── files.py        # TempFileStore: org-prefixed paths, signed links
│       │
│       ├── modules/
│       │   ├── __init__.py
│       │   ├── leads/              # ── reference layout, identical in every module ──
│       │   │   ├── __init__.py     # empty: nothing is re-exported from the module root
│       │   │   ├── service/        # PUBLIC: the only package other modules may import
│       │   │   │   ├── __init__.py # exports LeadService protocol, DTOs, events, enums
│       │   │   │   ├── interface.py   # LeadService Protocol
│       │   │   │   ├── dtos.py     # LeadCreate, LeadUpdate, LeadView, LeadFilter, LeadScoringInput…
│       │   │   │   ├── events.py   # LeadCreated, LeadOwnerChanged, LeadArchived…
│       │   │   │   └── impl.py     # LeadServiceImpl (imported only by composition roots)
│       │   │   ├── domain/         # PRIVATE: pure rules, no I/O
│       │   │   │   ├── status.py   # lead status state machine (FRD §6.2)
│       │   │   │   ├── conversion.py  # conversion rules (LEAD-10–14)
│       │   │   │   └── duplicates.py  # normalization for duplicate checks
│       │   │   ├── repository/     # PRIVATE
│       │   │   │   ├── models.py   # LeadModel (SQLAlchemy)
│       │   │   │   └── repository.py  # LeadRepository(ScopedRepository)
│       │   │   ├── api/            # PRIVATE: imported only by g1crm.api
│       │   │   │   ├── router.py
│       │   │   │   └── schemas.py  # HTTP request/response models
│       │   │   ├── handlers.py     # PRIVATE: event handlers this module registers
│       │   │   └── jobs.py         # PRIVATE: job handlers (imported only by g1crm.worker)
│       │   │
│       │   ├── identity/           # signup, login, tokens, sessions, MFA, invitations, resets
│       │   │   ├── service/ domain/ repository/ api/ handlers.py jobs.py
│       │   │   └── repository/auth_lookup.py   # calls SECURITY DEFINER functions via auth_engine
│       │   ├── organization/       # org settings, users, teams, pipeline stages, AI switch, closure
│       │   ├── platform/           # Super Admin console, platform audit, health (uses platform_engine)
│       │   ├── customers/          # customers and contacts
│       │   ├── sales/              # opportunities, stage changes, Kanban
│       │   ├── work/               # tasks and activities
│       │   ├── reporting/          # dashboard, performance report (service + api only; no tables)
│       │   ├── dataio/             # CSV import and export
│       │   ├── notifications/      # in-app notifications
│       │   ├── audit/              # audit trail, archiving rules, erasure
│       │   └── ai/                 # see 1.2.1
│       │
│       ├── api/                    # COMPOSITION ROOT (HTTP)
│       │   ├── app.py              # create_app(): routers, middleware, handlers
│       │   ├── container.py        # ServiceContainer: builds module services per unit of work
│       │   ├── deps.py             # FastAPI dependencies: get_uow, get_request_context, get_platform_context
│       │   ├── middleware.py       # correlation ID, security headers
│       │   ├── error_handlers.py   # G1Error → ERR-01 response
│       │   ├── events_wiring.py    # registers every module's event handlers
│       │   └── public_routes.py    # allowlist of unauthenticated routes
│       │
│       ├── worker/                 # COMPOSITION ROOT (jobs)
│       │   ├── main.py             # entry point
│       │   ├── runner.py           # claim → build context → run handler → commit/retry
│       │   └── registry.py         # JobType → handler mapping from modules' jobs.py
│       │
│       ├── scheduler/              # COMPOSITION ROOT (periodic jobs)
│       │   ├── main.py             # entry point; holds a PostgreSQL advisory lock (single instance)
│       │   └── schedule.py         # periodic job table (HLD 8.2)
│       │
│       └── cli/
│           └── platform_admin.py   # create Super Admin (PLAT-01); uses platform module service
│
└── tests/
    └── (Section 1.16)
```

### 1.2.1 AI Module Layout

```text
modules/ai/
├── service/                        # PUBLIC
│   ├── interface.py                # AIScoringService, FollowUpService, AssistantService, AIUsageService
│   ├── dtos.py                     # ScoreResult, FollowUpDraft, AssistantAnswer, UsageSummary…
│   ├── events.py                   # AIScoreRecorded, AILimitThresholdReached
│   └── impl.py
├── gateway/                        # the ONLY package that imports `anthropic`
│   ├── client.py                   # ClaudeGateway: calls Claude; no database access
│   └── policy.py                   # per-feature ClientPolicy (timeout, retries, model, effort)
├── context_builders/               # build minimal inputs FROM MODULE SERVICES ONLY
│   ├── scoring.py
│   └── followup.py
├── prompts/                        # versioned prompts, rubric, output schemas
│   ├── registry.py
│   └── templates/                  # scoring_v1.md, followup_v1.md, assistant_v1.md
├── tools/
│   ├── registry.py                 # ToolSpec definitions (read-only)
│   ├── executor.py                 # ToolExecutor: validate → scope → call service → filter
│   └── definitions/                # one file per source module: leads.py, customers.py, sales.py…
├── assistant/
│   └── loop.py                     # AssistantLoop: tool loop with limits
├── validation/
│   ├── scoring.py
│   ├── followup.py
│   └── answer.py                   # display rules and record-link checks
├── usage/
│   └── meter.py                    # reservation and recording (AI-50)
├── repository/                     # PRIVATE: AI-owned tables only
│   ├── models.py                   # ai_score_records, ai_conversations, ai_messages, ai_logs, ai_usage
│   └── repository.py
├── api/
├── handlers.py                     # e.g. on LeadCreated → enqueue scoring job
└── jobs.py                         # score lead, expire stuck scoring
```

## 1.3 Module Responsibility Matrix

| Module | Responsibilities | Owns tables | Public services | Publishes events | Allowed to depend on |
|---|---|---|---|---|---|
| shared | Contexts, visibility, errors, unit of work, events, jobs API, email, files, settings | jobs | — | — | nothing in `modules` |
| audit | CRM audit trail, security events, archive/restore rules, erasure | audit_entries, security_events | AuditService, ErasureService | — | shared |
| organization | Org settings, users, teams, pipeline stages, AI switch, ideal customer profile, closure | organizations, users, teams, pipeline_stages | OrganizationService, UserDirectory, TeamService, PipelineService, OrganizationPlatformPort | UserDeactivated, UserRoleChanged, TeamMembershipChanged, OrganizationClosureRequested | audit |
| identity | Signup, login, tokens, sessions, MFA, invitations, verification, reset, email change | `auth.*` | IdentityService, SessionService | — | organization, audit |
| customers | Customers and contacts; CUST-07 reassignment (via event) | customers, contacts | CustomerService, ContactService | CustomerCreated, CustomerOwnerChanged, ContactOwnerChanged, CustomerArchived | organization, audit |
| sales | Opportunities, stage changes, Kanban, owner at close | opportunities | OpportunityService | OpportunityOwnerChanged, OpportunityStageChanged | customers, organization, audit |
| leads | Leads, status lifecycle, conversion, bulk actions, AI score storage | leads | LeadService | LeadCreated, LeadOwnerChanged, LeadUpdated, LeadArchived | sales, customers, organization, audit |
| work | Tasks, activities, overdue detection, denormalized related-record owner | tasks, activities | TaskService, ActivityService | TaskAssigned, TaskOverdue | leads, sales, customers, organization, audit |
| notifications | In-app notifications from events | notifications | NotificationService | — | work, leads, sales, customers, organization |
| reporting | Dashboard metrics, performance report | none | ReportingService | — | work, leads, sales, customers, organization |
| dataio | CSV import and export | imports, exports | ImportService, ExportService | ImportFinished, LargeExportCreated | notifications, work, leads, sales, customers, organization, audit |
| ai | Scoring, follow-ups, assistant, AI logs, usage limits | ai_* tables | AIScoringService, FollowUpService, AssistantService, AIUsageService | AIScoreRecorded, AILimitThresholdReached | reporting, notifications, work, leads, sales, customers, organization, audit |
| platform | Super Admin console, platform audit, health | platform_users, platform_audit, platform_settings | PlatformService | — | identity, organization, audit |

"Allowed to depend on" means importing that module's `service` package only.

## 1.4 Contexts

```python
# g1crm/shared/context.py

class Role(StrEnum):
    ORG_ADMIN = "org_admin"
    SALES_MANAGER = "sales_manager"
    SALES_EXECUTIVE = "sales_executive"
    VIEWER = "viewer"

class ViewerScope(StrEnum):
    ORGANIZATION = "organization"
    TEAM = "team"

class ActorKind(StrEnum):
    USER = "user"        # an organization user making a request, or a job acting for them
    SYSTEM = "system"    # scheduled jobs with no acting user

class Permission(StrEnum):
    RECORD_CREATE = "record.create"
    RECORD_EDIT = "record.edit"
    RECORD_ASSIGN = "record.assign"
    RECORD_ARCHIVE = "record.archive"
    LEAD_CONVERT = "lead.convert"
    PERSON_ERASE = "person.erase"
    REPORT_PERFORMANCE = "report.performance"
    DATA_IMPORT = "data.import"
    DATA_EXPORT = "data.export"
    AI_SCORE = "ai.score"
    AI_FOLLOWUP = "ai.followup"
    AI_ASSISTANT = "ai.assistant"
    ORG_ADMINISTER = "org.administer"
    AUDIT_VIEW = "audit.view"
    # Full list and role mapping: g1crm/shared/permissions.py (FRD §4.1).

@dataclass(frozen=True, slots=True)
class Actor:
    kind: ActorKind
    user_id: UUID | None          # None only for SYSTEM

@dataclass(frozen=True, slots=True)
class OrgSettingsSnapshot:
    currency: str
    default_country: str
    ai_enabled: bool
    status: OrganizationStatus    # Active / Suspended / Closing / Closed

@dataclass(frozen=True, slots=True, kw_only=True)
class RequestContext:
    """Who is acting, for which organization, with what rights. Immutable.

    Built only by ContextFactory (shared/context_factory.py) from data loaded
    from the database on every request or job run. Never built from request input.
    """
    organization_id: UUID
    actor: Actor
    role: Role | None                     # None for SYSTEM actors
    team_id: UUID | None
    team_member_ids: frozenset[UUID]      # for Sales Managers: their team incl. themselves
    viewer_scope: ViewerScope | None      # for Viewers
    permissions: frozenset[Permission]
    timezone: ZoneInfo
    locale: str
    org: OrgSettingsSnapshot
    session_id: UUID | None
    correlation_id: str
    _guard: InitVar[object]               # must be ContextFactory's private token

    def __post_init__(self, _guard: object) -> None: ...   # raises if guard is wrong
    def has(self, permission: Permission) -> bool: ...
    def require(self, permission: Permission) -> None: ...  # raises PermissionDenied (403)
    @property
    def user_id(self) -> UUID: ...        # raises if actor is SYSTEM

@dataclass(frozen=True, slots=True, kw_only=True)
class PlatformContext:
    """Context for Super Admin requests. Cannot be passed to CRM services."""
    platform_user_id: UUID
    mfa_verified: bool
    session_id: UUID
    correlation_id: str
    _guard: InitVar[object]
```

```python
# g1crm/shared/context_factory.py

@dataclass(frozen=True, slots=True)
class Principal:
    """Authoritative user state, loaded from the database for this request."""
    user_id: UUID
    organization_id: UUID
    role: Role
    status: UserStatus
    team_id: UUID | None
    timezone: str
    locale: str
    session_id: UUID | None

class ContextFactory:
    """The only place contexts are built. Callers: g1crm.api.deps, g1crm.worker.runner, tests."""

    def for_user(
        self, principal: Principal, team_member_ids: frozenset[UUID],
        viewer_scope: ViewerScope | None, org: OrgSettingsSnapshot, correlation_id: str,
    ) -> RequestContext: ...
        # Refuses deactivated users and suspended/closing/closed organizations (AUTH-10).

    def for_system_job(
        self, organization_id: UUID, org: OrgSettingsSnapshot,
        allowed: frozenset[Permission], correlation_id: str,
    ) -> RequestContext: ...

    def for_platform(
        self, platform_user_id: UUID, session_id: UUID, mfa_verified: bool, correlation_id: str,
    ) -> PlatformContext: ...
```

## 1.5 How a Request Gets Its Context

```mermaid
sequenceDiagram
    participant R as Request
    participant D as api.deps
    participant ID as identity: SessionService
    participant U as UnitOfWork
    participant ORG as organization: UserDirectory
    participant F as ContextFactory

    R->>D: Bearer access token
    D->>ID: verify_access_token(token)
    ID->>ID: Check signature and expiry
    ID->>ID: load_principal(session_id, user_id) via auth function (crm_auth)
    ID-->>D: Principal (current role, status, team, org) or 401
    D->>U: Begin transaction, SET LOCAL app.org_id = principal.organization_id
    D->>ORG: team members, viewer scope, org settings (under RLS)
    D->>F: for_user(...)
    F-->>D: RequestContext (or 401/403 if deactivated or org not active)
    D-->>R: Handler runs with (ctx, container)
```

- The access token carries only user ID, session ID and expiry. Role, team and status are always read from the database (FRD VIS-11).
- `load_principal` also confirms the session is not revoked, so logout, password reset and "end all sessions" take effect on the next request.
- Jobs follow the same path in `worker.runner`: the job row holds `organization_id` and optional `acting_user_id`; the runner loads the principal fresh before running.

## 1.6 Visibility Scope

```python
# g1crm/shared/visibility.py

class ScopeKind(StrEnum):
    ORGANIZATION = "organization"   # Org Admin; Viewer with organization scope; SYSTEM jobs
    OWNERS = "owners"               # Manager (team), Executive (self), Viewer with team scope
    NONE = "none"                   # Viewer with team scope but no team

@dataclass(frozen=True, slots=True)
class VisibilityScope:
    """Which records a context may see. Required by every repository read of CRM records."""
    organization_id: UUID
    kind: ScopeKind
    owner_ids: frozenset[UUID]          # used when kind == OWNERS
    include_unassigned_leads: bool      # Managers and Executives (VIS-03, VIS-04)
    assignee_id: UUID | None            # tasks assigned to the user are always visible (VIS-02)
    read_only: bool                     # Viewers

class OrgScopePurpose(StrEnum):
    """The only reasons to query a whole organization without record visibility."""
    ORGANIZATION_CONFIG = "organization_config"   # settings, stages, teams, user directory
    DUPLICATE_CHECK = "duplicate_check"           # FRD LEAD-07 / Decision D9
    SYSTEM_JOB = "system_job"                     # retention, overdue scan, closure
    AUDIT_READ = "audit_read"                     # Org Admin audit trail
    USAGE_METERING = "usage_metering"             # AI usage counters

@dataclass(frozen=True, slots=True)
class OrgScope:
    organization_id: UUID
    purpose: OrgScopePurpose

@dataclass(frozen=True, slots=True)
class ScopeRule:
    """How a table maps to visibility. Declared once per scoped repository."""
    owner_column: str | None            # e.g. "owner_id"
    unassigned_is_lead: bool            # leads: owner NULL means unassigned lead
    related_owner_column: str | None    # tasks/activities: denormalized owner of related record
    related_type_column: str | None     # tasks/activities: related record type
    assignee_column: str | None         # tasks: assignee_id

class VisibilityPolicy:
    def scope_for(self, ctx: RequestContext) -> VisibilityScope: ...
        # ORG_ADMIN → ORGANIZATION
        # SALES_MANAGER → OWNERS(team_member_ids), unassigned leads
        # SALES_EXECUTIVE → OWNERS({self}), unassigned leads
        # VIEWER → ORGANIZATION (read_only) or OWNERS(team) or NONE
        # SYSTEM → ORGANIZATION

    def org_scope(self, ctx: RequestContext, purpose: OrgScopePurpose) -> OrgScope: ...
```

**Task and activity visibility (VIS-06).** Tasks and activities store `related_type` and `related_owner_id`, the current owner of their related record. The `work` module keeps `related_owner_id` up to date by handling the `…OwnerChanged` events of leads, customers, contacts and opportunities. This lets the `work` repository apply visibility without reading other modules' tables:

```text
visible(task) =
      scope.kind == ORGANIZATION
   OR task.assignee_id == scope.assignee_id
   OR task.related_owner_id IN scope.owner_ids
   OR (scope.include_unassigned_leads AND task.related_type = 'lead' AND task.related_owner_id IS NULL)
```

## 1.7 Repository Interfaces

```python
# g1crm/shared/db/scoped.py

class ScopedRepository[ModelT: TenantMixin]:
    """Base for repositories of CRM record tables. Every read requires a VisibilityScope."""
    model: type[ModelT]
    rule: ScopeRule

    def __init__(self, session: AsyncSession) -> None: ...

    def _select(self, scope: VisibilityScope) -> Select[tuple[ModelT]]: ...
        # Always adds: organization_id == scope.organization_id, archived_at IS NULL (unless asked),
        # and the ScopeRule conditions. Every query in a subclass starts from _select().

    async def get(self, scope: VisibilityScope, id: UUID, *, include_archived: bool = False) -> ModelT | None: ...
    async def get_many(self, scope: VisibilityScope, ids: Sequence[UUID]) -> list[ModelT]: ...
    async def exists(self, scope: VisibilityScope, id: UUID) -> bool: ...
    async def add(self, scope: VisibilityScope, entity: ModelT) -> ModelT: ...
        # Checks entity.organization_id == scope.organization_id; refuses read_only scopes.

class OrgRepository[ModelT: TenantMixin]:
    """Base for organization-wide tables (config, audit, usage) and justified exceptions."""
    def _select(self, scope: OrgScope) -> Select[tuple[ModelT]]: ...
```

Rules for every repository:
- Public methods take `scope: VisibilityScope` or `scope: OrgScope` as the **first parameter, with no default**.
- Queries start from `self._select(scope)`; architecture tests reject `select(` calls on a module's own models outside `_select` and its subclasses' query builders.
- Repositories never commit; the unit of work does.
- Repositories return ORM objects only to their own service; services return DTOs to everyone else.
- No `relationship()` between models of different modules; cross-module references are plain composite foreign keys declared by table name.

Example: the leads repository.

```python
# g1crm/modules/leads/repository/repository.py

class LeadRepository(ScopedRepository[LeadModel]):
    model = LeadModel
    rule = ScopeRule(owner_column="owner_id", unassigned_is_lead=True,
                     related_owner_column=None, related_type_column=None, assignee_column=None)

    async def list(self, scope: VisibilityScope, filters: LeadFilter, page: PageRequest) -> Page[LeadModel]: ...
    async def search_text(self, scope: VisibilityScope, text: str, limit: int) -> list[LeadModel]: ...
    async def count_by_owner(self, scope: VisibilityScope, created: DateRange) -> dict[UUID | None, int]: ...
    async def find_duplicates(self, scope: OrgScope, email_norm: str | None, phone_e164: str | None,
                              exclude_id: UUID | None) -> list[DuplicateMatch]: ...
        # OrgScope with purpose DUPLICATE_CHECK only (asserted).
```

## 1.8 Service Interfaces

### 1.8.1 Conventions

- Interfaces are `typing.Protocol` classes in `<module>/service/interface.py`. Implementations live in `<module>/service/impl.py` and are imported only by composition roots and the module's own tests.
- The first parameter of every public method is `ctx: RequestContext` (or `PlatformContext` on platform ports).
- Inputs and outputs are DTOs (frozen Pydantic models). ORM objects never cross a module boundary.
- Methods that change nothing are marked `@read_only` (`g1crm/shared/readonly.py`). Only `@read_only` methods may back an AI tool (Section 1.11).
- Services obtain their scope from `VisibilityPolicy`, check permissions with `ctx.require(...)`, write audit entries through `AuditService`, and publish events through the unit of work. They never commit.

### 1.8.2 Wiring

```python
# g1crm/api/container.py  (composition root; also used by worker)

class ServiceContainer:
    """Builds module services for one unit of work. Services share the same transaction."""
    def __init__(self, uow: UnitOfWork, settings: Settings) -> None: ...

    @cached_property
    def audit(self) -> AuditService: ...
    @cached_property
    def organization(self) -> OrganizationService: ...
    @cached_property
    def customers(self) -> CustomerService: ...
    @cached_property
    def leads(self) -> LeadService: ...           # receives customers, sales, organization, audit
    # … one property per public service
```

### 1.8.3 Key Interfaces

```python
# g1crm/modules/leads/service/interface.py

class LeadService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, lead_id: UUID) -> LeadView: ...          # NotFound if not visible
    @read_only
    async def list(self, ctx: RequestContext, filters: LeadFilter, page: PageRequest) -> Page[LeadSummary]: ...
    @read_only
    async def search(self, ctx: RequestContext, text: str, limit: int = 20) -> list[LeadSummary]: ...
    @read_only
    async def get_ref(self, ctx: RequestContext, lead_id: UUID) -> RecordRef: ...      # id, owner_id, archived
    @read_only
    async def get_scoring_input(self, ctx: RequestContext, lead_id: UUID) -> LeadScoringInput: ...
        # Only FRD AI-03 fields: NO name, email or phone.
    @read_only
    async def get_followup_input(self, ctx: RequestContext, lead_id: UUID) -> LeadFollowUpInput: ...
        # Only FRD AI-22 fields: first name, no email or phone.
    @read_only
    async def metrics(self, ctx: RequestContext, period: DateRange) -> LeadMetrics: ...
    @read_only
    async def check_duplicates(self, ctx: RequestContext, email: str | None, phone: str | None,
                               exclude_id: UUID | None = None) -> list[DuplicateWarning]: ...

    async def create(self, ctx: RequestContext, data: LeadCreate) -> LeadView: ...
    async def update(self, ctx: RequestContext, lead_id: UUID, data: LeadUpdate,
                     expected_updated_at: datetime) -> LeadView: ...                 # Conflict if stale
    async def assign(self, ctx: RequestContext, lead_id: UUID, owner_id: UUID | None) -> LeadView: ...
    async def change_status(self, ctx: RequestContext, lead_id: UUID, status: LeadStatus,
                            lost_reason: str | None = None) -> LeadView: ...
    async def convert(self, ctx: RequestContext, lead_id: UUID, plan: ConversionPlan) -> ConversionResult: ...
    async def bulk_update(self, ctx: RequestContext, ids: Sequence[UUID], change: BulkLeadChange) -> BulkResult: ...
    async def archive(self, ctx: RequestContext, lead_id: UUID) -> None: ...
    async def restore(self, ctx: RequestContext, lead_id: UUID) -> None: ...

    # Called only by the ai module's scoring service (the documented automatic AI write, AI-C9).
    async def set_scoring_state(self, ctx: RequestContext, lead_id: UUID, state: ScoringState) -> None: ...
    async def record_ai_score(self, ctx: RequestContext, lead_id: UUID, score: LeadScoreSummary) -> None: ...
```

```python
# g1crm/modules/customers/service/interface.py

class CustomerService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, customer_id: UUID) -> CustomerView: ...
    @read_only
    async def list(self, ctx: RequestContext, filters: CustomerFilter, page: PageRequest) -> Page[CustomerSummary]: ...
    @read_only
    async def get_ref(self, ctx: RequestContext, customer_id: UUID) -> RecordRef: ...
    async def create(self, ctx: RequestContext, data: CustomerCreate) -> CustomerView: ...
    async def update(self, ctx: RequestContext, customer_id: UUID, data: CustomerUpdate,
                     expected_updated_at: datetime) -> CustomerView: ...
    async def assign(self, ctx: RequestContext, customer_id: UUID, owner_id: UUID,
                     cascade: bool = True) -> CustomerView: ...        # publishes CustomerOwnerChanged(cascade)
    async def archive(self, ctx: RequestContext, customer_id: UUID) -> None: ...   # AUD-11 check via sales ref

class ContactService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, contact_id: UUID) -> ContactView: ...
    @read_only
    async def list(self, ctx: RequestContext, filters: ContactFilter, page: PageRequest) -> Page[ContactSummary]: ...
    @read_only
    async def get_ref(self, ctx: RequestContext, contact_id: UUID) -> RecordRef: ...
    async def create(self, ctx: RequestContext, data: ContactCreate) -> ContactView: ...
    async def update(self, ctx: RequestContext, contact_id: UUID, data: ContactUpdate,
                     expected_updated_at: datetime) -> ContactView: ...
    async def assign(self, ctx: RequestContext, contact_id: UUID, owner_id: UUID) -> ContactView: ...
    async def reassign_for_customer(self, ctx: RequestContext, customer_id: UUID,
                                    previous_owner_id: UUID, new_owner_id: UUID) -> int: ...  # CUST-07
```

```python
# g1crm/modules/sales/service/interface.py

class OpportunityService(Protocol):
    @read_only
    async def get(self, ctx: RequestContext, opportunity_id: UUID) -> OpportunityView: ...
    @read_only
    async def list(self, ctx: RequestContext, filters: OpportunityFilter, page: PageRequest) -> Page[OpportunitySummary]: ...
    @read_only
    async def pipeline_summary(self, ctx: RequestContext) -> PipelineSummary: ...
    @read_only
    async def metrics(self, ctx: RequestContext, period: DateRange) -> SalesMetrics: ...
    @read_only
    async def has_open_for_customer(self, ctx: RequestContext, customer_id: UUID) -> bool: ...
    async def create(self, ctx: RequestContext, data: OpportunityCreate) -> OpportunityView: ...
    async def update(self, ctx: RequestContext, opportunity_id: UUID, data: OpportunityUpdate,
                     expected_updated_at: datetime) -> OpportunityView: ...
    async def move_stage(self, ctx: RequestContext, opportunity_id: UUID, stage_id: UUID,
                         lost_reason: str | None, expected_updated_at: datetime) -> OpportunityView: ...
    async def assign(self, ctx: RequestContext, opportunity_id: UUID, owner_id: UUID) -> OpportunityView: ...
    async def reassign_open_for_customer(self, ctx: RequestContext, customer_id: UUID,
                                         previous_owner_id: UUID, new_owner_id: UUID) -> int: ...  # CUST-07
```

```python
# g1crm/modules/work/service/interface.py

class TaskService(Protocol):
    @read_only
    async def list(self, ctx: RequestContext, filters: TaskFilter, page: PageRequest) -> Page[TaskView]: ...
    @read_only
    async def my_tasks(self, ctx: RequestContext) -> MyTasksView: ...
    @read_only
    async def metrics(self, ctx: RequestContext, period: DateRange) -> TaskMetrics: ...
    async def create(self, ctx: RequestContext, data: TaskCreate) -> TaskView: ...
    async def update(self, ctx: RequestContext, task_id: UUID, data: TaskUpdate,
                     expected_updated_at: datetime) -> TaskView: ...

class ActivityService(Protocol):
    @read_only
    async def timeline(self, ctx: RequestContext, record: RecordKey, filters: ActivityFilter,
                       page: PageRequest) -> Page[ActivityView]: ...
    @read_only
    async def recent_for(self, ctx: RequestContext, record: RecordKey, limit: int) -> list[ActivityView]: ...
    async def log(self, ctx: RequestContext, data: ActivityCreate) -> ActivityView: ...
        # Used by users; also by the follow-up "Save as draft note" endpoint (AI-26) — a user action.
    async def update(self, ctx: RequestContext, activity_id: UUID, data: ActivityUpdate,
                     expected_updated_at: datetime) -> ActivityView: ...
```

```python
# g1crm/modules/audit/service/interface.py

class AuditService(Protocol):
    async def record(self, ctx: RequestContext, entry: AuditEntryCreate) -> None: ...  # same transaction
    @read_only
    async def search(self, ctx: RequestContext, filters: AuditFilter, page: PageRequest) -> Page[AuditEntryView]: ...
    @read_only
    async def history(self, ctx: RequestContext, record: RecordKey) -> list[AuditEntryView]: ...

class ErasureService(Protocol):
    async def erase_person(self, ctx: RequestContext, record: RecordKey, confirmation: ErasureConfirmation) -> None: ...
        # Org Admin only; calls the SECURITY DEFINER function erase_personal_data (HLD 7.5).
```

```python
# g1crm/modules/organization/service/interface.py

class UserDirectory(Protocol):
    @read_only
    async def get_user(self, ctx: RequestContext, user_id: UUID) -> UserView: ...
    @read_only
    async def team_member_ids(self, ctx: RequestContext, team_id: UUID) -> frozenset[UUID]: ...
    @read_only
    async def assignable_users(self, ctx: RequestContext) -> list[UserSummary]: ...  # per LEAD-04 rules
    async def assert_can_assign_to(self, ctx: RequestContext, target_user_id: UUID) -> None: ...

class OrganizationService(Protocol):
    @read_only
    async def settings(self, ctx: RequestContext) -> OrganizationSettings: ...
    async def update_settings(self, ctx: RequestContext, data: OrganizationSettingsUpdate) -> OrganizationSettings: ...
    async def set_ai_enabled(self, ctx: RequestContext, enabled: bool) -> None: ...
    async def request_closure(self, ctx: RequestContext, password_confirmation: str) -> None: ...
    async def cancel_closure(self, ctx: RequestContext) -> None: ...
    # Users, teams and pipeline stages: TeamService, PipelineService and user-management methods
    # follow the same conventions.

class OrganizationPlatformPort(Protocol):
    """Used only by the platform module. Takes PlatformContext, never touches CRM records."""
    async def create_organization(self, pctx: PlatformContext, data: PlatformOrgCreate) -> UUID: ...
    async def set_status(self, pctx: PlatformContext, org_id: UUID, status: OrganizationStatus, reason: str) -> None: ...
    async def set_ai_limit(self, pctx: PlatformContext, org_id: UUID, tokens: int) -> None: ...
    @read_only
    async def list_organizations(self, pctx: PlatformContext, page: PageRequest) -> Page[OrgPlatformSummary]: ...
```

```python
# g1crm/modules/ai/service/interface.py

class AIScoringService(Protocol):
    async def request_score(self, ctx: RequestContext, lead_id: UUID) -> None: ...   # Re-analyse: enqueue job
    async def run_score_job(self, ctx: RequestContext, lead_id: UUID) -> None: ...   # worker only
    @read_only
    async def history(self, ctx: RequestContext, lead_id: UUID) -> list[ScoreRecordView]: ...

class FollowUpService(Protocol):
    async def generate(self, ctx: RequestContext, lead_id: UUID, options: FollowUpOptions) -> FollowUpDraft: ...
        # Returns a draft; stores nothing except the AI log entry.
    async def record_outcome(self, ctx: RequestContext, draft_id: UUID, outcome: FollowUpOutcome) -> None: ...

class AssistantService(Protocol):
    def answer(self, ctx: RequestContext, conversation_id: UUID | None,
               question: str) -> AsyncIterator[AssistantEvent]: ...                 # streamed (SSE)
    @read_only
    async def conversations(self, ctx: RequestContext, page: PageRequest) -> Page[ConversationSummary]: ...
    async def rate_answer(self, ctx: RequestContext, message_id: UUID, rating: AnswerRating) -> None: ...

class AIUsageService(Protocol):
    @read_only
    async def usage(self, ctx: RequestContext, month: YearMonth) -> UsageSummary: ...
```

## 1.9 Unit of Work and Events

```python
# g1crm/shared/db/uow.py

class UnitOfWork:
    """One database transaction. Sets the tenant for row-level security before any query."""
    session: AsyncSession

    def __init__(self, engine: AsyncEngine, event_bus: EventBus, job_queue: JobQueue) -> None: ...
    async def begin(self, organization_id: UUID) -> None: ...
        # BEGIN; SET LOCAL app.org_id = :org  (HLD 6.3). Must be called before any query.
    def publish(self, event: DomainEvent) -> None: ...    # collected; dispatched before commit
    async def commit(self) -> None: ...                   # dispatch events → flush → COMMIT
    async def rollback(self) -> None: ...
```

```python
# g1crm/shared/events.py

@dataclass(frozen=True, slots=True, kw_only=True)
class DomainEvent:
    organization_id: UUID
    occurred_at: datetime
    actor_user_id: UUID | None

class EventBus:
    def subscribe[E: DomainEvent](self, event_type: type[E], handler: EventHandler[E]) -> None: ...
    async def dispatch(self, ctx: RequestContext, container: ServiceContainerProtocol,
                       events: Sequence[DomainEvent]) -> None: ...
```

- Handlers run **in the same transaction** as the change that caused them, with the same request context. If a handler fails, the whole change rolls back.
- Handlers do quick work only (update a denormalized field, insert a notification, enqueue a job). Slow work is enqueued as a job, which is committed atomically with the change because the queue is in the same database.
- Event classes live in the publishing module's `service/events.py`; handlers live in the subscribing module's `handlers.py`; wiring is in `g1crm/api/events_wiring.py`.

| Event | Publisher | Subscribers |
|---|---|---|
| LeadCreated | leads | ai (enqueue scoring if created through the form), audit already recorded by the service |
| LeadOwnerChanged, CustomerOwnerChanged, ContactOwnerChanged, OpportunityOwnerChanged | leads, customers, sales | work (update `related_owner_id`), notifications (assignment) |
| CustomerOwnerChanged (cascade = true) | customers | customers handler (contacts), sales (open opportunities) — CUST-07 |
| TaskAssigned, TaskOverdue | work | notifications |
| UserDeactivated, UserRoleChanged | organization | identity (revoke sessions on deactivation) |
| ImportFinished, LargeExportCreated | dataio | notifications |
| AILimitThresholdReached | ai | notifications |
| OrganizationClosureRequested | organization | identity (end non-admin sessions), notifications |

## 1.10 Background Worker and Scheduler

```python
# g1crm/shared/jobs/api.py

class JobQueue(Protocol):
    async def enqueue(self, ctx: RequestContext, job_type: JobType, payload: JobPayload, *,
                      run_after: datetime | None = None, dedupe_key: str | None = None) -> UUID: ...
        # Stores organization_id and acting_user_id from ctx; inserted in the current transaction.
```

```python
# g1crm/worker/runner.py

class JobRunner:
    """Claims jobs with SELECT … FOR UPDATE SKIP LOCKED and runs them one transaction each."""
    async def run_forever(self) -> None: ...
    async def run_one(self, job: ClaimedJob) -> JobOutcome: ...
        # 1. Open a UnitOfWork and SET LOCAL app.org_id = job.organization_id
        # 2. Build the context: acting user → load Principal fresh (current permissions);
        #    no acting user → ContextFactory.for_system_job(allowed = job type's permission set)
        # 3. Call the registered handler(ctx, container, payload)
        # 4. Commit; on RetryableError back off; on PermanentError or max attempts mark Dead

class JobHandler[P: JobPayload](Protocol):
    async def __call__(self, ctx: RequestContext, container: ServiceContainer, payload: P) -> None: ...
```

- Each module defines its handlers in `<module>/jobs.py`; `g1crm/worker/registry.py` maps `JobType` to handlers.
- AI jobs are claimed subject to a per-organization concurrency limit (HLD 8.1).
- `g1crm/scheduler/main.py` takes a PostgreSQL advisory lock, so only one scheduler runs; it only inserts the periodic jobs listed in HLD 8.2 (with `dedupe_key` per period, so a restart cannot double-insert).

## 1.11 AI Module Internals

### 1.11.1 Gateway (no database access)

```python
# g1crm/modules/ai/gateway/policy.py

class AIFeature(StrEnum):
    SCORING = "scoring"
    FOLLOWUP = "followup"
    ASSISTANT = "assistant"

@dataclass(frozen=True, slots=True)
class ClientPolicy:
    model: str                    # from settings; initial "claude-opus-5-5"
    effort: str                   # always set explicitly
    timeout_seconds: float        # 30 (HLD 9.3)
    max_retries: int              # scoring 2; interactive 0 (app retries 429/529 once if time remains)
    max_output_tokens: int
    prompt_version: str
```

```python
# g1crm/modules/ai/gateway/client.py

class ClaudeGateway:
    """The only code that talks to Claude. Imports `anthropic`; must not import sqlalchemy,
    g1crm.shared.db, or any repository (import-linter contract C6)."""

    async def structured(self, feature: AIFeature, request: StructuredRequest[T]) -> GatewayResult[T]: ...
        # Structured outputs with a Pydantic schema. Checks stop reason (refusal, max_tokens).
    async def converse(self, feature: AIFeature, request: ConversationRequest) -> GatewayTurn: ...
        # One assistant turn with tool definitions; streaming to the caller.
    # Usage reservation and AI logs are done by the callers through UsageMeter and AILogWriter,
    # which belong to the ai module's repository layer — the gateway itself has no database access.
```

### 1.11.2 Tool Registry and Executor

```python
# g1crm/modules/ai/tools/registry.py

@dataclass(frozen=True, slots=True)
class ToolSpec[A: BaseModel, R: BaseModel]:
    name: str
    description: str
    arguments: type[A]                      # strict schema; no organization or user identity fields
    allowed_roles: frozenset[Role]
    access: Literal["read_only"]            # the only allowed value in v1
    call: Callable[[ServiceContainer, RequestContext, A], Awaitable[R]]
        # Must call exactly one @read_only method of a module's PUBLIC service.
    output_fields: frozenset[str]           # fields kept in the result sent to Claude
    max_rows: int = 50
    max_result_tokens: int = 4_000

class ToolRegistry:
    def register(self, spec: ToolSpec) -> None: ...      # refuses anything not read_only
    def get(self, name: str) -> ToolSpec | None: ...
    def definitions_for(self, ctx: RequestContext) -> list[ToolDefinition]: ...   # role-filtered, stable order
```

```python
# g1crm/modules/ai/tools/executor.py

class ToolExecutor:
    async def execute(self, ctx: RequestContext, container: ServiceContainer,
                      call: ToolCall) -> ToolResult: ...
        # 1. Unknown tool → error result + log
        # 2. ctx.role not in allowed_roles → error result + log
        # 3. Validate arguments against the strict schema
        # 4. spec.call(container, ctx, args) — the service applies visibility with ctx
        # 5. Keep output_fields, apply max_rows / max_result_tokens
        # 6. Wrap text values as untrusted data; record returned record IDs for answer validation
        # 7. Log (AI-40)
```

The `ctx` passed to tools is always the authenticated request context; tool arguments can never change it.

## 1.12 Exception Handling

### 1.12.1 Hierarchy

```python
# g1crm/shared/errors.py

class G1Error(Exception):
    code: ClassVar[str]
    http_status: ClassVar[int]
    retryable: ClassVar[bool] = False
    def __init__(self, message: str, *, details: list[ErrorDetail] | None = None) -> None: ...

class ValidationFailed(G1Error):        code = "validation_failed";    http_status = 422
class AuthenticationRequired(G1Error):  code = "authentication_required"; http_status = 401
class PermissionDenied(G1Error):        code = "permission_denied";    http_status = 403
class NotFound(G1Error):                code = "not_found";            http_status = 404   # also "not visible"
class Conflict(G1Error):                code = "conflict";             http_status = 409
class InvalidTransition(Conflict):      code = "invalid_transition"
class StaleRecord(Conflict):            code = "stale_record"          # UI-06
class DuplicateName(Conflict):          code = "duplicate_name"
class RateLimited(G1Error):             code = "rate_limited";         http_status = 429; retryable = True
class AILimitReached(G1Error):          code = "ai_limit_reached";     http_status = 429
class AIDisabled(G1Error):              code = "ai_disabled";          http_status = 403
class AIUnavailable(G1Error):           code = "ai_unavailable";       http_status = 503; retryable = True
class AIInvalidResponse(G1Error):       code = "ai_invalid_response";  http_status = 502
class AIRefused(G1Error):               code = "ai_refused";           http_status = 502
class ExternalServiceError(G1Error):    code = "external_service";     http_status = 503; retryable = True
```

### 1.12.2 Where Errors Are Raised and Handled

| Layer | Rule |
|---|---|
| Domain | Raises `InvalidTransition`, `ValidationFailed` for business rule violations. |
| Repository | Never raises HTTP-type errors; returns `None` for missing or not-visible rows; translates integrity errors (unique, foreign key) into `Conflict` / `ValidationFailed`. |
| Service | Missing or not visible → `NotFound`; role not allowed → `PermissionDenied` (only after the record is known to be visible, VIS-08); stale `expected_updated_at` → `StaleRecord`. |
| AI gateway | Maps Anthropic SDK exceptions: rate limit → `RateLimited`; overloaded / 5xx / timeout / connection → `AIUnavailable`; refusal stop reason → `AIRefused`; truncation or schema failure → `AIInvalidResponse`. No `anthropic` exception leaves the gateway. |
| API | `error_handlers.py` maps `G1Error` to the ERR-01 body `{"error": {"code", "message", "details", "reference_id"}}`. Any other exception → 500 with `reference_id` only; full detail goes to the log. |
| Worker | `retryable` errors → retry with exponential backoff; other `G1Error` → mark job Failed with code; unexpected → retry, then Dead after max attempts. |

## 1.13 Module Dependency Diagram

Arrows mean "imports the public `service` package of". Lower layers never import higher ones; events flow upward without imports (Section 1.9).

```mermaid
flowchart TB
    subgraph L1[Layer 1]
      AI[ai]
      DIO[dataio]
      PLAT[platform]
    end
    subgraph L2[Layer 2]
      REP[reporting]
      NOT[notifications]
    end
    subgraph L3[Layer 3]
      WORK[work]
    end
    subgraph L4[Layer 4]
      LEADS[leads]
      IDN[identity]
    end
    subgraph L5[Layer 5]
      SALES[sales]
    end
    subgraph L6[Layer 6]
      CUST[customers]
    end
    subgraph L7[Layer 7]
      ORG[organization]
    end
    subgraph L8[Layer 8]
      AUD[audit]
    end
    SH[shared]

    AI --> REP & NOT & WORK & LEADS & SALES & CUST & ORG & AUD
    DIO --> NOT & WORK & LEADS & SALES & CUST & ORG & AUD
    PLAT --> IDN & ORG & AUD
    REP --> WORK & LEADS & SALES & CUST & ORG
    NOT --> WORK & LEADS & SALES & CUST & ORG
    WORK --> LEADS & SALES & CUST & ORG & AUD
    LEADS --> SALES & CUST & ORG & AUD
    IDN --> ORG & AUD
    SALES --> CUST & ORG & AUD
    CUST --> ORG & AUD
    ORG --> AUD
    AUD --> SH
```

Composition roots (`g1crm.api`, `g1crm.worker`, `g1crm.scheduler`, `g1crm.cli`) sit above all modules and may import any module's `service`, `api`, `handlers` and `jobs` packages.

## 1.14 Boundary Contracts (`import-linter`)

```ini
# backend/.importlinter  (wildcard support requires import-linter ≥ 2.1; verify when the
# project is set up — if unavailable, CI generates the per-module contracts from a list)

[importlinter]
root_package = g1crm
include_external_packages = True

[importlinter:contract:C1-module-layers]
name = Modules depend only downward (HLD 2.4, LLD 1.13)
type = layers
containers = g1crm.modules
layers =
    ai | dataio | platform
    reporting | notifications
    work
    leads | identity
    sales
    customers
    organization
    audit

[importlinter:contract:C2-private-internals]
name = Other modules may import only a module's service package
type = forbidden
source_modules =
    g1crm.modules.*
forbidden_modules =
    g1crm.modules.*.repository
    g1crm.modules.*.domain
    g1crm.modules.*.api
    g1crm.modules.*.jobs
    g1crm.modules.*.handlers
    g1crm.modules.*.service.impl
allow_indirect_imports = True
# Each module's own subpackages are exempt (ignore_imports per module, generated).

[importlinter:contract:C3-ai-no-crm-data-access]
name = The ai module never imports CRM repositories or ORM models (special rule)
type = forbidden
source_modules =
    g1crm.modules.ai
forbidden_modules =
    g1crm.modules.leads.repository
    g1crm.modules.customers.repository
    g1crm.modules.sales.repository
    g1crm.modules.work.repository
    g1crm.modules.organization.repository
    g1crm.modules.audit.repository
    g1crm.modules.notifications.repository
    g1crm.modules.dataio.repository
    g1crm.modules.identity.repository
    g1crm.modules.platform.repository

[importlinter:contract:C4-shared-is-kernel]
name = shared imports no module and no composition root
type = forbidden
source_modules =
    g1crm.shared
forbidden_modules =
    g1crm.modules
    g1crm.api
    g1crm.worker
    g1crm.scheduler

[importlinter:contract:C5-anthropic-only-in-gateway]
name = Only the AI gateway imports the Anthropic SDK
type = forbidden
source_modules =
    g1crm.modules
    g1crm.shared
    g1crm.api
    g1crm.worker
forbidden_modules =
    anthropic
ignore_imports =
    g1crm.modules.ai.gateway.** -> anthropic

[importlinter:contract:C6-gateway-has-no-db]
name = The AI gateway has no database access (Claude never reaches PostgreSQL)
type = forbidden
source_modules =
    g1crm.modules.ai.gateway
forbidden_modules =
    sqlalchemy
    asyncpg
    g1crm.shared.db
    g1crm.modules.ai.repository

[importlinter:contract:C7-ai-tools-use-services-only]
name = AI tools and context builders reach data only through module services
type = forbidden
source_modules =
    g1crm.modules.ai.tools
    g1crm.modules.ai.context_builders
    g1crm.modules.ai.assistant
forbidden_modules =
    sqlalchemy
    asyncpg
    g1crm.shared.db
    g1crm.modules.ai.repository

[importlinter:contract:C8-privileged-engines]
name = Only identity uses the auth engine; only platform uses the platform engine
type = forbidden
source_modules =
    g1crm.modules
    g1crm.api
    g1crm.worker
forbidden_modules =
    g1crm.shared.db.auth_engine
    g1crm.shared.db.platform_engine
ignore_imports =
    g1crm.modules.identity.repository.** -> g1crm.shared.db.auth_engine
    g1crm.modules.platform.repository.** -> g1crm.shared.db.platform_engine
    g1crm.api.container -> g1crm.shared.db.*
    g1crm.worker.runner -> g1crm.shared.db.*

[importlinter:contract:C9-modules-dont-import-roots]
name = Modules never import composition roots
type = forbidden
source_modules =
    g1crm.modules
forbidden_modules =
    g1crm.api
    g1crm.worker
    g1crm.scheduler
    g1crm.cli

[importlinter:contract:C10-intra-module-layers]
name = Inside a module: api/jobs/handlers → service → repository → domain
type = layers
containers =
    g1crm.modules.leads
    g1crm.modules.customers
    g1crm.modules.sales
    g1crm.modules.work
    g1crm.modules.organization
    g1crm.modules.identity
    g1crm.modules.audit
    g1crm.modules.notifications
    g1crm.modules.dataio
    g1crm.modules.platform
layers =
    api | jobs | handlers
    service
    repository
    domain
```

## 1.15 Security Enforcement Points

| Rule | Enforcement point (code) | Verified by |
|---|---|---|
| Claude never accesses PostgreSQL | Only `ai/gateway` calls Claude; the gateway cannot import database code | C5, C6; T-ARCH-04 |
| All AI tools use module services | `ToolSpec.call` must call a `@read_only` method of a public service; tools cannot import database code | C3, C7; T-ARCH-05, T-ARCH-06 |
| AI write operations require approval | `ToolRegistry.register` refuses non-read-only tools; no tool targets a non-`@read_only` method; drafts saved only through the activities endpoint by the user | T-ARCH-05, T-AI-01 |
| Every database query requires a scope | `ScopedRepository` / `OrgRepository`; first parameter `scope` with no default; queries built from `_select(scope)` | T-ARCH-07, T-ARCH-08 |
| Organization context comes from authentication | `RequestContext` built only by `ContextFactory`; guard token; organization taken from the database principal | T-ARCH-09, T-ARCH-10 |
| Current permissions loaded on each request | `api.deps.get_request_context` → `SessionService.load_principal` every request; jobs reload the principal | T-SEC-03, T-SEC-04 |
| Row-level security | `UnitOfWork.begin` runs `SET LOCAL app.org_id` before any query; app role is not owner | T-ISO-01, T-ISO-02 |
| Not-visible records look missing | Services raise `NotFound` before any permission check | T-ISO-03 |
| IDs in request bodies checked | Services resolve referenced IDs through other services' `get_ref` (scoped) | T-ISO-04 |
| AI output validated | `ai/validation/*` called before storing or returning | T-AI-02, T-AI-03 |
| Data minimization to Claude | `LeadScoringInput` / `LeadFollowUpInput` DTOs omit name, email, phone | T-AI-04 |
| Privileged database roles | Only identity uses `auth_engine`; only platform uses `platform_engine` | C8 |
| Every endpoint authenticated | Router dependency check; public routes allowlisted | T-ARCH-11 |
| Audit is append-only | Database grants; only the `audit` module writes audit entries | T-SEC-05, C2 |

## 1.16 Testing Structure

```text
backend/tests/
├── conftest.py                   # settings, database fixtures (transaction per test), clock
├── factories/                    # build orgs, users per role, teams, records (test-only ContextFactory)
├── unit/                         # no database
│   ├── shared/                   # visibility policy per role, permission map, errors
│   └── <module>/                 # domain rules: lead status machine, conversion, normalization…
├── integration/                  # real PostgreSQL (container), app role, RLS on
│   └── <module>/                 # services and repositories with scopes
├── api/                          # HTTP tests through the FastAPI app
├── isolation/                    # tenant and visibility suite (runs on every change)
├── architecture/                 # import-linter + introspection tests (Section 1.17)
├── ai/
│   ├── unit/                     # tool registry, executor, validators, usage meter (gateway faked)
│   └── eval/                     # evaluation suite against the real API (HLD 9.11); separate CI job
└── jobs/                         # worker runner, scheduler deduplication
```

- Default test runs never call Claude: the gateway is replaced by a fake through the container.
- The evaluation suite (`ai/eval`) runs in a separate CI job on prompt, rubric, schema or model changes, because it calls the API and costs money.

## 1.17 Architecture Validation Tests

| ID | Test | Checks |
|---|---|---|
| T-ARCH-01 | `lint-imports` in CI | All contracts C1–C10 pass. |
| T-ARCH-02 | Table ownership | Every table in the metadata belongs to exactly one module (by model location); no module's repository references another module's table name in queries. |
| T-ARCH-03 | No cross-module relationships | No SQLAlchemy `relationship()` targets a model in another module. |
| T-ARCH-04 | Anthropic isolation | `anthropic` is imported only under `ai/gateway`; the gateway module graph contains no `sqlalchemy`. |
| T-ARCH-05 | Tools are read-only | Every registered `ToolSpec` has `access == "read_only"` and its `call` resolves to a method marked `@read_only` on a public service Protocol. |
| T-ARCH-06 | Tool argument schemas | No tool argument model has fields named `organization_id`, `org_id`, `user_id`, `actor` or similar identity fields; all schemas are strict (no extra properties). |
| T-ARCH-07 | Repository signatures | Every public async method of every `ScopedRepository` / `OrgRepository` subclass has a first parameter `scope` annotated `VisibilityScope` or `OrgScope` with no default. |
| T-ARCH-08 | Org-wide scopes are justified | `OrgScopePurpose.DUPLICATE_CHECK` is used only in leads/customers duplicate checks; `SYSTEM_JOB` only in `jobs.py` handlers (AST scan). |
| T-ARCH-09 | Context construction | `ContextFactory` is called only from `g1crm.api.deps`, `g1crm.worker.runner` and test factories; constructing `RequestContext` directly raises. |
| T-ARCH-10 | Service signatures | Every public method of every service Protocol takes `ctx: RequestContext` (or `pctx: PlatformContext` on platform ports) as its first parameter. |
| T-ARCH-11 | Endpoint authentication | Every route depends on `get_request_context` or `get_platform_context`, except routes in `public_routes.py`. |
| T-ARCH-12 | Tenant tables | Every model with `TenantMixin` has `organization_id`, a composite unique key `(organization_id, id)`, and (integration check) RLS enabled and forced in the database. |
| T-ARCH-13 | No raw SQL outside repositories | `text(` appears only in repository packages, `shared/db` and migrations. |
| T-ISO-01 | RLS without tenant | With no `app.org_id` set, every tenant table returns zero rows for the app role. |
| T-ISO-02 | Role privileges | The app role is not owner or superuser, has no `BYPASSRLS`, and cannot update or delete audit entries. |
| T-ISO-03 | Cross-organization requests | For every route with an ID, a user of organization A requesting a record of organization B gets 404. |
| T-ISO-04 | Visibility per role | For each role, list, search, get, export, dashboard and every AI tool return exactly the records FRD §4.2 allows (shared fixture of records owned by different users). |
| T-SEC-03 | Permissions are current | Changing a user's role, or deactivating them, changes the result of their very next request with the same token. |
| T-SEC-04 | Jobs use current permissions | A job acting for a user who was deactivated after enqueueing fails with `PermissionDenied`. |
| T-SEC-05 | Audit writes | Only the `audit` module inserts into audit tables (AST scan plus grant check). |
| T-AI-01 | No AI writes | The assistant cannot cause any insert or update in CRM tables (assert row counts unchanged across a scripted conversation with a fake gateway requesting every tool). |
| T-AI-02 | Scoring validation | Invalid, refused or truncated gateway results never change a stored score. |
| T-AI-03 | Answer validation | Answers containing links to records not returned by tools, external links or images are rejected or sanitized. |
| T-AI-04 | Data minimization | The request captured by the fake gateway for scoring contains no lead name, email or phone; follow-up requests contain no email or phone. |

## 1.18 Decisions Made in This Section

| # | Decision | Reason |
|---|---|---|
| L1-1 | Reporting owns no tables and builds metrics from other modules' `metrics(...)` service methods. | Keeps table ownership strict; performance is checked in the load test (HLD 13.1). If a query proves too slow, a reporting read model is added in a later section. |
| L1-2 | Tasks and activities store `related_owner_id`, kept current by owner-change events. | Lets the `work` module apply VIS-06 without reading other modules' tables. |
| L1-3 | In-process, same-transaction domain events instead of direct calls for cross-module reactions. | Removes dependency cycles (customers ↔ sales, organization ↔ identity) and keeps changes atomic. |
| L1-4 | Two scope types: `VisibilityScope` for records and `OrgScope` with a fixed list of purposes. | Every query has a scope, while the few organization-wide reads (settings, duplicate checks, system jobs) stay explicit and testable. |
| L1-5 | Contexts are built only by `ContextFactory`, guarded by a private token. | Organization and identity cannot come from request input by accident. |
| L1-6 | Interfaces are `typing.Protocol`; implementations are wired only in composition roots. | Modules depend on interfaces; tests can substitute fakes. |

## 1.19 Approval

**Section:** 1 – Backend Package Architecture  
**Status:** **Approved by the Project Owner** (sole approving authority) on 2026-12-11. The approved refinements R-1 to R-10 (Section 2.15), R-11, R-12, R-15 and X-1 to X-4, X-6 (Section 3.15) take precedence over this section where they differ. Folding them into this section is an outstanding document update, not a further approval.

| Role | Name | Decision | Date |
|---|---|---|---|
| Project Owner (sole approving authority) | – | **Approved**, with the refinements above taking precedence | 2026-12-11 |
| Principal Architect | – | Not applicable: no separate approver (v1.0) | – |
| Technical Lead | – | Not applicable: no separate approver (v1.0) | – |

---

# 2. Detailed Database Design

**Scope:** PostgreSQL 16+ schema, row-level security, database roles, security functions, indexes, data lifecycle and the Alembic migration plan.  
**Authority:** BRD v1.2, FRD v1.2 and HLD v1.1 are authoritative. Where this section had to choose something those documents leave open, the choice is listed in Section 2.14 (decisions requiring approval), Section 2.11 (open questions) or Section 2.10 (assumptions). Nothing here changes a requirement.  
**Not in scope:** SQL in this section is illustrative design, not a migration to run. No migration is executed in this phase.

## 2.0 Change Log

### 2.0.0 LLD v1.0: approval (no technical change)

Section 2 (v0.6) is **approved by the Project Owner**, the sole approving authority, on 2026-12-11, subject to the open decision requests in Section 2.14.1. External sign-offs in Section 2.16 are Not applicable. Only status and approval text changed (2.8.4, 2.11.1 to 2.11.5, 2.14.1, 2.15, 2.16). No table, column, constraint, policy, grant, function, index, lifecycle rule, test or checklist item changed. Sections 2.0.1 to 2.0.4 below are history and are kept as written.

### 2.0.1 v0.6: finalization review (Project Owner acceptance)

On the project owner's instruction, reasonable technical recommendations are accepted and recorded as **Project Owner Accepted**. This is not an approval by the Principal Architect, the Principal Database Architect (the Database Owner of this section), the Technical Lead, the Security Reviewer, the Product Owner or Privacy / Legal; their sign-off is still pending (Section 2.16). Where the FRD leaves product behaviour open, the decision request stays open and the current design is the interim default (Section 2.14.1).

| # | Item | Change in v0.6 | Where |
|---|---|---|---|
| 1 | Decision status | Every Section 2 decision, architecture decision, open question, product decision and refinement has a recorded status and its outstanding external approval. | 2.14.1, 2.16 |
| 2 | D2-27, AD-1, AD-2, R-1 to R-10 | Project Owner Accepted. AD-1 still needs the HLD 6.2 amendment (Principal Architect). R-1 to R-10 take precedence over Section 1 where the two differ, until Section 1 is consolidated. R-7 named a non-existent `ForbiddenError`; it now names `PermissionDenied` (§1.12). | 2.5.1, 2.8.4, 2.11.2, 2.15 |
| 3 | N-1 to N-3 | Resolved as recommended, without the custom naming token: every composite foreign key, unique constraint and index has an explicit name from Section 2.3 or 2.6.2. The 2.1.2 rule and examples, T-DB-11 and checklist item 25 are aligned. The two unnamed unique constraints of `auth.credentials` and the two names abbreviated with "…" in 2.3.10 are now named. | 2.1.2, 2.3.2, 2.3.10, 2.11.5, T-DB-11 |
| 4 | Section 3 gap G3-7 | `auth.consume_one_time_token` sets `email_verified_at` for verification and invitation tokens. In v0.5 no function set it, so no user created by signup or invitation could log in. | 2.3.2, 2.5.4, T-DB-34 |
| 5 | Section 3 gap G3-8 | New columns `auth.credentials.pending_email_normalized` and `pending_email_requested_at`; new functions `auth.set_pending_email` (`crm_app`) and `auth.get_pending_email` (`crm_worker`); `auth.issue_one_time_token` takes the email-change address from the credential; expiry in `auth.purge_expired`. Job payloads still carry no address. | 2.3.2, 2.3.11, 2.5.4, 2.7.5, T-DB-34 |
| 6 | Section 3 gaps G3-1, G3-3, G3-6 | `exports.record_type` adds `task` and `activity`, allowed only while the organization is closing (ORG-20; service-enforced). `imports.status` adds `validating`; new column `imports.failure_code`. The `imports` column grant now also lists `column_mapping`, `duplicate_policy`, `owner_id` and `failure_code`, which the API updates (IMP-API-02, IMP-API-05) but v0.5 did not grant. | 2.3.7, 2.5.5 |
| 7 | Section 3 observation X-5 | `sec.platform_org_overview()` is named as an exception in checklist item 17 and T-DB-21. Its token value is `tokens_used` of the current UTC month. Its test reference is T-DB-21, not T-DB-09. | 2.5.6, 2.13, T-DB-21 |
| 8 | Index consistency | `ix_organizations__status_due` (2.3.1) does not start with `organization_id` and was missing from the 2.6.1 allow-list, so T-DB-27 would have failed; it is added. Indexes defined with their table in Section 2.3 are now listed in 2.6.2. | 2.6.1, 2.6.2, checklist item 4 |
| 9 | Global search (R-13) | 2.6.3 now says that the SPA merges global-search results (D3-6). | 2.6.3 |
| 10 | Open questions | OQ-1, OQ-3 and OQ-7 to OQ-10 accepted with their proposed answers. OQ-5 accepted with the safer default (no IP address stored). OQ-4, OQ-6 and FRD open question 4 stay open. | 2.11.1 |

Unchanged in v0.6: every other table, policy, grant, function, index, lifecycle rule and test. No migration was generated and no SQL was run.

### 2.0.2 v0.5: Alembic version table (D2-27) and naming review

| # | Gap found in v0.4 | Change (proposed, pending approval) | Where |
|---|---|---|---|
| 1 | Alembic stores the applied revision in its own table, `alembic_version`, which v0.4 does not mention. By default it is created in `public`, where T-DB-01 requires forced RLS and a `crm_tenant` policy on every table. | `public.alembic_version` is declared **migration metadata, not a tenant table**: RLS enabled and forced, exactly one policy `alembic_version__crm_owner__maintenance`, no privilege for any other role, `version_table_schema = "public"` set explicitly. No new schema. | 2.1.1, 2.2, 2.3.12, 2.5.3, 2.5.5, 2.6.1, D2-27 |
| 2 | v0.4 has each revision run `SET ROLE crm_owner` first. Alembic reads, and if missing creates, the version table **before the first revision runs**, with the role the connection has at that moment. `crm_migrate` would then own the table (breaking T-DB-32), or fail for lack of `CREATE` on `public`. | `migrations/env.py` runs `SET ROLE crm_owner` on the migration connection before Alembic touches the version table, and checks that it took effect. | 2.8.2, 2.8.4 |
| 3 | Under forced RLS, a role without a matching policy reads **zero rows instead of an error**. Alembic would then conclude that no revision was applied and run every revision again. | The owner policy is required. `env.py` stops when the version table exists but shows no row while the `util` schema exists. T-DB-33 tests the read path. | 2.8.4, T-DB-33 |
| 4 | Alembic names the version table's primary key `alembic_version_pkc`, not `pk_alembic_version` (2.1.2). | Recorded as the only tool-imposed naming exception. | 2.1.2, T-DB-11 |
| 5 | Alembic excludes its version table from autogenerate only when the schema name equals `version_table_schema`. It passes the default schema as `None`, not `"public"`, so with the schema set explicitly autogenerate would propose to drop `public.alembic_version`. | The autogenerate name filter in `env.py` excludes `alembic_version` in the default schema explicitly (implemented and unit-tested in backend Step 3A). | 2.8.4 |
| 6 | Implementing the naming convention in code (backend Step 3A) showed three inconsistencies between 2.1.2 and the names in Sections 2.3 and 2.6. | Recorded with proposed decisions for review; **not resolved**. | 2.11.5 |

Unchanged in v0.5: every other v0.4 design decision, table, policy, grant, function, index, lifecycle rule, open question and decision.

### 2.0.3 v0.4: C6 follow-up (RLS consistency)

| # | Inconsistency found in v0.3 | Correction | Where |
|---|---|---|---|
| 1 | Section 2.5.1 said `FORCE ROW LEVEL SECURITY` applies to "all tables", but T-DB-01 and Section 2.3.2 required only *enabled* RLS for `auth` and `platform`. | Forced RLS and the `crm_owner` maintenance policy are now required, and tested, on every table in `public`, `auth` and `platform`. | 2.3.2, 2.3.3, 2.5.1, 2.5.3, T-DB-01, checklist 1a |
| 2 | `platform` tables had grants (to `crm_platform` and function owners) but no documented policies. With RLS on, those grants would return no rows. | RLS coverage table: a policy for every granted role on every table, and a "grant ⇒ policy" rule, including `UPDATE` policies for row locking. | 2.5.3, T-DB-31, checklist 1b |
| 3 | Function-owner roles kept `CREATE` on `auth` and `sec` after migrations. They could then own new tables (an owner bypass) or functions outside review. | `CREATE` is granted only inside the revision that assigns ownership and is revoked before it ends; only `crm_owner` keeps `CREATE`. | 2.5.1, 2.8.2, T-DB-32, checklist 6, 6a |
| 4 | Views were not addressed. A view owned by `crm_owner` would read through the `crm_owner` maintenance policy and expose all organizations. | No views in v1; any future view must be `security_invoker = true`; no materialized views over RLS tables. | 2.5.1, 2.8.3, T-DB-32, checklist 6a |
| 5 | Membership in predefined `pg_*` roles was not excluded explicitly. | Excluded and tested. | 2.5.1, T-DB-06, checklist 6 |

Unchanged in v0.4: every other v0.3 design decision, table, diagram, index, function, lifecycle rule, open question and decision.

### 2.0.4 v0.3: technical review corrections (C1–C9)

| ID | Correction | Where |
|---|---|---|
| C1 | `util.uuid_v7()` rewritten so each RFC 9562 field is set explicitly: 48-bit big-endian millisecond timestamp, version `0111`, variant `10`, and the 74 random bits kept. It relied on the v4 layout before. Test T-DB-19 added. UUIDv7 is marked **unverified until T-DB-19 passes**. | 2.1.3, 2.5.2, 2.9 |
| C2 | Every `UPDATE` grant is now a column list. `organizations.status`, closure fields and `ai_monthly_token_limit` can be changed only through named functions. `erased_at` / `erased_by` and `leads.ai_score` / `ai_scored_at` cannot be inserted or updated directly by any login role. A sensitive-field matrix states what the database enforces and what only the service layer enforces. | 2.3.1, 2.3.4, 2.5.5 |
| C3 | The API identity can no longer run platform-wide or destructive maintenance. New identities: `crm_worker` (worker) and `crm_scheduler` (scheduler). Their shared table rights sit on a NOLOGIN group role `crm_tenant`. Destructive functions also require a matching running job. The HLD 6.2 change needed is recorded as **unresolved decision AD-1**. | 2.5.1, 2.5.6, 2.11.2 |
| C4 | Erasure now follows FRD AUD-20 literally. Name, email, phone, job title and notes become "Erased" (email and phone are no longer set to empty). A data inventory states what is erased, what is kept and what is deleted by retention. The open privacy and legal points are listed as blockers. The v0.2 decision D2-8 is withdrawn and becomes product decision PD-1. | 2.3.4, 2.5.6, 2.7.2, 2.11 |
| C5 | v0.2 refinement R-3 (managers see tasks assigned to team members) is withdrawn. Task visibility through the related record, task visibility through assignment, and activity visibility are now separate rules that follow VIS-02/03/06. Team-wide assignee visibility becomes the proposed FRD change FC-1. | 2.6.2, 2.11.3, 2.15 |
| C6 | RLS bypass model: superuser, `BYPASSRLS`, table owners, `FORCE ROW LEVEL SECURITY` and `SECURITY DEFINER` are now described separately. Trusted migration identities are named. Runtime logins are shown to be unable to assume privileged roles. | 2.5.1, 2.13, T-DB-06, T-DB-22 |
| C7 | The index rules and security checklist now list their exceptions explicitly: the `organizations` key, `jobs` (key `id`, nullable organization), and the cross-organization queue and aggregate indexes. A `CHECK` stops tenant dedupe keys from colliding across organizations. | 2.3.11, 2.6.1, 2.13 |
| C8 | The login sequence now names the database identity at each step. `auth.create_session` is executed by `crm_app` inside the transaction that reads user and organization status, and it requires a fresh successful login attempt. | 2.3.2, 2.5.4 |
| C9 | Section 1 refinements are consolidated: reporting boundary, Unit of Work event order, separate task and activity visibility, least-privilege System job scopes, the ContextFactory guard (not a security boundary), and AI score ownership. Section 1 itself is still unchanged. | 2.15 |

## 2.1 Conventions

### 2.1.1 Schemas

| Schema | Contents | Who can use it |
|---|---|---|
| `public` | All organization (tenant) tables: organization, CRM, work, data import/export, notifications, audit, AI, jobs. Also Alembic's migration metadata table `alembic_version`, which is not tenant data (Section 2.3.12, v0.5). | `crm_tenant` under RLS. `crm_tenant` is a NOLOGIN group role inherited by the runtime logins `crm_app` (API) and `crm_worker` (worker) (Section 2.5.1). `alembic_version`: `crm_owner` only, during migrations. |
| `auth` | Identity tables (credentials, sessions, tokens, MFA, login attempts) and the authentication functions. | No login role has table privileges. `crm_auth`, `crm_app`, `crm_worker` and `crm_platform` may only `EXECUTE` the functions listed for them (Section 2.5.4). |
| `platform` | Platform users, platform audit, platform settings, health metrics, organization closure records. | `crm_platform`. |
| `util` | Pure helper functions: `uuid_v7()`, `current_org_id()`, `current_user_id()`. | All application roles (`EXECUTE`). |
| `sec` | Narrow `SECURITY DEFINER` functions: erasure, closure purge, retention, job queue, platform aggregates. | `EXECUTE` granted per function (Section 2.5.6). |

`PUBLIC` has no privileges on any schema, table or function (`REVOKE ALL … FROM PUBLIC`, including default privileges).

### 2.1.2 Naming

| Object | Rule | Example |
|---|---|---|
| Table | Plural `snake_case` noun. | `pipeline_stages` |
| Column | `snake_case`. Foreign keys end in `_id`. Times end in `_at`. Booleans read as statements. | `owner_id`, `archived_at`, `ai_enabled` |
| Primary key | `pk_<table>` | `pk_leads` |
| Foreign key | `fk_<table>__<referencing column(s) other than organization_id>`, or a purpose name listed in Section 2.3 (N-1) | `fk_leads__owner_id`, `fk_opportunities__contact_of_customer` |
| Unique | `uq_<table>__<short columns>`: `org` for `organization_id`; other columns may be shortened; the name listed in Section 2.3 is authoritative (N-2) | `uq_teams__org_name` |
| Check | `ck_<table>__<rule>` | `ck_leads__email_or_phone` |
| Index | `ix_<table>__<short columns>[_<purpose>]`; the name listed in Section 2.6.2 is authoritative (N-3) | `ix_leads__org_owner_created_active` |
| RLS policy | `<table>__<role>__<purpose>` | `leads__crm_tenant__tenant` |

PostgreSQL truncates names at 63 bytes. Long names are shortened by hand (for example `org` for `organization_id`).

**Explicit names (v0.6, N-1 to N-3).** Every composite foreign key, every unique constraint or unique index and every index is created with the exact name listed in Section 2.3 or 2.6.2. A composite foreign key that Section 2.3 does not name gets the name this rule gives (for example `fk_leads__owner_id`). The SQLAlchemy `MetaData(naming_convention=…)` generates only the names that follow mechanically from the rules: primary keys (`pk_<table>`), single-column foreign keys (`fk_<table>__<column>`, including `fk_<table>__organization_id`) and checks (`ck_<table>__<rule>`, whose rule name is always given). A unit test fails if a composite foreign key, unique constraint or index in the model metadata has a generated name, and T-DB-11 compares the database's names with Sections 2.3 and 2.6.2.

**Exception (tool-imposed, v0.5, D2-27).** Alembic names the primary key of `public.alembic_version` `alembic_version_pkc`. It is the only name that does not follow this table. T-DB-11 allows it explicitly.

**Naming inconsistencies (v0.5, resolved in v0.6).** The three inconsistencies N-1 to N-3 between this table and Sections 2.3 and 2.6 are resolved as described in Section 2.11.5; this table and the explicit-name rule above reflect the resolution.

### 2.1.3 Identifiers (UUIDv7)

- Every primary identifier is a UUIDv7 as defined in RFC 9562 §5.7:
  - bits 0–47: `unix_ts_ms` (big-endian Unix time in milliseconds);
  - bits 48–51: version `0111`;
  - bits 52–63: `rand_a` (12 random bits);
  - bits 64–65: variant `10`;
  - bits 66–127: `rand_b` (62 random bits).
- IDs are time-ordered, so B-tree inserts stay at the right edge of the index. With 74 random bits, they cannot be guessed.
- The database default is `util.uuid_v7()` (Section 2.5.2). PostgreSQL 16 has no built-in v7 generator (`uuidv7()` arrives in PostgreSQL 18).
- The application may also supply IDs it generates itself, for example to return an ID before commit. Those IDs must follow the same layout and pass the same test.
- IDs created in the same millisecond are ordered randomly among themselves. RFC 9562 makes monotonic ordering within a millisecond optional, and nothing in this design depends on it.
- UUIDv7 embeds the creation time to the millisecond. This is accepted (A-13).
- **Verification status:** the function in Section 2.5.2 is a reviewed design that has **not yet been executed**. Until database test T-DB-19 passes in CI, this document does not claim working UUIDv7 support. If it fails, the fallback is UUIDv4 (`gen_random_uuid()`), which only loses index locality.

### 2.1.4 Primary and foreign keys in tenant tables

- Tenant tables use the **composite primary key `(organization_id, id)`**. It doubles as the unique key that composite foreign keys reference (HLD 7.1) and as the index that every RLS-filtered lookup uses. `id` alone is also globally unique in practice, but nothing relies on that.
- Every reference between tenant rows is a composite foreign key `(organization_id, <x>_id) → parent(organization_id, id)`. A row can therefore never point at a row of another organization: the database rejects it (HLD 6.1, layer 3).
- `organization_id → organizations(id)` uses `ON DELETE CASCADE` on every tenant table. This is used only by the closure purge (Section 2.7.3).
- References between tenant records use the default `NO ACTION` (checked at the end of the statement), never `RESTRICT`. This lets the closure cascade delete parents and children in one statement.
- PostgreSQL foreign-key checks are not subject to RLS, so a composite foreign key works even though the referenced row is hidden by a policy. This is what makes the composite key, not RLS, the guarantee against cross-organization links.

### 2.1.5 Common columns

| Column | Type | Rule | Applies to |
|---|---|---|---|
| `organization_id` | `uuid NOT NULL` | First column of the primary key and of every index. | All tenant tables |
| `id` | `uuid NOT NULL DEFAULT util.uuid_v7()` | | All tables with their own identity |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | | All tables |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` | Set by the application on every update (SQLAlchemy `onupdate`). No triggers. | Mutable tables |
| `created_by` | `uuid` | Composite FK to `users`. `NOT NULL` where a user always creates the row. | CRM records |
| `archived_at`, `archived_by` | `timestamptz NULL`, `uuid NULL` | Both set or both empty (`ck_<table>__archived_pair`). | All CRM records (FRD §3: every CRM entity) |

### 2.1.6 Data types

| Kind | Type | Rule |
|---|---|---|
| Time | `timestamptz` | Stored in UTC; the database session `TimeZone` is `UTC` for every role. Display uses the user's time zone (FRD D1). |
| Calendar date | `date` | Only `opportunities.expected_close_date` (FRD §3.8). |
| Money | `numeric(14,2)` with `CHECK (x >= 0)` | Always in the organization currency (FRD §3.1); no per-row currency. |
| Text | `text` with `CHECK (char_length(x) BETWEEN a AND b)` | One type everywhere. Limits come from FRD §3 and are listed per column. |
| Email | `text`, ≤ 254, light format check `'^[^@\s]+@[^@\s]+$'` | Full validation is in the application. A generated `*_email_normalized = lower(btrim(email))` column is used for duplicates and uniqueness. |
| Phone | `phone_raw text` (7–20, as entered) and `phone_e164 text` (`'^\+[1-9][0-9]{6,14}$'`) | The application normalizes with the organization's default country (FRD §3.5). The database checks only the E.164 shape. |
| Country / currency | `text` with `'^[A-Z]{2}$'` / `'^[A-Z]{3}$'` | Validated against ISO lists in the application. |
| Time zone | `text` | Validated against the IANA database (`zoneinfo`) in the application. A CHECK cannot use `pg_timezone_names`. |
| Structured AI output | `jsonb` with `jsonb_typeof` / length checks | Only where the FRD defines a list (score criteria, factors). Never for searchable CRM fields. |

### 2.1.7 Value sets: CHECK constraints, not enum types

HLD 7.1 allows either. This design uses **`text` columns with `CHECK (x IN (…))`** for every value set, with lower-case `snake_case` values (for example `cold_call`, `within_1_month`):

- Adding a value is a quick constraint swap (`ADD … NOT VALID` then `VALIDATE`), and removing one is possible. Enum types cannot drop values, and their changes are awkward in transactional migrations.
- The Python side defines one `StrEnum` per value set. A unit test compares each `StrEnum` with its CHECK constraint, so code and database cannot drift.
- Display labels ("Cold Call", "1–3 months") live in the frontend, not in the database.

## 2.2 Table Catalogue

All tables from HLD 7.2, plus the supporting tables this design needs. Supporting tables are marked **(+)** and justified in the last column.

| Module (owner) | Schema | Table | Tenant (RLS by org) | Purpose / justification |
|---|---|---|---|---|
| organization | public | `organizations` | Yes (by `id`) | Organization settings and status (FRD §3.1). |
| organization | public | `users` | Yes | Organization members (FRD §3.2). |
| organization | public | `teams` | Yes | Teams (FRD §3.4). |
| organization | public | `pipeline_stages` | Yes | Opportunity stages (FRD §3.9). |
| identity | auth | `credentials` | No (function access only) | Login email, password hash, verification, lockout. One row per user or platform user. Its unique email index enforces "unique across the platform" (FRD §3.2, §3.3). |
| identity | auth | `sessions` | No | One row per login session (token family); revoked flag (HLD 7.2). |
| identity | auth | `refresh_tokens` **(+)** | No | Refresh token hashes of a session. HLD 7.2 places these "in sessions"; a child table is needed to detect reuse of an *old* token (AUTH-06). |
| identity | auth | `one_time_tokens` | No | Verification, reset, invitation and email-change tokens, hashed (HLD 7.2). |
| identity | auth | `mfa_secrets` | No | Encrypted TOTP secrets of Super Admins (AUTH-12). |
| identity | auth | `login_attempts` | No | Per-account lockout and per-IP throttling input (AUTH-05). |
| platform | platform | `platform_users` | No | Super Admins (FRD §3.3). |
| platform | platform | `platform_audit` | No | Super Admin actions (PLAT-07). |
| platform | platform | `platform_settings` | No | Trial and default AI limits (PLAT-05). Single row. |
| platform | platform | `health_metrics` **(+)** | No | 5-minute aggregate buckets for the health page (PLAT-08). Holds counts only, no CRM data (HLD 6.5). |
| platform | platform | `organization_closures` **(+)** | No | The name and closure date kept after a purge (ORG-22: "only the organization's name, closure date and the platform audit entry are kept"). |
| leads | public | `leads` | Yes | Leads (FRD §3.5). |
| customers | public | `customers` | Yes | Customers (FRD §3.6). |
| customers | public | `contacts` | Yes | Contacts (FRD §3.7). |
| sales | public | `opportunities` | Yes | Opportunities (FRD §3.8). |
| work | public | `tasks` | Yes | Tasks (FRD §3.10). |
| work | public | `activities` | Yes | Activities (FRD §3.11). |
| dataio | public | `imports` | Yes | Import job metadata and counts (IMP-01–05). No file contents. |
| dataio | public | `exports` | Yes | Export job metadata (IMP-06, IMP-07). No file contents. |
| notifications | public | `notifications` | Yes | In-app notifications (NOTIF-01–03). |
| audit | public | `audit_entries` | Yes | CRM audit trail (AUD-01–03). Append-only. |
| audit | public | `security_events` | Yes | Login and security events (AUD-04). Append-only. |
| ai | public | `ai_score_records` | Yes | Every valid AI score (AI-06). |
| ai | public | `ai_conversations` | Yes | Assistant conversations (AI-30). |
| ai | public | `ai_messages` | Yes | Questions, answers and answer feedback (AI-30, AI-38). |
| ai | public | `ai_logs` | Yes | One row per AI request (AI-40, AI-41, AI-44). |
| ai | public | `ai_log_tool_calls` **(+)** | Yes | Tool calls of an assistant request (AI-40: "tool calls (name, parameters, row count, allowed or rejected)"). A child table keeps them queryable. |
| ai | public | `ai_usage` | Yes | Tokens per organization per month, with reservations (AI-50, AI-51). |
| shared | public | `jobs` | Yes, plus queue functions | Background jobs (HLD 8). `organization_id` is empty for platform-wide jobs. |
| migrations (Alembic) | public | `alembic_version` **(+)** | No (migration metadata; owner-only policy) | The revision applied to this database, written only by Alembic during migrations (HLD 7.7). Not tenant or business data. Section 2.3.12, D2-27 (v0.5). |

There are no role tables: the role is a column on `users` (HLD 7.2).

## 2.3 Table Definitions

Notation: **N** = nullable. Common columns from Section 2.1.5 are listed once per table as "common". Every tenant table has the composite primary key `(organization_id, id)`, the `organization_id → organizations` cascade FK, `ENABLE` and `FORCE ROW LEVEL SECURITY`, and the tenant policy in Section 2.5.3, unless the table says otherwise. The indexes listed here are explained in Section 2.6.

### 2.3.1 organization module

#### `public.organizations`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | PK `pk_organizations (id)` |
| name | text | | | 2–100 |
| business_email | text | | | Email rule |
| contact_number | text | | | 7–20 |
| default_country | text | | | `^[A-Z]{2}$` |
| currency | text | | | `^[A-Z]{3}$`. The change rule (no opportunities, no lead budgets) is checked by the service under a row lock on the organization. |
| default_timezone | text | | | IANA |
| viewer_scope | text | | `'organization'` | `organization`, `team` |
| ai_enabled | boolean | | `true` | |
| ideal_customer_profile | text | N | | ≤ 2,000 |
| status | text | | `'active'` | `active`, `suspended`, `closing`, `closed` (see Section 2.7.3 for `closed`) |
| status_reason | text | N | | ≤ 500. Required when `suspended` (PLAT-04): `ck_organizations__suspended_reason` |
| closure_requested_at, closure_requested_by | timestamptz, uuid | N | | Set together with `closure_due_at`. `closure_requested_by` has no FK: it is stored only for display and must not block a user change. |
| closure_due_at | timestamptz | N | | `ck_organizations__closing_due`: `(status = 'closing') = (closure_due_at IS NOT NULL)` |
| ai_monthly_token_limit | bigint | | | ≥ 0. Set from `platform_settings` at creation (PLAT-05). |
| created_at, updated_at | timestamptz | | `now()` | |

- RLS: `crm_tenant` sees only the row whose `id = util.current_org_id()`. `crm_tenant` has **no `INSERT` and no `DELETE`**, and may `UPDATE` only the organization-setting columns (Section 2.5.5). Creation, status changes, closure and AI quota go through the functions in Section 2.5.6:
  - signup: `sec.create_organization`;
  - Super Admin creation (PLAT-03): `sec.platform_create_organization`;
  - closure request and cancellation (ORG-20, ORG-21): `sec.request_org_closure`, `sec.cancel_org_closure`;
  - suspension and reactivation (PLAT-04): `sec.platform_set_org_status`;
  - AI quota (PLAT-05): `sec.platform_set_org_ai_limit`.
- `crm_platform` reads every row, but only the columns granted to it (Section 2.5.5). It has no `UPDATE` grant.
- Signup (AUTH-01) and platform creation (PLAT-03) both generate the ID first, set `app.org_id` to it, then insert. The `WITH CHECK` policy therefore also covers creation.
- Index: `ix_organizations__status_due` on `(closure_due_at) WHERE status = 'closing'`.

#### `public.users`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK `(organization_id, id)` |
| full_name | text | | | 2–100 |
| email | text | | | Email rule, as entered |
| email_normalized | text | | generated `lower(btrim(email))` | Platform-wide uniqueness is enforced in `auth.credentials` (Section 2.3.2). |
| role | text | | | `org_admin`, `sales_manager`, `sales_executive`, `viewer` (ORG-08: no platform role) |
| team_id | uuid | N | | FK `(organization_id, team_id) → teams`, `DEFERRABLE INITIALLY DEFERRED` |
| timezone | text | | | IANA |
| status | text | | `'invited'` | `invited`, `active`, `deactivated` |
| invited_by | uuid | N | | FK → users |
| activated_at, deactivated_at | timestamptz | N | | |
| common | | | | `created_at`, `updated_at` |

- Checks:
  - `ck_users__org_admin_no_team`: `role <> 'org_admin' OR team_id IS NULL`.
  - `ck_users__deactivated_at`: `(status = 'deactivated') = (deactivated_at IS NOT NULL)`.
- Unique `uq_users__org_id_team (organization_id, id, team_id)` is the target of the team-manager FK below.
- The application enforces "the last active Org Admin" (ORG-03) by locking the organization's Org Admin rows (`SELECT … FOR UPDATE`) before a change.
- RLS: tenant policy for `SELECT`, `INSERT`, `UPDATE`. `DELETE` has its own policy, `USING (… AND status = 'invited')`, so only a cancelled invitation (AUTH-09) can be deleted. Users who were ever active are never deleted.
- Indexes:
  - `ix_users__org_email (organization_id, email_normalized)`
  - `ix_users__org_team (organization_id, team_id) WHERE team_id IS NOT NULL`
  - `ix_users__org_role_status (organization_id, role, status)`

#### `public.teams`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| name | text | | | 2–60 |
| name_normalized | text | | generated `lower(btrim(name))` | `uq_teams__org_name (organization_id, name_normalized)` |
| manager_id | uuid | | | `uq_teams__org_manager (organization_id, manager_id)`: a manager manages exactly one team |
| common | | | | `created_at`, `updated_at`, `created_by` |

- **Manager is a member (FRD §3.4):**
  - Composite FK `fk_teams__manager_membership (organization_id, manager_id, id) → users (organization_id, id, team_id)`, `DEFERRABLE INITIALLY DEFERRED`.
  - The manager's `users.team_id` must therefore equal this team at commit.
  - Creating a team and setting its manager's `team_id` happen in one transaction.
- The manager's role is checked by the service. Encoding it in the key would make a role change need a key change.
- Teams are deleted, not archived (ORG-05). The service checks there are no members other than the manager; the deferred FK then requires the manager's `team_id` to be cleared in the same transaction. `crm_tenant` has `DELETE` on this table.

#### `public.pipeline_stages`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| name | text | | | 1–40 |
| name_normalized | text | | generated | `uq_pipeline_stages__org_name` |
| position | integer | | | ≥ 0. `uq_pipeline_stages__org_position (organization_id, position) DEFERRABLE INITIALLY DEFERRED`, so a reorder can swap positions in one transaction. |
| type | text | | | `open`, `won`, `lost` |
| common | | | | `created_at`, `updated_at` |

- At most one Won and one Lost per organization: `uq_pipeline_stages__org_won (organization_id) WHERE type = 'won'`, and the same for `lost`.
- "At least one" is guaranteed by signup creating them (OPP-01) and by the service refusing to remove them (OPP-02).
- `uq_pipeline_stages__org_id_type (organization_id, id, type)` is the target of the opportunity stage FK (Section 2.3.6).
- `type` is never updated (OPP-02 allows rename and reorder only).
- Stages are deleted when removed (ORG-06). The FK from opportunities blocks deleting a stage that still holds opportunities (OPP-03). `crm_tenant` has `DELETE`.

### 2.3.2 identity module (`auth` schema)

No login role has table privileges here. All access goes through the functions in Section 2.5.4, owned by `crm_fn_auth`. RLS is enabled **and forced** on each table, with a policy for `crm_fn_auth` and the `crm_owner` maintenance policy, as a second barrier (Section 2.5.3, RLS coverage).

#### `auth.credentials`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | PK |
| principal_kind | text | | | `user`, `platform_user` |
| organization_id, user_id | uuid | N | | FK `(organization_id, user_id) → public.users ON DELETE CASCADE` |
| platform_user_id | uuid | N | | FK → `platform.platform_users ON DELETE CASCADE` |
| email_normalized | text | | | **`uq_credentials__email` (platform-wide)** |
| password_hash | text | N | | Argon2id encoded string, `ck_credentials__argon2id`: `password_hash IS NULL OR starts_with(password_hash, '$argon2id$')`. Empty until an invitation is accepted. |
| email_verified_at | timestamptz | N | | Set by `auth.consume_one_time_token` when an `email_verification` or `invitation` token is consumed (v0.6, G3-7) |
| password_changed_at | timestamptz | N | | |
| locked_until | timestamptz | N | | Set by `auth.record_login_attempt` (AUTH-05) |
| pending_email_normalized | text | N | | v0.6 (G3-8). The new login email requested through AUTH-13, until it is confirmed. Email rule. Set only by `auth.set_pending_email`; cleared when the email-change token is consumed, or by `auth.purge_expired` (Section 2.7.5). |
| pending_email_requested_at | timestamptz | N | | Set with it. `ck_credentials__pending_email`: both set or both empty. |
| common | | | | `created_at`, `updated_at` |

- Check `ck_credentials__principal`: `(principal_kind = 'user' AND user_id IS NOT NULL AND organization_id IS NOT NULL AND platform_user_id IS NULL) OR (principal_kind = 'platform_user' AND platform_user_id IS NOT NULL AND user_id IS NULL AND organization_id IS NULL)`.
- Unique `uq_credentials__org_user (organization_id, user_id)` and `uq_credentials__platform_user (platform_user_id)`.
- The credential row is created when a user is invited or signs up, so the platform-wide email check also covers pending invitations (AUTH-09).

#### `auth.sessions`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | PK; the access token's session ID |
| credential_id | uuid | | | FK → credentials `ON DELETE CASCADE` |
| organization_id | uuid | N | | Copied from the credential, for "end all sessions of a user" and for the closure cascade |
| created_at, last_used_at | timestamptz | | `now()` | |
| expires_at | timestamptz | | | Absolute end. 7 days from the last refresh for users; 8 hours from login for Super Admins (AUTH-12). |
| principal_kind | text | | | Copied from the credential |
| mfa_verified_at | timestamptz | N | | `ck_sessions__platform_mfa`: `principal_kind <> 'platform_user' OR mfa_verified_at IS NOT NULL` (AUTH-12) |
| revoked_at | timestamptz | N | | |
| revoke_reason | text | N | | `logout`, `password_change`, `password_reset`, `admin_revoke`, `token_reuse`, `user_deactivated`, `org_closed` |

- Indexes:
  - `ix_sessions__credential_active (credential_id) WHERE revoked_at IS NULL`
  - `ix_sessions__expires (expires_at)`, used by the purge job

#### `auth.refresh_tokens` (+)

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | PK |
| session_id | uuid | | | FK → sessions `ON DELETE CASCADE` |
| token_hash | bytea | | | SHA-256 of the opaque token, `CHECK (octet_length(token_hash) = 32)`. `uq_refresh_tokens__hash` |
| issued_at, expires_at | timestamptz | | | |
| used_at | timestamptz | N | | Set when rotated. Presenting a token with `used_at` set revokes the session (AUTH-06). |

#### `auth.one_time_tokens`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | PK |
| purpose | text | | | `email_verification`, `password_reset`, `invitation`, `email_change` |
| credential_id | uuid | | | FK → credentials `ON DELETE CASCADE` |
| token_hash | bytea | | | SHA-256, `CHECK (octet_length(token_hash) = 32)`. `uq_one_time_tokens__hash` |
| new_email_normalized | text | N | | Only for `email_change` (AUTH-13). `ck_one_time_tokens__new_email` |
| expires_at | timestamptz | | | 24 h (verification, AUTH-02), 1 h (reset, AUTH-08), 7 days (invitation, AUTH-09), 24 h (email change: assumption A-6) |
| used_at | timestamptz | N | | Single use |
| created_at | timestamptz | | `now()` | |

- Issuing a token of a purpose invalidates earlier unused tokens of the same purpose and credential (sets `used_at`). This makes "resend" safe.
- **Raw tokens are never stored in any table, including job payloads.** The email job generates and hashes the token when it sends the email (Section 2.3.10).

#### `auth.mfa_secrets`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| platform_user_id | uuid | | | PK, FK → `platform.platform_users ON DELETE CASCADE` |
| secret_ciphertext | bytea | | | TOTP secret encrypted by the application (AES-256-GCM, key from the secret store) |
| key_version | smallint | | | Supports key rotation |
| last_used_step | bigint | N | | Stops reuse of a TOTP code within its time step |
| common | | | | `created_at`, `updated_at` |

#### `auth.login_attempts`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | PK |
| credential_id | uuid | N | | Empty when the email is unknown; the email itself is not stored |
| ip_hash | bytea | | | HMAC-SHA-256 of the client IP with a server secret, for per-IP throttling (AUTH-05). See OQ-5. |
| succeeded | boolean | | | |
| consumed_at | timestamptz | N | | Set when `auth.create_session` uses this successful attempt; an attempt creates at most one session (C8, Section 2.5.4) |
| attempted_at | timestamptz | | `now()` | |

- Indexes:
  - `ix_login_attempts__credential_time (credential_id, attempted_at) WHERE NOT succeeded`
  - `ix_login_attempts__ip_time (ip_hash, attempted_at)`
- Retention: 24 hours (Section 2.7.5). Only the last 15 minutes matter for AUTH-05.

### 2.3.3 platform module (`platform` schema)

These tables are not organization-owned. Each has RLS enabled **and forced**, the `crm_owner` maintenance policy, and a `USING (true)` policy for each role granted access. Those roles are `crm_platform` and the named function owners only; no tenant role has any privilege here (Section 2.5.3, RLS coverage).

#### `platform.platform_users`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | PK |
| full_name | text | | | 2–100 |
| email | text | | | Uniqueness via `auth.credentials` |
| status | text | | `'active'` | `active`, `deactivated` |
| common | | | | `created_at`, `updated_at` |

Created only by the CLI (PLAT-01). MFA is always required (AUTH-12), so there is no `mfa_enabled` column: the rule is enforced by login requiring an `auth.mfa_secrets` row.

#### `platform.platform_audit`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | PK |
| occurred_at | timestamptz | | `now()` | |
| actor_kind | text | | | `platform_user`, `system` (closure purge) |
| platform_user_id | uuid | N | | FK → platform_users. Required when `actor_kind = 'platform_user'`. |
| action | text | | | `login`, `login_failed`, `logout`, `organization_created`, `organization_suspended`, `organization_reactivated`, `ai_limit_changed`, `setting_changed`, `organization_purged` |
| target_type | text | N | | `organization`, `platform_setting`, `platform_user` |
| target_id | uuid | N | | No FK: the organization may later be purged |
| reason | text | N | | ≤ 500. Required for suspension and reactivation (PLAT-04) |
| details | jsonb | | `'{}'` | Old and new values for limits and settings. Never contains secrets or CRM data. |

- Append-only: `crm_platform` has `SELECT, INSERT` only. Deletion after 24 months (PLAT-07) happens only through the job-bound `sec.purge_platform_audit(job_id)`, executed by `crm_worker` (Section 2.5.6).
- Index: `ix_platform_audit__occurred (occurred_at DESC)`, `ix_platform_audit__target (target_type, target_id, occurred_at DESC)`.

#### `platform.platform_settings`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | boolean | | `true` | PK, `CHECK (id)`: one row only |
| trial_ai_monthly_token_limit | bigint | | | ≥ 0 |
| default_ai_monthly_token_limit | bigint | | | ≥ 0 |
| updated_at | timestamptz | | `now()` | |
| updated_by | uuid | N | | FK → platform_users |

Seeded by migration with placeholder values. The real values come from FRD open question 4 (Section 2.11). No tenant role reads this table: `sec.create_organization` reads the trial limit itself (AUTH-01b), and `sec.platform_create_organization` reads the default limit.

#### `platform.health_metrics` (+)

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| bucket_start | timestamptz | | | PK; 5-minute bucket |
| ai_requests, ai_errors, ai_timeouts | integer | | 0 | |
| jobs_failed, jobs_dead | integer | | 0 | |
| active_organizations, active_users | integer | | 0 | Distinct counts in the bucket |

Written only by `sec.rollup_health_metrics()`. Read by `crm_platform`. Retention 35 days (assumption A-8), to cover PLAT-08's 30-day view.

#### `platform.organization_closures` (+)

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id | uuid | | | PK. No FK: the organization row no longer exists. |
| organization_name | text | | | |
| closed_at | timestamptz | | | |

Written only by `sec.purge_organization()`. Keeps exactly what ORG-22 allows. Kept indefinitely, as ORG-22 sets no limit.

### 2.3.4 leads module

#### `public.leads`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| first_name, last_name | text | | | 1–60 each |
| email | text | N | | Email rule, `ck_leads__email_format`: `erased_at IS NOT NULL OR email ~ '^[^@\s]+@[^@\s]+$'`. After erasure the value is the literal `Erased` (AUD-20). |
| email_normalized | text | N | generated `lower(btrim(email))` | |
| phone_raw | text | N | | 7–20, `ck_leads__phone_raw_length`: `erased_at IS NOT NULL OR char_length(phone_raw) BETWEEN 7 AND 20`. After erasure the value is the literal `Erased` (AUD-20). |
| phone_e164 | text | N | | E.164 rule. A derived copy of `phone_raw`, used only for duplicates and search. `ck_leads__phone_pair`: `erased_at IS NOT NULL OR (phone_raw IS NULL) = (phone_e164 IS NULL)`. Erasure clears it, because "Erased" is not an E.164 value; the visible phone field shows "Erased" as AUD-20 requires. |
| customer_id | uuid | N | | FK `(organization_id, customer_id) → customers` |
| company_name | text | N | | ≤ 120 |
| job_title | text | N | | ≤ 100 |
| source | text | | | `website`, `referral`, `event`, `cold_call`, `social_media`, `advertisement`, `import`, `other` |
| industry | text | N | | ≤ 60 |
| company_size | text | N | | `1-10`, `11-50`, `51-200`, `201-1000`, `1000+` |
| estimated_budget | numeric(14,2) | N | | ≥ 0 |
| requirements | text | N | | ≤ 5,000 |
| timeline | text | | `'unknown'` | `within_1_month`, `1_3_months`, `3_6_months`, `6_plus_months`, `unknown` |
| decision_maker | text | | `'unknown'` | `yes`, `no`, `unknown` |
| notes | text | N | | ≤ 5,000 |
| status | text | | `'new'` | `new`, `contacted`, `qualified`, `unqualified`, `lost`, `converted`. Transitions (FRD §6.2) are checked by the service. |
| lost_reason | text | N | | ≤ 500. `ck_leads__lost_reason`: `status <> 'lost' OR lost_reason IS NOT NULL` |
| owner_id | uuid | N | | FK → users. Empty means unassigned (VIS-07). |
| ai_score | smallint | N | | 0–100. **No login role can insert or update it.** Only `sec.apply_ai_score` sets it, copying the score from a stored `ai_score_records` row of the same lead (Section 2.5.6). |
| ai_category | text | N | generated (below) | `high`, `medium`, `low`. Never written by code (AI-05). |
| ai_score_status | text | | `'not_scored'` | `not_scored`, `scoring`, `scored`, `failed`, `limit_reached`, `ai_disabled` |
| ai_scoring_started_at | timestamptz | N | | Set when status becomes `scoring`. Used for AI-10 (2 minutes) and AI-02 (once per minute). `ck_leads__scoring_started`: `ai_score_status <> 'scoring' OR ai_scoring_started_at IS NOT NULL` |
| ai_scored_at | timestamptz | N | | Time of the latest valid score. Same rule as `ai_score`. |
| ai_score_stale | boolean | | `false` | AI-11 |
| converted_customer_id | uuid | N | | FK → customers |
| converted_contact_id | uuid | N | | FK → contacts |
| converted_opportunity_id | uuid | N | | FK → opportunities (added after `opportunities` exists, Section 2.8) |
| converted_at, converted_by | timestamptz, uuid | N | | |
| erased_at, erased_by | timestamptz, uuid | N | | **No login role can insert or update them** (they are left out of the column grants). Only `sec.erase_personal_data` sets them (AUD-20). |
| common | | | | `created_at`, `updated_at`, `created_by NOT NULL`, `archived_at`, `archived_by` |

```sql
ai_category text GENERATED ALWAYS AS (
  CASE WHEN ai_score >= 70 THEN 'high'
       WHEN ai_score >= 40 THEN 'medium'
       WHEN ai_score IS NOT NULL THEN 'low' END) STORED,     -- FRD AI-05

search_text text GENERATED ALWAYS AS (
  lower(first_name || ' ' || last_name || ' ' || coalesce(email, '') || ' '
        || coalesce(company_name, '') || ' ' || coalesce(phone_e164, ''))) STORED
```

Checks:

| Check | Rule | Source |
|---|---|---|
| `ck_leads__email_or_phone` | `erased_at IS NOT NULL OR email IS NOT NULL OR phone_raw IS NOT NULL` | FRD §3.5. Erased leads are exempt from this and the format checks because their values are the literal "Erased" (AUD-20). |
| `ck_leads__converted` | `(status = 'converted') = (converted_contact_id IS NOT NULL AND converted_at IS NOT NULL)` | LEAD-11: the contact is required; customer and opportunity are optional |
| `ck_leads__scored` | `ai_score_status <> 'scored' OR ai_score IS NOT NULL` | AI-06 |
| `ck_leads__archived_pair`, `ck_leads__erased_pair` | both set or both empty | |

#### `public.customers`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| name | text | | | 1–120 |
| name_normalized | text | | generated `lower(btrim(name))` | Duplicate check (CUST-04) |
| industry | text | N | | ≤ 60 |
| website | text | N | | ≤ 2,048, `^https?://` |
| website_domain | text | N | | Lower-case host without `www.`, set by the application from `website`, for CUST-04 |
| business_email | text | N | | Email rule |
| phone_raw, phone_e164 | text | N | | As for leads, with the pair check |
| address | text | N | | ≤ 300 |
| company_size | text | N | | As for leads |
| owner_id | uuid | | | FK → users. Always set (VIS-07). |
| notes | text | N | | ≤ 5,000 |
| search_text | text | | generated | `lower(name || ' ' || coalesce(business_email,'') || ' ' || coalesce(phone_e164,''))` |
| common | | | | including `archived_at`, `archived_by` |

AUD-11 (no archive with open opportunities) is checked by the sales service, called by the customer service, inside the archive transaction.

#### `public.contacts`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| first_name, last_name | text | | | 1–60 |
| email, email_normalized | text | N | | As for leads |
| phone_raw, phone_e164 | text | N | | As for leads, including the erasure exemptions |
| designation | text | N | | ≤ 100 |
| customer_id | uuid | N | | FK → customers. Empty for an individual (B2C) buyer. |
| owner_id | uuid | | | FK → users. Always set. |
| notes | text | N | | ≤ 5,000 |
| erased_at, erased_by | timestamptz, uuid | N | | As for leads: set only by `sec.erase_personal_data` (AUD-20) |
| search_text | text | | generated | name, email, phone |
| common | | | | including archive columns |

- Checks `ck_contacts__email_or_phone`, `ck_contacts__email_format`, `ck_contacts__phone_raw_length`, `ck_contacts__phone_pair`, as for leads (FRD §3.7).
- **Unique `uq_contacts__org_customer_id (organization_id, customer_id, id)`.** It is the target of the opportunity "contact belongs to customer" FK.

### 2.3.5 sales module

#### `public.opportunities`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| name | text | | | 1–120 |
| customer_id | uuid | N | | FK → customers |
| primary_contact_id | uuid | N | | FK → contacts |
| associated_lead_id | uuid | N | | FK → leads |
| value | numeric(14,2) | | | ≥ 0 |
| stage_id | uuid | | | See stage FK below |
| stage_type | text | | | `open`, `won`, `lost`: a copy of the stage's type, kept correct by the FK |
| expected_close_date | date | | | |
| owner_id | uuid | | | FK → users |
| lost_reason | text | N | | ≤ 500 |
| closed_at | timestamptz | N | | |
| owner_at_close_id | uuid | N | | FK → users |
| search_text | text | | generated | `lower(name)` |
| common | | | | including archive columns |

Keys and checks:

| Constraint | Definition | Source |
|---|---|---|
| `fk_opportunities__stage` | `(organization_id, stage_id, stage_type) → pipeline_stages (organization_id, id, type)` | Lets CHECKs below see the stage type without a trigger |
| `fk_opportunities__contact` | `(organization_id, primary_contact_id) → contacts` | |
| `fk_opportunities__contact_of_customer` | `(organization_id, customer_id, primary_contact_id) → contacts (organization_id, customer_id, id)` (`MATCH SIMPLE`) | FRD §3.8: when both are set, the contact must belong to the customer. With either empty, the FK is not checked. |
| `ck_opportunities__buyer` | `num_nonnulls(customer_id, primary_contact_id) >= 1` | FRD §3.8 |
| `ck_opportunities__lost_reason` | `stage_type <> 'lost' OR lost_reason IS NOT NULL` | OPP-12 |
| `ck_opportunities__closed` | `(stage_type = 'open') = (closed_at IS NULL AND owner_at_close_id IS NULL)` | OPP-12: set on Won/Lost, cleared on reopening |
| `ck_opportunities__open_no_reason` | `stage_type <> 'open' OR lost_reason IS NULL` | OPP-12: cleared on reopening |

Side effect of `fk_opportunities__contact_of_customer`: changing a contact's customer while it is the primary contact of an opportunity with a different customer is rejected. See OQ-3.

### 2.3.6 work module

Tasks and activities link to one record through **four nullable composite foreign keys** (HLD 7.3). There is no generic `record_type` + `record_id` pair.

#### `public.tasks`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| title | text | | | 1–200 |
| description | text | N | | ≤ 2,000 |
| due_at | timestamptz | | | |
| priority | text | | `'medium'` | `low`, `medium`, `high`, `urgent` |
| status | text | | `'pending'` | `pending`, `in_progress`, `completed`, `cancelled` |
| assignee_id | uuid | | | FK → users |
| lead_id, contact_id, customer_id, opportunity_id | uuid | N | | Each a composite FK to its table |
| related_type | text | N | generated | `CASE WHEN lead_id IS NOT NULL THEN 'lead' WHEN contact_id … END`. Cannot drift from the FKs. |
| related_owner_id | uuid | N | | FK → users. Owner of the related record, kept current by `…OwnerChanged` events (LLD §1.6, L1-2) |
| completed_at | timestamptz | N | | |
| overdue_notified_for | timestamptz | N | | The `due_at` value an overdue notification was sent for (NOTIF-02: once per due date) |
| common | | | | `created_by NOT NULL` (TASK-07), archive columns |

| Check | Rule | Source |
|---|---|---|
| `ck_tasks__one_related` | `num_nonnulls(lead_id, contact_id, customer_id, opportunity_id) <= 1` | FRD §3.10: optional, one record |
| `ck_tasks__related_owner` | `related_type IS NOT NULL OR related_owner_id IS NULL` | |
| `ck_tasks__completed_at` | `(status = 'completed') = (completed_at IS NOT NULL)` | TASK-05 |

#### `public.activities`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| type | text | | | `call`, `meeting`, `email`, `note`, `other` |
| subject | text | | | 1–200 |
| body | text | N | | ≤ 10,000. Cleared by erasure (AUD-20). |
| occurred_at | timestamptz | | `now()` | "Not in the future" is checked by the service: a CHECK cannot use `now()` reliably. |
| duration_minutes | integer | N | | 0–1,440. `ck_activities__duration_type`: `duration_minutes IS NULL OR type IN ('call','meeting')` |
| lead_id, contact_id, customer_id, opportunity_id | uuid | N | | Composite FKs |
| related_type | text | | generated | As for tasks; never empty here |
| related_owner_id | uuid | N | | As for tasks. Empty when the related lead is unassigned. |
| source | text | | `'manual'` | `manual`, `ai_followup_draft` (AI-26) |
| common | | | | `created_by NOT NULL` (ACT-03), archive columns |

| Check | Rule | Source |
|---|---|---|
| `ck_activities__one_related` | `num_nonnulls(lead_id, contact_id, customer_id, opportunity_id) = 1` | FRD §3.11: exactly one |
| `ck_activities__ai_draft_is_note` | `source <> 'ai_followup_draft' OR type = 'note'` | AI-26 |

### 2.3.7 dataio module

File contents are never stored in the database. Files are kept in organization-prefixed storage (`orgs/<organization_id>/imports/<id>/…`) and deleted after 24 hours (HLD 6.6).

#### `public.imports`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| record_type | text | | | `lead`, `customer`, `contact` (IMP-01) |
| status | text | | `'uploaded'` | `uploaded`, `validating`, `validated`, `importing`, `completed`, `failed`, `cancelled`. `validating` (v0.6, G3-6): the mapping is confirmed and validation is queued or running. |
| file_name | text | | | ≤ 255, as uploaded; display only |
| file_size_bytes | integer | | | 1–10,485,760 (10 MB, IMP-01) |
| file_sha256 | bytea | | | |
| storage_key | text | N | | Cleared when the file is purged |
| skipped_report_key | text | N | | Skipped-rows CSV (IMP-03); same 24-hour life |
| files_expire_at | timestamptz | | | `created_at + 24 h` |
| column_mapping | jsonb | N | | File column → field. Holds no row values. Empty until the worker has read the header row and stored the suggested mapping (Section 3, D3-27). |
| duplicate_policy | text | N | | `skip`, `import` (IMP-02 step 4) |
| failure_code | text | N | | v0.6 (G3-3). Why a whole file failed: `too_many_rows` (over 10,000, IMP-01), `not_utf8`, `unreadable_header`, `no_rows`, `internal_error`. `ck_imports__failure_code`: `(status = 'failed') = (failure_code IS NOT NULL)` |
| owner_id | uuid | N | | FK → users; empty means unassigned (leads only, IMP-02 step 5) |
| total_rows, valid_rows, invalid_rows, duplicate_rows, imported_rows, skipped_rows | integer | N | | 0–10,000 |
| completed_at | timestamptz | N | | |
| common | | | | `created_by NOT NULL` (the importer, for the signed link and NOTIF-02) |

#### `public.exports`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| record_type | text | | | `lead`, `customer`, `contact`, `opportunity` (IMP-06), and `task`, `activity` (v0.6, G3-1). `task` and `activity` are allowed only while the organization is `closing`, for the full closure export of ORG-20; the export service enforces this. |
| status | text | | `'queued'` | `queued`, `building`, `ready`, `failed`, `expired` |
| filters | jsonb | | `'{}'` | The list filters used (IMP-06) |
| row_count | integer | N | | 0–50,000 |
| storage_key | text | N | | |
| file_expires_at | timestamptz | N | | 24 h after completion |
| completed_at | timestamptz | N | | |
| common | | | | `created_by NOT NULL` |

Every import and export also writes an audit entry (IMP-07). `crm_tenant` has no `DELETE` on either table; metadata retention is OQ-4.

### 2.3.8 notifications module

#### `public.notifications`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| recipient_id | uuid | | | FK → users |
| type | text | | | `record_assigned`, `task_assigned`, `task_overdue`, `import_finished`, `large_export`, `ai_limit_80`, `ai_limit_100` (NOTIF-02) |
| actor_id | uuid | N | | FK → users; who caused it |
| lead_id, customer_id, contact_id, opportunity_id, task_id, import_id, export_id | uuid | N | | Composite FKs. `ck_notifications__one_target`: `num_nonnulls(…) <= 1` |
| read_at | timestamptz | N | | |
| created_at | timestamptz | | `now()` | |

- **No text column.** The UI builds the message from `type` and the target, fetched with the recipient's current visibility (NOTIF-03). A notification therefore never copies a record name or a personal detail, so erasure and archiving need no notification changes.
- `crm_tenant` has `SELECT, INSERT, UPDATE (read_at), DELETE` (`DELETE` for 90-day retention). That a user marks only their own notifications as read is enforced by the service, not by the database (Section 2.5.5).

### 2.3.9 audit module

`audit_entries` and `security_events` are **append-only for every login role**: grants are `SELECT, INSERT` only, and their RLS policies exist only `FOR SELECT` and `FOR INSERT` (AUD-02, HLD 7.5). The only changes are made by `sec.erase_personal_data`, `sec.purge_organization` and `sec.apply_log_retention` (Section 2.5.6).

#### `public.audit_entries`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| occurred_at | timestamptz | | `now()` | |
| actor_kind | text | | | `user`, `system` |
| actor_user_id | uuid | N | | FK → users. Required when `actor_kind = 'user'`. |
| action | text | | | `create`, `update`, `status_change`, `stage_change`, `assign`, `archive`, `restore`, `convert`, `erase`, `import`, `export`, `delete`, `settings_change` (AUD-01; `delete` covers teams, stages and cancelled invitations) |
| record_type | text | | | `lead`, `customer`, `contact`, `opportunity`, `task`, `activity`, `user`, `team`, `pipeline_stage`, `organization`, `import`, `export` |
| record_id | uuid | | | **No FK, by design** (below) |
| changes | jsonb | | `'[]'` | Array of `{"field", "old", "new"}` (AUD-01). Never contains passwords or tokens. |
| metadata | jsonb | | `'{}'` | For example `{"row_count": 97}` for imports and exports (IMP-07) |
| request_id | uuid | N | | Correlates with logs |

- **Why audit uses `record_type` + `record_id` without an FK.** The audit trail is a log of events, not a relationship between live records. A log must keep describing a record whose row is later deleted, such as a deleted team, a removed stage or a cancelled invitation. Organization isolation still holds: `organization_id` is in the primary key, RLS filters it, and every lookup is by `(organization_id, record_type, record_id)`. The HLD 7.3 rule against generic type + ID pairs applies to record links that must stay valid (tasks, activities), and those use real FKs.
- `jsonb_typeof(changes) = 'array'` check.

#### `public.security_events`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| occurred_at | timestamptz | | `now()` | |
| event_type | text | | | `login`, `logout`, `login_failed`, `lockout`, `password_reset`, `password_changed`, `role_changed`, `session_revoked`, `user_deactivated`, `user_reactivated`, `email_changed` (AUD-04) |
| user_id | uuid | N | | FK → users; the subject |
| actor_user_id | uuid | N | | FK → users; who did it, if different |
| ip_address | inet | N | | Stored only if OQ-5 is approved; otherwise always empty |
| details | jsonb | | `'{}'` | Never contains passwords or tokens (AUD-04) |

Failed logins for an unknown email have no organization and are not recorded here. They count only toward per-IP throttling in `auth.login_attempts`.

### 2.3.10 ai module

#### `public.ai_score_records`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| lead_id | uuid | | | FK → leads |
| score | smallint | | | 0–100 |
| category | text | | generated, same rule as `leads.ai_category` | AI-05 |
| criteria | jsonb | | | Array of exactly 6 `{criterion, rating, reason}` (AI-04, AI-09). `ck_ai_score_records__criteria`: `jsonb_typeof(criteria) = 'array' AND jsonb_array_length(criteria) = 6` |
| explanation | text | | | 1–1,000 |
| positive_factors, negative_factors, missing_information | jsonb | | `'[]'` | Arrays of 0–5 items |
| recommended_action_type | text | | | `call`, `email`, `meeting`, `nurture`, `disqualify` |
| recommended_action_description | text | | | 1–300 |
| rubric_version, prompt_version, model | text | | | AI-09, AI-07 |
| trigger | text | | | `lead_created`, `reanalyse` (AI-01) |
| requested_by | uuid | N | | FK → users (AI-06: "who requested them") |
| created_at | timestamptz | | `now()` | |

- Index `ix_ai_score_records__org_lead_created (organization_id, lead_id, created_at DESC)` serves "latest score" and history.
- Rows are written only after the output passed validation (AI-06). Invalid outputs are never stored; only the AI log records the failure.

#### `public.ai_conversations`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| user_id | uuid | | | FK → users. `uq_ai_conversations__org_id_user (organization_id, id, user_id)` is the target of the message FK. |
| title | text | | | 1–200 |
| last_message_at | timestamptz | | `now()` | Retention clock (OQ-7) |
| created_at | timestamptz | | `now()` | |

#### `public.ai_messages`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| conversation_id | uuid | | | FK → ai_conversations `ON DELETE CASCADE` |
| user_id | uuid | | | The conversation's user. FK `(organization_id, conversation_id, user_id) → ai_conversations (organization_id, id, user_id)` (unique key on conversations), so it cannot differ from the conversation's user. |
| role | text | | | `user`, `assistant` |
| content | text | | | `user`: 1–1,000 (AI-31). `assistant`: ≤ 20,000 (assumption A-9). |
| record_links | jsonb | | `'[]'` | `[{"type","id"}]` cited in the answer (AI-35). Links are re-checked against current visibility when shown (AI-30). |
| feedback | text | N | | `helpful`, `not_helpful`; assistant messages only (AI-38) |
| feedback_comment | text | N | | ≤ 1,000 |
| feedback_at | timestamptz | N | | |
| created_at | timestamptz | | `now()` | |

- Only the final question and answer texts are stored. Tool results are not stored, so an old conversation never replays data the user can no longer see.
- **Privacy policy (AI-30).** Both tables have an extra `RESTRICTIVE` policy for `crm_tenant`, `USING (user_id = util.current_user_id())`. A request can therefore read only its own user's conversations, even through a repository bug. System jobs (retention, closure) have no user and act through the policies of their function owners (Section 2.5.6).

#### `public.ai_logs`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| user_id | uuid | N | | FK → users |
| feature | text | | | `lead_scoring`, `followup`, `assistant` |
| started_at | timestamptz | | `now()` | |
| duration_ms | integer | N | | |
| model, prompt_version | text | | | |
| rubric_version | text | N | | Scoring only |
| input_records | jsonb | | `'[]'` | `[{"type","id"}]`: IDs only (AI-40, AI-41) |
| input_fields | text[] | | `'{}'` | Field names only, never values (AI-41) |
| input_tokens, output_tokens, cache_read_tokens | integer | | 0 | Including retries (AI-50) |
| attempts | smallint | | 1 | |
| reserved_tokens | integer | | 0 | The usage reservation this request holds; set to 0 when settled |
| outcome | text | N | | `success`, `invalid_response`, `timeout`, `error`, `limit_reached`, `ai_disabled` (AI-40). Empty while running. A refusal is stored as `invalid_response` with `error_code = 'refusal'`. |
| error_code | text | N | | Short code, for example `http_529`, `schema_validation`, `refusal`, `max_tokens` |
| error_detail | text | N | | ≤ 1,000. Never contains prompt text, output text, keys or tokens (AI-41). |
| score_record_id | uuid | N | | FK → ai_score_records, `ON DELETE SET NULL (score_record_id)` |
| message_id | uuid | N | | FK → ai_messages, `ON DELETE SET NULL (message_id)` |
| draft_activity_id | uuid | N | | FK → activities. Set only when the draft was saved (AI-41). |
| followup_decision | text | N | | `saved`, `copied`, `discarded` (AI-27) |
| followup_edit_percent | numeric(5,2) | N | | 0–100 (AI-27) |
| approval_status | text | N | | **`ck_ai_logs__approval_unused`: `approval_status IS NULL`** (AI-44: present, unused in v1) |
| request_id | uuid | N | | |

- `ON DELETE SET NULL (column)` (PostgreSQL 15+) clears only the reference column, never `organization_id`.
- **Write rules for `crm_tenant`:**
  - `SELECT` and `INSERT`.
  - `UPDATE` only on the columns that complete a request: `duration_ms`, token counts, `attempts`, `reserved_tokens`, `outcome`, `error_code`, `error_detail`, `score_record_id`, `message_id`, `draft_activity_id`, `followup_decision`, `followup_edit_percent` (column-level grant).
  - No `DELETE`. Deletion after 12 months (AI-43) happens through `sec.apply_log_retention`.
  - Nobody has `UPDATE` on `approval_status`.

#### `public.ai_log_tool_calls` (+)

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id, id | uuid | | | PK |
| ai_log_id | uuid | | | FK → ai_logs `ON DELETE CASCADE` |
| seq | smallint | | | 1–10 (AI-31). `uq_ai_log_tool_calls__org_log_seq (organization_id, ai_log_id, seq)` |
| tool_name | text | | | As requested by the model, ≤ 100 (unknown names are logged too, AI-33) |
| parameters | jsonb | | | Validated parameters, or the rejected input truncated to 2 KB |
| decision | text | | | `allowed`, `rejected` |
| rejection_reason | text | N | | `unknown_tool`, `role_not_allowed`, `invalid_parameters`, `limit_exceeded` |
| row_count | integer | N | | ≤ 50 (AI-32) |
| duration_ms | integer | N | | |

Same write rules as `ai_logs`: `SELECT, INSERT` only.

#### `public.ai_usage`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| organization_id | uuid | | | PK part |
| month | date | | | PK part. First day of the UTC month (AI-50). `CHECK (extract(day FROM month) = 1)` |
| tokens_used | bigint | | 0 | ≥ 0 |
| tokens_reserved | bigint | | 0 | ≥ 0. In-flight reservations (HLD 7.2) |
| requests, errors | integer | | 0 | |
| notified_80_at, notified_100_at | timestamptz | N | | NOTIF-02 / AI-52: once per month each |
| updated_at | timestamptz | | `now()` | |

- Reservation is a single conditional statement under RLS, so concurrent requests cannot overspend:

```sql
UPDATE ai_usage u
   SET tokens_reserved = tokens_reserved + :estimate, updated_at = now()
  FROM organizations o
 WHERE u.organization_id = o.id AND u.month = :month
   AND u.tokens_used + u.tokens_reserved + :estimate <= o.ai_monthly_token_limit
RETURNING u.tokens_used, u.tokens_reserved;          -- no row: limit reached (AI-51)
```

- Settlement moves the reservation to `tokens_used` with the actual count.
- The row of the month is created with `INSERT … ON CONFLICT DO NOTHING`.
- A worker crash can leave a reservation behind. Each reservation is also recorded on its `ai_logs` row (`reserved_tokens`). A periodic job releases the reservations of log rows that still have no outcome after 15 minutes (A-10), and marks them `error` with `error_code = 'abandoned'`.

### 2.3.11 shared: `public.jobs`

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| id | uuid | | `util.uuid_v7()` | **PK `(id)`**: platform jobs have no organization |
| organization_id | uuid | N | | FK → organizations `ON DELETE CASCADE`. Empty for platform-wide jobs (closure purge, health rollup, fan-out). |
| acting_user_id | uuid | N | | FK `(organization_id, acting_user_id) → users` (VIS-12) |
| type | text | | | `^[a-z_]+\.[a-z_]+$`, for example `leads.score`. The code registry lists the types; HLD 8.2 lists them. Types starting `platform.` (platform-wide) and `maintenance.` (per-organization maintenance) are reserved for the scheduler's queue functions. |
| is_ai | boolean | | `false` | For the per-organization AI concurrency limit (HLD 8.1) |
| payload | jsonb | | `'{}'` | IDs and options only. **Never personal data, secrets or tokens.** `pg_column_size(payload) <= 8192` |
| status | text | | `'queued'` | `queued`, `running`, `succeeded`, `dead`, `cancelled` |
| attempts, max_attempts | smallint | | 0, 5 | |
| run_after | timestamptz | | `now()` | Backoff and scheduling |
| locked_by | text | N | | Worker ID |
| lease_expires_at | timestamptz | N | | A running job whose lease expired is claimable again |
| last_error | text | N | | ≤ 2,000. Error class and code only. |
| dedupe_key | text | N | | `uq_jobs__type_dedupe (type, dedupe_key) WHERE dedupe_key IS NOT NULL`. `ck_jobs__dedupe_scoped`: `dedupe_key IS NULL OR organization_id IS NULL OR starts_with(dedupe_key, organization_id::text || ':')`. An organization's key therefore can never collide with, or reveal, another organization's key (C7). |
| created_at, finished_at | timestamptz | | | |

- `ck_jobs__platform_type`: `(organization_id IS NULL) = starts_with(type, 'platform.')`. A platform job always has an empty organization, and the reverse.
- RLS for `crm_tenant`:
  - `SELECT` where `organization_id = util.current_org_id()`.
  - `INSERT` with `WITH CHECK (organization_id = util.current_org_id() AND NOT starts_with(type, 'maintenance.'))`. Tenant code can enqueue its own organization's ordinary jobs, but no platform job (its organization would be empty) and no maintenance job.
  - No `UPDATE` or `DELETE`.
- Claiming, completing and failing jobs, and inserting platform and maintenance jobs, go only through the `sec` queue functions (Section 2.5.6). Those are executable by `crm_worker` or `crm_scheduler`, never by `crm_app`.
- **Email jobs carry no address and no token.** The payload names the purpose and the credential or user ID. The handler looks up the address when it runs, and issues the one-time token when it sends. A retry issues a new token, which invalidates the previous one. For an email change, the new address is read with `auth.get_pending_email` (v0.6, G3-8).

### 2.3.12 Migration metadata: `public.alembic_version` (+) (v0.5, D2-27)

Created and maintained by Alembic, not by an ORM model. It is **not** a tenant table and holds no business data.

| Column | Type | N | Default | Rules |
|---|---|---|---|---|
| version_num | varchar(32) | | | Primary key `alembic_version_pkc` (named by Alembic; exception in 2.1.2). One row per applied head; one row in this design, which has no branches. |

- **Schema:** `public`, set explicitly with Alembic's `version_table_schema = "public"`, so its location never depends on `search_path`. No additional schema is created for it.
- **Owner:** `crm_owner`. Alembic creates the table as `crm_owner`, because `migrations/env.py` runs `SET ROLE crm_owner` before Alembic reads or creates it (Section 2.8.4).
- **RLS and policy:** set by revision `0001_foundation`, in the same transaction in which Alembic creates the table:

  ```sql
  ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.alembic_version FORCE ROW LEVEL SECURITY;
  CREATE POLICY alembic_version__crm_owner__maintenance ON public.alembic_version
    FOR ALL TO crm_owner USING (true) WITH CHECK (true);   -- migrations only (2.8.4)
  REVOKE ALL ON public.alembic_version FROM PUBLIC;
  ```

  - It is the table's **only** policy. It follows the maintenance-policy pattern of Section 2.5.1 and is narrow by role: it names only `crm_owner`, which no runtime login can reach (T-DB-22).
  - `FOR ALL` is needed: Alembic inserts, updates and deletes the row (upgrade, downgrade, stamp, merge).
  - Without this policy, `FORCE` would make the table read as empty for `crm_owner` too (Section 2.8.4, step 4).
- **Grants:** none. No privilege for `crm_tenant`, `crm_app`, `crm_worker`, `crm_scheduler`, `crm_auth`, `crm_platform` or any `crm_fn_*` role. `crm_migrate` holds `crm_owner` with `INHERIT FALSE`, so without `SET ROLE` it receives "permission denied", never an empty result.
- **Not organization-owned:** no `organization_id`, no `crm_tenant` policy. It is named in the exceptions of checklist items 1 and 2, Section 2.6.1 and T-DB-27.
- **Autogenerate:** never compared (Section 2.8.4); there is no model for it.

## 2.4 Entity-Relationship Diagrams

Every relationship between tenant tables below is a composite foreign key that includes `organization_id`, so no line in these diagrams can cross organizations. Dotted lines are references **without** a foreign key. The diagrams show key columns only; Section 2.3 has the full columns.

### 2.4.1 Organization and CRM records

```mermaid
erDiagram
    organizations ||--o{ users : "organization_id"
    organizations ||--o{ teams : "organization_id"
    organizations ||--o{ pipeline_stages : "organization_id"
    teams |o--o{ users : "team_id (members)"
    users ||--o| teams : "manager_id (manages exactly one)"

    customers |o--o{ contacts : "customer_id (empty = B2C)"
    customers |o--o{ leads : "customer_id (optional link)"
    users |o--o{ leads : "owner_id (empty = unassigned)"
    users ||--o{ customers : "owner_id"
    users ||--o{ contacts : "owner_id"

    leads }o--o| customers : "converted_customer_id"
    leads }o--o| contacts : "converted_contact_id"
    leads |o--o| opportunities : "converted_opportunity_id"

    customers |o--o{ opportunities : "customer_id"
    contacts |o--o{ opportunities : "primary_contact_id (+ customer_id must match)"
    leads |o--o{ opportunities : "associated_lead_id"
    pipeline_stages ||--o{ opportunities : "stage_id + stage_type"
    users ||--o{ opportunities : "owner_id, owner_at_close_id"

    organizations {
        uuid id PK
        text status
        text viewer_scope
    }
    users {
        uuid organization_id PK
        uuid id PK
        text role
        uuid team_id FK
    }
    teams {
        uuid organization_id PK
        uuid id PK
        uuid manager_id FK
    }
    leads {
        uuid organization_id PK
        uuid id PK
        uuid owner_id FK
        uuid customer_id FK
        text status
        smallint ai_score
    }
    customers {
        uuid organization_id PK
        uuid id PK
        uuid owner_id FK
    }
    contacts {
        uuid organization_id PK
        uuid id PK
        uuid customer_id FK
        uuid owner_id FK
    }
    opportunities {
        uuid organization_id PK
        uuid id PK
        uuid customer_id FK
        uuid primary_contact_id FK
        uuid associated_lead_id FK
        uuid stage_id FK
        text stage_type FK
    }
    pipeline_stages {
        uuid organization_id PK
        uuid id PK
        text type
    }
```

### 2.4.2 Work, AI, notifications, audit and jobs

```mermaid
erDiagram
    leads |o--o{ tasks : "lead_id"
    contacts |o--o{ tasks : "contact_id"
    customers |o--o{ tasks : "customer_id"
    opportunities |o--o{ tasks : "opportunity_id"
    users ||--o{ tasks : "assignee_id"

    leads |o--o{ activities : "lead_id"
    contacts |o--o{ activities : "contact_id"
    customers |o--o{ activities : "customer_id"
    opportunities |o--o{ activities : "opportunity_id"

    leads ||--o{ ai_score_records : "lead_id"
    users ||--o{ ai_conversations : "user_id"
    ai_conversations ||--o{ ai_messages : "conversation_id + user_id"
    ai_logs ||--o{ ai_log_tool_calls : "ai_log_id"
    ai_logs }o--o| ai_score_records : "score_record_id"
    ai_logs }o--o| ai_messages : "message_id"
    ai_logs }o--o| activities : "draft_activity_id"
    organizations ||--o{ ai_usage : "organization_id + month"

    users ||--o{ notifications : "recipient_id"
    users |o--o{ audit_entries : "actor_user_id"
    audit_entries }o..o| leads : "record_type + record_id (no FK)"
    users |o--o{ security_events : "user_id"

    organizations |o--o{ jobs : "organization_id (empty = platform job)"
    users |o--o{ jobs : "acting_user_id"

    tasks {
        uuid organization_id PK
        uuid id PK
        uuid lead_id FK
        uuid contact_id FK
        uuid customer_id FK
        uuid opportunity_id FK
        text related_type "generated"
        uuid related_owner_id FK
        uuid assignee_id FK
    }
    activities {
        uuid organization_id PK
        uuid id PK
        uuid lead_id FK
        uuid contact_id FK
        uuid customer_id FK
        uuid opportunity_id FK
        text related_type "generated"
    }
    jobs {
        uuid id PK
        uuid organization_id FK "nullable"
        uuid acting_user_id FK
        text status
    }
    audit_entries {
        uuid organization_id PK
        uuid id PK
        text record_type
        uuid record_id "no FK"
    }
```

Tasks: at most one of the four FKs is set (`ck_tasks__one_related`). Activities: exactly one (`ck_activities__one_related`). Notifications also have nullable FKs to leads, customers, contacts, opportunities, tasks, imports and exports, at most one set; they are left out of the diagram for readability.

### 2.4.3 Identity and platform

```mermaid
erDiagram
    users ||--o| credentials : "organization_id + user_id"
    platform_users ||--o| credentials : "platform_user_id"
    credentials ||--o{ sessions : "credential_id"
    sessions ||--o{ refresh_tokens : "session_id"
    credentials ||--o{ one_time_tokens : "credential_id"
    credentials |o--o{ login_attempts : "credential_id"
    platform_users ||--o| mfa_secrets : "platform_user_id"
    platform_users |o--o{ platform_audit : "platform_user_id"
    platform_audit }o..o| organizations : "target_id (no FK)"
```

## 2.5 Multi-Tenant Security: Roles, RLS, Grants and Functions

### 2.5.1 Database identities and roles

**Runtime identities (C3).** HLD 6.2 gives the API and the worker one identity, `crm_app`. This design splits it, because the worker and scheduler must run platform-wide and destructive maintenance that the API must never be able to call. The split changes HLD 6.2. It is decision AD-1 (Section 2.11.2): option (a) is Project Owner Accepted (v0.6); the HLD 6.2 amendment needs the Principal Architect and is pending. If AD-1 is rejected, `crm_app` would hold the worker and scheduler rights too. Then only the function guards in Section 2.5.6 would protect those operations, and that risk is recorded as R-DB-1.

| Role | Login | Member of | Owns | Rights | Credentials present in |
|---|---|---|---|---|---|
| `crm_owner` | No | – | Schemas, tables, plain (non-definer) functions | Owner rights; see the bypass model below | Nobody (NOLOGIN) |
| `crm_migrate` | Yes | `crm_owner` and each `crm_fn_*` (`SET TRUE, INHERIT FALSE`) | – | Can become the owner roles to change the schema. **Trusted, not runtime.** | The one-off `migrate` container only |
| `crm_tenant` | No | – | – | Tenant table grants and policies (Section 2.5.5) | – (group role) |
| `crm_app` | Yes | `crm_tenant` (`INHERIT TRUE, SET FALSE`) | – | Tenant rights; `EXECUTE` on the request-path functions in 2.5.4 and 2.5.6 | `api` containers |
| `crm_worker` | Yes | `crm_tenant` (`INHERIT TRUE, SET FALSE`) | – | Tenant rights; `EXECUTE` on the job-queue, scoring and maintenance functions | `worker` containers |
| `crm_scheduler` | Yes | none | – | **No table rights.** `EXECUTE` only on `sec.orgs_needing`, `sec.enqueue_platform_job`, `sec.enqueue_maintenance_job` | `scheduler` container |
| `crm_auth` | Yes | none | – | `USAGE` on `auth`, `util`. `EXECUTE` on the pre-authentication lookup functions. No table rights. | `api` containers |
| `crm_platform` | Yes | none | – | Platform schema rights (2.5.5); `EXECUTE` on the platform functions. No CRM tables (PLAT-06). | `api` containers (platform console) |
| `crm_fn_auth` | No | – | `auth.*` functions | `auth` tables only (HLD 6.4) | – |
| `crm_fn_org` | No | – | Organization creation and closure functions | Org-scoped: `organizations`, `audit_entries` (insert), `users` (read), `platform.platform_settings` (read the trial limit) | – |
| `crm_fn_score` | No | – | `sec.apply_ai_score` | Org-scoped: read `ai_score_records`, update `leads` AI score columns | – |
| `crm_fn_erasure` | No | – | `sec.erase_personal_data`, `sec.redact_changes` | Org-scoped: `leads`, `contacts`, `activities`, `ai_score_records`, `audit_entries`, `users` (read) | – |
| `crm_fn_queue` | No | – | Queue functions | `jobs` across organizations. Read-only status and time columns of `organizations`, `leads`, `tasks`, `imports`, `exports`, `ai_logs`. | – |
| `crm_fn_purge` | No | – | `sec.purge_organization` | `organizations` select and delete across organizations; insert into `platform.organization_closures` and `platform.platform_audit` | – |
| `crm_fn_maint` | No | – | Retention and feedback functions | Org-scoped delete on `security_events`, `ai_logs`, `ai_conversations`; read of `ai_messages.feedback`; delete on old `platform.platform_audit` rows | – |
| `crm_fn_platform` | No | – | Platform functions | Counts-only columns across organizations; insert and update of `organizations` (creation, status, quota); `platform.*` writes | – |

- All roles: `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION`. No role is granted with `ADMIN OPTION`.
- Policies and grants for tenant tables name **`crm_tenant`**. `crm_app` and `crm_worker` get them by inheritance: PostgreSQL applies a policy to members that inherit the named role. Neither can `SET ROLE crm_tenant`, and neither can reach any other role.
- Login role settings:
  - `statement_timeout`: `15s` for `crm_app`; `5min` for `crm_worker`. Long functions raise their own limit with `SET` in the function definition.
  - `idle_in_transaction_session_timeout = '30s'`.
  - `TimeZone = 'UTC'`.
  - `lock_timeout = '5s'` for `crm_migrate`.

#### RLS bypass model (C6)

| Mechanism | What it does | Who has it in this design |
|---|---|---|
| `SUPERUSER` | Bypasses every permission check, including RLS. | No role created by this design. The managed service's administrative role (used once, by an operator, to run the bootstrap script) is **trusted and not used at runtime**. Its exact rights depend on the provider (OQ-6). |
| `BYPASSRLS` attribute | Ignores all RLS policies. | No role (T-DB-06). |
| Table owner | Ignores the table's RLS **unless** `FORCE ROW LEVEL SECURITY` is set. It can also turn RLS off at any time (`ALTER TABLE … NO FORCE` / `DISABLE ROW LEVEL SECURITY`, `DROP POLICY`). | `crm_owner` owns every table, so **`crm_owner` can bypass RLS by changing the table**. Anyone who can become `crm_owner` can bypass RLS: only `crm_migrate` (trusted) and the provider's administrative role. |
| `FORCE ROW LEVEL SECURITY` | Applies policies to the owner as well. | **Every table in `public`, `auth` and `platform`**, with no exception (Section 2.5.3, T-DB-01). It stops an *accidental* bypass by owner-run statements (for example a data migration forgetting a filter). It is **not** protection against a deliberate owner, because the owner can remove it. |
| `SECURITY DEFINER` | The function runs with its owner's privileges; RLS is evaluated with the owner as the current role. | The `crm_fn_*` roles own definer functions. They own **no tables, views or other relations** (T-DB-32) and lack `BYPASSRLS`, so a definer function can reach exactly what its owner's explicit policies and grants allow. No definer function is owned by `crm_owner` (T-DB-07). |
| Views and materialized views | A view is evaluated with its **owner's** privileges and policies unless it is created `WITH (security_invoker = true)`. A materialized view stores rows read with its owner's rights and has no RLS of its own. | **None exist in v1.** A view owned by `crm_owner` would pass through the `crm_owner` maintenance policy (`USING (true)`) and show every organization's rows to whoever may query it. Rule: no materialized views over RLS tables; any future view must be `security_invoker = true` and owned by `crm_owner`. Checked by T-DB-32. |
| Creating objects (`CREATE` on a schema) | Whoever creates a table owns it, and so bypasses its RLS unless `FORCE` is set and can remove `FORCE`. | Only `crm_owner` has `CREATE` on `public`, `auth`, `platform`, `util` and `sec` after migrations. `CREATE` on `auth` and `sec` is given to a `crm_fn_*` role only **inside** the migration revision that assigns it a function, and revoked before that revision ends (Section 2.8.2). No runtime login has `CREATE` anywhere (T-DB-32). |
| Predefined roles (`pg_read_all_data`, `pg_write_all_data`, `pg_monitor`, …) | Grant broad table privileges; they do not bypass RLS, but they would break the per-table grant model. | Not granted to any role in this design (T-DB-06). |
| Referential integrity | Foreign-key checks and `ON DELETE` actions are not filtered by RLS. | All composite FKs. Because the FK key includes the caller's own `organization_id`, a check can only find rows of the caller's organization. It cannot be used to probe another organization. The closure cascade relies on this. |

**Statements this design supports:**

1. No **runtime** login role (`crm_app`, `crm_worker`, `crm_scheduler`, `crm_auth`, `crm_platform`) can bypass RLS. Each of these holds:
   - none is superuser or has `BYPASSRLS`;
   - none owns an object or has `CREATE` on any schema;
   - none is a member of a predefined role;
   - none can `SET ROLE` to `crm_owner`, `crm_tenant` or any `crm_fn_*` role;
   - `crm_app` and `crm_worker` only inherit `crm_tenant`, which owns nothing and has no `CREATE`;
   - no view exists through which they could reach the owner's rights.

   Verified by T-DB-06, T-DB-22 and T-DB-32.
2. **Trusted identities** that can bypass RLS: `crm_migrate` (by becoming `crm_owner` or a function owner) and the provider's administrative role. They are used only by the migration step and by operators. Their credentials are not present in runtime containers (A-15, checked by the Section 8 deployment test).
3. `crm_owner` has one explicit policy on **every table in `public`, `auth` and `platform`**, `<table>__crm_owner__maintenance … TO crm_owner USING (true) WITH CHECK (true)`. It is used only by reviewed data migrations, which run as `crm_owner` under `FORCE`. Writing this policy out makes the trusted bypass visible and reviewable, instead of relying on turning `FORCE` off. The same policy is why views owned by `crm_owner` are restricted (row "Views" above).
4. Function-owner roles (`crm_fn_*`) are NOLOGIN, are members of nothing, and are reachable only by `crm_migrate`. They act at runtime only *inside* their definer functions, through explicit per-role policies (Section 2.5.3).

### 2.5.2 Helper functions and the organization context

```sql
-- Organization and user of the current transaction. NULL when not set.
CREATE FUNCTION util.current_org_id() RETURNS uuid
  LANGUAGE sql STABLE PARALLEL SAFE
  AS $$ SELECT nullif(current_setting('app.org_id', true), '')::uuid $$;

CREATE FUNCTION util.current_user_id() RETURNS uuid
  LANGUAGE sql STABLE PARALLEL SAFE
  AS $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;

-- UUIDv7 per RFC 9562 §5.7. Byte offsets are 0-based (get_byte/set_byte);
-- overlay() positions are 1-based.
CREATE FUNCTION util.uuid_v7() RETURNS uuid
  LANGUAGE plpgsql VOLATILE PARALLEL SAFE
  SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
  v_ms bigint := floor(extract(epoch FROM clock_timestamp()) * 1000);
  v    bytea  := uuid_send(gen_random_uuid());              -- 16 bytes from a CSPRNG
BEGIN
  -- Bytes 0..5: unix_ts_ms, 48-bit big-endian. int8send gives 8 big-endian bytes;
  -- bytes 3..8 (1-based) are the low 48 bits.
  v := overlay(v PLACING substring(int8send(v_ms) FROM 3 FOR 6) FROM 1 FOR 6);
  -- Byte 6: high nibble = version 0111 (0x70); low nibble kept random (rand_a, 4 bits).
  v := set_byte(v, 6, (get_byte(v, 6) & 15) | 112);
  -- Byte 7: untouched random (rand_a, 8 bits).
  -- Byte 8: top two bits = variant 10 (0x80); low 6 bits kept random (rand_b).
  v := set_byte(v, 8, (get_byte(v, 8) & 63) | 128);
  -- Bytes 9..15: untouched random (rand_b, 56 bits).  Total random: 4 + 8 + 6 + 56 = 74 bits.
  RETURN encode(v, 'hex')::uuid;
END
$$;
```

- **Design check against RFC 9562**:
  - `int8send` yields 8 big-endian bytes, and `substring(… FROM 3 FOR 6)` takes the low 48 bits, so bytes 0–5 hold the millisecond time, most significant byte first.
  - `& 15 | 112` forces the high nibble of byte 6 to `0111`; `& 63 | 128` forces the top bits of byte 8 to `10`.
  - Every other bit comes from `gen_random_uuid()`, which uses a cryptographically strong generator; its fixed v4 bits are all overwritten.
  - The time field overflows only in the year 10889.
- **Not yet executed.** T-DB-19 must pass before the function is considered correct (Section 2.1.3).
- `util.uuid_v7` is a plain function (not `SECURITY DEFINER`) owned by `crm_owner`; `EXECUTE` is granted to the tenant, worker and function-owner roles.

**How the context is set.** At the start of every tenant transaction, `UnitOfWork` (LLD §1.9) runs:

```sql
SELECT set_config('app.org_id',  :org_id,  true),   -- true = transaction-local, same as SET LOCAL
       set_config('app.user_id', :user_id, true);   -- empty string for System jobs
```

- `set_config(…, true)` is used instead of `SET LOCAL` because it accepts bind parameters.
- Both values end with the transaction, so they cannot carry over to the next user of a pooled connection, including under PgBouncer in transaction mode (HLD 6.3).
- Session-level `SET` of these names is forbidden. A test checks that a pooled connection starts every transaction with both values empty (T-DB-05).
- These settings are **set by trusted application code**. A database role that can run SQL can set them to any value. They are an isolation mechanism against application bugs, not an authentication mechanism. The authenticated identity comes from the request pipeline (LLD §1.5).

**Behaviour when the context is missing (HLD 6.3):**

| Situation | Result |
|---|---|
| `app.org_id` not set | `util.current_org_id()` is `NULL`. `organization_id = NULL` is never true, so every tenant `SELECT`, `UPDATE` and `DELETE` affects zero rows, and every `INSERT` fails with "new row violates row-level security policy". |
| `app.org_id` set to a non-UUID | The cast raises an error and the transaction fails. |
| Application code forgets its own `organization_id` filter | RLS still filters. The isolation tests (T-ISO-*) catch the missing filter, because the repository layer must also filter (defence in depth, HLD 6.1). |
| Org-scoped `sec` function called without context | The function checks `util.current_org_id() IS NOT NULL` first and raises `insufficient_privilege` (`42501`). |

The application never treats zero rows caused by a missing context as "not found". `UnitOfWork` refuses to open a tenant transaction without an organization, and the System context sets it explicitly (VIS-12).

### 2.5.3 RLS policies

Every tenant table runs the same steps in its creating migration, through one migration helper `enable_tenant_rls(table, …)`:

```sql
ALTER TABLE public.leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.leads FORCE ROW LEVEL SECURITY;          -- applies to the table owner too (see 2.5.1)

CREATE POLICY leads__crm_tenant__tenant ON public.leads
  FOR ALL TO crm_tenant
  USING      (organization_id = (SELECT util.current_org_id()))
  WITH CHECK (organization_id = (SELECT util.current_org_id()));

CREATE POLICY leads__crm_owner__maintenance ON public.leads   -- trusted migrations only (2.5.1)
  FOR ALL TO crm_owner USING (true) WITH CHECK (true);

-- Column-level grants: see Section 2.5.5. No DELETE (BR-010).
```

- `(SELECT util.current_org_id())` is evaluated once per statement (an InitPlan), not once per row, and lets the planner use the `organization_id`-leading indexes.
- Policies name the role (`TO crm_tenant`), so a policy never applies to a role it was not written for. A role with no policy on a table sees nothing, even if it was mistakenly granted access.

**Tables whose policies differ from the template:**

| Table | Policy for `crm_tenant` | Why |
|---|---|---|
| `organizations` | `FOR SELECT` and `FOR UPDATE` with `id = current_org_id()`. No `INSERT` or `DELETE` policy. | Creation and status changes go through functions (C2). |
| `users` | Separate `SELECT`, `INSERT`, `UPDATE` tenant policies, and a `DELETE` policy with `AND status = 'invited'` | Only cancelled invitations are deleted (AUTH-09). Permissive policies are OR-ed, so a `FOR ALL` policy would allow any delete. |
| `audit_entries`, `security_events` | `FOR SELECT` and `FOR INSERT` only | Append-only (AUD-02). No `UPDATE` or `DELETE` policy *and* no grant: two independent barriers. |
| `ai_logs`, `ai_log_tool_calls` | `FOR SELECT`, `FOR INSERT`, and `FOR UPDATE` on `ai_logs` (the column grant limits what can change) | Logs are never deleted by tenant code. |
| `ai_conversations`, `ai_messages` | Tenant policy **plus** `AS RESTRICTIVE … USING (user_id = (SELECT util.current_user_id()))` | Private to their user (AI-30). |
| `jobs` | `FOR SELECT` (own organization) and `FOR INSERT` (own organization, no `maintenance.` type; Section 2.3.11) | Status changes and platform jobs go through the queue functions. |

```sql
CREATE POLICY audit_entries__crm_tenant__read ON public.audit_entries
  FOR SELECT TO crm_tenant USING (organization_id = (SELECT util.current_org_id()));
CREATE POLICY audit_entries__crm_tenant__append ON public.audit_entries
  FOR INSERT TO crm_tenant WITH CHECK (organization_id = (SELECT util.current_org_id()));
GRANT SELECT, INSERT ON public.audit_entries TO crm_tenant;   -- never UPDATE or DELETE

CREATE POLICY ai_conversations__crm_tenant__owner ON public.ai_conversations
  AS RESTRICTIVE FOR ALL TO crm_tenant
  USING      (user_id = (SELECT util.current_user_id()))
  WITH CHECK (user_id = (SELECT util.current_user_id()));
```

**Function-owner policies** follow the same pattern, `TO crm_fn_<x>`, limited to the commands each function needs. Org-scoped owners (`crm_fn_org`, `crm_fn_score`, `crm_fn_erasure`, `crm_fn_maint` for tenant data) use `organization_id = (SELECT util.current_org_id())`, so even a definer function cannot leave the caller's organization. Cross-organization owners (`crm_fn_queue`, `crm_fn_purge`, `crm_fn_platform`) use `USING (true)`, but have column-level grants limited to what their functions read or write.

#### RLS coverage for every table (v0.4)

**Uniform rule.** Every table in `public`, `auth` and `platform` has:

1. RLS `ENABLE`d and `FORCE`d;
2. the `crm_owner` maintenance policy;
3. for **every role that holds any privilege on the table**, a policy `TO` that role (or to `crm_tenant`, which it inherits) covering each granted command.

Rule 3 is needed because, with RLS on, a grant without a matching policy returns no rows. Without it, the documents could claim access that does not work. `SELECT … FOR SHARE` / `FOR UPDATE` also needs an `UPDATE` policy: every role that locks rows (`crm_tenant` on `users` and `organizations`; `crm_platform` on `platform_users`; `crm_fn_queue` on `jobs`) has one. There is **no table without RLS**. T-DB-01 and T-DB-31 verify all three rules from the catalogue (`pg_class`, `pg_policies`, `information_schema` privileges).

| Schema / tables | Roles with privileges, and their policies | Policy expression | Why this form |
|---|---|---|---|
| `public`: tenant tables | `crm_tenant` (template and the variants above); org-scoped `crm_fn_*` owners; cross-organization `crm_fn_queue`, `crm_fn_purge`, `crm_fn_platform` (column-limited); `crm_owner` maintenance | `organization_id = current_org_id()`, or `true` for cross-organization owners | Tenant isolation |
| `public.organizations` | `crm_tenant` (`SELECT`, `UPDATE` on own row); `crm_fn_org` (insert own new row; update status and closure columns); `crm_fn_platform`, `crm_fn_purge`, `crm_fn_queue` (`true`, column-limited); `crm_platform` (`SELECT` on its granted columns, `true`); `crm_owner` | `id = current_org_id()` for tenant and org-scoped owners; `true` for platform and cross-organization roles | The row *is* the organization (exception in 2.6.1). `crm_platform` reads all organizations' metadata columns only (HLD 6.5). |
| `public.jobs` | `crm_tenant` (own organization, non-null); `crm_fn_queue` (`true`); `crm_fn_platform` (`true`, status columns); `crm_owner` | as stated | Platform jobs have no organization (exception in 2.6.1) |
| `auth.*` (all six tables) | `crm_fn_auth` only (`true`); `crm_owner` maintenance. **No login role and no other function owner has any privilege.** | `true` | Pre-authentication lookups are not organization-scoped (HLD 6.4). Access is only through `auth` functions with exact keys. |
| `platform.platform_users` | `crm_platform` (`SELECT`, `UPDATE`); `crm_fn_platform` (`SELECT`, active check); `crm_owner` | `true` | Platform data is not tenant data. No tenant role holds a privilege, so tenant roles see nothing (RLS and grants). |
| `platform.platform_audit` | `crm_platform` (`SELECT`, `INSERT`); `crm_fn_platform` and `crm_fn_purge` (`INSERT`); `crm_fn_maint` (`SELECT`, `DELETE`, with `USING (occurred_at < now() - interval '24 months')`); `crm_owner` | `true`, except the retention delete | Append-only for `crm_platform` (no `UPDATE`/`DELETE` grant or policy) |
| `platform.platform_settings` | `crm_platform` (`SELECT`); `crm_fn_platform` (`SELECT`, `UPDATE`); `crm_fn_org` (`SELECT` of the trial limit column); `crm_owner` | `true` | Changes only through `sec.platform_update_settings` |
| `platform.health_metrics` | `crm_platform` (`SELECT`); `crm_fn_platform` (`SELECT`, `INSERT`, `UPDATE`, `DELETE`); `crm_owner` | `true` | Aggregates only (PLAT-08) |
| `platform.organization_closures` | `crm_platform` (`SELECT`); `crm_fn_purge` (`SELECT`, `INSERT`); `crm_owner` | `true` | Written only by the purge |
| `public.alembic_version` (v0.5) | `crm_owner` maintenance only. **No privilege for any other role.** | `true` | Migration metadata, not tenant data (2.3.12, D2-27). Read and written only by migrations, as `crm_owner`. |

**Exceptions, stated once.**

- `auth.*` and `platform.*` use `USING (true)` instead of an organization predicate. They are not organization-owned. Their protection is that **only the listed roles have any privilege**, and the trusted identities involved are the function owners `crm_fn_auth`, `crm_fn_platform`, `crm_fn_purge`, `crm_fn_maint` and `crm_fn_org`, plus the `crm_platform` login for the platform console (HLD 6.5).
- `crm_platform` is the only **runtime login** with a `USING (true)` policy on any table. Its privileges are limited to platform tables and named metadata columns of `organizations`, and it has no privilege on any CRM table (PLAT-06, T-DB-09). `USING (true)` gives it no bypass: it cannot see a table or column it has not been granted.
- `public.alembic_version` (v0.5) is the only table in `public` without a `crm_tenant` policy. It is not organization-owned, and no role other than its owner `crm_owner` holds a privilege on it, so rule 3 requires no other policy (Section 2.3.12).

### 2.5.4 Authentication functions and login sequence

All `auth.*` functions are `SECURITY DEFINER`, owned by `crm_fn_auth`, `SET search_path = pg_catalog, pg_temp`, and use fully qualified names. They read and write **only the `auth` schema** (HLD 6.4). Each takes an exact key (email, token hash or ID), returns at most one row and the minimum fields, and cannot list or search.

| Function | `EXECUTE` granted to | Returns / does | FRD |
|---|---|---|---|
| `find_login_credential(email_normalized)` | `crm_auth` | Credential ID, principal kind and ID, organization ID, password hash, verified flag, `locked_until` | AUTH-04 |
| `record_login_attempt(credential_id, ip_hash, succeeded)` | `crm_auth` | Inserts the attempt. After 5 failures in 15 minutes it sets `locked_until`. Returns the attempt ID and `locked_until`. | AUTH-05 |
| `ip_attempt_count(ip_hash, since)` | `crm_auth` | A number | AUTH-05 |
| `create_session(login_attempt_id, refresh_hash, expires_at)` | **`crm_app`** | Creates a user session and its first refresh token (checks below) | AUTH-04 |
| `create_platform_session(login_attempt_id, refresh_hash, expires_at)` | **`crm_platform`** | The same for a Super Admin. Also requires a TOTP step marked within the last 2 minutes. | AUTH-12 |
| `rotate_refresh_token(old_hash, new_hash, new_expires_at)` | `crm_auth` | `ok` with session ID and principal; `reused` (the session is revoked); or `invalid` | AUTH-06 |
| `get_session(session_id)` | `crm_auth` | Principal kind and ID, organization ID, `revoked`, `expires_at` | VIS-11 |
| `revoke_session(session_id, reason)` | `crm_auth` | – | AUTH-07 |
| `consume_one_time_token(purpose, token_hash)` | `crm_auth` | Principal, organization, new email (email change); marks the token used. In the same transaction (v0.6): for `email_verification` and `invitation`, sets the credential's `email_verified_at` if empty (G3-7); for `email_change`, clears the credential's pending email (G3-8). | AUTH-02, -09, -13 |
| `reset_password(token_hash, new_password_hash)` | `crm_auth` | Consumes the token, sets the hash and revokes all sessions, in one transaction | AUTH-08 |
| `get_mfa_secret(platform_user_id)`, `mark_totp_step(platform_user_id, step)` | `crm_auth` | Ciphertext and key version. `mark_totp_step` refuses a step not greater than the last one used, and records the time. | AUTH-12 |
| `email_is_registered(email_normalized)` | `crm_app` | Boolean | AUTH-01a, AUTH-09 |
| `create_user_credential(user_id, email_normalized)` | `crm_app` | Checks the user is in `current_org_id()`; fails on a duplicate email | AUTH-01, AUTH-09 |
| `set_password(user_id, new_password_hash, keep_session_id)` | `crm_app` | Same check. Revokes the user's other sessions. | AUTH-11 |
| `revoke_user_sessions(user_id, reason)` | `crm_app` | Same check | ORG-04, ORG-11, ORG-20 |
| `set_login_email(user_id, email_normalized)`, `delete_invited_credential(user_id)` | `crm_app` | Same check | AUTH-13, AUTH-09 |
| `set_pending_email(user_id, email_normalized)` (v0.6, G3-8) | `crm_app` | Same check. Stores the requested new email and its time, and invalidates the credential's unused `email_change` tokens. It does not check uniqueness, so the response reveals nothing (D3-14). | AUTH-13 |
| `issue_one_time_token(purpose, user_id, token_hash)` | **`crm_worker`** | Same check against the job's organization. Tokens are issued by the email job when it sends (Section 2.3.11). For `email_change` (v0.6, G3-8), copies the credential's pending email into `new_email_normalized` and refuses if there is none. | AUTH-02, -08, -09, -13 |
| `get_pending_email(user_id)` (v0.6, G3-8) | `crm_worker` | Same check against the job's organization. Returns the pending new email, or nothing. The email job uses it to address the confirmation link, or the "account exists" notice (D3-14). The request decides which of the two is sent, with `auth.email_is_registered` (`crm_app`), and the job payload carries only that purpose and the user ID (Section 2.3.11). | AUTH-13 |
| `purge_expired()` | `crm_worker` | Deletes expired auth rows (Section 2.7.5) | – |
| `count_active_principals(since)` | `crm_fn_platform` | Counts only | PLAT-08 |
| `create_platform_credential(…)`, `set_mfa_secret(…)` | `crm_platform` | Used by the CLI only | PLAT-01 |

```sql
CREATE FUNCTION auth.find_login_credential(p_email_normalized text)
RETURNS TABLE (credential_id uuid, principal_kind text, principal_id uuid,
               organization_id uuid, password_hash text, email_verified boolean,
               locked_until timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
  SELECT c.id, c.principal_kind, coalesce(c.user_id, c.platform_user_id),
         c.organization_id, c.password_hash, c.email_verified_at IS NOT NULL, c.locked_until
    FROM auth.credentials c
   WHERE c.email_normalized = p_email_normalized          -- exact match only; no LIKE, no listing
$$;
ALTER FUNCTION auth.find_login_credential(text) OWNER TO crm_fn_auth;
REVOKE ALL ON FUNCTION auth.find_login_credential(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth.find_login_credential(text) TO crm_auth;
```

#### Login sequence for organization users (C8)

```mermaid
sequenceDiagram
    participant API as API (identity module)
    participant A as crm_auth
    participant T as crm_app transaction (app.org_id, app.user_id set)

    API->>A: auth.find_login_credential(email)
    API->>API: Argon2id verify (dummy verify if no row)
    API->>A: auth.record_login_attempt(credential, ip_hash, ok?) → attempt_id, locked_until
    alt wrong password, unverified, or locked
        API->>T: INSERT security_events (login_failed / lockout)
        API-->>API: generic failure (AUTH-04)
    else password OK
        API->>T: SELECT status, role FROM users … FOR SHARE
        API->>T: SELECT status FROM organizations … FOR SHARE
        alt user not active, organization suspended/closed, or closing and not Org Admin
            T-->>API: refuse (AUTH-10, ORG-20)
        else allowed
            API->>T: auth.create_session(attempt_id, refresh_hash, expires_at)
            API->>T: INSERT security_events (login)
            T-->>API: COMMIT → issue access and refresh tokens
        end
    end
```

| Step | Identity | What the database enforces | What only the application enforces |
|---|---|---|---|
| 1. Look up the credential | `crm_auth` | Exact-match lookup in `auth` only | – |
| 2. Verify the password | – | – | The Argon2id check, and a dummy check when no row exists. The database cannot verify a password hash. |
| 3. Record the attempt | `crm_auth` | Lockout counting; the attempt row is the only proof of success the session function accepts | That `succeeded` is reported truthfully |
| 4. Read status | `crm_app`, with `app.org_id` from the credential and `app.user_id` set to the user | RLS limits the read to that organization | The refusal rules (AUTH-10, ORG-20) |
| 5. Create the session | `crm_app`, **in the same transaction as step 4** | `auth.create_session` refuses unless: the attempt succeeded; it is less than 2 minutes old; `consumed_at` is empty (it is then set); its credential's organization equals `current_org_id()`; and its user equals `current_user_id()` | – |
| 6. Security event | `crm_app` | Append-only | – |

**A status change right after login cannot grant access.**

- Step 4 takes `FOR SHARE` locks on the user and organization rows. A concurrent deactivation, role change or suspension waits for the login transaction to commit, and then commits after it.
  - Deactivation revokes all sessions in its own transaction (`UserDeactivated` → `auth.revoke_user_sessions`), and that includes the session just created.
- Independently, every request reloads the session with `auth.get_session` (`crm_auth`), then the user's role, team and status and the organization's status under RLS (`crm_app`) (VIS-11, LLD §1.5 as refined by R-1).
  - A role change or suspension that commits after login therefore takes effect on the next request, whatever the session holds.
- Refresh (AUTH-06): `auth.rotate_refresh_token` (`crm_auth`), followed by the same status read (`crm_app`). An inactive user or organization causes the session to be revoked instead of issuing a token.

**Super Admins** follow steps 1–3, then verify TOTP (`get_mfa_secret` and `mark_totp_step` through `crm_auth`). Next, in one `crm_platform` transaction, they read `platform.platform_users.status … FOR SHARE`, call `auth.create_platform_session` and insert a `platform_audit` login entry. The password and TOTP checks themselves are enforced by the application. The database enforces that a session exists only after a recorded successful attempt and a recorded TOTP step.

### 2.5.5 Table and column privileges (C2)

**Rules:**

1. Every `UPDATE` grant is a **column list**. No `UPDATE` grant ever includes `id`, `organization_id`, `created_at`, `created_by`, `erased_at`, `erased_by`, or a generated column.
2. Every `INSERT` grant on a table with controlled columns is also a column list. Controlled columns are left out, so their defaults (`NULL`, `'active'` …) apply.
3. A grant is the **database-enforced** limit. Which *module or user* may use a granted column is decided by the service layer (role checks, module ownership enforced by import-linter and T-ARCH tests). This section marks the two clearly.
4. Default privileges grant nothing. Each migration grants exactly what is listed here. T-DB-20 compares the catalogue (`information_schema.column_privileges`) with this table.

**Tenant tables: grants to `crm_tenant`** (inherited by `crm_app` and `crm_worker`; always under the RLS policies of 2.5.3):

| Table | SELECT | INSERT | UPDATE (columns) | DELETE |
|---|---|---|---|---|
| `organizations` | all | **none** | `name, business_email, contact_number, default_country, currency, default_timezone, viewer_scope, ai_enabled, ideal_customer_profile, updated_at` | none |
| `users` | all | all non-generated columns | `full_name, email, role, team_id, timezone, status, activated_at, deactivated_at, updated_at` | invited rows only (policy) |
| `teams` | all | all non-generated | `name, manager_id, updated_at` | yes |
| `pipeline_stages` | all | all non-generated | `name, position, updated_at` (**not `type`**: OPP-02) | yes |
| `leads` | all | all except `erased_at, erased_by, ai_score, ai_scored_at` | business fields, `owner_id, status, lost_reason, ai_score_status, ai_scoring_started_at, ai_score_stale, converted_*, archived_at, archived_by, updated_at` | none |
| `customers` | all | all non-generated | business fields, `owner_id, archived_at, archived_by, updated_at` | none |
| `contacts` | all | all except `erased_at, erased_by` | business fields, `customer_id, owner_id, archived_at, archived_by, updated_at` | none |
| `opportunities` | all | all non-generated | business fields, `stage_id, stage_type, owner_id, lost_reason, closed_at, owner_at_close_id, archived_at, archived_by, updated_at` | none |
| `tasks` | all | all non-generated | `title, description, due_at, priority, status, assignee_id, lead_id, contact_id, customer_id, opportunity_id, related_owner_id, completed_at, overdue_notified_for, archived_at, archived_by, updated_at` | none |
| `activities` | all | all non-generated | `type, subject, body, occurred_at, duration_minutes, related_owner_id, archived_at, archived_by, updated_at` (**not `source`, not the related-record FKs**) | none |
| `imports`, `exports` | all | all non-generated | status, counts, keys, expiry and completion columns; for `imports` also `column_mapping`, `duplicate_policy`, `owner_id` and `failure_code` (v0.6) | none |
| `notifications` | all | all | `read_at` | yes (retention) |
| `audit_entries`, `security_events` | all | all | **none** | none |
| `ai_score_records` | all | all non-generated | **none** | none |
| `ai_conversations` | own user (restrictive policy) | all | `title, last_message_at` | none |
| `ai_messages` | own user | all | `feedback, feedback_comment, feedback_at` | none |
| `ai_logs` | all | all except `approval_status` | completion columns (Section 2.3.10) | none |
| `ai_log_tool_calls` | all | all | none | none |
| `ai_usage` | all | `organization_id, month` | `tokens_used, tokens_reserved, requests, errors, notified_80_at, notified_100_at, updated_at` | none |
| `jobs` | own organization | ordinary types only (policy) | none | none |

**Platform tables: grants to `crm_platform`:**

| Table | Rights |
|---|---|
| `organizations` | `SELECT (id, name, status, status_reason, created_at, ai_monthly_token_limit)` only. **No `UPDATE`**: status and quota change through functions that also write the platform audit (PLAT-04, PLAT-05, PLAT-07). |
| `platform.platform_users` | `SELECT`; `UPDATE (full_name, status, updated_at)` |
| `platform.platform_audit` | `SELECT, INSERT` |
| `platform.platform_settings` | `SELECT`. Changes go through `sec.platform_update_settings`, which writes the platform audit. |
| `platform.health_metrics`, `platform.organization_closures` | `SELECT` |
| `auth.*` | none |

`crm_scheduler` and `crm_auth` have **no table privileges** at all.

**Migration metadata (v0.5).** `public.alembic_version` has no grant to any role, and `PUBLIC` is revoked. Only its owner `crm_owner` uses it, during migrations (Section 2.3.12). T-DB-20 and T-DB-33 check that no other role holds a privilege on it.

**Sensitive fields: who can do what** ("DB" = enforced by grants, policies, checks or functions; "Service" = enforced only by application code):

| Field | Read | Insert | Update | Column-restricted | Dedicated function | Enforcement |
|---|---|---|---|---|---|---|
| `organizations.status`, `status_reason` | `crm_tenant` (own org); `crm_platform` | `sec.create_organization`, `sec.platform_create_organization` (always `active`) | Closing / cancel: `sec.request_org_closure`, `sec.cancel_org_closure` (`crm_app`). Suspend / reactivate: `sec.platform_set_org_status` (`crm_platform`). Purge: `sec.purge_organization` (`crm_worker`). | No login role has a grant | Yes | **DB** for who can change it. Password re-entry before closure (ORG-20) is checked by the service. |
| `organizations.closure_requested_*`, `closure_due_at` | as above | – | Closure functions only | No login role has a grant | Yes | **DB** |
| `organizations.ai_monthly_token_limit` | `crm_tenant` (for the reservation statement); `crm_platform` | Creation functions (trial or default limit from `platform_settings`) | `sec.platform_set_org_ai_limit` (`crm_platform`) | No login role has a grant | Yes | **DB** |
| `organizations` settings (`name`, `currency`, `ai_enabled`, `viewer_scope`, …) | `crm_tenant` | creation functions | `crm_tenant` | Yes | No | **DB** limits the columns. **Service**: Org Admin only (ORG-01, ORG-09); currency only while no opportunities and no lead budgets (FRD §3.1). |
| `leads.erased_at/by`, `contacts.erased_at/by` | `crm_tenant` | No login role | `sec.erase_personal_data` only | Excluded from all grants | Yes | **DB** |
| `leads.ai_score`, `ai_scored_at` | `crm_tenant` | No login role | `sec.apply_ai_score` only (`crm_worker`). It copies the value from an `ai_score_records` row of the same lead. | Excluded from all grants | Yes | **DB**: a lead's score always equals a stored, validated score record. **Service**: that only the AI scoring job calls it. |
| `leads.ai_category` | all | – | – | Generated | – | **DB** (AI-05) |
| `leads.ai_score_status`, `ai_scoring_started_at`, `ai_score_stale` | `crm_tenant` | `crm_tenant` | `crm_tenant` | Yes | No | **Service**: only `LeadService` changes them (AI-01, AI-10, AI-11, AI-12). Tenant code in another module would not be stopped by the database; import-linter C4–C6 and T-ARCH tests stop it. `ck_leads__scored` (DB) prevents `scored` without a score. |
| `ai_score_records.*` | `crm_tenant` | `crm_tenant` | nobody | No `UPDATE` grant | No | **DB**: records cannot change. **Service**: only the AI module inserts, and only validated output (AI-06). |
| `leads` / `contacts` personal fields | `crm_tenant` | `crm_tenant` | `crm_tenant` | Yes | No | **Service**: role rules (FRD §4.1); whether an erased record may be edited again (PD-6). |
| `users.role`, `team_id`, `status` | `crm_tenant` | `crm_tenant` | `crm_tenant` | Yes | No | **Service**: Org Admin only; last active Org Admin (ORG-03). **DB**: `ck_users__org_admin_no_team`, team-manager FK. |
| `pipeline_stages.type` | `crm_tenant` | `crm_tenant` | nobody | Excluded | No | **DB** (OPP-02) |
| `activities.source` and related-record FKs | `crm_tenant` | `crm_tenant` | nobody | Excluded | No | **DB**: an AI draft note cannot be relabelled as manual (BR-009); an activity cannot be moved to another record. |
| `audit_entries.*`, `security_events.*` | `crm_tenant` | `crm_tenant` | Erasure function (audit `changes` only); retention function (delete) | No `UPDATE`/`DELETE` grant | Yes | **DB** (AUD-02) |
| `ai_logs.approval_status` | `crm_tenant` | nobody | nobody | Excluded; `CHECK (approval_status IS NULL)` | – | **DB** (AI-44) |
| `ai_usage` counters | `crm_tenant` | `crm_tenant` | `crm_tenant` | Yes | No | **Service**: only `AIUsageService` changes them. The database can't tell an honest settlement from a wrong one. |
| `notifications.read_at` | `crm_tenant` | – | `crm_tenant` | Yes | No | **Service**: a user marks only their own notifications. |
| `tasks.related_owner_id`, `activities.related_owner_id` | `crm_tenant` | `crm_tenant` | `crm_tenant` | Yes | No | **Service**: kept current by owner-change handlers (L1-2). A wrong value affects visibility, so T-ISO tests cover it. |
| `jobs.status`, `attempts`, `locked_by`, `lease_expires_at` | `crm_tenant` (own org) | defaults | Queue functions only (`crm_worker`) | No `UPDATE` grant | Yes | **DB** |
| `auth.*` (hashes, secrets, sessions) | nobody directly | `auth` functions | `auth` functions | No table grants | Yes | **DB** |
| `platform.platform_settings.*` | `crm_platform` | seed | `sec.platform_update_settings` (`crm_platform`) | No `UPDATE` grant | Yes | **DB** |

**AI has no database role.** Claude never connects to PostgreSQL (AR-1). AI-originated data reaches the database only as `crm_worker` or `crm_app` through module services:

- **Score records:** inserted by the AI module (`crm_tenant` grant), then copied to the lead by `sec.apply_ai_score` (DB-enforced consistency).
- **AI logs:** written by the AI module.
- **Follow-up draft notes:** saved only after the user confirms (AI-26).

Assistant tools are read-only (AI-32). That only the AI scoring path writes these is **service-enforced** (import-linter C4–C6, T-AI-01 to T-AI-04).

### 2.5.6 Security functions (`sec` schema) (C3)

Every `sec` function:

- is `SECURITY DEFINER` with `SET search_path = pg_catalog, pg_temp` and schema-qualified names;
- is owned by one `crm_fn_*` role, never `crm_owner`;
- has `REVOKE ALL … FROM PUBLIC` and only the `EXECUTE` grants listed below;
- validates its inputs and its context before changing anything;
- returns no CRM field value across organizations.

**Job binding.** Destructive and platform-wide functions take a `p_job_id`. They call the private helper `sec.assert_running_job(p_job_id, p_type)`, owned by `crm_fn_queue`. `EXECUTE` on it is granted only to the `crm_fn_*` owners that need it, never to a login role. The helper checks that:

- the job exists;
- it is `running` with an unexpired lease;
- it has exactly the expected type;
- for per-organization jobs, its organization equals `util.current_org_id()`.

It then returns the job's payload. Only the scheduler's functions can create `platform.*` and `maintenance.*` jobs (Section 2.3.11). Even a compromised worker identity can therefore run a destructive function only for a job the scheduler created, and the function still applies its own checks (for example, the closure date).

| Function | Owner | `EXECUTE` | Input validation | Organization scope | Actor / job authorization | Output | Changes data | Tests |
|---|---|---|---|---|---|---|---|---|
| `create_organization(fields…)` | `crm_fn_org` | `crm_app` | Table CHECKs; `id` must equal `current_org_id()` and must not exist | The new organization (context set to its ID) | Signup (unauthenticated). Rate limit and CAPTCHA are in the application (AUTH-01b). | – | Inserts one `organizations` row: `active`, trial AI limit | T-DB-20, T-DB-28 |
| `platform_create_organization(platform_user_id, fields…)` | `crm_fn_platform` | `crm_platform` | Table CHECKs | New organization | Caller-supplied platform user must be `active` (identity asserted by the platform module) | New ID | Inserts `organizations` row with the default AI limit; `platform_audit` entry. The first Org Admin is then invited in a separate `crm_app` transaction with `app.org_id` set to the new ID (organization module, PLAT-03). If that step fails, the Super Admin can resend the invitation. | T-DB-28 |
| `request_org_closure()` | `crm_fn_org` | `crm_app` | Organization is `active` | `current_org_id()` | `current_user_id()` is an active Org Admin (ORG-20). Password re-entry is application-enforced. | `closure_due_at` | Sets `closing`, closure columns; audit entry | T-DB-28 |
| `cancel_org_closure()` | `crm_fn_org` | `crm_app` | Organization is `closing` and not yet due | `current_org_id()` | Active Org Admin (ORG-21) | – | Sets `active`, clears closure columns; audit entry | T-DB-28 |
| `platform_set_org_status(platform_user_id, org_id, status, reason)` | `crm_fn_platform` | `crm_platform` | `status` ∈ {`active`, `suspended`}; current status ∈ {`active`, `suspended`}; reason 1–500 | One organization | Active platform user (asserted) | – | Status and reason; `platform_audit` entry (PLAT-04, PLAT-07) | T-DB-28 |
| `platform_set_org_ai_limit(platform_user_id, org_id, limit)` | `crm_fn_platform` | `crm_platform` | `limit ≥ 0` | One organization | Active platform user | – | AI limit; `platform_audit` entry with old and new value (PLAT-05) | T-DB-28 |
| `platform_update_settings(platform_user_id, trial, default)` | `crm_fn_platform` | `crm_platform` | `≥ 0` | Platform | Active platform user | – | `platform_settings`; `platform_audit` entry | T-DB-28 |
| `platform_org_overview()` | `crm_fn_platform` | `crm_platform` | – | All organizations | Platform identity only | ID, name, created date, status, user count, and `tokens_used` of the current UTC month (PLAT-02; v0.6, X-5) | None | T-DB-21 |
| `apply_ai_score(lead_id, score_record_id)` | `crm_fn_score` | `crm_worker` | Record exists in `current_org_id()` for that lead and is newer than `leads.ai_scored_at` | `current_org_id()` | Scoring job context (service-enforced) | – | Lead `ai_score`, `ai_scored_at`, `ai_score_status = 'scored'`, `ai_score_stale = false` | T-DB-25 |
| `erase_personal_data(record_type, record_id)` | `crm_fn_erasure` | `crm_app` | `record_type` ∈ {`lead`, `contact`}; record exists and is not erased | `current_org_id()` | `current_user_id()` is an active Org Admin (FRD §4.1). Double confirmation is in the UI. | – | AUD-20 changes (below); `erase` audit entry | T-DB-12 |
| `ai_feedback_summary(from, to)` | `crm_fn_maint` | `crm_app` | `from < to`, at most 13 months | `current_org_id()` | Active Org Admin (AI-38) | Helpful / not helpful counts | None | T-DB-14 |
| `apply_log_retention(job_id)` | `crm_fn_maint` | `crm_worker` | Job binding (`maintenance.retention`) | `current_org_id()` | Job binding | Row counts | Deletes security events > 24 months, AI logs > 12 months, conversations past retention (fixed constants) | T-DB-21, T-DB-23 |
| `purge_platform_audit(job_id)` | `crm_fn_maint` | `crm_worker` | Job binding (`platform.audit_purge`) | Platform | Job binding | Row count | Deletes `platform_audit` entries > 24 months | T-DB-21, T-DB-23 |
| `purge_organization(job_id)` | `crm_fn_purge` | `crm_worker` | Job binding (`platform.closure_purge`). Organization ID **taken from the job payload**, not a parameter. Organization must be `closing` with `closure_due_at <= now()`. | The one organization in the payload | Job binding; scheduler created the job only for a due organization | Purged organization ID | Deletes the organization and, by cascade, all its data (Section 2.7.3) | T-DB-13, T-DB-23 |
| `purge_finished_jobs(job_id)` | `crm_fn_queue` | `crm_worker` | Job binding (`platform.jobs_purge`) | All jobs | Job binding | Row count | Deletes finished jobs > 14 days | T-DB-21 |
| `rollup_health_metrics(job_id, bucket_start)` | `crm_fn_platform` | `crm_worker` | Job binding (`platform.health_rollup`); bucket aligned to 5 minutes and in the past | Aggregates across organizations | Job binding | – | Upserts one bucket; deletes buckets > 35 days | T-DB-21 |
| `claim_jobs(worker_id, max_jobs, ai_per_org)` | `crm_fn_queue` | `crm_worker` | `max_jobs ≤ 20`, `ai_per_org ≥ 1` | All jobs | Worker identity | Job ID, organization, acting user, type, payload (IDs only), attempts | Claims jobs (status, lease) | T-DB-17 |
| `complete_job`, `fail_job`, `extend_lease` `(job_id, worker_id, …)` | `crm_fn_queue` | `crm_worker` | Job is `running` and `locked_by = worker_id` | One job | Worker identity | – | Job status; `fail_job` sets `dead` at the attempt limit | T-DB-17 |
| `orgs_needing(kind)` | `crm_fn_queue` | `crm_scheduler` | `kind` ∈ {`stuck_scoring`, `overdue_tasks`, `abandoned_ai_reservations`, `retention`, `expired_files`, `closure_due`} | All organizations | Scheduler identity | **Organization IDs only** | None | T-DB-21 |
| `enqueue_maintenance_job(type, org_id, dedupe_key)` | `crm_fn_queue` | `crm_scheduler` | `type` in the fixed `maintenance.*` list; organization exists; dedupe key prefixed with the organization | One organization | Scheduler identity | Job ID | Inserts one tenant job | T-DB-26 |
| `enqueue_platform_job(type, payload, dedupe_key, run_after)` | `crm_fn_queue` | `crm_scheduler` | `type` in the fixed `platform.*` list. For `platform.closure_purge`, the payload organization must be due (rechecked). | Platform | Scheduler identity | Job ID | Inserts one platform job | T-DB-26 |
| `assert_running_job(job_id, type)` | `crm_fn_queue` | `crm_fn_maint`, `crm_fn_purge`, `crm_fn_platform` | As described above | As described above | – | Payload | None | T-DB-23 |

Functions with **no** `EXECUTE` for `crm_app`: every row granted to `crm_worker`, `crm_scheduler`, `crm_platform` or a function owner. T-DB-21 checks with `has_function_privilege` that `crm_app` cannot execute any of them. Destructive platform-wide operations (`purge_organization`, `purge_platform_audit`, `purge_finished_jobs`) are therefore out of the API's reach at the database level. This holds only if AD-1 is approved.

"Actor asserted by the platform module" means the database checks that the given platform user exists and is active. It cannot prove that this user made the request. That proof is the platform module's authenticated session (MFA), so it is application-enforced.

**Erasure (FRD AUD-20, AUD-21, HLD 7.5) (C4):**

```sql
CREATE FUNCTION sec.erase_personal_data(p_record_type text, p_record_id uuid)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
  v_org   uuid := util.current_org_id();
  v_actor uuid := util.current_user_id();
BEGIN
  IF v_org IS NULL OR v_actor IS NULL THEN
    RAISE EXCEPTION 'organization and user context required' USING ERRCODE = '42501';
  END IF;
  PERFORM 1 FROM public.users                                   -- Org Admin only (FRD §4.1)
   WHERE organization_id = v_org AND id = v_actor AND role = 'org_admin' AND status = 'active';
  IF NOT FOUND THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;

  IF p_record_type = 'lead' THEN
    UPDATE public.leads
       SET first_name = 'Erased', last_name = 'Erased',                     -- AUD-20: replaced
           email      = CASE WHEN email     IS NULL THEN NULL ELSE 'Erased' END,
           phone_raw  = CASE WHEN phone_raw IS NULL THEN NULL ELSE 'Erased' END,
           phone_e164 = NULL,                                               -- derived copy (see 2.3.4)
           job_title  = CASE WHEN job_title IS NULL THEN NULL ELSE 'Erased' END,
           notes      = CASE WHEN notes     IS NULL THEN NULL ELSE 'Erased' END,
           requirements = NULL,                                             -- AUD-20: cleared
           erased_at = now(), erased_by = v_actor, updated_at = now()
     WHERE organization_id = v_org AND id = p_record_id AND erased_at IS NULL;
    IF NOT FOUND THEN RAISE EXCEPTION 'not found' USING ERRCODE = 'P0002'; END IF;
    UPDATE public.activities SET body = NULL, updated_at = now()            -- AUD-20: cleared
     WHERE organization_id = v_org AND lead_id = p_record_id;
    DELETE FROM public.ai_score_records                                     -- AUD-20: deleted
     WHERE organization_id = v_org AND lead_id = p_record_id;
  ELSIF p_record_type = 'contact' THEN
    UPDATE public.contacts
       SET first_name = 'Erased', last_name = 'Erased',
           email       = CASE WHEN email       IS NULL THEN NULL ELSE 'Erased' END,
           phone_raw   = CASE WHEN phone_raw   IS NULL THEN NULL ELSE 'Erased' END,
           phone_e164  = NULL,
           designation = CASE WHEN designation IS NULL THEN NULL ELSE 'Erased' END,  -- job title
           notes       = CASE WHEN notes       IS NULL THEN NULL ELSE 'Erased' END,
           erased_at = now(), erased_by = v_actor, updated_at = now()
     WHERE organization_id = v_org AND id = p_record_id AND erased_at IS NULL;
    IF NOT FOUND THEN RAISE EXCEPTION 'not found' USING ERRCODE = 'P0002'; END IF;
    UPDATE public.activities SET body = NULL, updated_at = now()
     WHERE organization_id = v_org AND contact_id = p_record_id;
  ELSE
    RAISE EXCEPTION 'unsupported record type' USING ERRCODE = '22023';
  END IF;

  -- AUD-20: remove personal values from earlier audit entries of this record,
  -- keeping who changed what and when.
  UPDATE public.audit_entries
     SET changes = sec.redact_changes(changes, p_record_type)
   WHERE organization_id = v_org AND record_type = p_record_type AND record_id = p_record_id;

  INSERT INTO public.audit_entries (organization_id, actor_kind, actor_user_id, action, record_type, record_id)
  VALUES (v_org, 'user', v_actor, 'erase', p_record_type, p_record_id);    -- AUD-21: no erased values
END
$$;
ALTER FUNCTION sec.erase_personal_data(text, uuid) OWNER TO crm_fn_erasure;
REVOKE ALL ON FUNCTION sec.erase_personal_data(text, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sec.erase_personal_data(text, uuid) TO crm_app;
```

- **Fields that were empty stay empty.** AUD-20 says the fields are "replaced" with "Erased". This design replaces values that exist and does not invent values for empty fields. The point is listed as PD-2 for Product Owner confirmation.
- **Contact "job title"**: AUD-20 names *job title*; for contacts this is `designation` (FRD §3.7: "Job title").
- **The lead's own score fields** (`ai_score`, `ai_category`, `ai_score_status`, `ai_scored_at`) are **left unchanged**, because AUD-20 deletes only the score *records*. The lead can then show a score with no explanation (AI-07). The withdrawn v0.2 decision D2-8 (also reset the score) is now product decision PD-1.
- `sec.redact_changes(changes, record_type)` (same owner, no grant to anyone else) replaces `old` and `new` with `"Erased"` for the record type's personal fields, keeping the field name, actor and time:
  - leads: `first_name`, `last_name`, `email`, `phone_raw`, `phone_e164`, `job_title`, `notes`, `requirements`;
  - contacts: `first_name`, `last_name`, `email`, `phone_raw`, `phone_e164`, `designation`, `notes`.
- What the function does **not** erase is listed in Section 2.7.2.

**Job claiming (HLD 8.1):**

```sql
CREATE FUNCTION sec.claim_jobs(p_worker text, p_max int, p_ai_per_org int)
RETURNS TABLE (id uuid, organization_id uuid, acting_user_id uuid, type text, payload jsonb, attempts smallint)
LANGUAGE sql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
  WITH picked AS (
    SELECT j.id
      FROM public.jobs j
     WHERE ((j.status = 'queued'  AND j.run_after <= now())
         OR (j.status = 'running' AND j.lease_expires_at < now()))      -- crashed worker
       AND (NOT j.is_ai OR (SELECT count(*) FROM public.jobs r
                             WHERE r.organization_id = j.organization_id AND r.is_ai
                               AND r.status = 'running' AND r.lease_expires_at >= now()) < p_ai_per_org)
     ORDER BY j.run_after
     LIMIT least(p_max, 20)
     FOR UPDATE SKIP LOCKED)
  UPDATE public.jobs j
     SET status = 'running', attempts = j.attempts + 1, locked_by = p_worker,
         lease_expires_at = now() + interval '5 minutes'
    FROM picked
   WHERE j.id = picked.id
  RETURNING j.id, j.organization_id, j.acting_user_id, j.type, j.payload, j.attempts
$$;
ALTER FUNCTION sec.claim_jobs(text, int, int) OWNER TO crm_fn_queue;
REVOKE ALL ON FUNCTION sec.claim_jobs(text, int, int) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sec.claim_jobs(text, int, int) TO crm_worker;      -- not crm_app
```

- The per-organization AI limit is a soft limit: two workers claiming at the same moment can exceed it by at most the number of workers (2). This is acceptable for fairness (HLD 8.1).
- The runner checks `attempts > max_attempts` before running, and calls `fail_job`, which marks such a job `dead`.
- After claiming, the runner opens a **separate** `crm_worker` transaction with `app.org_id` set to the job's organization to do the work (VIS-12). The claim transaction never touches tenant data.

**Closure purge (outline):**

```sql
-- sec.purge_organization(p_job_id uuid) RETURNS uuid  -- owner crm_fn_purge, EXECUTE crm_worker
--   v_payload := sec.assert_running_job(p_job_id, 'platform.closure_purge');
--   v_org     := (v_payload ->> 'organization_id')::uuid;
--   SELECT name, status, closure_due_at FROM public.organizations WHERE id = v_org FOR UPDATE;
--   IF NOT FOUND AND EXISTS (closure row for v_org) THEN RETURN v_org;   -- already purged (idempotent retry)
--   IF status <> 'closing' OR closure_due_at > now() THEN RAISE '42501';
--   INSERT INTO platform.organization_closures (organization_id, organization_name, closed_at) …;
--   INSERT INTO platform.platform_audit (actor_kind 'system', action 'organization_purged', target …);
--   DELETE FROM public.organizations WHERE id = v_org;                 -- cascades (2.7.3)
--   SET statement_timeout = '30min' is part of the function definition.
```

## 2.6 Index Design

### 2.6.1 Rules

1. **Every index on an organization-owned table starts with `organization_id`**, except the listed exceptions below. RLS and the repositories always filter by it, and it keeps each organization's rows together in the index.
2. List and search indexes are **partial, `WHERE archived_at IS NULL`**. Archived rows are excluded from lists, search, duplicate checks and dashboards (AUD-12); the "Archived" filter is rare and uses the primary key range scan. Duplicate-check indexes also add `AND erased_at IS NULL`: erased records hold the literal "Erased" and must never match each other or a new record.
3. Every foreign key column used for joins, detail pages or cascades has an index (PostgreSQL does not create them automatically). The closure cascade finds rows through each table's `(organization_id, id)` primary key.
4. Trigram indexes use `btree_gin`, so a single GIN index holds `organization_id` and the trigram column. Without it, a search would first collect matches from every organization and then filter.
5. No index is added without a query that needs it. New indexes on large tables are created `CONCURRENTLY` (Section 2.8.3).

**Exceptions to rule 1 (C7).** Each is deliberate, listed here, and checked by T-DB-27 against an allow-list:

| Object | Key or index | Why it does not start with `organization_id` | Who can use it |
|---|---|---|---|
| `organizations` | PK `(id)`; `ix_organizations__status_due (closure_due_at) WHERE status = 'closing'` (v0.6) | The row *is* the organization; RLS uses `id = current_org_id()`. The index serves the cross-organization closure-due scan `sec.orgs_needing('closure_due')`. | Tenant roles (own row only); platform functions; `crm_fn_queue` |
| `jobs` | PK `(id)`; `organization_id` nullable | Platform jobs have no organization (`ck_jobs__platform_type`). | Tenant roles see only their own organization's rows (RLS) |
| `jobs` | `ix_jobs__claimable`, `ix_jobs__lease`, `ix_jobs__finished` | Cross-organization **queue** indexes: workers claim from all organizations in time order. | Only `crm_fn_queue` and `crm_fn_platform` functions can read across organizations. Tenant queries are still filtered by RLS. |
| `jobs` | `uq_jobs__type_dedupe (type, dedupe_key)` | Global uniqueness of dedupe keys. Tenant keys are prefixed with their organization (`ck_jobs__dedupe_scoped`), so they cannot collide across organizations or reveal each other. | Scheduler functions; tenant inserts |
| `ai_logs` | `ix_ai_logs__started_outcome (started_at) INCLUDE (outcome, organization_id)` | Cross-organization **aggregate** index for the health rollup (PLAT-08). | Only `sec.rollup_health_metrics` (counts). Tenant queries use the org-leading indexes. |
| `auth.*`, `platform.*` | Their own keys | Not organization-owned tables; no tenant role has access (Section 2.5.5). | `crm_fn_auth`, `crm_platform`, platform functions |
| `auth.credentials` | `uq_credentials__email` (platform-wide) | Email is unique across the platform (FRD §3.2, §3.3). | Auth functions only |
| `public.alembic_version` (v0.5) | PK `alembic_version_pkc (version_num)` | Migration metadata, not organization-owned (2.3.12, D2-27). | `crm_owner` during migrations only |

A cross-organization index is a performance structure, not an access path. Access is still decided by grants and policies, and no tenant role can run a query that crosses organizations.

### 2.6.2 Index catalogue

| Table | Index | Columns / condition | Query it serves |
|---|---|---|---|
| leads | `ix_leads__org_created_active` | `(organization_id, created_at DESC) WHERE archived_at IS NULL` | Org Admin and organization-scope Viewer default list (LEAD-05) |
| leads | `ix_leads__org_owner_created_active` | `(organization_id, owner_id, created_at DESC) WHERE archived_at IS NULL` | Manager / Executive lists (`owner_id = ANY(:owner_ids)`), owner filter, ORG-04 counts |
| leads | `ix_leads__org_unassigned_active` | `(organization_id, created_at DESC) WHERE owner_id IS NULL AND archived_at IS NULL` | "Unassigned" filter and the unassigned part of Manager / Executive visibility (VIS-03, VIS-04) |
| leads | `ix_leads__org_status_active` | `(organization_id, status, created_at DESC) WHERE archived_at IS NULL` | Status filter; dashboard counts by status |
| leads | `ix_leads__org_score_active` | `(organization_id, ai_score DESC NULLS LAST) WHERE archived_at IS NULL` | Sort and range by score; category filter (derived from the score) |
| leads | `ix_leads__org_score_status` | `(organization_id, ai_score_status) WHERE ai_score_status IN ('scoring','failed','limit_reached')` | AI-12 filter; AI-10 stuck check (`scoring` with `ai_scoring_started_at`) |
| leads | `ix_leads__org_customer` | `(organization_id, customer_id) WHERE customer_id IS NOT NULL` | Customer detail "linked leads" (CUST-02), filter by linked customer |
| leads | `ix_leads__org_email_dup` | `(organization_id, email_normalized) WHERE archived_at IS NULL AND erased_at IS NULL AND email_normalized IS NOT NULL` | Duplicate check (LEAD-07), exact match |
| leads | `ix_leads__org_phone_dup` | `(organization_id, phone_e164) WHERE archived_at IS NULL AND erased_at IS NULL AND phone_e164 IS NOT NULL` | Duplicate check (LEAD-07), exact match |
| leads | `ix_leads__search_trgm` | `GIN (organization_id, search_text gin_trgm_ops) WHERE archived_at IS NULL` | Text search over name, email, phone, company (LEAD-05, HLD 7.4) |
| customers | `ix_customers__org_owner_name_active` | `(organization_id, owner_id, name_normalized) WHERE archived_at IS NULL` | Owner-scoped list sorted by name |
| customers | `ix_customers__org_name_active` | `(organization_id, name_normalized) WHERE archived_at IS NULL` | Organization list; **duplicate name check** (CUST-04) |
| customers | `ix_customers__org_domain_dup` | `(organization_id, website_domain) WHERE archived_at IS NULL AND website_domain IS NOT NULL` | Duplicate domain check (CUST-04) |
| customers | `ix_customers__search_trgm` | `GIN (organization_id, search_text gin_trgm_ops) WHERE archived_at IS NULL` | Search (CUST-01) |
| contacts | `ix_contacts__org_owner_created_active` | `(organization_id, owner_id, created_at DESC) WHERE archived_at IS NULL` | Owner-scoped lists |
| contacts | `ix_contacts__org_customer` | `(organization_id, customer_id)` | Customer detail (CUST-02); FK; "Individual buyers only" uses `customer_id IS NULL` on the owner index |
| contacts | `ix_contacts__org_email_dup`, `ix_contacts__org_phone_dup` | As for leads, including `erased_at IS NULL` | LEAD-07 and CUST-04 duplicate checks across leads **and** contacts |
| contacts | `ix_contacts__search_trgm` | As for leads | Search |
| opportunities | `ix_opportunities__org_stage_active` | `(organization_id, stage_id) INCLUDE (value) WHERE archived_at IS NULL AND stage_type = 'open'` | Kanban columns with count and total value (OPP-11); stage removal check (OPP-03) |
| opportunities | `ix_opportunities__org_owner_stage_active` | `(organization_id, owner_id, stage_id) INCLUDE (value) WHERE archived_at IS NULL` | Owner-scoped Kanban and lists |
| opportunities | `ix_opportunities__org_close_date_open` | `(organization_id, expected_close_date) WHERE archived_at IS NULL AND stage_type = 'open'` | "Overdue close date" flag (OPP-13), close-date filter |
| opportunities | `ix_opportunities__org_closed` | `(organization_id, closed_at, owner_at_close_id) INCLUDE (value, stage_type) WHERE stage_type IN ('won','lost') AND archived_at IS NULL` | Won/lost dashboard metrics by period and by owner at close (DASH-10, FRD Decision D2) |
| opportunities | `ix_opportunities__org_customer`, `__org_contact`, `__org_lead` | `(organization_id, customer_id)`, `(organization_id, primary_contact_id)`, `(organization_id, associated_lead_id)`, each `WHERE … IS NOT NULL` | Detail pages (CUST-02, CUST-03); FKs; AUD-11 check |
| opportunities | `ix_opportunities__search_trgm` | `GIN (organization_id, search_text gin_trgm_ops) WHERE archived_at IS NULL` | Search |
| tasks | `ix_tasks__org_assignee_due` | `(organization_id, assignee_id, due_at)` | "My Tasks" Overdue / Today / Upcoming / Completed (TASK-03, TASK-04): the assignment path of task visibility (VIS-02, VIS-06). If the proposed FRD change FC-1 is approved, it also serves team-wide assignee visibility. Not filtered on archive: AUD-13 keeps open tasks visible to the assignee. |
| tasks | `ix_tasks__org_related_owner` | `(organization_id, related_owner_id, due_at)` | The related-record path of task visibility (VIS-06), including unassigned-lead tasks (`related_owner_id IS NULL`) |
| tasks | `ix_tasks__org_overdue_scan` | `(organization_id, due_at) WHERE status IN ('pending','in_progress') AND archived_at IS NULL` | Overdue notification scan (NOTIF-02), every 5 minutes |
| tasks | `ix_tasks__org_lead`, `__org_contact`, `__org_customer`, `__org_opportunity` | `(organization_id, <fk>, due_at) WHERE <fk> IS NOT NULL` | Record detail pages; FKs |
| activities | `ix_activities__org_lead_time`, `__org_contact_time`, `__org_customer_time`, `__org_opportunity_time` | `(organization_id, <fk>, occurred_at DESC) WHERE <fk> IS NOT NULL` | Timelines in reverse time order (ACT-02); the 10 / 5 most recent activities sent to scoring and follow-up (AI-03, AI-22) |
| activities | `ix_activities__org_related_owner_time` | `(organization_id, related_owner_id, occurred_at DESC)` | Activity visibility, through the related record only (VIS-06); "activities in a date range" (assistant `list_activities`) |
| notifications | `ix_notifications__org_recipient_created` | `(organization_id, recipient_id, created_at DESC)` | Bell list (NOTIF-01) |
| notifications | `ix_notifications__org_recipient_unread` | `(organization_id, recipient_id) WHERE read_at IS NULL` | Unread count |
| notifications | `ix_notifications__org_created` | `(organization_id, created_at)` | 90-day retention delete |
| audit_entries | `ix_audit_entries__org_record_time` | `(organization_id, record_type, record_id, occurred_at DESC)` | Record history (LEAD-08, OPP-14); erasure redaction |
| audit_entries | `ix_audit_entries__org_time` | `(organization_id, occurred_at DESC)` | Audit search by date range (AUD-03) |
| audit_entries | `ix_audit_entries__org_actor_time` | `(organization_id, actor_user_id, occurred_at DESC)` | Search by user (AUD-03) |
| audit_entries | `ix_audit_entries__org_action_time` | `(organization_id, action, occurred_at DESC)` | Search by action (AUD-03) |
| security_events | `ix_security_events__org_time`, `__org_user_time` | `(organization_id, occurred_at)`, `(organization_id, user_id, occurred_at DESC)` | Retention (24 months); per-user security history |
| ai_logs | `ix_ai_logs__org_started` | `(organization_id, started_at DESC)` | Org Admin log view (AI-42); 12-month retention |
| ai_logs | `ix_ai_logs__org_feature_started` | `(organization_id, feature, started_at DESC)` | Log filter by feature; follow-up KPI (AI-27) |
| ai_logs | `ix_ai_logs__started_outcome` | `(started_at) INCLUDE (outcome, organization_id)` | Health rollup across organizations (PLAT-08) |
| ai_logs | `ix_ai_logs__org_open` | `(organization_id, started_at) WHERE outcome IS NULL` | Abandoned reservations (Section 2.3.10) |
| ai_conversations | `ix_ai_conversations__org_user_last` | `(organization_id, user_id, last_message_at DESC)` | "Reopen earlier conversations" (AI-30); retention |
| ai_messages | `ix_ai_messages__org_conversation_created` | `(organization_id, conversation_id, created_at)` | Conversation view; FK |
| jobs | `ix_jobs__claimable` | `(run_after) WHERE status = 'queued'` | `claim_jobs` |
| jobs | `ix_jobs__lease` | `(lease_expires_at) WHERE status = 'running'` | Recovery of crashed jobs; AI concurrency count |
| jobs | `ix_jobs__org_running_ai` | `(organization_id) WHERE status = 'running' AND is_ai` | Per-organization AI concurrency (HLD 8.1) |
| jobs | `uq_jobs__type_dedupe` | `(type, dedupe_key) WHERE dedupe_key IS NOT NULL` | Scheduler restart safety (LLD §1.10) |
| jobs | `ix_jobs__finished` | `(finished_at) WHERE status IN ('succeeded','dead','cancelled')` | Job retention; failed-job count for the health page |
| auth.sessions, auth.refresh_tokens, auth.one_time_tokens, auth.login_attempts | as listed in Section 2.3.2 | | Token lookups by hash (unique), purge by expiry, lockout window |
| organizations, users, platform_audit, ai_score_records (v0.6) | `ix_organizations__status_due`, `ix_users__org_email`, `ix_users__org_team`, `ix_users__org_role_status`, `ix_platform_audit__occurred`, `ix_platform_audit__target`, `ix_ai_score_records__org_lead_created` | As listed with the table in Section 2.3 | See Section 2.3 |

### 2.6.3 Search behaviour

- **Text search** (LEAD-05, CUST-01, HLD 7.4): `search_text ILIKE '%' || :q || '%'`, with `:q` lower-cased and its `%` and `_` escaped. The trigram GIN index serves it. The service then keeps only matches at the start of a word (`search_text ~ ('(^|\s)' || :q_regex_escaped)`), as LEAD-05 requires.
- **Two-character queries** produce no trigrams, so the index cannot narrow them. They scan the organization's active rows through the `organization_id`-leading list index. At the NFR scale (100,000 leads per organization) this stays within the 500 ms p95 target (assumption A-4, to confirm in the performance test).
- **Global search** queries leads, customers, contacts and opportunities separately through their list endpoints, each with the user's visibility scope; the SPA merges the top results (Section 3, D3-6; v0.6, R-13).
- Visibility filters (`owner_id = ANY(:ids)`) are applied in the same SQL statement as the text condition. PostgreSQL combines the trigram bitmap with the row filter.
- **Duplicate checks** always use exact equality on `email_normalized` or `phone_e164`, never trigram similarity (HLD 7.4).

## 2.7 Data Lifecycle

### 2.7.1 Archive and restore (AUD-10 to AUD-13, BR-010)

| Step | Database effect |
|---|---|
| Archive | `UPDATE … SET archived_at = now(), archived_by = :user`. The audit entry is written in the same transaction. |
| Restore | Both columns set back to `NULL`, with an audit entry. |
| Effect | Partial indexes drop the row from lists, search, duplicate checks and dashboards (AUD-12). Exports, AI context builders and assistant tools add `archived_at IS NULL` through the repository scope. |
| Guards (service, in the same transaction) | No customer with open opportunities (AUD-11). No new links to archived customers or contacts (CUST-06): the FK cannot see archive state, so the linking service checks it under `SELECT … FOR SHARE` on the target. |
| Deletion | No login role has `DELETE` on CRM record tables (grants to `crm_tenant`, Section 2.5.5). Rows leave only through erasure (which keeps the row) or the closure purge. |

### 2.7.2 Personal data erasure (AUD-20, AUD-21) (C4)

**Flow.**

1. The Org Admin confirms twice in the UI.
2. The API (`crm_app`) calls `ErasureService` (LLD §1.8), which calls `sec.erase_personal_data` in the request transaction (Section 2.5.6). Everything happens in that one transaction: either all of it is erased or nothing is.
3. Afterwards, a search for the person's email or phone finds nothing:
   - the stored values are now "Erased";
   - `email_normalized`, `search_text` and `phone_e164` are recomputed or cleared in the same statement;
   - the duplicate indexes exclude erased rows.
4. Backups keep the old values until they expire after 30 days (AUD-21, HLD 7.7). No backup is edited.

**Data inventory for one erased lead or contact.** "Retained" means the data stays until the stated event. **"Blocker"** means a privacy or legal decision is needed before go-live: the applicable data protection laws are still open in BRD §15.

| Data | Where | Treatment in this design | Basis | Until | Status |
|---|---|---|---|---|---|
| First and last name | `leads` / `contacts` | Replaced with "Erased" | AUD-20 | Immediately | Matches FRD |
| Email, phone | `email`, `phone_raw` | Replaced with "Erased" (if present). The derived `phone_e164` and `email_normalized` are cleared or recomputed. | AUD-20 | Immediately | Matches FRD; empty fields stay empty (PD-2) |
| Job title / designation, notes | same | Replaced with "Erased" (if present) | AUD-20 | Immediately | Matches FRD |
| Requirements (lead) | `leads.requirements` | Cleared | AUD-20 | Immediately | Matches FRD |
| Bodies of activities on the record | `activities.body` | Cleared | AUD-20 | Immediately | Matches FRD |
| Activity **subjects** on the record | `activities.subject` | **Retained** (not named in AUD-20; a subject may contain the person's name) | – | Life of the organization | **Blocker** (PD-3) |
| AI score records of the lead | `ai_score_records` | Deleted | AUD-20 | Immediately | Matches FRD |
| The lead's own score fields | `leads.ai_score`, `ai_score_status`, … | **Retained** | AUD-20 is silent | Life of the organization | Product decision PD-1 |
| The record's own audit entries | `audit_entries` (`record_type`, `record_id` = the record) | Personal old/new values replaced with "Erased" | AUD-20 | Immediately | Matches FRD |
| Audit entries of the record's **activities and tasks** (for example an activity body change) | `audit_entries` of other records | **Retained** (AUD-20 covers "that record's" entries only) | AUD-05: life of the organization | Life of the organization | **Blocker** (PD-3) |
| **Tasks** linked to the record (title, description) | `tasks` | **Retained**. They are *not* removed by any AI retention; tasks have no retention limit. | – | Life of the organization | **Blocker** (PD-3) |
| Opportunity names, customer records naming the person (for example a sole trader) | `opportunities`, `customers` | Retained | – | Life of the organization | **Blocker** (PD-3) |
| AI assistant questions and answers mentioning the person | `ai_messages` | Retained, then deleted by conversation retention | AI-30 | 12 months (clock: OQ-7) | **Blocker** (PD-3): is 12-month deletion acceptable? |
| AI tool-call parameters (for example a searched name) | `ai_log_tool_calls.parameters` | Retained, then deleted with the AI log | AI-43 | 12 months | **Blocker** (PD-3) |
| AI log input references | `ai_logs.input_records`, `input_fields` | IDs and field names only; no personal value | AI-41 | 12 months | No personal data |
| Notifications | `notifications` | No copied text (Section 2.3.8) | – | 90 days | No personal data |
| Converted counterpart (the contact created from an erased lead, or the reverse) | `contacts` / `leads` | **Not erased automatically.** It is a separate record that needs its own erasure. | AUD-20: "a lead or contact" | Life of the organization | Product decision PD-4 |
| Import / export files | Object storage | Deleted | HLD 6.6 | 24 hours | Matches design |
| Import / export metadata (`file_name`, `filters`, which may hold a searched name) | `imports`, `exports` | Retained | – | OQ-4 | **Blocker** (PD-3, OQ-4) |
| Data already sent to Claude | Anthropic | Outside this database. Governed by the Anthropic data retention terms for the account. | ORG-12 | Provider terms | To state in the privacy notice |
| Backups | Managed PostgreSQL | Unchanged; they expire | AUD-21 | 30 days | Matches FRD |

**Not claimed:** this design does not claim that erasure removes the person from every table. It does exactly what FRD v1.2 AUD-20 lists, nothing more and nothing less. Extending it needs an FRD revision approved by the Product Owner after the privacy and legal review (PD-3).

### 2.7.3 Organization closure and purge (ORG-20 to ORG-22)

| Time | Event | Identity and function | Database effect |
|---|---|---|---|
| Day 0 | Org Admin requests closure (ORG-20) | `crm_app` → `sec.request_org_closure()`, then `auth.revoke_user_sessions` for non-admins | `status = 'closing'`, `closure_requested_at/by`, `closure_due_at = now() + 30 days`; audit entry |
| Days 0–30 | Org Admins export data | `crm_app`, ordinary exports | `exports` rows. Only Org Admins can log in (AUTH-10, service and login check). |
| Any time ≤ 30 days | Cancel (ORG-21) | `crm_app` → `sec.cancel_org_closure()` | `status = 'active'`, closure columns cleared; audit entry |
| Day 30+ | Due | `crm_scheduler` → `sec.orgs_needing('closure_due')`, then `sec.enqueue_platform_job('platform.closure_purge', {organization_id})`, which rechecks the due date | One platform job (empty organization, so the cascade cannot delete the job that runs it) |
| Purge | Worker runs the job | `crm_worker` → `sec.purge_organization(job_id)` | In one transaction: job binding; lock and recheck; insert `platform.organization_closures` (name, `closed_at`); insert `platform_audit` `organization_purged`; `DELETE FROM public.organizations`. The `ON DELETE CASCADE` FKs remove every tenant row, including audit entries (the AUD-02 closure exception), AI logs, conversations, notifications, jobs, and the users' `auth` credentials, sessions and tokens. |
| After purge | Same job, after commit | `crm_worker` (object storage credentials) | Deletes the storage prefix `orgs/<organization_id>/`. On retry, the function sees the closure row, returns without changes, and the file deletion runs again (idempotent). |
| +30 days | Backups expire | – | ORG-22: backup copies disappear under normal retention. |

`ORG-22` names a `Closed` status. After the purge, the organization exists only as its `organization_closures` row, which is the Closed state; the value `closed` stays in the CHECK list to match FRD §3.1, but no row is left in that state (D2-10).

The cascade runs as the table owners. Referential actions are not filtered by RLS and do not need the caller's grants. It can be started only by `crm_fn_purge`, through a job-bound function that refuses any organization not past its due date, and only `crm_worker` may execute that function.

**Size.** At the NFR maximum (100,000 leads plus related rows and audit), one cascade deletes a few million rows. This runs in a nightly job with `statement_timeout` raised for that function only (`SET statement_timeout = '30min'` in the function definition). If later measurements show it is too slow, the function can delete in batches per table before the final `DELETE` (OQ-9).

### 2.7.4 Retention schedule

| Data | Keep | Mechanism | Runs as | Source |
|---|---|---|---|---|
| CRM records, archived records | Life of the organization | Never deleted (only erasure / closure) | – | BR-010 |
| `audit_entries` | Life of the organization | Deleted only by the closure cascade | – | AUD-05 |
| `security_events` | 24 months | Daily per-organization `maintenance.retention` job calls `sec.apply_log_retention(job_id)` | `crm_worker` (function owner `crm_fn_maint`) | AUD-05 |
| `ai_logs`, `ai_log_tool_calls` | 12 months | Same function | `crm_worker` (owner `crm_fn_maint`) | AI-43 |
| `ai_conversations`, `ai_messages` | 12 months (clock: OQ-7) | Same function | `crm_worker` (owner `crm_fn_maint`) | AI-30 |
| `ai_score_records` | Life of the lead | Deleted only by erasure or closure | – | AI-06 |
| `notifications` | 90 days | Daily per-organization `maintenance.retention` job, plain `DELETE` under RLS | `crm_worker` | NOTIF-01 |
| `platform_audit` | 24 months | Daily `platform.audit_purge` job calls `sec.purge_platform_audit(job_id)` | `crm_worker` (owner `crm_fn_maint`) | PLAT-07 |
| `health_metrics` | 35 days | `sec.rollup_health_metrics(job_id, …)` deletes older buckets | `crm_worker` (owner `crm_fn_platform`) | PLAT-08, A-8 |
| `jobs` (finished) | 14 days | Daily `platform.jobs_purge` job calls `sec.purge_finished_jobs(job_id)` | `crm_worker` (owner `crm_fn_queue`) | A-7 |
| `ai_usage` | Life of the organization | Small (one row per month) | – | ORG-07 |
| `imports`, `exports` metadata | Open | – | – | OQ-4 |
| Import and export files | 24 hours | Hourly: `sec.orgs_needing('expired_files')`, then a per-organization `maintenance.expired_files` job deletes objects where `files_expire_at < now()` and clears `storage_key` under RLS | `crm_scheduler`, `crm_worker` | HLD 6.6 |
| `organization_closures` | Indefinite | – | – | ORG-22 |

Deletes run in batches of 5,000 rows per statement (`DELETE … WHERE ctid IN (SELECT ctid … LIMIT 5000)`), repeated until none remain, so no single transaction holds locks for long.

### 2.7.5 Sessions, tokens and login attempts

The daily job `identity.purge_expired` calls `auth.purge_expired()` (owner `crm_fn_auth`, `EXECUTE` to `crm_worker` only). It deletes only rows past the fixed limits below, so it is not job-bound:

| Table | Deleted when |
|---|---|
| `auth.refresh_tokens` | `expires_at < now() - 1 day` |
| `auth.sessions` | `expires_at < now() - 1 day`, or revoked more than 1 day ago |
| `auth.one_time_tokens` | `expires_at < now() - 1 day` (used or not) |
| `auth.login_attempts` | `attempted_at < now() - 24 hours` |
| `auth.credentials` pending email (v0.6) | `pending_email_requested_at < now() - 2 days`: both pending columns are cleared (24-hour link, A-6, plus the one-day grace) |

The one-day grace keeps a just-expired token's row long enough to answer "this link has expired" instead of "invalid". Deactivating a user (ORG-04) or suspending an organization (PLAT-04) does not delete anything: access is refused on the next request by status checks (VIS-11, AUTH-10).

### 2.7.6 Temporary files

- Uploaded import files, skipped-row reports and export files live only in object storage under `orgs/<organization_id>/…`. The database holds only their keys and expiry times.
- Each download link is signed, short-lived (5 minutes, A-11) and checked against `imports.created_by` / `exports.created_by` before the link is issued (HLD 6.6).
- The hourly purge job deletes expired files and clears their keys. A file that the job fails to delete is retried next hour; the key stays set until deletion succeeds.

## 2.8 Alembic Migration Plan

### 2.8.1 Outside Alembic: bootstrap

`ops/db/bootstrap_roles.sql` is run once per environment by an operator with the provider's administrative role:

1. Create the login roles `crm_migrate`, `crm_app`, `crm_worker`, `crm_scheduler`, `crm_auth` and `crm_platform`, with passwords from the secret store. Create the NOLOGIN roles `crm_owner`, `crm_tenant` and the `crm_fn_*` roles (`auth`, `org`, `score`, `erasure`, `queue`, `purge`, `maint`, `platform`).
2. All roles: `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION`.
3. Grant `crm_tenant` to `crm_app` and `crm_worker` with `INHERIT TRUE, SET FALSE` and without `ADMIN OPTION`. No other role is granted to a runtime login.
4. Grant `crm_owner` and each `crm_fn_*` to `crm_migrate` with `SET TRUE, INHERIT FALSE`. The migrator must `SET ROLE` explicitly and does not hold their rights by default. This is the trusted migration privilege (Section 2.5.1).
5. Create the database owned by `crm_owner`. `REVOKE ALL ON DATABASE … FROM PUBLIC`. Grant `CONNECT` to the six login roles.
6. Set the role-level settings from Section 2.5.1.
7. Store each login's password only in the secret scope of the container that uses it (A-15).

The script is idempotent. A CI job checks the resulting catalogue (`pg_roles`, `pg_auth_members`) against the expected list (T-DB-06, T-DB-22).

### 2.8.2 Revision sequence

Every revision runs as `crm_owner`: `migrations/env.py` runs `SET ROLE crm_owner` on the migration connection before Alembic reads or creates its version table (Section 2.8.4). v0.4 placed `SET ROLE` at the start of each revision, which is too late for the version table. Each revision creates RLS, policies (including the `crm_owner` maintenance policy) and grants **in the same revision as the table**. A table therefore never exists without isolation, even briefly between revisions. Ownership of a definer function is assigned with `ALTER FUNCTION … OWNER TO crm_fn_<x>` inside the same revision. PostgreSQL requires the new owner to have `CREATE` on the function's schema at that moment. The revision therefore grants `CREATE` on `auth` or `sec` to that `crm_fn_*` role, assigns ownership, and **revokes `CREATE` again before the revision ends**. After every revision, only `crm_owner` has `CREATE` on any application schema (T-DB-32). RLS, `FORCE` and policies are created the same way for `auth` and `platform` tables as for `public` tables.

| # | Revision | Contents | Depends on |
|---|---|---|---|
| 0001 | `foundation` | Extensions `pg_trgm`, `btree_gin` (`gen_random_uuid` is built in from PostgreSQL 13). Schemas `util`, `auth`, `platform`, `sec`, with `CREATE` revoked from `PUBLIC`. `util.*` functions, including `util.uuid_v7()`. Default privileges (`REVOKE … FROM PUBLIC`). `USAGE` on schemas for the roles in Section 2.5.1. `CREATE` on every application schema only for `crm_owner` (function owners receive it temporarily per revision, see above). RLS, `FORCE`, the owner policy and `REVOKE … FROM PUBLIC` on `public.alembic_version`, which Alembic created earlier in the same transaction (2.3.12, v0.5). | bootstrap |
| 0002 | `organization` | `organizations`, `teams`, `users` (FK `users.team_id` and `teams` manager FK, both deferrable, added after both tables exist), `pipeline_stages`. RLS, policies, column grants. | 0001 |
| 0003 | `platform` | `platform_users`, `platform_audit`, `platform_settings` (seed row), `health_metrics`, `organization_closures`. Grants to `crm_platform`. | 0001 |
| 0004 | `identity` | `auth` tables (FKs to `users` and `platform_users`), `crm_fn_auth` policies, all `auth.*` functions with owner changes and `EXECUTE` grants. | 0002, 0003 |
| 0005 | `customers` | `customers`, `contacts`. | 0002 |
| 0006 | `leads_sales` | `leads` (without `converted_opportunity_id` FK), `opportunities`, then `ALTER TABLE leads ADD CONSTRAINT … converted_opportunity_id FK`. Circular references are resolved inside one revision. | 0005 |
| 0007 | `work` | `tasks`, `activities`. | 0006 |
| 0008 | `dataio_notifications` | `imports`, `exports`, `notifications` (FKs to records, tasks, imports, exports). | 0007 |
| 0009 | `audit` | `audit_entries`, `security_events`, append-only policies and grants. | 0002 |
| 0010 | `ai` | `ai_score_records`, `ai_conversations`, `ai_messages`, `ai_logs`, `ai_log_tool_calls`, `ai_usage`. | 0006, 0007 |
| 0011 | `jobs` | `jobs`, including `ck_jobs__platform_type` and `ck_jobs__dedupe_scoped`. | 0002 |
| 0012 | `security_functions` | All `sec.*` functions (organization, score, erasure, queue, purge, maintenance, platform), the function-owner policies they need on existing tables, and `EXECUTE` grants to `crm_app`, `crm_worker`, `crm_scheduler` and `crm_platform` exactly as in Section 2.5.6. Last, because the functions reference most tables. | 0004–0011 |

Revisions 0001–0012 are the initial schema of release 1. Before the first production deployment they may be squashed; after it, they are never edited.

### 2.8.3 Safe migration rules (from release 2 on)

- **Backward compatible with the previous release** (HLD 7.7): expand, deploy, contract. A column is added nullable or with a constant default, back-filled in batches, then constrained in a later release. A column is dropped only one release after the code stops using it.
- **Constraints on large tables:** `ADD CONSTRAINT … NOT VALID`, then `VALIDATE CONSTRAINT` in a separate transaction. Validation does not block writes.
- **Indexes on large tables:** `CREATE INDEX CONCURRENTLY` in a revision marked non-transactional (Alembic `autocommit_block`). If it fails, the invalid index is dropped and the revision rerun.
- **Value-set changes:** a new CHECK is added `NOT VALID` with the wider list, validated, and the old one dropped.
- **Every new table, in any schema,** must enable and force RLS and create the `crm_owner` maintenance policy in its revision. Tenant tables do this with `enable_tenant_rls`. Every role it grants must also get a matching policy. CI tests T-DB-01 and T-DB-31 fail otherwise.
- **No view or materialized view** may be added unless it is `security_invoker = true` and owned by `crm_owner` (materialized views over RLS tables are not allowed). T-DB-32 fails otherwise.
- **Every new `SECURITY DEFINER` function** must set `search_path`, be owned by a `crm_fn_*` role, revoke `PUBLIC`, and be added to the function table in Section 2.5.6 with its grants. Tests T-DB-07 and T-DB-21 check `pg_proc` and the `EXECUTE` matrix.
- **Data migrations** run as `crm_owner` through the explicit maintenance policy, set `app.org_id` per organization where the change is per-organization, and are reviewed as trusted operations (Section 2.5.1).
- `lock_timeout = 5s` for `crm_migrate`. A migration that cannot get its lock fails and is retried, rather than queueing behind traffic.
- Downgrade scripts exist for development and CI. Production rolls forward.

### 2.8.4 Alembic version table and the migration connection (v0.5, D2-27)

Alembic records the applied revision in `public.alembic_version` (Section 2.3.12). It reads that table at the start of every command and, if the table is missing, creates it **before the first revision runs**, with whatever role the connection has at that moment. The migration environment (`migrations/env.py`) therefore does the following, in order:

1. Connects as `crm_migrate`. Its credentials exist only in the `migrate` container (A-15). The URL comes from settings, never from `alembic.ini`.
2. Runs `SET ROLE crm_owner` and checks that `current_user = 'crm_owner'`; otherwise it stops. `crm_migrate` holds `crm_owner` with `SET TRUE, INHERIT FALSE` (Section 2.8.1).
3. Configures Alembic with `version_table = "alembic_version"` and `version_table_schema = "public"`, explicitly, so the location does not depend on `search_path`. The autogenerate name filter excludes `alembic_version` in the default schema. Alembic passes the default schema to autogenerate as `None`, so its own exclusion, which compares the schema name with `version_table_schema`, would not apply, and autogenerate would propose to drop the table.
4. Stops if `public.alembic_version` exists but shows no row while the `util` schema exists. Under forced RLS, a missing or wrong policy returns zero rows instead of an error. Without this check, Alembic would treat the database as empty and run every revision again.
5. Runs the initial release-1 upgrade in **one transaction** (Alembic's default, `transaction_per_migration = False`). The version table, its RLS and its policy are then committed together with revision `0001`, so the table never exists without them. Revisions that need a non-transactional step (`CREATE INDEX CONCURRENTLY`, Section 2.8.3) use `autocommit_block`, as before.

- Runtime logins never use the migration path and have no privilege on the table (T-DB-20, T-DB-33).
- **Local development is outside this design.** A local development account that owns its own database (backend README) has no `crm_owner` role. There, `env.py` skips step 2, and the table is owned by that account. Step 2 runs only when the migration role is configured; the setting is defined in Section 8. Local development databases are never used for the T-DB tests, which run against a database created by the bootstrap script (Section 2.9).
- **Implementation status:** step 3 is implemented in `env.py` (backend Step 3A). Steps 2 and 4 follow D2-27, which is Project Owner Accepted (v0.6); they are implemented in a later backend step. D2-27 is approved with Section 2 (v1.0, Section 2.16).

## 2.9 Database Verification Tests

These extend LLD §1.17 and run in CI against a real PostgreSQL 16 created by the bootstrap script and the migrations (`tests/db/`). The migrations are also applied one revision at a time, with T-DB-01 run after each, so no intermediate schema lacks isolation. **None of these tests has been run yet**; this is the test design.

| ID | Test | Guards |
|---|---|---|
| T-DB-01 | **Every table in `public`, `auth` and `platform`** has `relrowsecurity = true`, `relforcerowsecurity = true`, and the `crm_owner` maintenance policy. Every table in `public` also has at least one policy `TO crm_tenant`, **except `public.alembic_version`, which has exactly one policy, `alembic_version__crm_owner__maintenance`, and no other (v0.5)**. Every table in `auth` has a policy `TO crm_fn_auth` and no policy for any login role. No table in these schemas is missing from the check: it covers every relation of kind `r` or `p`. | HLD 6.3, 2.5.3 (v0.4) |
| T-DB-02 | As `crm_app` and as `crm_worker`, with no `app.org_id`: every tenant table returns zero rows, and every `INSERT` fails. | HLD 6.3 |
| T-DB-03 | Inserting or updating any composite FK to point at a row of another organization fails with a foreign-key violation, for each FK. | HLD 6.1 layer 3 |
| T-DB-04 | As `crm_app` and `crm_worker`: `UPDATE` and `DELETE` on `audit_entries` and `security_events` fail with "permission denied". | AUD-02, FRD §12 acceptance |
| T-DB-05 | A pooled connection starts every transaction with `app.org_id` and `app.user_id` empty. | HLD 6.3 |
| T-DB-06 | The set of roles equals the list in Section 2.5.1 (so no AI role or other extra role exists). No role has `rolsuper`, `rolbypassrls` or `rolreplication`. Runtime logins own no objects. `crm_app` and `crm_worker` are members only of `crm_tenant` (`inherit = true`, `set = false`, `admin = false`). `crm_scheduler`, `crm_auth` and `crm_platform` are members of no role. No role created by this design is a member of any predefined `pg_*` role. `crm_fn_*` and `crm_tenant` are members of nothing. | 2.5.1 (C6) |
| T-DB-07 | Every `SECURITY DEFINER` function sets `search_path`, is owned by a `crm_fn_*` role (never `crm_owner`), and `PUBLIC` cannot execute it. | 2.5.6 |
| T-DB-08 | No login role has `DELETE` on CRM record tables. | BR-010 |
| T-DB-09 | `crm_auth` and `crm_scheduler` have no privilege on any table. `crm_platform` has none on CRM tables, and only the listed columns of `organizations`. | HLD 6.4, PLAT-06 |
| T-DB-10 | Each Python `StrEnum` equals the value list of its CHECK constraint. | 2.1.7 |
| T-DB-11 | Alembic autogenerate against the migrated database produces no changes. Every composite foreign key, unique constraint or unique index and index has exactly the name listed in Sections 2.3 and 2.6.2 (v0.6, N-1 to N-3); primary keys, single-column foreign keys and checks follow the 2.1.2 rules. The only allowed exception is Alembic's own `alembic_version_pkc` (v0.5). Autogenerate never proposes a change to `public.alembic_version` (2.8.4). | 2.1.2, 2.11.5 |
| T-DB-12 | **Erasure.** Afterwards: <br>• names, and email, phone, job title/designation and notes where present, equal "Erased"; empty fields stay empty; <br>• `requirements` and the record's activity bodies are empty; <br>• the lead's score records are gone, and the lead's own score fields are unchanged (PD-1); <br>• the record's audit `changes` hold "Erased" for its personal fields, with field names, actors and times intact; <br>• an `erase` entry exists with no erased values; <br>• the erased record is not returned by the duplicate check or by an email search; <br>• another organization is untouched. <br>A non-admin caller and `crm_worker` are refused. | AUD-20, AUD-21 (C4) |
| T-DB-13 | **Purge.** Refused for an active organization or one not yet due, even with a matching job. Refused without a matching running job. Afterwards no row with that `organization_id` remains in any tenant table or in `auth`; the closure row and platform audit entry exist. A retry is a no-op. | ORG-22 |
| T-DB-14 | Two users of the same organization: neither can read the other's conversations or messages. `ai_feedback_summary` returns counts only and refuses a non-admin. | AI-30, AI-38 |
| T-DB-15 | Opportunity rules: contact of another customer rejected; Lost without reason rejected; Open with `closed_at` rejected; no customer and no contact rejected. | FRD §3.8, OPP-12 |
| T-DB-16 | `ai_logs.approval_status` cannot be set to any value. | AI-44 |
| T-DB-17 | Two concurrent `claim_jobs` calls never return the same job; a job with an expired lease is reclaimed; `complete_job` with another worker's ID is refused. | HLD 8.1 |
| T-DB-18 | Tasks: two related records rejected. Activities: zero or two related records rejected. `related_type` matches the set FK. | HLD 7.3 |
| T-DB-19 | **UUIDv7 (C1).** Generate 10,000 IDs with `util.uuid_v7()`, recording the clock before and after. For every ID: <br>• `get_byte(uuid_send(id), 6) >> 4 = 7` (version); <br>• `get_byte(uuid_send(id), 8) >> 6 = 2` (variant `10`); <br>• the first 48 bits, read as a big-endian integer, lie between the recorded times in milliseconds. <br>Across the IDs: all are unique; IDs from a later millisecond sort after earlier ones; `rand_a` and `rand_b` are not constant (at least 9,990 distinct `rand_b` values). The same checks run on IDs generated by the application. | 2.1.3 |
| T-DB-20 | **Column privileges (C2).** `information_schema.table_privileges` and `column_privileges` equal Section 2.5.5 exactly. Negative cases, each expecting "permission denied": <br>• `crm_app`: `INSERT` into `organizations`; `UPDATE` of `organizations.status`, `ai_monthly_token_limit` or `closure_due_at`; <br>• `crm_app` or `crm_worker`: `UPDATE` of `leads.erased_at`, `leads.ai_score`, `leads.ai_scored_at`, `contacts.erased_by`, `pipeline_stages.type` or `activities.source`; `INSERT` of a lead with `ai_score` or `erased_at`; <br>• `crm_platform`: `UPDATE` of `organizations`; <br>• **(v0.5)** every login role (`crm_migrate` without `SET ROLE`, `crm_app`, `crm_worker`, `crm_scheduler`, `crm_auth`, `crm_platform`): `SELECT`, `INSERT`, `UPDATE` or `DELETE` on `public.alembic_version`. | 2.5.5, 2.3.12 |
| T-DB-21 | **EXECUTE matrix (C3).** `has_function_privilege` for every login role and every `auth.*` and `sec.*` function equals Sections 2.5.4 and 2.5.6. In particular, `crm_app` cannot execute `claim_jobs`, `orgs_needing`, `enqueue_*`, `purge_organization`, `purge_platform_audit`, `purge_finished_jobs`, `apply_log_retention`, `rollup_health_metrics`, `apply_ai_score` or `issue_one_time_token`. `crm_scheduler` can execute exactly its three functions. Result signatures of cross-organization functions match an allow-list (IDs or counts only). The exceptions are `claim_jobs` and `sec.platform_org_overview()` (v0.6, X-5): the latter's non-count columns must be among the `organizations` columns granted to `crm_platform`, and its token count must equal `ai_usage.tokens_used` of the current UTC month. | 2.5.6 |
| T-DB-22 | **No privilege escalation (C6).** For every runtime login and each of `crm_owner`, `crm_tenant` and `crm_fn_*`: `SET ROLE` fails, and `pg_has_role(login, role, 'SET')` is false. `pg_has_role(login, crm_owner, 'MEMBER')` is false. | 2.5.1 |
| T-DB-23 | **Job binding.** Each job-bound function fails with a missing job, the wrong type, a job not running, an expired lease, or a job of another organization. | 2.5.6 |
| T-DB-24 | **Session creation (C8).** `auth.create_session` refuses: a failed attempt; an attempt older than 2 minutes; an already-consumed attempt; an attempt whose credential is not in `current_org_id()` / `current_user_id()`. `crm_auth` cannot execute it. `create_platform_session` refuses without a TOTP step in the last 2 minutes. | 2.5.4 |
| T-DB-25 | `sec.apply_ai_score` refuses a record of another lead, of another organization, or older than the current score; on success the lead's score equals the record's. | 2.5.6 (C2) |
| T-DB-26 | Enqueue functions refuse unlisted types, and a closure purge for an organization that is not due. Tenant `INSERT` of a `maintenance.*` or `platform.*` job is refused. | 2.3.11, 2.5.6 |
| T-DB-27 | **Keys and indexes (C7).** Every organization-owned table except `organizations` and `jobs` has `organization_id` as the first primary-key column. `public.alembic_version` is not organization-owned and is excluded by name (v0.5). Every index on such tables starts with `organization_id`, except the allow-list in Section 2.6.1. A tenant job with a dedupe key not prefixed by its organization is rejected. | 2.6.1 |
| T-DB-28 | **Organization functions.** `create_organization` creates `active` with the trial limit. Closure request and cancel are refused for a non-admin and in the wrong status, and write audit entries. `platform_set_org_status` allows only `active ↔ suspended`, refuses a closing organization, requires a reason and writes `platform_audit`. Limit and settings changes write `platform_audit`. | 2.5.6 |
| T-DB-29 | **Login race (C8).** With two connections: deactivating the user (and revoking sessions) while a login transaction holds its `FOR SHARE` lock waits for it to commit; afterwards the new session is revoked and the next request is refused. Suspending the organization after login makes the next request fail. | 2.5.4 |
| T-DB-30 | Token columns hold only 32-byte hashes (`octet_length(token_hash) = 32`); `password_hash` values start with `$argon2id$` (Section 2.3.2 checks). | 2.3.2 |
| T-DB-31 | **Grant ⇒ policy (v0.4).** For every table in `public`, `auth` and `platform`, every role holding a table or column privilege has, directly or through an inherited role, a policy for each granted command. Roles that lock rows also need an `UPDATE` policy. The test also runs each runtime login's documented read path (for example `crm_platform` listing organizations, `crm_platform` reading `platform_settings`) and expects rows, so a missing policy cannot pass silently. | 2.5.3 (v0.4) |
| T-DB-32 | **Ownership and object creation (v0.4).** <br>• Every relation in `public`, `auth` and `platform` is owned by `crm_owner`, including `public.alembic_version` (v0.5). <br>• Every function is owned by `crm_owner` (plain functions) or a `crm_fn_*` role (definer functions). <br>• Only `crm_owner` has `CREATE` on `public`, `auth`, `platform`, `util` and `sec`, and no runtime login, `crm_tenant` or `crm_fn_*` role has it. <br>• No materialized view exists. <br>• Every view has `security_invoker = true`. | 2.5.1 (v0.4) |
| T-DB-33 | **Migration version table (v0.5).** After all revisions are applied through the migration path (`crm_migrate`, then `SET ROLE crm_owner`): <br>• `public.alembic_version` exists, is owned by `crm_owner`, has `relrowsecurity` and `relforcerowsecurity`, and its only policy is `alembic_version__crm_owner__maintenance` `TO crm_owner`; <br>• as `crm_owner`, `alembic current` reports the head revision, so the read path works under `FORCE`; <br>• `has_table_privilege` is false for every login role, `crm_tenant` and every `crm_fn_*` role, for every privilege; <br>• `crm_migrate` without `SET ROLE` receives "permission denied", not an empty result; <br>• no `alembic_version` table exists in any other schema, and the application schemas are exactly `public`, `auth`, `platform`, `util` and `sec`; <br>• with the owner policy removed in a disposable test database, `env.py` stops instead of running revisions again (2.8.4, step 4). | 2.3.12, 2.8.4, D2-27 |
| T-DB-34 | **Account email state (v0.6, G3-7, G3-8).** <br>• Consuming an `email_verification` or `invitation` token sets `email_verified_at`, and `find_login_credential` then reports the account verified; consuming a `password_reset` token does not change it. <br>• `set_pending_email` (`crm_app`), `get_pending_email` and `issue_one_time_token` (`crm_worker`) refuse a user of another organization. <br>• `issue_one_time_token('email_change', …)` refuses when no pending email exists. <br>• Consuming the email-change token clears both pending columns. <br>• `auth.purge_expired` clears pending emails older than 2 days. <br>• No `jobs.payload` contains an email address. | 2.3.2, 2.5.4, 2.7.5 |

Section 1 isolation tests are extended by the visibility rules in R-3 (Section 2.15):

- **T-ISO-05:** a Sales Manager sees a task linked to a team member's lead, but not a standalone task assigned to a team member (until FC-1 is decided).
- **T-ISO-06:** an activity is visible only through its related record, never through any assignment.
- **T-ISO-07:** tasks on unassigned leads are visible to Managers and Executives.

## 2.10 Design Assumptions

| # | Assumption | Effect if wrong |
|---|---|---|
| A-1 | The managed PostgreSQL service allows custom NOLOGIN roles, role membership with `SET`/`INHERIT` options (PostgreSQL 16), `SECURITY DEFINER` functions owned by those roles, and the `pg_trgm` and `btree_gin` extensions. | Function-owner design must change (OQ-6). |
| A-2 | Import and export files are stored in S3-compatible object storage; the database stores only keys. | Section 2.3.7 changes. |
| A-3 | One primary database in one region, without read replicas, in v1. | Replicas would need the same roles and RLS; nothing else changes. |
| A-4 | Two-character searches that scan one organization's active rows stay within the 500 ms p95 at 100,000 leads. | Add per-column `text_pattern_ops` prefix indexes. To confirm in performance tests. |
| A-5 | Phone numbers are normalized to E.164 by the application (libphonenumber), with the organization's default country. | – |
| A-6 | An email-change confirmation link is valid for 24 hours (AUTH-13 states no duration; same as verification). | Change one constant. |
| A-7 | Finished jobs are kept 14 days. | Change one constant. |
| A-8 | Health metric buckets are kept 35 days (PLAT-08 shows 30 days). | Change one constant. |
| A-9 | An assistant answer is at most 20,000 characters. | Change one CHECK. |
| A-10 | An AI reservation without an outcome after 15 minutes is abandoned (all AI time limits are well below this). | Change one constant. |
| A-11 | Signed download links are valid 5 minutes. | Change one constant. |
| A-12 | Jobs are retried up to 5 attempts with a 5-minute lease. | Section 5 (background jobs) may tune these. |
| A-13 | The creation time embedded in UUIDv7 IDs is not sensitive. | Use UUIDv4 for any table where it is. |
| A-14 | The IP hashing key and the MFA encryption key live in the secret store, not in the database. | – |
| A-15 | Each container receives only its own database credentials: `api` gets `crm_app`, `crm_auth` and `crm_platform`; `worker` gets `crm_worker`; `scheduler` gets `crm_scheduler`; `migrate` gets `crm_migrate`. This is verified in Section 8 (deployment). | Without it, the identity split (AD-1) protects nothing. |
| A-16 | The provider's administrative role is used only by operators for bootstrap and emergencies, never by the application. | It is a trusted RLS-bypass path (Section 2.5.1). |
| A-17 | Password (Argon2id) and TOTP verification happen in the application; the database cannot verify them. | – (stated so no database enforcement is claimed) |

## 2.11 Open Questions and Unresolved Decisions

### 2.11.1 Open questions

| # | Question | Proposed answer | Blocks |
|---|---|---|---|
| OQ-1 | How is a Super Admin's password or MFA reset? The FRD has no flow for platform users. | Only through the CLI (PLAT-01), audited in `platform_audit`. | `auth` CLI functions |
| OQ-2 | *Replaced by PD-3 (Section 2.11.3), which lists every item outside AUD-20.* | – | – |
| OQ-3 | When a contact is the primary contact of an opportunity that has a customer, can the contact be moved to another customer? | No: the database rejects it, and the UI asks the user to change the opportunity first. | `fk_opportunities__contact_of_customer` |
| OQ-4 | How long are import and export metadata rows (counts, filters, file names) kept? | 12 months, like AI logs; the audit trail already records each import and export permanently. | Retention job; PD-3 |
| OQ-5 | Should IP addresses be stored? `login_attempts` needs a keyed hash for AUTH-05 (kept 24 h). Should `security_events` store the IP, and for how long? | Store the IP in `security_events` for 24 months for security investigations, if the data protection review agrees. | `security_events.ip_address` |
| OQ-6 | Which managed PostgreSQL service is used? Does it meet A-1, offer point-in-time recovery (HLD 7.7), and what exactly can its administrative role do (A-16)? | Choose a service that meets A-1 and document its admin role's rights. | Bootstrap script |
| OQ-7 | Does the 12-month conversation retention (AI-30) start at creation or at the last message? | Last message (`last_message_at`). | Retention function |
| OQ-8 | Can a Sales Manager exist without a team, for example between invitation and team creation? | Yes; until they have a team they see their own records and unassigned leads only. | `users` checks |
| OQ-9 | Is a single cascade delete fast enough for the largest organization's purge? | Measure in the performance test; batch per table if not. | `sec.purge_organization` |
| OQ-10 | When a lead leaves Lost, or an opportunity moves from Lost to Won, is the lost reason kept or cleared? OPP-12 only covers reopening to an Open stage. | Lead: kept (history is in the audit trail). Opportunity Lost → Won: cleared. | Service rules only; no CHECK added |

FRD open question 4 (the trial and default AI limits) remains open; `platform_settings` is seeded with placeholders until it is answered.

**Status (v0.6; approval authority updated in LLD v1.0):**

- **Approved with the proposed answer:** OQ-1, OQ-3, OQ-7, OQ-8, OQ-9 (measured in the performance test) and OQ-10. Each follows from an existing requirement or adds no feature.
- **OQ-5: approved with the safer default**, not the proposed answer. No IP address is stored in `security_events` in v1, so the column stays empty. `login_attempts` keeps only the keyed hash AUTH-05 needs. Storing IP addresses would need a new Project Owner decision, taken with PD-3.
- **OQ-4: decision request open** (Project Owner, together with PD-3). Interim: import and export metadata is kept; no job deletes it.
- **OQ-6: open.** An operations decision for Section 8 (Project Owner). It blocks running the bootstrap script outside local development, not the design.
- **FRD open question 4: open** (Project Owner). Placeholder limits are seeded.

### 2.11.2 Architecture decisions (decided by the Project Owner; the HLD is not edited here)

| # | Decision | Options | Recommendation | Effect on this section |
|---|---|---|---|---|
| AD-1 | **Split the runtime database identity.** HLD 6.2 says `crm_app` is used by the API and the worker. This design uses `crm_app` (API), `crm_worker` (worker) and `crm_scheduler` (scheduler), sharing tenant rights through the NOLOGIN role `crm_tenant`. | (a) Approve the split and amend HLD 6.2. (b) Keep one `crm_app`: the API identity can then execute the purge and maintenance functions, protected only by their job binding and checks (risk R-DB-1). | (a) | 2.5.1, 2.5.6, 2.8.1, T-DB-06, T-DB-21, T-DB-22, R-2, R-10 |
| AD-2 | **Who creates sessions.** HLD 6.2 describes `crm_auth` as the identity for "login and token lookups". This design has `crm_app` (and `crm_platform` for Super Admins) execute `auth.create_session` inside the status-check transaction (C8). | (a) Accept: `crm_auth` stays lookup-only. (b) Give `create_session` to `crm_auth`: the session would then be created outside the status-check transaction, with no database link between the two. | (a) | 2.5.4 |

**Risk R-DB-1** (only if AD-1 option b): a compromise of the API process could call `sec.purge_organization` for any due organization, or delete expired data early. The job binding (T-DB-23) still requires a matching running job created by the scheduler. Likelihood low, impact high.

**Status (LLD v1.0).** AD-1: option (a) approved by the Project Owner. The HLD 6.2 text has **not yet been amended**; until it is, HLD 6.2 and this section differ, and this section applies. The amendment is a document update, not a further approval. AD-2: option (a) approved by the Project Owner.

### 2.11.3 Product and privacy decisions (open; decided by the Project Owner)

| # | Question | Current design (FRD-literal) | Options |
|---|---|---|---|
| PD-1 | After erasure, should the lead's own score fields (`ai_score`, category, status) be reset? AUD-20 deletes only the score records. | Kept. The lead may show a score whose explanation is gone (AI-07). | Keep; or reset to Not scored (needs an FRD AUD-20 amendment). |
| PD-2 | AUD-20 says the fields are "replaced" with "Erased". Should a field that was empty also become "Erased"? | Empty fields stay empty. | Keep; or fill every listed field. |
| PD-3 | **Erasure scope beyond AUD-20 (blocker before go-live).** Not erased today: <br>• activity subjects; <br>• audit entries of the record's activities and tasks; <br>• tasks' titles and descriptions; <br>• opportunity and customer names that name the person; <br>• AI assistant messages (deleted after 12 months); <br>• AI tool-call parameters (12 months); <br>• import and export metadata (OQ-4). <br>Full list in Section 2.7.2. | FRD-literal: only the AUD-20 list. | Project Owner decision, after the applicable data protection laws are identified (BRD §15: still open; the Project Owner may take legal advice) → if extended, an FRD revision (FC-2), then a new `sec.erase_personal_data` version. |
| PD-4 | When a lead was converted, should erasing the lead (or the contact) also erase its counterpart? | No; each needs its own erasure. | Keep; or erase both together (FRD change). |
| PD-5 | TASK-07 lets a task's creator update it, but VIS-06 makes a task visible only through its related record or its assignee. Can a creator who is neither see the task? | VIS-06 applies: no. | Keep; or add "creator" to VIS-06 (FRD change). |
| PD-6 | May an erased lead or contact be edited afterwards, which could re-add personal data? | Not prevented by the database; the service allows the normal edit rules. | Make erased records read-only (service rule; database check possible). |
| PD-7 | A Viewer with team scope but no team "sees nothing" (VIS-05). Does that include a task assigned to them (VIS-06)? | VIS-06 assignment path applies: they see tasks assigned to them. | Keep; or VIS-05 overrides (FRD clarification). |

**Status (LLD v1.0).** PD-1 to PD-7 remain **open decision requests**, decided by the Project Owner. The "Current design" column is the interim default that implementation follows; it applies the FRD literally and adds no behaviour. PD-3 is still a go-live blocker: approving Section 2 does not decide it.

### 2.11.4 Proposed FRD changes (not applied; open, decided by the Project Owner)

| # | Change | Reason | If approved |
|---|---|---|---|
| FC-1 | **Team-wide task-assignee visibility.** Add to VIS-03 (and VIS-05 for team-scope Viewers): "…and tasks assigned to members of their team, even when the task has no related record or its related record is not visible." | VIS-02 defines "own" for tasks to include tasks assigned to the user. Read together with VIS-03, a Manager might be expected to see tasks assigned to team members. VIS-06 does not say so. The v0.2 refinement R-3 assumed it; it is withdrawn, and this design implements the narrower VIS-06 reading. | Add `OR task.assignee_id IN scope.owner_ids` to the task rule (R-3); no schema change (index exists). |
| FC-2 | Erasure scope extension | PD-3 | New erasure function version, tests, data inventory update |

**Status (LLD v1.0).** FC-1 and FC-2 remain open decision requests for the Project Owner. Until FC-1 is decided, the narrower VIS-06 reading (R-3) applies.

### 2.11.5 Naming inconsistencies (v0.5; resolved in v0.6)

Found while implementing the Section 2.1.2 naming convention in code (backend Step 3A). The code convention follows the 2.1.2 rules literally: `fk_%(table_name)s__%(column_0_N_name)s`, `uq_…` and `ix_…` likewise. Each name listed in Sections 2.3 and 2.6 will be given explicitly in the models, so the open items do not block model code, but each needs a decision before revision `0002`. **Approver:** the Project Owner (LLD v1.0; originally addressed to the Principal Database Architect and the Technical Lead).

| # | Inconsistency (exact) | Proposed decision (recommended) | Alternative | Effect |
|---|---|---|---|---|
| N-1 | **Composite foreign-key names.** 2.1.2 rule: `fk_<table>__<column(s)>`, example `fk_leads__owner_id`. Section 2.1.4 makes every reference between tenant rows the composite key `(organization_id, <x>_id)`, so applying the rule to all columns gives `fk_leads__organization_id_owner_id`, not the example. Section 2.3 also names some foreign keys by purpose rather than by column: `fk_opportunities__stage` on `(organization_id, stage_id, stage_type)`, `fk_opportunities__contact`, `fk_opportunities__contact_of_customer`, `fk_teams__manager_membership`. | Amend the rule to `fk_<table>__<referencing columns other than organization_id>`. The single-column `organization_id → organizations` key keeps `fk_<table>__organization_id`. A purpose name is allowed where the column list does not describe the rule, and is listed in Section 2.3. In code, a custom convention token leaves out `organization_id`, so `fk_leads__owner_id` is generated; purpose names are given explicitly. | Keep the rule literal (all columns): `fk_leads__organization_id_owner_id`. Change the 2.1.2 example, and rename the purpose-named keys in 2.3 to column names (for example `fk_opportunities__organization_id_stage_id_stage_type`). | **Recommended:** the 2.1.2 example and the 2.3 names stay valid; names are shorter; one custom token needs a unit test. **Alternative:** no custom code; every 2.3 foreign-key name changes, including references in OQ-3 and Section 2.12; longer names come closer to the 63-byte limit. |
| N-2 | **`teams` unique constraint.** The 2.1.2 example is `uq_teams__organization_id_name_normalized`. Section 2.3.1 defines the same constraint as `uq_teams__org_name (organization_id, name_normalized)`. The other unique constraints in 2.3 use the shortened form (`uq_teams__org_manager`, `uq_pipeline_stages__org_name`, `uq_contacts__org_customer_id`). | Section 2.3.1 is authoritative: `uq_teams__org_name`. Change the 2.1.2 example to it, and state in the rule that unique-constraint names abbreviate `organization_id` as `org`, may drop the `_normalized` suffix, and are always given explicitly. | 2.1.2 is authoritative: rename every unique constraint in 2.3 to the generated full-column form (for example `uq_teams__organization_id_name_normalized`, `uq_teams__organization_id_manager_id`). | **Recommended:** one example changes; names stay short; each unique constraint is named explicitly in code. **Alternative:** every unique name in 2.3 and 2.12 changes (Section 3 references none); generated names can be used. |
| N-3 | **Index names.** The 2.1.2 rule is `ix_<table>__<columns>[_<purpose>]`. Every index in Section 2.6.2 is hand-shortened and most carry a purpose (`ix_leads__org_owner_created_active`, `ix_leads__org_email_dup`, `ix_leads__search_trgm`, `ix_jobs__claimable`). Many are partial, expression or GIN indexes whose purpose a column list cannot express, so the generated form never matches the catalogue. Section 3 references two of them (`ix_contacts__org_email_dup`, `ix_contacts__org_phone_dup`). | State in 2.1.2 that every index is named explicitly with its Section 2.6.2 name, and that `<columns>` is an abbreviated list (`org` for `organization_id`). In code, `Column(index=True)` is not used; a unit test fails if any index in the metadata has a generated name, and T-DB-11 compares index names with Section 2.6.2. | Generate names for plain column indexes; name only partial, expression and GIN indexes explicitly. | **Recommended:** one naming source (2.6.2), checked by a test; Section 3 references stay valid. **Alternative:** two naming styles in one catalogue; generated names change whenever an index's columns change. |

**Resolution (v0.6, Project Owner Accepted).** The recommended option of each item is adopted, with one simplification: instead of the custom naming-convention token proposed for N-1, composite foreign keys are named explicitly.

- **N-1.** The rule is `fk_<table>__<referencing columns other than organization_id>`, and purpose names listed in Section 2.3 are allowed. Composite foreign keys are always named explicitly in the models: with their Section 2.3 name or, where 2.3 gives none, the name this rule gives (for example `fk_leads__owner_id`). Single-column foreign keys, including `fk_<table>__organization_id`, keep the generated name, which already follows the rule.
- **N-2.** Section 2.3 is authoritative (`uq_teams__org_name`), and the 2.1.2 example is changed to it. Unique constraints and unique indexes are always named explicitly. The two unnamed unique constraints of `auth.credentials` are named in 2.3.2.
- **N-3.** Every index is named explicitly with its Section 2.6.2 name. 2.6.2 now also lists the indexes defined with their table in Section 2.3.
- **Checks.** A backend unit test fails if any composite foreign key, unique constraint or index in the model metadata has a generated name; it is added with the first models (backend Step 3B). T-DB-11 compares the database with Sections 2.3 and 2.6.2. The naming convention in `g1crm.shared.db.base` stays as the fallback and needs no change.
- **Approval.** Approved by the Project Owner with Section 2 (LLD v1.0, 2026-12-11).

## 2.12 Traceability

| Source | Requirement | Design element |
|---|---|---|
| BRD §5, FRD BR-001, VIS-01 | Every record belongs to one organization; no cross-organization access | `organization_id` in every tenant PK (exceptions in 2.6.1); composite FKs (2.1.4); RLS (2.5.3); T-DB-02, T-DB-03, T-DB-27 |
| FRD VIS-02 to VIS-07 | Visibility by role, unassigned leads | Owner and unassigned indexes (2.6.2); `tasks/activities.related_owner_id` (2.3.6); separate task and activity rules (R-3); T-ISO-05 to T-ISO-07 |
| FRD VIS-11, AUTH-10 | Current role and status on each request | `auth.get_session` + RLS read of `users` and `organizations` (2.5.4); T-DB-29 |
| FRD VIS-12, HLD 6.6 | Jobs run with explicit organization and user | `jobs.organization_id`, `acting_user_id`; separate tenant transaction after claiming (2.5.6); System job scopes (R-7) |
| FRD §3.1–3.11 | Data model | Tables in 2.3 with FRD lengths and value sets |
| FRD §3.1, ORG-01, ORG-09 | Organization settings | Column-level `UPDATE` grant (2.5.5); T-DB-20 |
| FRD §3.2, §3.3 | Email unique across the platform | `uq_credentials__email` (2.3.2) |
| FRD §3.4, ORG-05 | Manager manages one team and is a member | `uq_teams__org_manager`, deferred manager-membership FK (2.3.1) |
| FRD §3.8, OPP-12 | Buyer required; contact belongs to customer; close fields | `ck_opportunities__*`, `fk_opportunities__contact_of_customer`, stage-type FK (2.3.5); T-DB-15 |
| FRD §3.9, OPP-01–03 | One Won and one Lost stage; removal rules; type fixed | Partial unique indexes; FK `NO ACTION`; no `UPDATE` grant on `type` (2.3.1, 2.5.5) |
| FRD §3.10, §3.11, HLD 7.3 | Tasks and activities link to one record | Four composite FKs + `num_nonnulls` checks (2.3.6); related FKs not updatable on activities; T-DB-18 |
| FRD LEAD-05, CUST-01, HLD 7.4 | Search | `search_text` + `btree_gin` trigram indexes (2.6.3) |
| FRD LEAD-07, CUST-04, D9 | Duplicate checks | Exact partial indexes on normalized email, phone, name, domain, excluding archived and erased rows (2.6.2) |
| FRD AUTH-02–09, AUTH-12, AUTH-13 | Tokens, lockout, sessions, MFA | `auth` tables and functions (2.3.2, 2.5.4); T-DB-24, T-DB-30 |
| FRD AUTH-04, AUTH-10 | Login checks status; inactive users refused | Two-step login with session creation in the status transaction (2.5.4); T-DB-24, T-DB-29 |
| FRD ORG-20, ORG-21 | Closure request and cancel | `sec.request_org_closure`, `sec.cancel_org_closure` (2.5.6, 2.7.3); T-DB-28 |
| FRD ORG-22, AUD-02, HLD 7.5 | Closure purge | Job-bound `sec.purge_organization`, `organization_closures`, cascade FKs (2.7.3); T-DB-13, T-DB-23 |
| FRD AUD-01–05, HLD 7.5 | Audit, append-only | `audit_entries`, `security_events`, SELECT/INSERT-only grants and policies (2.3.9); T-DB-04 |
| FRD AUD-10–13, BR-010 | Archive, no deletion | Archive columns, partial indexes, no `DELETE` grant (2.7.1); T-DB-08 |
| FRD AUD-20, AUD-21, HLD 7.5 | Erasure | `sec.erase_personal_data`, FRD-literal (2.5.6); data inventory (2.7.2); T-DB-12; PD-1 to PD-4, PD-6 |
| FRD BR-009, AI-26 | AI-generated data distinguishable | `activities.source` not updatable (2.5.5); `ck_activities__ai_draft_is_note` |
| FRD AI-04–07, AI-09 | Score record, category from score | `ai_score_records`, generated `category` / `ai_category`; lead score only via `sec.apply_ai_score` (2.3.4, 2.5.6); T-DB-25 |
| FRD AI-10, AI-11, AI-12 | Stuck, stale, limit-reached states | `ai_score_status`, `ai_scoring_started_at`, `ai_score_stale` (service-enforced, 2.5.5) |
| FRD AI-30, AI-38 | Private conversations, feedback | Restrictive RLS (2.5.3); `sec.ai_feedback_summary`; T-DB-14 |
| FRD AI-40–44 | AI logs without copied content; approval status unused | `ai_logs` IDs and field names only, `ck_ai_logs__approval_unused` (2.3.10); T-DB-16 |
| FRD AI-50–52 | Monthly token usage and limit | `ai_usage` with conditional reservation (2.3.10); quota changeable only by the platform function (2.5.6) |
| FRD IMP-01–07 | Import and export | `imports`, `exports`, file keys only (2.3.7) |
| FRD NOTIF-01–03 | Notifications | `notifications` without text (2.3.8) |
| FRD PLAT-02–08 | Platform console | `platform` schema; platform functions with audit for creation, status, quota and settings (2.5.6); `health_metrics`; `platform_audit` append-only; T-DB-28 |
| BRD §8 (AI), AR-1, AR-5, BR-005, BR-006 | Claude has no database access; no AI writes except scores | No AI role (T-DB-06); scoring exception through `LeadService` and `sec.apply_ai_score` (2.5.5) |
| BRD NFR retention, AUD-05, AI-43, NOTIF-01, PLAT-07 | Retention periods | Retention schedule (2.7.4) |
| HLD 6.2 | Database roles | 2.5.1; AD-1, AD-2 (unresolved) |
| HLD 6.3 | RLS rules | 2.5.2, 2.5.3 (RLS coverage for every table in `public`, `auth`, `platform`); bypass model (2.5.1); T-DB-01, T-DB-31, T-DB-32 |
| HLD 6.5, PLAT-06 | Platform separation | `platform` tables forced RLS with policies only for `crm_platform` and named function owners; no CRM table privileges for `crm_platform` (2.5.3); T-DB-09, T-DB-31 |
| HLD 6.4 | Pre-authentication lookups without bypassing RLS | `auth` functions reading only the `auth` schema (2.5.4) |
| HLD 7.1 | Conventions | 2.1 |
| HLD 7.7 | Migrations by `crm_migrate`, backward compatible | 2.8 |
| HLD 6.3, HLD 7.7 (v0.5) | Migration metadata isolated like every other table; migrations only through `crm_migrate` as `crm_owner` | `public.alembic_version`: forced RLS, owner-only policy, no grants (2.3.12); `SET ROLE crm_owner` in `env.py` before Alembic touches the table, empty-read stop, explicit `version_table_schema`, autogenerate exclusion (2.8.4); D2-27; T-DB-01, T-DB-11, T-DB-20, T-DB-32, T-DB-33 |
| FRD AUTH-02, AUTH-09, AUTH-13 (v0.6) | Email verified by verification or invitation; email change confirmed at the new address | `auth.consume_one_time_token` sets `email_verified_at`; `pending_email_*` columns, `auth.set_pending_email`, `auth.get_pending_email` (2.3.2, 2.5.4); T-DB-34 |
| FRD ORG-20, IMP-01 to IMP-05 (v0.6) | Full export at closure; import failure reasons and validation state | `exports.record_type` adds `task` and `activity` (closing organizations only); `imports.status` `validating`; `imports.failure_code` (2.3.7); T-DB-10 |
| HLD 7.1 (v0.6) | Consistent constraint and index names | Explicit names (2.1.2, 2.11.5); T-DB-11 |
| HLD 8.1, 8.2 | Job queue with `SKIP LOCKED`, AI fairness, scheduler | `sec.claim_jobs`, scheduler functions (2.5.6); T-DB-17, T-DB-26 |
| LLD §1.6, L1-2 | `related_owner_id` | `tasks`, `activities` (2.3.6); R-3 |

## 2.13 Security Review Checklist

Each item is a single checkable statement, with the test that checks it. "Organization-owned table" means every table in `public` except `public.alembic_version` (migration metadata, D2-27) and `jobs` rows whose organization is empty.

| # | Check | Exceptions (explicit) | Verified by |
|---|---|---|---|
| ☐ 1 | Every organization-owned table has RLS enabled **and forced**, a policy `TO crm_tenant` using `util.current_org_id()`, and the `crm_owner` maintenance policy. | `organizations` (policy on `id`); `jobs` (policy on nullable `organization_id`; tenant roles can neither see nor insert rows with an empty organization) | T-DB-01, T-DB-26 |
| ☐ 1a | Every table in `auth` and `platform` also has RLS enabled **and forced** and the `crm_owner` maintenance policy. `auth` tables have policies only for `crm_fn_auth`. `platform` tables have `USING (true)` policies only for `crm_platform` and the named function owners. | Not organization-owned: no organization predicate, by design (Section 2.5.3, RLS coverage) | T-DB-01, T-DB-09 |
| ☐ 1b | Every role holding a privilege on a table has a policy for each granted command (and an `UPDATE` policy if it locks rows). | – | T-DB-31 |
| ☐ 1c | **(v0.5)** `public.alembic_version` has RLS enabled **and forced**, exactly one policy (`alembic_version__crm_owner__maintenance`, `TO crm_owner`), no privilege for any other role, and owner `crm_owner`. Migrations reach it only through `SET ROLE crm_owner`; a read that returns no row stops the migration. | Not organization-owned: no `crm_tenant` policy, by design (2.3.12) | T-DB-01, T-DB-20, T-DB-32, T-DB-33 |
| ☐ 2 | `organization_id` is the first primary-key column. | `organizations` (PK `id`), `jobs` (PK `id`), `alembic_version` (PK `version_num`; not organization-owned, v0.5) | T-DB-27 |
| ☐ 3 | Every reference between tenant rows is a composite FK including `organization_id`. | `jobs.organization_id → organizations(id)` and the `organization_id` FKs themselves (single column by nature) | T-DB-03 |
| ☐ 4 | Every index on an organization-owned table starts with `organization_id`. | The allow-list in Section 2.6.1 (queue, aggregate and closure-due indexes) | T-DB-27 |
| ☐ 5 | No role has `SUPERUSER`, `BYPASSRLS` or `REPLICATION`; the role set equals Section 2.5.1. | The provider's administrative role, which is outside this design (A-16) | T-DB-06 |
| ☐ 6 | No runtime login owns an object, has `CREATE` on any schema, is a member of a predefined `pg_*` role, or can `SET ROLE` to `crm_owner`, `crm_tenant` or any `crm_fn_*` role. `crm_app` and `crm_worker` inherit only `crm_tenant`. | – | T-DB-06, T-DB-22, T-DB-32 |
| ☐ 6a | All relations are owned by `crm_owner`; `crm_fn_*` roles own only definer functions and keep no `CREATE` after migrations; no materialized view exists and every view is `security_invoker`. | – | T-DB-32 |
| ☐ 7 | The only identities able to bypass RLS are `crm_migrate` (via `crm_owner`) and the provider's administrative role. Neither credential is present in a runtime container. | – | T-DB-22 (database side); Section 8 deployment test (A-15) |
| ☐ 8 | The organization context is transaction-local; missing context returns no rows and fails inserts. | – | T-DB-02, T-DB-05 |
| ☐ 9 | No login role can `UPDATE` or `DELETE` `audit_entries` or `security_events`. | Only `sec.erase_personal_data` (audit `changes`) and `sec.apply_log_retention` (old security events), as function owners | T-DB-04, T-DB-21 |
| ☐ 10 | No login role can `DELETE` CRM records. | Erasure keeps rows; closure deletes by cascade | T-DB-08 |
| ☐ 11 | Table and column privileges equal Section 2.5.5. No login role can write `organizations.status`, closure columns, `ai_monthly_token_limit`, `erased_at/by`, `leads.ai_score/ai_scored_at`, `pipeline_stages.type`, `activities.source` or `ai_logs.approval_status`. | Changes only through the named functions | T-DB-20 |
| ☐ 12 | `EXECUTE` grants equal Sections 2.5.4 and 2.5.6. `crm_app` can execute no worker, scheduler or platform function. | – (depends on AD-1) | T-DB-21 |
| ☐ 13 | Every destructive or platform-wide function is job-bound. | `auth.purge_expired` (fixed expiry limits only) | T-DB-23 |
| ☐ 14 | Every `SECURITY DEFINER` function fixes `search_path`, is owned by a `crm_fn_*` role (never `crm_owner`), and `PUBLIC` cannot execute it. | – | T-DB-07 |
| ☐ 15 | `crm_auth` and `crm_scheduler` have no table privileges; `crm_platform` has none on CRM tables. | – | T-DB-09 |
| ☐ 16 | A session can be created only from a fresh, unconsumed, successful attempt whose credential matches the transaction's organization and user. | Password and TOTP checks themselves are application-enforced (A-17) | T-DB-24, T-DB-29 |
| ☐ 17 | Cross-organization functions return only IDs or counts. | `claim_jobs` returns job payloads, which contain IDs and options only (payload content is service-enforced). `sec.platform_org_overview()` also returns the organization name, created date and status, which `crm_platform` may already read (v0.6, X-5). | T-DB-21 (signature allow-list) |
| ☐ 18 | Erasure changes exactly the FRD AUD-20 items and records an `erase` entry without erased values. | Items outside AUD-20 are retained (Section 2.7.2, PD-3) | T-DB-12 |
| ☐ 19 | A lead's score always equals a stored score record of that lead; `approval_status` is always empty; no AI role exists. | Which module calls the scoring functions is service-enforced (import-linter C4–C6) | T-DB-25, T-DB-16, T-DB-06 |
| ☐ 20 | Conversations are private to their user at the database level. | Retention runs through `crm_fn_maint` | T-DB-14 |
| ☐ 21 | Token columns hold only 32-byte hashes; password columns hold only Argon2id strings; MFA secrets are ciphertext. | – | T-DB-30 |
| ☐ 22 | Notifications have no free-text column. | – | T-DB-11 (schema snapshot) |
| ☐ 23 | Every migration creates RLS, policies and grants in the same revision as its table. | – | T-DB-01 after each revision |
| ☐ 24 | UUIDv7 IDs have the correct version, variant and timestamp. | – | T-DB-19 |
| ☐ 25 | **(v0.6)** Every composite foreign key, unique constraint and index has the name listed in Section 2.3 or 2.6.2. | Alembic's `alembic_version_pkc` | T-DB-11 |
| ☐ 26 | **(v0.6)** A login email becomes verified only when a verification or invitation token is consumed. A pending new email is stored only in `auth.credentials`, never in a job payload. | – | T-DB-34 |

## 2.14 Decisions Requiring Approval

| # | Decision | Alternative rejected | Reason |
|---|---|---|---|
| D2-1 | Value sets are `text` + `CHECK`, not enum types (HLD 7.1 allows both). | PostgreSQL enums | Values can be removed; simpler migrations. |
| D2-2 | Tenant tables use the composite primary key `(organization_id, id)`. | `id` PK plus a unique `(organization_id, id)` | One index instead of two; every lookup includes the organization anyway. |
| D2-3 | UUIDv7 from `util.uuid_v7()` (explicit RFC 9562 fields), subject to T-DB-19; the application may also generate them. | UUIDv4; waiting for PostgreSQL 18 | Index locality; works on PostgreSQL 16. UUIDv4 is the fallback if T-DB-19 fails. |
| D2-4 | No role has `BYPASSRLS`. Cross-organization and controlled operations use NOLOGIN function-owner roles (`crm_fn_auth`, `_org`, `_score`, `_erasure`, `_queue`, `_purge`, `_maint`, `_platform`) with explicit policies. The owner's trusted bypass is made explicit as a `crm_owner` maintenance policy. | One privileged role with `BYPASSRLS` | Each function reaches only the rows and columns its policy allows; the trusted path is visible. |
| D2-5 | Auth functions read only the `auth` schema. Login creates the session through `crm_app` inside the transaction that reads user and organization status, and requires a fresh successful attempt. | Auth functions that read `users` and `organizations` | Keeps HLD 6.4 and links the status check to session creation (AD-2). |
| D2-6 | `auth.credentials` is the platform-wide email registry, created at invitation or signup. | Unique indexes on `users` and `platform_users` plus a cross-table check | One unique index enforces FRD §3.2 / §3.3, including pending invitations. |
| D2-7 | Erasure follows AUD-20 literally ("Erased" values). Derived copies (`phone_e164`, `email_normalized`, `search_text`) are cleared or recomputed, and erased rows are excluded from duplicate indexes and from the format checks. | v0.2: empty email and phone (withdrawn) | Matches FRD v1.2 without inventing a rule. |
| D2-8 | *Withdrawn.* Resetting the lead's score on erasure is now PD-1. | – | Not stated in FRD. |
| D2-9 | Conversations and messages have a restrictive per-user RLS policy using `app.user_id`. | Service-layer check only | AI-30 privacy holds even with a repository bug. |
| D2-10 | Closure deletes the `organizations` row (cascade) after copying the name and date to `platform.organization_closures`. | Keep the row with status `closed` | One statement removes everything; nothing can be forgotten when tables are added. |
| D2-11 | Notifications store no text. | Store a rendered message | No personal data to erase or retain. |
| D2-12 | Audit entries reference records by `record_type` + `record_id` without an FK. | FK per record type | An audit log must outlive deleted teams, stages and invitations. |
| D2-13 | Job status changes only through `sec` queue functions. Per-organization maintenance: the scheduler gets organization IDs from `sec.orgs_needing` and enqueues `maintenance.*` jobs, which the worker runs under RLS. | Cross-organization maintenance statements | Tenant data is always changed under RLS. |
| D2-14 | No login role has `DELETE` on CRM record tables. | Rely on the service layer | BR-010 enforced by the database. |
| D2-15 | `ai_logs` and `ai_log_tool_calls` are insert-only for tenant roles, except the request-completion columns; deletion only by the retention function. | Ordinary table | AI evidence cannot be changed by the application. |
| D2-16 | Email jobs carry no address or token; the worker issues the token at send time. | Encrypted payload | No secret stored outside `auth` hashes. |
| D2-17 | Search uses a generated `search_text` column with a `btree_gin` trigram index. | One trigram index per column | One index per table; organization filtered inside the index. |
| D2-18 | Organization status, AI quota and platform settings change only through `crm_platform` functions that also write the platform audit; status only `active ↔ suspended`. | Column `UPDATE` grants to `crm_platform` (v0.2) | Audit entry guaranteed (PLAT-07); closure cannot be bypassed. |
| D2-19 | Refresh token hashes are in a child table `auth.refresh_tokens`. | Hashes in the session row | Needed to detect reuse of an old token (AUTH-06). |
| D2-20 | Tables added beyond HLD 7.2: `auth.refresh_tokens`, `platform.health_metrics`, `platform.organization_closures`, `ai_log_tool_calls`. | – | Justified in 2.2. |
| D2-21 | Runtime identities `crm_app` (API), `crm_worker`, `crm_scheduler`, with tenant rights on the NOLOGIN group `crm_tenant`. **Depends on AD-1.** | One `crm_app` | The API cannot run platform-wide or destructive maintenance. |
| D2-22 | Organization creation and closure through `crm_fn_org` functions; `crm_tenant` has no `INSERT` on `organizations` and no `UPDATE` on status, closure or quota. | Column grants to the application | Platform-controlled fields cannot be changed by tenant code. |
| D2-23 | `leads.ai_score` / `ai_scored_at` set only by `sec.apply_ai_score` from a stored score record. | Ordinary column update | A lead score can never differ from a validated record. |
| D2-24 | Every `UPDATE` grant is a column list; identity, ownership, creation and erasure columns are never updatable. | Table-wide `UPDATE` | Smallest writable surface; testable (T-DB-20). |
| D2-25 | Destructive and platform-wide functions are bound to a running job of the right type. | Parameters only | A caller needs a scheduler-created job, not just `EXECUTE`. |
| D2-26 | `jobs` checks: platform type ⇔ empty organization; tenant dedupe keys prefixed with the organization. | Convention only | Platform jobs cannot be created by tenant code; dedupe keys cannot collide across organizations. |
| D2-27 | **(v0.5)** Alembic's version table stays in `public` as `public.alembic_version`, treated as migration metadata: RLS enabled and forced, one `crm_owner` maintenance policy, no grants to any other role, `version_table_schema = "public"` set explicitly. `migrations/env.py` runs `SET ROLE crm_owner` before Alembic reads or creates the table, and stops on an empty read (2.3.12, 2.8.4). | (a) A dedicated schema for migration metadata (a sixth schema). (b) Exempting the table from forced RLS. | No new schema. The table follows the rule that applies to every other table (forced RLS, explicit owner policy), and runtime roles can neither read nor change the schema version. |

### 2.14.1 Decision status (LLD v1.0)

The Project Owner is the sole approving authority (LLD v1.0). "Approved" means approved by the Project Owner on 2026-12-11 with Section 2. Items marked **Open** are not decided by that approval; each needs an explicit Project Owner decision. No external approval is required for any item.

| Item | Status | Interim behaviour or note | Outstanding action |
|---|---|---|---|
| D2-1 to D2-7, D2-9 to D2-20, D2-22 to D2-26 | Approved | – | – |
| D2-8 | Withdrawn (v0.3); now PD-1 | – | – |
| D2-21 | Approved | Depends on AD-1 (approved) | – |
| D2-27 | Approved | `env.py` steps 2 and 4 are implemented in a later backend step (2.8.4) | Implementation |
| AD-1 | Option (a) approved | HLD 6.2 still names one `crm_app` identity until amended | Amend the HLD 6.2 text (document update) |
| AD-2 | Option (a) approved | – | – |
| N-1 to N-3 | Approved (2.11.5) | – | – |
| G3-1, G3-3, G3-6 (Section 3 gaps) | Approved; applied in 2.3.7 and 2.5.5 | Task and activity exports only while closing (G3-1 scope as designed) | – |
| G3-7, G3-8 (Section 3 gaps) | Approved; applied in 2.3.2, 2.5.4 and 2.7.5 | – | – |
| X-5 (Section 3 observation) | Approved; applied in 2.5.6, 2.13 and T-DB-21 | – | – |
| OQ-1, OQ-3, OQ-5, OQ-7 to OQ-10 | Approved (2.11.1); OQ-5 with the safer default | No IP address stored | OQ-5 may be revisited by the Project Owner with PD-3 |
| OQ-4 | **Open** decision request | Metadata kept | Project Owner decision (with PD-3) |
| OQ-6 | **Open** | Blocks bootstrap outside local development | Project Owner operations decision (Section 8) |
| PD-1 to PD-7 | **Open** decision requests | Current design (FRD-literal) | Project Owner decision; PD-3 is a go-live blocker and depends on the applicable data protection laws (BRD §15) |
| FC-1, FC-2 | **Open** (proposed FRD changes) | FRD-literal reading | Project Owner decision |
| R-1 to R-10 | Approved; take precedence over Section 1 where they differ | Section 1 text not yet consolidated | Fold into Section 1 (document update) |
| FRD open question 4 | **Open** | Placeholder AI limits | Project Owner decision |

## 2.15 Proposed Refinements to Section 1 (consolidated)

Section 1 is **not edited**. These refinements are approved by the Project Owner with Section 2 (LLD v1.0) and take precedence over Section 1 where the two differ. They will be folded into Section 1 in its next consolidated version (Section 1.19). They replace the v0.2 list. R-3 is rewritten (C5), and R-5 to R-10 are new (C9).

| # | Section 1 item | Refinement |
|---|---|---|
| R-1 | §1.5 request sequence | `auth.get_session` (`crm_auth`) returns only the principal ID, organization ID and session state. Role, team and status are read in the tenant transaction under RLS by `UserDirectory`, before `ContextFactory` runs. Login follows Section 2.5.4. |
| R-2 | §1.10 `JobRunner`, scheduler | The runner (`crm_worker`) claims, completes and fails jobs only through `sec.claim_jobs`, `complete_job`, `fail_job` and `extend_lease`. The scheduler (`crm_scheduler`) has no ORM access to tables; it calls `sec.orgs_needing`, `enqueue_maintenance_job` and `enqueue_platform_job`. Depends on AD-1. |
| R-3 | §1.6 task visibility | Replace the single formula with separate rules (below). The v0.2 addition `assignee_id IN scope.owner_ids` is **withdrawn**; it becomes the proposed FRD change FC-1. |
| R-4 | §1.9 `UnitOfWork.begin` | Sets `app.user_id` as well as `app.org_id` (empty for System jobs). |
| R-5 | §1.9 `UnitOfWork.commit` | Event order is fixed (below). |
| R-6 | §1.2, §1.3, L1-1 reporting | Reporting boundary (below). |
| R-7 | §1.4 `ContextFactory.for_system_job`, §1.6 `SYSTEM → ORGANIZATION` | Least-privilege System job scopes (below). |
| R-8 | §1.4 `_guard`, L1-5 | The guard is not a security boundary (below). |
| R-9 | §1.8 `LeadService.record_ai_score`, ai module | AI score ownership (below). |
| R-10 | §1.2 `shared/db/engine.py`, §1.14 contracts | Each composition root uses its own database identity: `api` → `crm_app`, plus `crm_auth` (identity module) and `crm_platform` (platform module); `worker` → `crm_worker`; `scheduler` → `crm_scheduler`. A new import-linter contract stops `g1crm.api` from importing the worker-only `sec` wrappers (queue, purge, maintenance, `apply_ai_score`). |

**R-3: task and activity visibility (C5).** Following FRD VIS-02, VIS-03, VIS-04, VIS-05 and VIS-06, there are three separate paths:

```text
related_visible(type, owner) =                     -- visibility of the related record
      scope.kind == ORGANIZATION
   OR owner IN scope.owner_ids                     -- VIS-03 / VIS-04 / VIS-05 owners
   OR (scope.include_unassigned_leads AND type == 'lead' AND owner IS NULL)

task_visible(t) =
      scope.kind == ORGANIZATION
   OR (t.related_type IS NOT NULL AND related_visible(t.related_type, t.related_owner_id))  -- path 1: related record
   OR t.assignee_id == ctx.user_id                                                          -- path 2: assigned to me (VIS-02, VIS-06)

activity_visible(a) =
      related_visible(a.related_type, a.related_owner_id)        -- path 3: related record only (VIS-06)
```

- Activities are never visible through an assignment: they have no assignee, and `VisibilityScope.assignee_id` is not used for them.
- A standalone task (no related record) is visible to Org Admins, organization-scope Viewers and its assignee. That a Manager also sees standalone tasks assigned to team members is FC-1 (not adopted). Its creator is PD-5.
- A Viewer with scope `NONE` sees tasks assigned to them only if PD-7 confirms it.
- AUD-13 (open tasks on an archived record stay visible to the assignee) is covered by path 2.

**R-5: Unit of Work event order (C9).** `commit()` runs:

1. `flush()`: IDs, defaults and constraint errors appear before any handler runs.
2. Dispatch the collected events in publication order. Handlers run in the same transaction and context, and may change data and publish new events.
3. `flush()` again; if handlers published new events, repeat steps 2–3, at most 5 rounds (more raises an error, which catches event cycles).
4. `COMMIT`.

Any handler error rolls the whole transaction back. Jobs enqueued by handlers are rows in the same transaction, so they exist only if the change commits.

**R-6: reporting boundary (C9).**

- In v1, the reporting module owns no tables and no read model. It obtains every number from the modules' `metrics(ctx, period)` methods (L1-1).
- Each `metrics` method runs aggregate SQL on its own module's tables, applies the caller's `VisibilityScope`, and returns typed aggregates, never rows.
- Performance metrics take no AI score input (DASH-12, BR-012); a T-ARCH test checks that `SalesMetrics` and `TaskMetrics` have no AI fields.
- The "reporting read model" mentioned in L1-1 is a deferred option, not part of v1. If one is ever needed, it will be owned by reporting, fed only by published events (never by reading other modules' tables), and need its own LLD change and approval.

**R-7: least-privilege System job scopes (C9).** `SYSTEM → ORGANIZATION` scope for every job is replaced by a per-job-type declaration in `g1crm/worker/registry.py`:

| Job type | Context | Permissions (`ctx.require`) | Scope |
|---|---|---|---|
| `leads.score` | Acting user (Re-analyse) or System (form create) | `leads.read_scoring_input`, `leads.record_score`, `ai.score` | The one lead |
| `maintenance.stuck_scoring` | System | `leads.expire_scoring` | `OrgScope(SYSTEM_JOB)` on leads only |
| `maintenance.overdue_tasks` | System | `tasks.scan_overdue`, `notifications.create` | `OrgScope(SYSTEM_JOB)` on tasks |
| `maintenance.retention` | System | `notifications.purge`, `ai.apply_retention` | Own organization |
| `maintenance.expired_files` | System | `dataio.purge_files` | Own organization |
| `maintenance.abandoned_ai_reservations` | System | `ai.release_reservations` | Own organization |
| `dataio.import`, `dataio.export` | Acting user (current permissions, VIS-12) | As for the user | User's `VisibilityScope` |
| `email.send` | System | `identity.issue_token`, `organization.read_recipient` | One user |
| `platform.*` | No tenant context | Calls its one `sec` function only | – |

- A System context carries only its declared permissions, so a service called outside them refuses with `PermissionDenied`. T-ARCH-08 is extended to check each job type against its declaration.
- At the database level, `crm_worker` still has full tenant table rights: per-job least privilege is **service-enforced**, not database-enforced.

**R-8: the ContextFactory guard is not a security boundary (C9).**

- The private `_guard` token stops *accidental* construction of a `RequestContext`. Any code in the same process can import the token, so it cannot stop deliberate misuse.
- The controls that matter:
  1. Only `g1crm.api.deps` and `g1crm.worker.runner` may import `ContextFactory` (new import-linter contract, plus an AST test that no other module constructs a context).
  2. Identity comes only from a verified token or a job row, with permissions reloaded from the database (VIS-11).
  3. RLS isolates organizations in the database.
- L1-5's rationale will be reworded accordingly.

**R-9: AI score ownership (C9).**

| Data | Owning module | Written by | Database control |
|---|---|---|---|
| `ai_score_records` | ai | `AIScoringService`, after output validation (AI-06) | Insert-only for tenant roles; deleted only by erasure or closure |
| `leads.ai_score`, `ai_scored_at` | leads | `LeadService.record_ai_score(ctx, lead_id, score_record_id)`, which calls `sec.apply_ai_score`. The signature changes from passing a score summary to passing the record ID. | Not writable by any login role (2.5.5) |
| `leads.ai_score_status`, `ai_scoring_started_at`, `ai_score_stale` | leads | `LeadService.set_scoring_state` and lead updates (AI-11) | Column grant; service-enforced |
| Score history on the lead page | ai (read) | `AIScoringService.history(ctx, lead_id)` | – |

The ai module never updates `leads`, and the leads module never imports the ai repository. The erasure function deletes score records as a documented controlled operation (Section 2.5.6).

## 2.16 Approval

**Section:** 2 – Detailed Database Design (v0.6)  
**Status:** **Approved by the Project Owner** (sole approving authority) on 2026-12-11, subject to the open decision requests: PD-1 to PD-7, FC-1, FC-2, OQ-4, OQ-6 and FRD open question 4 (Section 2.14.1). These stay open until the Project Owner decides each one. External reviewer sign-offs are not applicable (LLD v1.0, "Approval Authority").

**Approval history**

| Date | Version | Authority | Decision |
|---|---|---|---|
| 2026-12-11 | Section 2 v0.6 (LLD v0.9) | Project Owner | Technical recommendations accepted (recorded then as "Project Owner Accepted") |
| 2026-12-11 | Section 2 v0.6 (LLD v1.0) | Project Owner, sole approving authority | **Approved**, subject to the open decision requests above |

| Role | Name | Decision | Date |
|---|---|---|---|
| Project Owner (sole approving authority) | – | **Approved (v0.6)**, subject to the open decision requests | 2026-12-11 |
| Principal Architect | – | Not applicable: no separate approver (v1.0) | – |
| Principal Database Architect / Database Owner | – | Not applicable: no separate approver (v1.0) | – |
| Technical Lead | – | Not applicable: no separate approver (v1.0) | – |
| Security Reviewer | – | Not applicable: no separate approver (v1.0) | – |
| Product Owner | – | Not applicable: no separate approver (v1.0); product decisions are taken by the Project Owner | – |
| Privacy / Legal | – | Not applicable: no separate approver (v1.0); PD-3 remains open | – |

---

# 3. API Contracts

**Scope:** The HTTP API of the `api` container. It covers conventions, formats, errors, authentication, tenant context, the endpoint catalogue, concurrency, rate limiting, acceptance tests and traceability.  
**Authority:** BRD v1.2, FRD v1.2 and HLD v1.1 are authoritative. This section uses the module boundaries and service interfaces of Section 1 and the database design of Section 2. Section 2 (v0.6) is approved by the Project Owner (LLD v1.0); if it changes, this section must be checked again. Where this section had to choose something the source documents leave open, the choice is listed in Section 3.13 (decisions requiring approval) or Section 3.14 (open questions and gaps). Nothing here changes a requirement.  
**Not in scope:** Python code, OpenAPI files and migrations. The OpenAPI document is generated from the routers (HLD 4.4). A CI contract test compares it with this section (T-API-50).  
**Sections 1 and 2 are not modified.** Changes this section needs in them are listed as proposals in Section 3.15.

## 3.0 Change Log

### 3.0.0 LLD v1.0: approval (no technical change)

Section 3 (v0.8) is **approved by the Project Owner**, the sole approving authority, on 2026-12-11, subject to the open decision requests in Section 3.13.1. External sign-offs in Section 3.16 are Not applicable. Only status and approval text changed (Authority line, 3.13 introduction and D3-20, D3-24, D3-36, D3-38 and D3-43 approval notes, 3.13.1, 3.14.1 "Still open", 3.14.3, 3.15 introduction, 3.15.2 heading, 3.15.3 status, 3.16). No endpoint, schema, error code, rate limit, security rule or test changed. Sections 3.0.1 to 3.0.3 below are history and are kept as written.

### 3.0.1 v0.8: finalization review (Project Owner acceptance)

Decisions the project owner accepted are recorded as **Project Owner Accepted** (Section 3.13.1). They are not approvals by the roles in Section 3.16, which stay pending. Where the FRD is silent on product behaviour, the decision request stays open and the current design is the interim default.

| # | Item | Change in v0.8 | Where |
|---|---|---|---|
| M1 | Decision status | D3-1 to D3-43, FC-3, OQ3-1 to OQ3-12, G3-1 to G3-9, R-11 to R-15 and X-1 to X-6 each have a recorded status and outstanding approval. | 3.13.1, 3.16 |
| M2 | D3-27 | Changed to the HLD 4.1 and 10.2 option: the API no longer reads the CSV header; the worker reads it and stores the suggested mapping. The deviation, and the Principal Architect approval it needed, are gone. Detail code `invalid_csv_header` is replaced by the import `failure_code` `unreadable_header`. | IMP-API-01, IMP-API-02, 3.4, 3.10.3, D3-27 |
| M3 | G3-1 | EXP-API-01 accepts `task` and `activity` while the organization is closing (ORG-20); otherwise 409 `invalid_state`. | 3.8.15 |
| M4 | G3-3, G3-6, OQ3-1 | `ImportView.failure_code`; IMP-API-02 sets `validating`. | 3.8.15 |
| M5 | G3-7, G3-8 | Verification and invitation tokens mark the email verified. The email-change address is stored as a pending email in `auth` and read by the email job. | AUTH-API-02, AUTH-API-10, AUTH-API-11, 3.7 |
| M6 | G3-2, G3-4, G3-5 | Closed with no Section 2 change. | 3.14.2 |
| M7 | R-13, R-14, X-5 | Applied in Section 2 v0.6. R-11, R-12, R-15, X-1 to X-4 and X-6 are Project Owner Accepted; folding them into Section 1 needs the Principal Architect. | 3.15 |
| M8 | Tests and traceability | T-API-66 to T-API-68 added; 3.12 rows for AUTH, ORG-20 and IMP updated. | 3.11, 3.12 |
| M9 | References | Section 3 now depends on Section 2 v0.6. | Authority, 3.16 |

Not changed: every endpoint, schema and test not named above. D3-20, D3-24, the partial-success part of D3-38, FC-3, OQ3-3 and OQ3-4 remain decision requests for the Product Owner.

### 3.0.2 v0.7: focused correction pass (Section 3 only)

| # | Finding in v0.6 | Correction | Where |
|---|---|---|---|
| L1 | G3-9 and K19 said that Section 2 gives `crm_platform` no function returning the PLAT-02 counts. That is wrong. Section 2.5.6 already defines `sec.platform_org_overview()`: <br>• owner `crm_fn_platform`; <br>• `EXECUTE` granted to `crm_platform`; <br>• returns ID, name, created date, status, user count and AI tokens this month (PLAT-02); <br>• Section 2.5.6 lists T-DB-09 for it, and T-DB-21 covers its `EXECUTE` grant and result signature. | G3-9 is **withdrawn**. K19 is marked as superseded. PLAT-API-01 reads the counts through `OrganizationPlatformPort.list_organizations`, which calls the existing function as `crm_platform`, and no longer returns `null`. `ai_monthly_token_limit` comes from the separate `crm_platform` column grant on `organizations` (Section 2.5.5), not from the function. No database function is added. | PLAT-API-01, PLAT-API-02, 3.12, T-API-65, 3.14.2, 3.16 |
| L2 | `PlatformOrgSummary` is also returned by PLAT-API-02 and by PLAT-API-05 to 07, and v0.6 did not say where those calls get their counts. | All `PlatformOrgSummary` responses use the same read, filtered to the one organization. `status_reason` comes from the column grant. | PLAT-API-02 |
| L3 | PLAT-API-01 filters by status and name and sorts, but the Section 1 signature `list_organizations(pctx, page)` has no filter or sort parameter. | Marked † and added to the R-11 changed signatures. | PLAT-API-01, 3.15.1 |
| L4 | LEAD-API-09 checked every lead before writing, but did not say what stops another transaction from changing a lead, the target user or the caller's own role or team between the check and the write. | The bulk action now runs in this order: <br>1. Lock the caller's and target user rows `FOR SHARE` and re-read them. <br>2. Lock the visible requested leads `FOR UPDATE` in ascending ID order. <br>3. Validate each lead while the locks are held. <br>4. Skip and report the invalid leads; update and audit the valid ones in the same transaction. <br>5. Roll back everything on an unexpected database error. <br>A general lock-order rule is added to 3.9.1. The partial-success behaviour stays pending with the Product Owner (D3-38); the context re-check is new pending decision D3-43. | LEAD-API-09, 3.4, 3.9.1, D3-38, D3-43, T-API-64 |
| L5 | v0.6 listed the target owner among the per-lead checks. The target owner rules (active, within the caller's assign scope, LEAD-04) are the same for every lead. | The target owner is checked once, under lock. If it fails, the whole request fails and nothing changes. This clarifies v0.6 and adds no business rule. | LEAD-API-09 |
| L6 | G3-1, G3-6, G3-7 and G3-8 did not state the exact database limitation, the affected service, the minimum change or the approver. G3-7 was also too narrow: no function in Section 2.5.4 sets `auth.credentials.email_verified_at` for **any** purpose, so ordinary email verification (AUTH-02, AUTH-API-02) is affected as well. Login (`find_login_credential` returns the verified flag) then refuses every user created by signup or invitation. | 3.14.2 rewritten for these gaps with: the limitation, affected API and service, minimum proposed Section 2 change, approver and status. All stay pending. | 3.14.2, AUTH-API-02, 3.7 |
| L7 | Cross-section review of the corrected areas found two points in Sections 1 and 2 that Section 3 cannot settle: <br>• checklist item 17 and T-DB-21 versus the columns `platform_org_overview` returns, and the undefined meaning of "AI tokens this month"; <br>• which database session `OrganizationPlatformPort` uses, given contract C8. | Recorded as X-5 and X-6. The cost of computing counts for every organization on each list call is OQ3-12. | 3.15.3, 3.14.1 |

**Checked in v0.7 with no further change needed:**

- `crm_tenant` holds column `UPDATE` grants on `leads` and `users`, and `UPDATE` policies on both (Section 2.5.3, "roles that lock rows"). The `FOR UPDATE` and `FOR SHARE` locks of L4 are therefore permitted under RLS, and RLS keeps them within the caller's organization.
- FRD LEAD-15 ("each change is checked and audited individually") is met by L4.
- HLD 6.5 (the platform module has no access to CRM tables) is met by L1. `crm_platform` reaches only counts, through a definer function, and reads no CRM table directly.
- PLAT-06 is unaffected.

**Not changed:**

- D3-1 to D3-42 stay pending. D3-38 is revised, not approved.
- D3-27 still requires the Principal Architect's approval.
- FC-3 stays pending with the Product Owner.
- Sections 1 and 2 are unchanged.

### 3.0.3 v0.6: technical correction pass (Section 3 only)

**The mandatory correction (K1)** fixes a contradiction about follow-up outcomes:

- In v0.5, T-API-41 expected `discarded` when the editor was closed, while 3.8.18 and OQ3-4 left the outcome empty.
- Now an outcome is recorded **only** when the user explicitly chooses one. This applies to Discarded too.
- Closing the editor, navigating away or closing the browser without a choice creates no activity and leaves the outcome empty.
- **This differs from the FRD §13.3 acceptance criterion** "Closing the editor without saving or copying logs the outcome as Discarded". It is therefore recorded as proposed FRD change **FC-3**, pending the Product Owner. The FRD is not changed.

**Cross-section review.** Section 3 was checked against Section 1 (interfaces and module layers), Section 2 (schema, grants, functions), BRD v1.2, FRD v1.2 and HLD v1.1. The corrections:

| # | Inconsistency in v0.5 | Correction | Where |
|---|---|---|---|
| K1 | T-API-41 contradicted 3.8.18 and OQ3-4 (above). | Explicit outcomes only; T-API-41 rewritten; T-API-56 (explicit Discarded) and T-API-57 (Save) added. `edit_percent` is required for `saved` and `copied` and optional for `discarded`; `activity_id` is accepted only for `saved`. | 3.8.18, T-API-41, T-API-56, T-API-57, OQ3-4, FC-3 |
| K2 | `LeadView.ai.latest` embedded the full score record, but the leads module cannot read `ai_score_records` (the ai module sits above leads, LLD §1.13). | `LeadView` keeps only the lead's own score fields. The full latest record comes from AISC-API-02 (`page_size=1`). | 3.8.7, 3.8.17 |
| K3 | `ContactView.converted_from_lead` needed the customers module to read leads (an upward dependency). | Removed. CUST-03 uses the new lead filter `converted_contact_id` and the combined timeline (ACT-API-01). | 3.8.7, 3.8.9 |
| K4 | Several endpoints needed a lower-layer module to read a higher-layer module: <br>• ownership counts and bulk reassignment (organization → CRM modules); <br>• stage removal moving opportunities (organization → sales); <br>• the currency lock (organization → leads, sales); <br>• the associated-lead check (sales → leads); <br>• contact duplicate checks against leads (customers → leads); <br>• AUD-11 (customers → sales). <br>The last two are also in Sections 1 and 2. | Mapped to a module that may depend on the others, or to a domain event. The remaining cases need dependency-inversion ports (**R-15**, Architect decision D3-36). Listed in 3.15.2. | USR-API-10, -11; STG-API-05; ORG-API-02; OPP-API-03/05; CON-API-02; CUST-API-07 |
| K5 | `CUST-API-06` returned counts of reassigned contacts and opportunities. CUST-07 runs through event handlers (LLD §1.9), which return nothing to the caller. | The counts were removed from the response. | 3.8.8 |
| K6 | Endpoints sent `expected_updated_at`, paging or filters that the Section 1 signatures lack: `assign`, `change_status`, `convert`, `AuditService.history`, `AIScoringService.history`, `pipeline_summary`, `my_tasks`. Several missing methods were not marked †. | Every needed method or signature change is marked † and listed in the R-11 traceability table. | 3.8, 3.15.1 |
| K7 | `LEAD-API-09` used a savepoint per lead, but the Unit of Work has no savepoints, and events from a rolled-back lead would still be dispatched (LLD §1.9, R-5). | Each lead is checked before any write; leads failing a check are skipped. An unexpected database error fails the whole batch (D3-38). | 3.8.7 |
| K8 | `PLAT-API-02` returned `closure_due_at`, a column `crm_platform` is not granted (Section 2.5.5). | Removed. | 3.8.21 |
| K9 | `PLAT-API-03` did not say which identity creates the default pipeline stages. `crm_platform` has no CRM table rights. | Stages are created in the same `crm_app` transaction as the first-admin invitation (Section 2.5.6), and re-created if missing by PLAT-API-04. | 3.8.21, 3.7 |
| K10 | A wrong *current* password on an authenticated request returned 401 `invalid_credentials`, which a client would treat as a lost session. | Now 422 `validation_failed` with detail `current_password_incorrect` (D3-37). | AUTH-API-11, ME-API-03, ORG-API-07 |
| K11 | The 422 codes used in the catalogue (for example `user_not_active`) were not defined in 3.4. | 3.4 now lists them as `details[].code` values under `validation_failed`. `question_too_broad` is listed as a stream-only code. | 3.4 |
| K12 | Export idempotency (3.9.2) said a repeat creates a second export, but 3.10.1 allows one queued export per user. | A repeat while the first is queued or building returns 429. | 3.9.2 |
| K13 | The one-AI-request-per-user check (D3-29) counted log rows with an empty outcome. A crashed request leaves its row empty for up to 15 minutes (A-10), which would block the user. Concurrent checks could also both pass. | Only rows started in the last 2 minutes count, and the check takes a per-user transaction advisory lock. | D3-29, 3.10.1 |
| K14 | `MeView.locale`: `users` has no locale column (Section 2), although `RequestContext.locale` exists (Section 1). | Removed from the API. The inconsistency between Sections 1 and 2 is recorded as X-4. | 3.8.1, 3.15.3 |
| K15 | `ORG-API-07` returned 202, but the closure request is synchronous (only the purge is later). It also did not say that non-admin sessions are ended. | 200; sessions ended (Section 2.7.3). | 3.8.3 |
| K16 | Accepting an invitation, confirming an email change, and the email-change notices need behaviour that Section 2 does not specify: <br>• which function marks the invited email verified; <br>• how the new address reaches the email job, whose payload may not hold personal data (2.3.11). | Recorded as gaps G3-7 and G3-8, with the public-flow identities stated in 3.7. | 3.7, 3.14.2 |
| K17 | Imports: after `PUT mapping` the status stays `uploaded`, so a client cannot tell "waiting for mapping" from "validation running". | The counts are cleared until validation ends, and the client polls. A `validating` status is gap G3-6. | IMP-API-02, 3.14.2 |
| K18 | Missing † marks and minor items: `CON-API-02`, task and activity archive and restore, `TASK-API-02/03`; archived-record handling not stated for every action; `StageView.opportunity_count` (organization cannot count opportunities); the CORS wording (same-origin deployment); refresh from two browser tabs could look like token reuse. | Marks added; a general archived rule added in 3.8.0; the count removed; CORS clarified (D3-40); multi-tab refresh recorded (OQ3-11). | 3.8, 3.10.2, 3.9.2 |
| K19 | `PLAT-API-01` returned `user_count` and `ai_tokens_this_month` (PLAT-02), but Section 2 gives `crm_platform` no grant or function that reads `users` or `ai_usage`. | Recorded as gap G3-9. The fields are `null` until it is resolved. **Superseded in v0.7 (L1):** the finding was wrong; `sec.platform_org_overview()` exists, G3-9 is withdrawn and the fields are returned. | 3.8.21, 3.14.2 |
| K20 | Endpoints without a named service method: platform settings, health, audit and `me`; the performance CSV; several notification, import and export actions. | Mapped to named methods, marked †, and listed in R-11. | 3.8, 3.15.1 |

**Not changed:**

- D3-1 to D3-35 stay **pending approval**. Some are only clarified (D3-17, D3-29); none is approved.
- D3-27 still requires the Principal Architect's approval.
- New decisions D3-36 to D3-42 are also pending.
- Sections 1 and 2 are unchanged. Their required changes are in 3.15.

## 3.1 Design Principles

| # | Principle | Source |
|---|---|---|
| A1 | **Identity and organization come only from the authenticated session.** No CRM endpoint accepts an organization ID or an acting-user ID in the path, query, body or headers. | FRD VIS-01, HLD 4.3 |
| A2 | **Request models are strict.** Unknown body fields and unknown query parameters are rejected with 422. A request carrying `organization_id`, `created_by`, `owner_at_close_id`, `ai_score`, `erased_at` or any other server-controlled field fails validation; it is never silently ignored. | VIS-01, LLD 2.5.5 |
| A3 | **Not visible means not found.** A record outside the caller's visibility returns 404 before any permission check. 403 is used only for a visible record the role may not act on. | VIS-08 |
| A4 | **Every referenced ID is resolved through the caller's scope**, whether it is in the path or the body. | VIS-10, HLD 5.2 |
| A5 | **Routers are thin.** A router validates the HTTP schema, obtains the context, calls one public service method with `ctx` and maps the result. Business rules live in services (LLD §1.8). | LLD P3, P5 |
| A6 | **One transaction per request.** Writes and their audit entries commit together (HLD 4.2). AI calls are made outside the request's tenant transaction, so a slow AI call never holds database locks. | HLD 4.2, AI-C5 |
| A7 | **State changes with business rules are separate action endpoints** (`assign`, `status`, `stage`, `convert`, `archive`, `restore`, `erase`). Each has its own permission, validation and audit action. `PATCH` changes plain fields only. | FRD §15, AUD-01 |
| A8 | **No AI write path.** No endpoint lets AI output change CRM data. The assistant endpoint runs only read-only tools. A follow-up draft is saved only by the user through the ordinary activities endpoint. | BR-005, BR-006, AI-C9, HLD 9.8 |
| A9 | **No personal data or secrets in URLs**, except the list search parameter `q` (Section 3.10.4). One-time tokens travel in request bodies. | HLD 10.4 |
| A10 | **Enumerated values are the database values** (`snake_case`, Section 2.1.7). The frontend owns display labels. | LLD 2.1.7 |

## 3.2 Versioning and URL Conventions

- **Base path:** `/api/v1`. Platform endpoints: `/api/v1/platform/...` (HLD 11).
- **Versioning:** major version in the path.
  - Within `v1`, only additive changes are made: new endpoints, new optional request fields, new response fields.
  - Clients must ignore response fields they do not know.
  - A new enumeration value in a response is announced in the release notes before it is used.
  - Removing or renaming a field, tightening validation, or changing a status code or a meaning needs `/api/v2`. Both versions are then served for at least one release, following the backward-compatibility rule of HLD 7.7.
- **Paths:**
  - plural nouns, lower case, words joined by hyphens (`/pipeline-stages`, `/audit-log`);
  - no trailing slash, and no automatic redirects;
  - record IDs are UUIDs.
  - A path ID that is not a valid UUID returns **404**, not 422, so a malformed and a hidden ID look the same (D3-5).
- **Actions:** `POST /{collection}/{id}/{action}`, for example `POST /leads/{id}/convert`.
- **JSON and query names:** `snake_case`.
- **Health probes** (`/healthz`, `/readyz`) are outside `/api` and contain no data. They are specified in Section 8.

## 3.3 Standard Request and Response Formats

### 3.3.1 Media types and size limits

| Use | Content type | Limit |
|---|---|---|
| Request bodies | `application/json; charset=utf-8` | 1 MB (larger than any valid body: the longest field, an activity body, is 10,000 characters) |
| CSV upload (`POST /imports` only) | `multipart/form-data` | 10 MB file (IMP-01); request limit 11 MB |
| Responses | `application/json`, `text/event-stream` (assistant), `text/csv` (report export) | – |
| Export and import files | Delivered only through short-lived signed links (HLD 6.6) | – |

Exceeding a limit returns 413 `payload_too_large`. Any other content type returns 415 `unsupported_media_type`.

### 3.3.2 Response envelope

Every successful JSON response has the same shape:

```json
{
  "data": { "...": "the resource, or an array for lists" },
  "meta": { "page": 1, "page_size": 25, "total_items": 132, "total_pages": 6 },
  "warnings": []
}
```

- `data` is always present. `meta` appears only on paged lists.
- `warnings` is always present and usually empty. It carries non-blocking warnings, for example possible duplicates (LEAD-07: "warnings, not errors", FRD §16).
- Status codes:
  - **200** for reads and synchronous actions;
  - **201** for creation;
  - **202** for accepted asynchronous work (scoring, imports, exports), with the resource and its status in `data`;
  - **204** for actions with nothing to return.

### 3.3.3 Data types

| Type | JSON form | Rule |
|---|---|---|
| ID | string, UUID | Generated by the server; never accepted in a create body |
| Timestamp | string, RFC 3339 in UTC with `Z` and microseconds, e.g. `2026-12-11T09:30:15.123456Z` | Microseconds are kept so `expected_updated_at` compares exactly (Section 3.9) |
| Date | string `YYYY-MM-DD` | Only `expected_close_date` and date-range filters |
| Money | string decimal, `^\d{1,12}(\.\d{1,2})?$`, e.g. `"12500.00"` | Never a JSON number, so no binary rounding. Always in the organization currency (FRD §3.1); responses do not repeat the currency. |
| Ratio | number between 0 and 1, or `null` | `null` when the denominator is zero (for example win rate with no closed deals) |
| Enumeration | string, Section 2.3 value | e.g. `cold_call`, `within_1_month` |
| Text | string | Leading and trailing white space is removed. An empty optional field becomes `null`. NUL and other control characters are rejected, except line feed and tab in multi-line fields (notes, requirements, descriptions, bodies). Lengths are counted in characters, as in FRD §3. |

**`PATCH` semantics.** A field left out is unchanged. A field sent as `null` is cleared, and this is allowed only for nullable fields. Required fields cannot be cleared (422).

### 3.3.4 Shared shapes

| Shape | Fields | Notes |
|---|---|---|
| `UserRef` | `id`, `full_name` | Embedded wherever a user is referenced (owner, assignee, actor) |
| `RecordLink` | `type` (`lead`, `customer`, `contact`, `opportunity`, `task`, `activity`, `import`, `export`), `id`, `label`, `visible`, `archived` | `label` is the record's display name. Following VIS-09, a linked record that the caller cannot see is still named, with `visible: false`, and it opens only if visible. |
| `Warning` | `code`, `message`, `details` | See `possible_duplicate` below |
| `Page meta` | `page`, `page_size`, `total_items`, `total_pages` | Section 3.6 |

**Duplicate warning (LEAD-07, CUST-04, D9):**

```json
{
  "code": "possible_duplicate",
  "message": "A record with the same email or phone already exists.",
  "details": {
    "visible_matches": [ { "type": "contact", "id": "…", "label": "Asha Rao", "visible": true, "archived": false, "matched_on": ["email"] } ],
    "hidden_match_count": 1
  }
}
```

Matches the caller cannot see are only counted. Their IDs, names and fields are never returned (D9).

## 3.4 Standard Error Response Format

All errors use the ERR-01 format of LLD §1.12:

```json
{
  "error": {
    "code": "validation_failed",
    "message": "Some fields are not valid.",
    "details": [ { "field": "body.email", "code": "invalid_email", "message": "Enter a valid email address." } ],
    "reference_id": "01J…"
  }
}
```

**Content rules:**

- `reference_id` is the request's correlation ID. It is also returned in the `X-Request-ID` header and written in the server log (ERR-01).
- `details[].field` is a path such as `body.contact.email` or `query.page`.
- Messages are fixed texts for each code. They never echo submitted values, so a response never reflects personal data or injected text back.
- No stack trace, SQL, internal path, class name or sensitive value is ever included (ERR-02).

**Status codes and error codes.** The status codes follow FRD §16. The codes marked **(new)** are proposed subclasses of the Section 1 hierarchy (R-12, Section 3.15).

| Status | Code | When |
|---|---|---|
| 422 | `validation_failed` | Schema or field validation failed, including unknown fields and unknown query parameters |
| 422 | `invalid_token` (new) | Verification, reset, invitation or email-change token unknown, used or expired. One code for all three cases. |
| 422 | `captcha_failed` (new) | CAPTCHA check failed (AUTH-01b) |
| 401 | `authentication_required` | Missing, invalid or expired access token; revoked or expired session; user deactivated; organization suspended, closed, or closing for a non-admin (VIS-11, AUTH-10) |
| 401 | `invalid_credentials` (new) | Login failed. The same code and message is used for an unknown email, a wrong password and a locked account (AUTH-04, AUTH-05; D3-9). |
| 401 | `invalid_mfa` (new) | Wrong or reused TOTP code, or expired MFA challenge |
| 401 | `invalid_refresh` (new) | Refresh token unknown, expired, or reused (reuse also revokes the session, AUTH-06) |
| 403 | `email_not_verified` (new) | Correct password but email not verified (AUTH-02). Returned only after the password is verified. |
| 403 | `account_inactive` (new) | Correct password, but the user or organization may not log in (AUTH-10, ORG-20) |
| 403 | `csrf_failed` (new) | Missing or wrong CSRF token on refresh or logout (HLD 10.1) |
| 403 | `permission_denied` | Role does not allow the action on a visible record, or wrong principal kind (a user on `/platform`, a Super Admin on a CRM route, PLAT-06) |
| 403 | `ai_disabled` | AI switched off for the organization (ORG-09) |
| 404 | `not_found` | Record does not exist, is not visible, or the path ID is malformed. A body ID that fails the scope check also returns 404, with `details[].field` naming the body field (VIS-10). |
| 409 | `conflict` and its subclasses | `stale_record` (UI-06), `invalid_transition` (Section 6.2, OPP-12), `duplicate_name`, and these new codes: <br>• `record_read_only`: converted lead, LEAD-14; <br>• `record_archived`; <br>• `last_org_admin`: ORG-03; <br>• `cannot_invite`: AUTH-09; <br>• `open_opportunities`: AUD-11; <br>• `protected_stage`: OPP-02; <br>• `team_not_empty`: ORG-05; <br>• `manages_team`; <br>• `currency_locked`: §3.1; <br>• `invalid_state`: import, export or closure in the wrong status; <br>• `answer_in_progress`; <br>• `outcome_already_recorded`; <br>• `context_changed` (v0.7, D3-43): the caller's role, status or team changed while a bulk action was being prepared. |
| 413 | `payload_too_large` | Body or file over the limit |
| 415 | `unsupported_media_type` | Wrong content type |
| 405 | `method_not_allowed` | Framework level |
| 429 | `rate_limited` | Rate limit exceeded (Section 3.10). Includes the `Retry-After` header. |
| 429 | `ai_limit_reached` | Monthly AI limit reached (AI-51) |
| 502 | `ai_invalid_response`, `ai_refused` | Invalid AI output after one retry (AI-C4), or refusal (HLD 9.3) |
| 503 | `ai_unavailable`, `external_service` | AI timeout, overload or 5xx (HLD 9.3); email or storage provider failure |
| 500 | `internal_error` | Unexpected error; `reference_id` only |

**Detail codes (v0.6, K11).** Where the catalogue shows "422 `<code>`" with a code not in the table above, the response is:

- top-level code `validation_failed`;
- that code in `details[].code`;
- `details[].field` naming the field concerned.

The detail codes are:

| Detail code | Meaning |
|---|---|
| `email_or_phone_required` | Neither email nor phone given |
| `linked_record_archived` | Linked customer or contact is archived (CUST-06) |
| `contact_not_of_customer` | Contact belongs to another customer (FRD §3.8) |
| `buyer_required` | Opportunity without customer or contact |
| `lost_reason_required` | Lost without a reason (LEAD-06, OPP-12) |
| `user_not_active` | Owner or assignee not active |
| `occurred_in_future` | Activity date in the future |
| `move_target_required` | Stage removal without a target |
| `confirmation_mismatch` | Erasure confirmation does not repeat the record ID |
| `export_too_large` | Export over 50,000 rows |
| `contact_in_use_by_opportunity` | Contact's customer change blocked (Section 2.3.5) |
| `current_password_incorrect` | Wrong current password on an authenticated request (D3-37) |

**Stream-only code.** `question_too_broad` appears only in an assistant `error` event (AIAS-API-01), when 10 tool calls or 60 seconds are reached (HLD 9.6).

**Order of checks for every request.** The order is fixed, so a response never reveals more than the earlier steps allow:

1. Rate limit.
2. Authentication.
3. Request context and principal kind.
4. Schema validation (422). This does not depend on stored data, so it reveals nothing.
5. Role-level permission for actions that need no record (403), for example a Viewer calling `POST /leads`.
6. Path record visibility (404).
7. Body ID visibility (404).
8. Record-level permission (403).
9. Concurrency check (`stale_record`, 409).
10. Business rules (409 or 422).

## 3.5 Authentication and Authorization

### 3.5.1 Tokens and cookies (HLD 10.1, FRD AUTH-06)

| Item | Design |
|---|---|
| Access token | JWT signed with HS256 using a key from the secret store; `kid` header for key rotation (D3-2). <br>Claims: `iss`, `aud` (`g1crm-api`), `sub` (principal ID), `sid` (session ID), `iat`, `exp` (15 minutes), `typ = "access"`. **No role, team, organization or kind claims** (VIS-11). <br>Sent as `Authorization: Bearer …`. The SPA keeps it in memory only. |
| Refresh token | Opaque, 256 random bits, stored only as a SHA-256 hash (`auth.refresh_tokens`). <br>Sent in the cookie `__Secure-g1_refresh` with `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth/refresh` and `Max-Age` of 7 days. For Super Admins, the session's 8-hour end is enforced by `auth.sessions.expires_at` (AUTH-12). |
| CSRF token | Cookie `__Host-g1_csrf` with `Secure; SameSite=Strict; Path=/`. It is readable by the SPA (not `HttpOnly`). Its value is an HMAC of the session ID under a server key. <br>`POST /auth/refresh` and `POST /auth/logout` require the header `X-CSRF-Token` to equal the cookie and to match the session (double-submit, bound to the session; HLD 10.1). Other endpoints use the bearer header, which a browser does not send across sites, so they need no CSRF token. |
| Page reload | The SPA calls `POST /auth/refresh` to obtain a new access token. |
| Token signature failure, expiry, unknown `kid` | 401 `authentication_required` |

### 3.5.2 Per-request authentication (LLD §1.5, Section 2.5.4, refinement R-1)

1. Verify the JWT signature, `aud`, `typ` and `exp`.
2. Call `auth.get_session(sid)` as `crm_auth`. The session must exist, be unrevoked and unexpired, and its principal must match `sub`.
3. **CRM routes** require principal kind `user`. The tenant transaction then opens as `crm_app` with `app.org_id` set to the session's organization and `app.user_id` set to the user. The user's role, team and status and the organization's status are read under RLS. The request is refused with 401 if:
   - the user is not `active`;
   - the organization is `suspended` or `closed`;
   - the organization is `closing` and the user is not an Org Admin (AUTH-10, ORG-20).
4. **Platform routes** require principal kind `platform_user`. The session must have `mfa_verified_at` set, and the platform user must be `active`. Otherwise the request gets 401, or 403 if the principal kind is wrong.
5. `ContextFactory` builds `RequestContext` or `PlatformContext`. Handlers receive only this context.

### 3.5.3 Public (unauthenticated) endpoints

These are the only routes without a session. They are listed in `g1crm/api/public_routes.py` and checked by T-ARCH-11:

- `POST /auth/signup`
- `POST /auth/verify-email` and `POST /auth/verify-email/resend`
- `POST /auth/login` and `POST /auth/mfa`
- `POST /auth/refresh` (cookie and CSRF token)
- `POST /auth/forgot-password` and `POST /auth/reset-password`
- `POST /auth/accept-invite`
- `POST /auth/change-email/confirm`

### 3.5.4 Authorization

Two checks run on every operation (HLD 5.1):

1. **Role permission.** Routers declare the `Permission` required (LLD §1.4) and call `ctx.require(...)`. The map follows FRD §4.1:

| FRD §4.1 action | Permission | Org Admin | Sales Manager | Sales Executive | Viewer |
|---|---|---|---|---|---|
| View records | (visibility only) | All | Team + unassigned leads | Own + unassigned leads | Viewer scope |
| Create leads, customers, contacts, opportunities | `record.create` | ✓ | ✓ | ✓ | – |
| Edit records | `record.edit` | All | Visible | Own | – |
| Assign or reassign | `record.assign` | Anyone | Within own team | Claim an unassigned lead | – |
| Convert leads | `lead.convert` | ✓ | Visible | Own | – |
| Archive and restore | `record.archive` | ✓ | Visible | – | – |
| Erase a person's data | `person.erase` | ✓ | – | – | – |
| Create tasks and activities | `record.create` | ✓ | On visible records | On visible records | – |
| Dashboard | (scope only) | Organization | Team | Self | Viewer scope |
| Sales performance report | `report.performance` | Organization | Team | – | – |
| Import and export CSV | `data.import`, `data.export` | ✓ | Team scope | – | – |
| AI lead scoring (re-analyse) | `ai.score` | ✓ | ✓ | Own leads | View scores only |
| AI follow-up | `ai.followup` | ✓ | ✓ | Own leads | – |
| AI assistant | `ai.assistant` | ✓ | ✓ | ✓ | ✓ |
| Users, teams, settings, AI switch, audit, AI usage and log, closure | `org.administer`, `audit.view` | ✓ | – | – | – |

2. **Record visibility and record-level rules.** These are applied by the service through `VisibilityPolicy` (LLD §1.6, refined by R-3). Examples: "Executive edits own records only" and "Manager assigns only within the team".

**Viewers** receive 403 on every write endpoint (BR-007). The exceptions are their own profile, password and email, notifications (mark as read), assistant questions and answer feedback, because these do not change CRM records (D3-12).

**Super Admins** are refused on every CRM route, and organization users on every `/platform` route, with 403 (PLAT-06).

## 3.6 Pagination, Sorting and Filtering

| Rule | Design |
|---|---|
| Pagination | Page-based (HLD 11). `page` is ≥ 1 (default 1). `page_size` is 1–100 (default 25, LEAD-05). A page past the end returns an empty `data` with correct `meta`, not 404. |
| Totals | `total_items` is an exact count under the same scope and filters. At the NFR scale (100,000 leads per organization) this is one indexed count. It is confirmed by the performance test (A-4 in Section 2; D3-7). |
| Sorting | `sort=<field>` ascending or `sort=-<field>` descending. One field per request, from the endpoint's allow-list. `id` is always added as the final tie-breaker so pages are stable. An unknown sort field returns 422. |
| Multi-value filters | Repeat the parameter, for example `status=new&status=contacted`. |
| Ranges | `<field>_from` and `<field>_to`, both inclusive. Date ranges (`YYYY-MM-DD`) are interpreted in the **user's time zone** (FRD D1). Timestamps are compared in UTC. |
| Unassigned | `owner_id=unassigned` selects unassigned leads (LEAD-05); it is valid only on lead lists. |
| Owner and other ID filters | Each ID must be visible to the caller. A user outside the caller's scope returns 404 (VIS-10, AI-32). |
| Text search | `q` is 2–100 characters, with start-of-word matching over the fields listed per endpoint (LEAD-05, Section 2.6.3). |
| Archived | `archived=exclude` (default) or `archived=only`. `only` requires `record.archive` (AUD-12: "shown to users who can restore them"); otherwise the request gets 403. |
| Unknown query parameters | 422 (A2) |

## 3.7 Organization and Tenant Context Handling

1. The organization of every CRM request is the organization of the authenticated session (Section 3.5.2). No CRM endpoint has an organization in its path, query or body. A2 makes any attempt fail with 422 (T-API-03).
2. The acting user is always `ctx.user_id`. The service sets `created_by`, `archived_by`, `converted_by`, `requested_by` and audit actors; clients cannot.
3. `UnitOfWork.begin` sets `app.org_id` and `app.user_id` with `set_config(…, true)` before any query (Section 2.5.2, R-4). RLS (Section 2.5.3) is therefore active for every statement of the request, independently of repository filters.
4. Every record ID in the path or body is resolved through the caller's scope with the owning module's `get_ref` before use (VIS-10, LLD §1.8). Records of another organization are invisible because of RLS and composite foreign keys (Section 2.1.4), and the response is 404.
5. **Platform endpoints** run as `crm_platform` with a `PlatformContext`. They never open a tenant transaction, except for the first-admin invitation of PLAT-03, which uses a `crm_app` transaction whose organization is the newly created organization (Section 2.5.6). A path organization ID on `/platform` names the **target** of a platform action. It gives no access to that organization's CRM tables, because `crm_platform` has no privilege on them (Section 2.5.5, T-DB-09).
6. **Pre-authentication endpoints** have no tenant context. They call only `auth.*` functions as `crm_auth`, except in these cases, each of which opens a `crm_app` transaction:
   - **Signup:** the context is the new organization's ID. The transaction creates the organization, the user, the credential and the default stages (Section 2.3.1).
   - **Login step 4:** the context comes from the credential row. The transaction reads status and creates the session (Section 2.5.4).
   - **Accept invitation (v0.6):** `auth.consume_one_time_token` (`crm_auth`) returns the user and organization. A `crm_app` transaction with that context then:
     - sets the password (`auth.set_password`);
     - updates `users.full_name`, `status = 'active'` and `activated_at`;
     - The email was already marked verified when the token was consumed (`auth.consume_one_time_token`, Section 2.5.4; G3-7 resolved in Section 2 v0.6).
   - **Confirm email change (v0.6):** the token is consumed (`crm_auth`, which returns the new email), then `auth.set_login_email` runs and `users.email` is updated in a `crm_app` transaction with the returned context. The link reached the new address through the pending email stored by `auth.set_pending_email` at request time and read by the email job with `auth.get_pending_email` (Section 2.5.4; G3-8 resolved in Section 2 v0.6).

   In both of the last two flows the token is consumed in a separate transaction before the `crm_app` step. If that second step fails, the token is spent, and the user must request a new link. This is accepted (D3-41).
7. **Jobs** enqueued by a request store `ctx.organization_id` and, where relevant, `ctx.user_id` (VIS-12, LLD §1.10).
8. **No shared caching.** Every API response carries `Cache-Control: no-store` and `Vary: Authorization`, so no proxy or browser cache can serve one user's response to another.

## 3.8 Endpoint Catalogue

### 3.8.0 How to read the catalogue

- Paths are relative to `/api/v1`.
- **Permission** names the FRD §4.1 rule. "Any user" means all four organization roles.
- **Request** and **Response** name a schema in this section; "Paged" marks lists using Section 3.6.
- **Service** gives the public service method called (LLD §1.8). Methods marked † are not yet declared in Section 1 and are proposed in R-11 (Section 3.15).
- **Errors** lists the endpoint-specific errors. These always apply as well:
  - 401 `authentication_required` (non-public routes);
  - 422 `validation_failed`;
  - 429 `rate_limited`;
  - 500 `internal_error`;
  - 404 `not_found` for every path ID.
- Field rules (lengths, value sets) are those of FRD §3 and Section 2.3, which the request schemas reproduce exactly. They are not repeated unless an endpoint adds a rule.
- **Archived records (v0.6, K18).** Every edit and action endpoint on an archived record returns 409 `record_archived` to users with `record.archive`, and 404 to everyone else (D3-20). The exceptions are `restore`, `erase` and the read endpoints.
- **Module layers (v0.6, K4).** The service named for each endpoint belongs to a module that may import every module it needs (LLD §1.13). Where that is impossible without an upward import, the endpoint names the port of R-15 (3.15.2).

### 3.8.1 Authentication and sessions (`/auth`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| AUTH-API-01 | `POST /auth/signup` | Create an organization, its Org Admin, credential and default stages; send verification email (`IdentityService.signup`†) | Public | `SignupRequest` | 202, `{"status": "accepted"}`. **Identical** whether or not the email exists (AUTH-01a). | §3.1 organization fields; `full_name` 2–100; password policy AUTH-03 (≥ 10, a letter and a digit); ISO country and currency; IANA time zone; `captcha_token` required | 422 `captcha_failed`; 429 (per IP, AUTH-01b) |
| AUTH-API-02 | `POST /auth/verify-email` | Consume a verification token (`IdentityService.verify_email`†). The function marks the email verified (Section 2.5.4; G3-7 resolved in Section 2 v0.6). | Public | `{token}` | 204 | Token is a 43-character base64url string | 422 `invalid_token` |
| AUTH-API-03 | `POST /auth/verify-email/resend` | Send a new verification link if the address belongs to an unverified account (AUTH-02) (`IdentityService.resend_verification`†) | Public | `{email, captcha_token}` | 202, identical in all cases | Email format | 429 |
| AUTH-API-04 | `POST /auth/login` | Verify credentials and status; create a session (Section 2.5.4) (`IdentityService.login`†) | Public | `{email, password}` | 200 `LoginResult`: <br>• organization user: `access_token`, `expires_in` (900), `user` (`MeView`), `organization` (`OrganizationSummary`); sets the refresh and CSRF cookies; <br>• Super Admin: `{mfa_required: true, mfa_token, expires_in: 120}`, with no session yet | Email ≤ 254 characters; password 1–256 characters (the length limit prevents hashing abuse) | 401 `invalid_credentials`; 403 `email_not_verified`; 403 `account_inactive`; 429 (per IP, AUTH-05) |
| AUTH-API-05 | `POST /auth/mfa` | Verify TOTP and create the Super Admin session (AUTH-12) (`IdentityService.verify_mfa`†) | Public | `{mfa_token, code}` | 200: `access_token`, `expires_in`, `platform_user` (`PlatformUserView`); sets cookies | `code` is 6 digits. `mfa_token` is a JWT (`typ = "mfa"`, 2 minutes) naming the successful login attempt. | 401 `invalid_mfa` (a wrong code also counts as a failed login attempt for AUTH-05, D3-10); 429 |
| AUTH-API-06 | `POST /auth/refresh` | Rotate the refresh token (AUTH-06) (`SessionService.refresh`†) | Public (refresh cookie and `X-CSRF-Token`) | none | 200: `access_token`, `expires_in`; rotated cookies | – | 401 `invalid_refresh` (reuse revokes the session); 401 `authentication_required` (user or organization no longer active; the session is revoked); 403 `csrf_failed` |
| AUTH-API-07 | `POST /auth/logout` | Revoke the current session (AUTH-07) (`SessionService.logout`†) | Any authenticated principal and `X-CSRF-Token` | none | 204; cookies cleared | – | 403 `csrf_failed` |
| AUTH-API-08 | `POST /auth/forgot-password` | Send a reset link if the account exists (AUTH-08) (`IdentityService.request_password_reset`†) | Public | `{email, captcha_token}` | 202, identical in all cases | Email format | 429 |
| AUTH-API-09 | `POST /auth/reset-password` | Set a new password; end all sessions (AUTH-08) (`IdentityService.reset_password`†) | Public | `{token, new_password}` | 204 | AUTH-03 | 422 `invalid_token` |
| AUTH-API-10 | `POST /auth/accept-invite` | Accept an invitation: set name and password, mark the email verified (AUTH-09; D3-13) (`IdentityService.accept_invitation`†; flow in 3.7) | Public | `{token, full_name, password}` | 204. The user then logs in. | `full_name` 2–100; AUTH-03 | 422 `invalid_token` (also when the invitation was cancelled or expired after 7 days) |
| AUTH-API-11 | `POST /auth/change-email` | Request an email change after password confirmation (AUTH-13) (`IdentityService.request_email_change`†) | Any user (Viewer included) | `{current_password, new_email}` | 202, identical whether or not the new email is registered (D3-14) | Email format; new email differs from the current one. The request stores the address with `auth.set_pending_email` and enqueues the confirmation, or the D3-14 notice if the address is registered; the job payload holds no address (G3-8 resolved in Section 2 v0.6). | 422 `current_password_incorrect` (D3-37); 429 |
| AUTH-API-12 | `POST /auth/change-email/confirm` | Apply the change; notify the old address (AUTH-13) (`IdentityService.confirm_email_change`†; flow in 3.7) | Public | `{token}` | 204 | – | 422 `invalid_token`; 409 `conflict` (the address was registered by someone else in the meantime) |

**Schemas:**

- `SignupRequest`: `organization {name, business_email, contact_number, default_country, currency, default_timezone}`, `admin {full_name, email, password}`, `captcha_token`.
- `MeView`: `id`, `full_name`, `email`, `role`, `team_id`, `timezone`, `permissions` (list of `Permission` values, used by the UI to hide actions, UI-01).
- `OrganizationSummary`: `id`, `name`, `currency`, `default_country`, `default_timezone`, `status`, `ai_enabled`.

**Login response rules.**

- `invalid_credentials` is returned after the dummy Argon2id check when no account exists, so response time does not reveal the account (Section 2.5.4).
- `email_not_verified` and `account_inactive` are returned only after a correct password. They reveal nothing to someone who does not know the password.
- Tokens issued in emails reach the SPA in the URL **fragment** (`#token=…`), which browsers never send to servers. The SPA then posts them in the body. Tokens therefore never appear in server or proxy logs.

### 3.8.2 Current user (profile)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| ME-API-01 | `GET /users/me` | Current user and permissions (`UserDirectory.get_user`) | Any user | – | `MeView` | – | – |
| ME-API-02 | `PATCH /users/me` | Change own name and time zone (AUTH-11) (`UserDirectory.update_profile`†) | Any user | `{full_name?, timezone?}` | `MeView` | 2–100 characters; IANA time zone | – |
| ME-API-03 | `POST /users/me/password` | Change password; end the user's other sessions (AUTH-11) (`IdentityService.change_password`†) | Any user | `{current_password, new_password}` | 204 | AUTH-03; new password differs from the current one | 422 `current_password_incorrect` (D3-37) |

### 3.8.3 Organization (`/organization`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| ORG-API-01 | `GET /organization` | Organization settings (`OrganizationService.settings`) | Any user | – | `OrganizationView`. Org Admins get every field; other roles get `OrganizationSummary` (D3-15). | – | – |
| ORG-API-02 | `PATCH /organization` | Edit settings (ORG-01) (`OrganizationService.update_settings`) | Org Admin | `{name?, business_email?, contact_number?, default_country?, default_timezone?, viewer_scope?, currency?, expected_updated_at}` | `OrganizationView` | §3.1 rules. Currency only while there are no opportunities and no lead budgets (checked under the organization row lock). The organization module cannot read leads or opportunities itself, so it asks through the `CurrencyUsagePort` of R-15 (K4). | 403; 409 `currency_locked`; 409 `stale_record` |
| ORG-API-03 | `GET /organization/ai-settings` | AI switch and ideal customer profile (`OrganizationService.settings`) | Org Admin | – | `{ai_enabled, ideal_customer_profile, updated_at}` | – | 403 |
| ORG-API-04 | `PATCH /organization/ai-settings` | Switch AI on or off (ORG-09); edit the profile (ORG-10) (`OrganizationService.set_ai_enabled`, `OrganizationService.update_settings`) | Org Admin | `{ai_enabled?, ideal_customer_profile?, expected_updated_at}` | as ORG-API-03 | Profile ≤ 2,000 characters | 403; 409 `stale_record` |
| ORG-API-05 | `GET /organization/ai-usage` | AI usage for the current and previous month (ORG-07) (`AIUsageService.usage`, called once per month) | Org Admin | `month` (`YYYY-MM`, optional; only the current or previous month) | `AIUsageView[]` | – | 403 |
| ORG-API-06 | `GET /organization/closure` | Closure state (`OrganizationService.closure_state`†) | Org Admin | – | `ClosureView` `{status, closure_requested_at, closure_requested_by: UserRef, closure_due_at}` | – | 403 |
| ORG-API-07 | `POST /organization/closure` | Request closure (ORG-20) (`OrganizationService.request_closure`). Non-admin sessions are ended in the same transaction (`OrganizationClosureRequested` → identity handler, Section 2.7.3). | Org Admin | `{password}` | 200 `ClosureView` (v0.6: synchronous; only the purge is later) | Password re-entry verified (Argon2id) | 422 `current_password_incorrect` (D3-37); 403; 409 `invalid_state` (not active) |
| ORG-API-08 | `DELETE /organization/closure` | Cancel closure within 30 days (ORG-21) (`OrganizationService.cancel_closure`) | Org Admin | – | 200 `ClosureView` | – | 403; 409 `invalid_state` (not closing, or already due) |

**Response schemas:**

- `OrganizationView`: the §3.1 fields, plus `ai_monthly_token_limit` (read-only), `status`, `status_reason` and `updated_at`. `status`, `status_reason` and `ai_monthly_token_limit` cannot be sent in a request.
- `AIUsageView`: `month`, `tokens_used`, `tokens_reserved`, `limit` (the current limit; past limits are not stored), `percent_used`, `requests`, `errors`.

**AI data disclosure.** The ORG-12 text stating which data each AI feature sends is static, versioned frontend content shown on the AI settings page; no endpoint serves it.

### 3.8.4 Users (`/users`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| USR-API-01 | `GET /users` | User directory (`UserDirectory.list_users`†) | Any user (D3-16) | Filters: `role`, `status`, `team_id`, `q` (name or email; Org Admin only). Sort: `full_name` (default), `created_at`, `role`. | Paged. <br>• Org Admin: `UserView` for all users. <br>• Other roles: `UserSummary` for users in their visibility scope (Manager: team; Executive: self; Viewer: scope), active users only. | – | 403 (`q` or `status` used by a non-admin) |
| USR-API-02 | `GET /users/{id}` | One user (`UserDirectory.get_user`) | Org Admin; others for users in scope | – | `UserView` or `UserSummary` | – | – |
| USR-API-03 | `GET /users/assignable` | Users the caller may assign records or tasks to (LEAD-04, TASK-02) (`UserDirectory.assignable_users`) | Any user with `record.assign` or `record.create` | `purpose` = `record` or `task` | `UserSummary[]` (active users only) | – | 403 (Viewer) |
| USR-API-04 | `POST /users/invite` | Invite a user (ORG-02, AUTH-09) (`UserDirectory.invite`†) | Org Admin | `{email, full_name, role, team_id?}` | 201 `UserView` (`status: invited`) | Role in the four organization roles (ORG-08); team rules of §3.2; `full_name` is provisional and the invitee may change it (G3-2) | 403; 409 `cannot_invite` (email registered anywhere on the platform; no reason given) |
| USR-API-05 | `POST /users/{id}/invitation/resend` | Resend an invitation; new 7-day token (`UserDirectory.resend_invitation`†) | Org Admin | – | 202 | User status is `invited` | 403; 409 `invalid_state` |
| USR-API-06 | `DELETE /users/{id}/invitation` | Cancel an invitation; deletes the invited user and credential (`UserDirectory.cancel_invitation`†) | Org Admin | – | 204 | User status is `invited` | 403; 409 `invalid_state` |
| USR-API-07 | `PATCH /users/{id}` | Update name, role, team, time zone (ORG-02) (`UserDirectory.update_user`†) | Org Admin | `{full_name?, role?, team_id?, timezone?, expected_updated_at}` | `UserView` | ORG-08 roles; Org Admins have no team; a Sales Manager's team is the team they manage | 403; 409 `last_org_admin` (ORG-03); 409 `manages_team` (role change or team move of a team's manager); 409 `stale_record` |
| USR-API-08 | `POST /users/{id}/deactivate` | Deactivate; revoke sessions through `UserDeactivated` (ORG-02, ORG-04) (`UserDirectory.deactivate`†) | Org Admin | `{expected_updated_at}` | `UserView` | Not self if self is the last active Org Admin | 403; 409 `last_org_admin`; 409 `stale_record` |
| USR-API-09 | `POST /users/{id}/reactivate` | Reactivate (`UserDirectory.reactivate`†) | Org Admin | `{expected_updated_at}` | `UserView` | Status is `deactivated` | 403; 409 `invalid_state` |
| USR-API-10 | `GET /users/{id}/ownership` | Counts of records and open tasks the user owns (ORG-04) (`ReportingService.ownership_summary`†). v0.6, K4: reporting may read every CRM module; organization may not. | Org Admin | – | `{leads, customers, contacts, open_opportunities, open_tasks}` | – | 403 |
| USR-API-11 | `POST /users/{id}/reassign-records` | Bulk-reassign the user's records to another active user (ORG-04) (`UserDirectory.request_reassignment`†). v0.6, K4: it publishes `UserRecordsReassignmentRequested`; the handlers in leads, customers, sales and work move their own records in the same transaction (LLD §1.9). | Org Admin | `{to_user_id, record_types: [lead, customer, contact, opportunity, task]}` | 204. The client reloads USR-API-10 for the new counts; handlers return no counts. | Target is active and different from the source; each change is audited and notified (NOTIF-02) | 403; 404 (target); 422 `user_not_active` |
| USR-API-12 | `DELETE /users/{id}/sessions` | End all sessions of a user (ORG-11) (`SessionService.revoke_all`†) | Org Admin | – | 204 | – | 403 |

**Schemas and rules:**

- `UserView`: `id`, `full_name`, `email`, `role`, `team_id`, `timezone`, `status`, `invited_by: UserRef`, `activated_at`, `deactivated_at`, `created_at`, `updated_at`.
- `UserSummary`: `id`, `full_name`, `role`, `team_id`.
- **USR-API-11 is synchronous** (D3-17, pending). v0.6 clarification: it runs as **one** request transaction in which each module's event handler moves its own records. Event handlers share the request transaction (LLD §1.9), so the earlier "one transaction per record type" was not possible. For `opportunity` it moves open opportunities only, because won and lost deals keep `owner_at_close` (FRD D2). For `task` it moves tasks assigned to the user that are Pending or In Progress.

### 3.8.5 Teams (`/teams`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| TEAM-API-01 | `GET /teams` | List teams (`TeamService.list`†) | Any user (D3-16) | Sort: `name` | `TeamView[]` (fewer than 1,000 per organization, so not paged; D3-18) | – | – |
| TEAM-API-02 | `GET /teams/{id}` | Team with members (`TeamService.get`†) | Org Admin; others for their own team | – | `TeamDetail` (`TeamView` + `members: UserSummary[]`) | – | – |
| TEAM-API-03 | `POST /teams` | Create a team (ORG-05) (`TeamService.create`†) | Org Admin | `{name, manager_id}` | 201 `TeamView` | Name 2–60, unique in the organization (case-insensitive); the manager is an active Sales Manager without a team. The manager's `team_id` is set in the same transaction (Section 2.3.1). | 403; 404 (manager); 409 `duplicate_name`; 409 `manages_team` |
| TEAM-API-04 | `PATCH /teams/{id}` | Rename (ORG-05) (`TeamService.rename`†) | Org Admin | `{name, expected_updated_at}` | `TeamView` | As above | 403; 409 `duplicate_name`; 409 `stale_record` |
| TEAM-API-05 | `DELETE /teams/{id}` | Delete a team with no members other than its manager (ORG-05) (`TeamService.delete`†) | Org Admin | – | 204 | The manager's `team_id` is cleared in the same transaction | 403; 409 `team_not_empty` |

- `TeamView`: `id`, `name`, `manager: UserRef`, `member_count`, `created_at`, `updated_at`.
- Membership is changed with `PATCH /users/{id}` (`team_id`).
- Changing a team's manager is not an FRD v1 function, so no endpoint exists for it (OQ3-6).

### 3.8.6 Pipeline stages (`/organization/pipeline-stages`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| STG-API-01 | `GET /organization/pipeline-stages` | Stages in order (`PipelineService.list_stages`†) | Any user | – | `StageView[]` | – | – |
| STG-API-02 | `POST /organization/pipeline-stages` | Add an Open stage (OPP-02) (`PipelineService.add_stage`†) | Org Admin | `{name, position?}` | 201 `StageView` | Name 1–40, unique (case-insensitive). The type is always `open`. If `position` is left out, the stage is placed before Won. | 403; 409 `duplicate_name` |
| STG-API-03 | `PATCH /organization/pipeline-stages/{id}` | Rename, Won and Lost too (`PipelineService.rename_stage`†) | Org Admin | `{name, expected_updated_at}` | `StageView` | As above; `type` cannot be sent | 403; 409 `duplicate_name`; 409 `stale_record` |
| STG-API-04 | `PUT /organization/pipeline-stages/order` | Reorder all stages (ORG-06) (`PipelineService.reorder_stages`†) | Org Admin | `{stage_ids: [...]}` | `StageView[]` | Must list every stage of the organization exactly once (positions are swapped in one transaction, Section 2.3.1) | 403; 422 |
| STG-API-05 | `DELETE /organization/pipeline-stages/{id}` | Remove an Open stage, moving its opportunities (OPP-03) (`OpportunityService.remove_stage`†). v0.6, K4: this lives in sales, which moves the opportunities and then calls `PipelineService.remove_stage`†; organization cannot move opportunities itself. | Org Admin | Query `move_to_stage_id` (required if the stage holds any opportunity, archived ones included) | 204 | The target is a different **Open** stage (D3-19). Each moved opportunity gets an audit `stage_change` entry (OPP-14). | 403; 404 (target); 409 `protected_stage` (Won or Lost, OPP-02); 422 `move_target_required` |

`StageView`: `id`, `name`, `position`, `type`, `updated_at`.

v0.6: `opportunity_count` was removed, because the organization module cannot count opportunities (K4). Per-stage counts come from OPP-API-02. A removal request that needs a target and has none gets 422.

### 3.8.7 Leads (`/leads`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| LEAD-API-01 | `GET /leads` | List and search (LEAD-05) (`LeadService.list`) | Any user (visibility) | `LeadFilter`. Sort: `name`, `created_at` (default `-created_at`), `status`, `ai_score`, `owner`. | Paged `LeadSummary` | Section 3.6; `score_min ≤ score_max`, each 0–100 | 403 (`archived=only` without `record.archive`); 404 (owner or customer filter not visible) |
| LEAD-API-02 | `POST /leads/duplicate-check` | Check for possible duplicates before saving (LEAD-07) (`LeadService.check_duplicates`) | `record.create` or `record.edit` | `{email?, phone?, exclude_lead_id?}` | `{warnings: [possible_duplicate]}` | At least one of email or phone. POST, so personal data stays out of URLs. | 403 |
| LEAD-API-03 | `POST /leads` | Create (LEAD-01) and request scoring (AI-01) (`LeadService.create`) | `record.create` | `LeadCreate` | 201 `LeadView`, plus `warnings` (possible duplicates) | FRD §3.5. Email or phone required. Phone normalized with the organization country (FRD D6). Customer visible and not archived (LEAD-09, CUST-06). `owner_id` may be sent only by an Org Admin (any active user, or `null` for unassigned); for other roles the owner is the creator. | 403 (`owner_id` sent by a non-admin); 404 (customer, owner); 422 `linked_record_archived`; 422 `email_or_phone_required` |
| LEAD-API-04 | `GET /leads/{id}` | Lead detail with score summary (LEAD-02). The full AI panel (AI-07) comes from AISC-API-02 (K2). (`LeadService.get`) | Any user (visibility) | – | `LeadView` | Archived leads are returned only to users with `record.archive` (D3-20) | – |
| LEAD-API-05 | `PATCH /leads/{id}` | Edit fields (LEAD-03) (`LeadService.update`) | `record.edit` | `LeadUpdate` + `expected_updated_at` | `LeadView` + `warnings` | As create. A change to any AI-03 field sets `ai_score_stale` (AI-11). | 403; 404 (customer); 409 `record_read_only` (converted); 409 `record_archived` (D3-20); 409 `stale_record` |
| LEAD-API-06 | `POST /leads/{id}/assign` | Assign, reassign, claim (LEAD-04) (`LeadService.assign`†: needs an `expected_updated_at` parameter, R-11) | `record.assign` (Executive: claim only) | `{owner_id: uuid or null, expected_updated_at}` | `LeadView` | <br>• Org Admin: any active user, or `null`. <br>• Manager: self or a team member. <br>• Executive: only `owner_id = self` on an unassigned lead. <br>Unassigning (`null`) is Org Admin only (D3-21). The new owner is notified unless they assigned it themselves (NOTIF-02). | 403; 404 (owner outside scope); 409 `record_read_only`; 409 `stale_record`; 422 `user_not_active` |
| LEAD-API-07 | `POST /leads/{id}/status` | Change status (LEAD-06, §6.2) (`LeadService.change_status`†: needs `expected_updated_at`) | `record.edit` | `{status, lost_reason?, expected_updated_at}` | `LeadView` | Transition allowed by §6.2. `converted` is never accepted here. `lost_reason` 1–500 is required for `lost`. | 403; 409 `invalid_transition`; 409 `stale_record` |
| LEAD-API-08 | `POST /leads/{id}/convert` | Convert, all or nothing (LEAD-10 to 14) (`LeadService.convert`†: needs `expected_updated_at`) | `lead.convert` | `ConversionRequest` | 200 `ConversionResult` + `warnings` (duplicates for the new customer or contact) | Below | 403; 404 (linked records); 409 `invalid_transition` (status not `qualified`); 409 `stale_record`; 422 `linked_record_archived`; 422 `contact_not_of_customer` |
| LEAD-API-09 | `POST /leads/bulk` | Bulk assign or status change (LEAD-15) (`LeadService.bulk_update`) | Org Admin, Manager | `{lead_ids: [1–100 unique], action: assign or change_status, owner_id?, status?, lost_reason?}` | 200 `BulkResult` `{results: [{lead_id, outcome, error_code?}], updated, failed}` | Each lead is checked, changed and audited individually, with the same rules as LEAD-API-06/07 (LEAD-15). Everything runs in **one request transaction**, in this order (v0.7, L4 and L5; D3-38, D3-43): <br>1. **Caller lock.** The caller's `users` row is locked `FOR SHARE`, and so are the rows of their team members for a Manager. These rows are re-read. If the role, status or team membership differs from the request context, the whole request is refused with 409 `context_changed` and nothing changes. <br>2. **Target lock** (`assign` only). The target user's row is locked `FOR SHARE`. It must be active and within the caller's assign scope (LEAD-04). Otherwise the whole request fails, with 404 on `body.owner_id` or 422 `user_not_active`, and nothing changes. <br>3. **Lead locks.** One `SELECT … FOR UPDATE` locks the requested leads, in ascending `id` order, with the caller's visibility scope in its `WHERE` clause. If another transaction changes a lead while this one waits, PostgreSQL re-checks the condition against the newest row version (READ COMMITTED). A lead that has left the caller's scope is therefore not locked, and is reported `not_found`, exactly like a lead that was never visible. <br>4. **Validation under the locks**, against each locked lead's current values: <br>  • record-level permission and ownership (a Manager: owner in the team, or unassigned); <br>  • not converted (`record_read_only`) and not archived (`record_archived`); <br>  • status transition (§6.2, `invalid_transition`) and lost reason (`lost_reason_required`). <br>Leads that fail are skipped and reported with their `error_code`. <br>5. **Write.** Each valid lead is updated, its audit entry written and its events published in the same transaction. Commit releases the locks. <br>6. **Failure.** An unexpected database error, including a deadlock or the 15-second statement timeout, rolls back the whole transaction (500), and no lead is changed. <br>Because every value that is checked is locked from the check until commit, a check can never be passed on a value read earlier and changed by another transaction. No savepoints are used (LLD §1.9, R-5). No `expected_updated_at` (D3-22). Whether a batch may partly succeed is still pending with the Product Owner (D3-38). | 403; 404 (`owner_id`); 409 `context_changed`; 422 `user_not_active` |
| LEAD-API-10 | `POST /leads/{id}/archive` | Archive (AUD-10) (`LeadService.archive`) | `record.archive` | – | `LeadView` | – | 403; 409 `invalid_state` (already archived) |
| LEAD-API-11 | `POST /leads/{id}/restore` | Restore (AUD-10) (`LeadService.restore`) | `record.archive` | – | `LeadView` | – | 403; 409 `invalid_state` |
| LEAD-API-12 | `POST /leads/{id}/erase` | Erase personal data (AUD-20) (`ErasureService.erase_person`) | `person.erase` (Org Admin) | `{confirm_record_id}` (must equal the path ID: the second confirmation, D3-23) | 204 | Not already erased | 403; 409 `invalid_state` (already erased); 422 `confirmation_mismatch` |
| LEAD-API-13 | `GET /leads/{id}/history` | Field, status and assignment timeline (LEAD-08) (`LeadService.history`†). It checks the lead's visibility, then calls `AuditService.history`†, which gains paging (R-11). The audit module cannot check lead visibility itself (K4, K6). | Any user (visibility) | Sort: `-occurred_at` | Paged `AuditEntryView` | – | – |

**Schemas:**

- `LeadFilter`:
  - `status[]`, `owner_id[]` (or `unassigned`), `source[]`;
  - `ai_category[]` (`high`, `medium`, `low`, `not_scored`), `score_min`, `score_max`, `ai_score_status[]`;
  - `customer_id`, `converted_contact_id` (v0.6, K3: finds the lead a contact was converted from, for CUST-03), `created_from`, `created_to`, `q`, `archived`.
- `LeadCreate`:
  - `first_name*`, `last_name*`, `email`, `phone`, `customer_id`, `company_name`, `job_title`, `source*`;
  - `industry`, `company_size`, `estimated_budget` (money), `requirements`, `timeline` (default `unknown`), `decision_maker` (default `unknown`), `notes`;
  - `owner_id` (Org Admin only).
  - Status is always `new` at creation.
- `LeadUpdate`: the same fields except `owner_id`; all optional. Status and owner change only through their action endpoints.
- `LeadSummary`: `id`, `first_name`, `last_name`, `email`, `phone`, `company_name`, `status`, `source`, `owner: UserRef | null`, `ai_score`, `ai_category`, `ai_score_status`, `created_at`, `archived`.
- `LeadView`:
  - every §3.5 field, plus `phone_e164`, `customer: RecordLink | null`, `owner: UserRef | null`, `lost_reason`;
  - `ai: {score, category, status, stale, scored_at}`. These are the lead's own columns. v0.6, K2: the full latest score record is **not** embedded, because the leads module cannot read `ai_score_records`. The UI loads it with AISC-API-02 (`page_size=1`);
  - `conversion: {customer, contact, opportunity: RecordLink | null, converted_at, converted_by}`;
  - `erased_at`, `archived_at`, `archived_by`, `created_at`, `created_by`, `updated_at`;
  - `allowed_actions` (for example `["edit", "assign", "convert", "rescore", "follow_up"]`). These are computed by the same checks as the endpoints and drive UI-01. They are a convenience, never a security control.
- `ConversionRequest`:
  - `customer: {action: use_lead_customer | link | create | none, customer_id?, new?: CustomerCreate}`;
  - `contact: {action: create | link, contact_id?, new?: ContactCreate}` (prefilled by the UI from the lead, LEAD-11);
  - `opportunity: {create: bool, name?, value?, stage_id?, expected_close_date?, lost_reason?}`;
  - `expected_updated_at`.
- **Conversion rules:**
  - A new customer or contact gets the owner from LEAD-13: the lead's owner, or the converting user when the lead is unassigned. It is not taken from the request.
  - A new contact's customer is the chosen customer.
  - When an opportunity is created and both a customer and a contact are set, the contact must belong to the customer (FRD §3.8).
  - The lead becomes `converted`, stores the links, and becomes read-only.
  - Everything happens in one transaction (LEAD-12).
- `ConversionResult`: `lead: LeadView`, `customer: RecordLink | null`, `contact: RecordLink`, `opportunity: RecordLink | null`.

### 3.8.8 Customers (`/customers`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| CUST-API-01 | `GET /customers` | List and search (CUST-01) (`CustomerService.list`) | Any user (visibility) | `owner_id[]`, `industry`, `company_size[]`, `q` (name, email, phone), `archived`. Sort: `name` (default), `created_at`, `owner`. | Paged `CustomerSummary` | Section 3.6 | 403 (`archived=only`); 404 (owner) |
| CUST-API-02 | `POST /customers/duplicate-check` | Duplicate warning (CUST-04) (`CustomerService.check_duplicates`†) | `record.create` or `record.edit` | `{name?, website?, exclude_customer_id?}` | `{warnings}` | At least one field | 403 |
| CUST-API-03 | `POST /customers` | Create (`CustomerService.create`) | `record.create` | `CustomerCreate` | 201 `CustomerView` + `warnings` | FRD §3.6. Website `^https?://`, ≤ 2,048 characters. The owner defaults to the creator. Only an Org Admin may set another active user (by analogy with LEAD-01; D3-24). Never unassigned (VIS-07). | 403; 404 (owner) |
| CUST-API-04 | `GET /customers/{id}` | Detail (CUST-02) (`CustomerService.get`) | Any user (visibility) | – | `CustomerView` | Archived: as D3-20 | – |
| CUST-API-05 | `PATCH /customers/{id}` | Edit (`CustomerService.update`) | `record.edit` | `CustomerUpdate` + `expected_updated_at` | `CustomerView` + `warnings` | As create | 403; 409 `record_archived`; 409 `stale_record` |
| CUST-API-06 | `POST /customers/{id}/assign` | Reassign, with linked records (CUST-05, CUST-07) (`CustomerService.assign`†: `reassign_linked` maps to the `cascade` parameter; needs `expected_updated_at`) | Org Admin (anyone); Manager (within team) | `{owner_id, reassign_linked: true, expected_updated_at}` | `CustomerView`. v0.6, K5: no counts, because linked records move in event handlers (LLD §1.9). | `reassign_linked` defaults to `true` (CUST-07). Only contacts and Open-stage opportunities with the same previous owner move. | 403 (Executive, Viewer); 404 (owner); 409 `stale_record`; 422 `user_not_active` |
| CUST-API-07 | `POST /customers/{id}/archive` | Archive (AUD-10) (`CustomerService.archive`). The AUD-11 check reads opportunities through `OpenOpportunityPort` (R-15). Customers cannot import sales; this is also inconsistent in Sections 1 and 2 (X-1). | `record.archive` | – | `CustomerView` | No opportunity in an Open stage (AUD-11) | 403; 409 `open_opportunities`; 409 `invalid_state` |
| CUST-API-08 | `POST /customers/{id}/restore` | Restore (`CustomerService.restore`†) | `record.archive` | – | `CustomerView` | – | 403; 409 `invalid_state` |

- `CustomerView`: the §3.6 fields, plus `website_domain`, `phone_e164`, `owner: UserRef`, `contact_count`, `allowed_actions`, archive and timestamp fields. v0.6: `open_opportunity_count` was removed, because the customers module cannot count opportunities. The UI uses OPP-API-01 with `customer_id`.
- `CustomerSummary`: `id`, `name`, `industry`, `company_size`, `owner`, `created_at`, `archived`.
- The CUST-02 detail lists come from the record lists with filters: contacts (`/contacts?customer_id=`), linked leads (`/leads?customer_id=`), opportunities (`/opportunities?customer_id=`), tasks (`/tasks?related_type=customer&related_id=`), and the combined activity timeline (ACT-API-01).

### 3.8.9 Contacts (`/contacts`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| CON-API-01 | `GET /contacts` | List and search (CUST-01) (`ContactService.list`) | Any user (visibility) | `owner_id[]`, `customer_id`, `individual_only` (bool), `q` (name, email, phone), `archived`. Sort: `name` (default), `created_at`, `owner`. | Paged `ContactSummary` | OQ3-3 (industry and size filters) | 403; 404 |
| CON-API-02 | `POST /contacts/duplicate-check` | Duplicate warning (CUST-04 → LEAD-07) (`ContactService.check_duplicates`†). Matches among leads come through `LeadDuplicatePort` (R-15, X-2). | `record.create` or `record.edit` | `{email?, phone?, exclude_contact_id?}` | `{warnings}` | At least one field | 403 |
| CON-API-03 | `POST /contacts` | Create (`ContactService.create`) | `record.create` | `ContactCreate` | 201 `ContactView` + `warnings` | FRD §3.7. Email or phone required. Customer visible and not archived (CUST-06). Owner as for customers (D3-24). | 403; 404; 422 `linked_record_archived`; 422 `email_or_phone_required` |
| CON-API-04 | `GET /contacts/{id}` | Detail (CUST-03) (`ContactService.get`) | Any user (visibility) | – | `ContactView` | D3-20 | – |
| CON-API-05 | `PATCH /contacts/{id}` | Edit, including changing the customer (`ContactService.update`) | `record.edit` | `ContactUpdate` + `expected_updated_at` | `ContactView` + `warnings` | As create. A customer change is rejected when the contact is the primary contact of an opportunity with a different customer (Section 2.3.5, OQ-3). | 403; 404; 409 `record_archived`; 409 `stale_record`; 422 `contact_in_use_by_opportunity` |
| CON-API-06 | `POST /contacts/{id}/assign` | Reassign (CUST-05) (`ContactService.assign`†) | Org Admin; Manager (within team) | `{owner_id, expected_updated_at}` | `ContactView` | – | 403; 404; 409 `stale_record`; 422 `user_not_active` |
| CON-API-07 | `POST /contacts/{id}/archive` | Archive (`ContactService.archive`†) | `record.archive` | – | `ContactView` | – | 403; 409 `invalid_state` |
| CON-API-08 | `POST /contacts/{id}/restore` | Restore (`ContactService.restore`†) | `record.archive` | – | `ContactView` | – | 403; 409 `invalid_state` |
| CON-API-09 | `POST /contacts/{id}/erase` | Erase personal data (AUD-20) (`ErasureService.erase_person`) | `person.erase` | `{confirm_record_id}` | 204 | As LEAD-API-12 | 403; 409; 422 |

- `ContactView`: the §3.7 fields, plus `phone_e164`, `customer: RecordLink | null`, `owner: UserRef`, `erased_at`, `allowed_actions`, archive and timestamp fields.
- The lead a contact was converted from (CUST-03) is not part of `ContactView`: customers sit below leads (§1.13), so the contacts module cannot read leads. The client finds it with LEAD-API-01 `converted_contact_id={id}`, which applies lead visibility (D3-42, K3).
- `ContactSummary`: `id`, `first_name`, `last_name`, `email`, `phone`, `designation`, `customer: RecordLink | null`, `owner`, `created_at`, `archived`.

### 3.8.10 Opportunities (`/opportunities`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| OPP-API-01 | `GET /opportunities` | List and search (OPP-10) (`OpportunityService.list`) | Any user (visibility) | `stage_id[]`, `owner_id[]`, `customer_id`, `individual_only`, `close_from`, `close_to`, `value_min`, `value_max`, `q` (name), `archived`. Sort: `name`, `created_at`, `value`, `expected_close_date` (default), `stage`, `owner`. | Paged `OpportunitySummary` | Section 3.6; `value_min ≤ value_max` | 403; 404 |
| OPP-API-02 | `GET /opportunities/pipeline` | Kanban columns: count and total value per Open stage (OPP-11) (`OpportunityService.pipeline_summary`†: the Section 1 signature has no filter parameter) | Any user (visibility) | `owner_id[]`, `customer_id` | `{columns: [{stage: StageView, count, total_value}]}` | Totals cover visible, non-archived opportunities only. Cards are loaded per column with OPP-API-01 (`stage_id=…`). | 404 |
| OPP-API-03 | `POST /opportunities` | Create (`OpportunityService.create`) | `record.create` | `OpportunityCreate` | 201 `OpportunityView` | FRD §3.8. Value ≥ 0. Customer or contact required. The contact must belong to the customer when both are set. Linked records visible; customers and contacts not archived (CUST-06). `associated_lead_id`, when sent, is checked for visibility through `LeadReferencePort` (R-15): sales sits below leads and cannot import it (K4). `lost_reason` required when the stage is Lost. Owner as for customers (D3-24). | 403; 404; 422 `buyer_required`; 422 `contact_not_of_customer`; 422 `linked_record_archived` |
| OPP-API-04 | `GET /opportunities/{id}` | Detail (`OpportunityService.get`) | Any user (visibility) | – | `OpportunityView` | D3-20 | – |
| OPP-API-05 | `PATCH /opportunities/{id}` | Edit fields, not stage or owner (`OpportunityService.update`) | `record.edit` | `OpportunityUpdate` + `expected_updated_at` | `OpportunityView` | As create, including the `LeadReferencePort` check | 403; 404; 409 `record_archived`; 409 `stale_record`; 422 |
| OPP-API-06 | `POST /opportunities/{id}/stage` | Move stage, including Kanban drags (OPP-11, OPP-12, UI-06) (`OpportunityService.move_stage`) | `record.edit` | `{stage_id, lost_reason?, expected_updated_at}` | `OpportunityView` | `lost_reason` 1–500 required for Lost. Won or Lost sets `closed_at` and `owner_at_close`. Moving back to Open clears them and `lost_reason`. Audited (OPP-14). | 403; 404 (stage); 409 `record_archived`; 409 `stale_record`; 422 `lost_reason_required` |
| OPP-API-07 | `POST /opportunities/{id}/assign` | Reassign (CUST-05) (`OpportunityService.assign`†: needs `expected_updated_at`) | Org Admin; Manager (within team) | `{owner_id, expected_updated_at}` | `OpportunityView` | `owner_at_close` is not changed (FRD D2) | 403; 404; 409 `record_archived`; 409 `stale_record`; 422 `user_not_active` |
| OPP-API-08 | `POST /opportunities/{id}/archive` | Archive (`OpportunityService.archive`†) | `record.archive` | – | `OpportunityView` | – | 403; 409 `invalid_state` |
| OPP-API-09 | `POST /opportunities/{id}/restore` | Restore (`OpportunityService.restore`†) | `record.archive` | – | `OpportunityView` | – | 403; 409 `invalid_state` |
| OPP-API-10 | `GET /opportunities/{id}/history` | Stage changes and field history (OPP-14) (`OpportunityService.history`†, which checks visibility and reads `AuditService.history`; that method returns an unpaged list, so paging is also †) | Any user (visibility) | – | Paged `AuditEntryView` | – | – |

- `OpportunityView`: the §3.8 fields, plus `customer`, `primary_contact`, `associated_lead` (each a `RecordLink`, VIS-09), `stage: StageView`, `owner: UserRef`, `owner_at_close: UserRef | null`, `closed_at`, `is_close_date_overdue` (OPP-13: open and `expected_close_date` before today in the user's time zone), `allowed_actions`, archive and timestamp fields.
- `OpportunitySummary`: `id`, `name`, `customer`, `primary_contact`, `value`, `stage`, `expected_close_date`, `is_close_date_overdue`, `owner`, `created_at`, `archived`.

### 3.8.11 Tasks (`/tasks`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| TASK-API-01 | `GET /tasks` | List (TASK-01, TASK-06) (`TaskService.list`) | Any user (visibility; R-3) | `status[]`, `assignee_id[]`, `priority[]`, `due_from`, `due_to`, `overdue` (bool, TASK-04), `related_type[]`, `related_id` (with `related_type`), `archived`. Sort: `due_at` (default), `priority`, `created_at`, `status`. | Paged `TaskView` | Section 3.6 | 403; 404 |
| TASK-API-02 | `GET /tasks/my` | My Tasks group (TASK-03) (`TaskService.my_tasks`†: Section 1 returns one unpaged `MyTasksView`; a group parameter and paging are needed) | Any user | `group` = `overdue`, `today`, `upcoming` or `completed` (required) | Paged `TaskView`. Groups use the user's time zone. | – | – |
| TASK-API-03 | `GET /tasks/my/summary` | Counts per group (`TaskService.my_tasks_summary`†) | Any user | – | `{overdue, today, upcoming, completed}` | – | – |
| TASK-API-04 | `GET /tasks/{id}` | Detail (`TaskService.get`†) | Any user (visibility) | – | `TaskView` | – | – |
| TASK-API-05 | `POST /tasks` | Create, standalone or on a record (TASK-01) (`TaskService.create`) | `record.create` (Org Admin; Manager and Executive on visible records or standalone) | `TaskCreate` | 201 `TaskView` | FRD §3.10. The assignee defaults to the creator. TASK-02 rules (Executive: self only; Manager: self or team; Org Admin: anyone active). The related record is visible. A related customer or contact must not be archived (CUST-06). The assignee is notified unless they created the task. | 403; 404 (assignee, related record); 422 `linked_record_archived` |
| TASK-API-06 | `PATCH /tasks/{id}` | Update, including status, completion and reopening (TASK-05, TASK-07) (`TaskService.update`) | The assignee, the creator, or a user who can edit the related record (TASK-07) | `TaskUpdate` + `expected_updated_at` | `TaskView` | Assignee change follows TASK-02. `completed_at` is set or cleared by the server (TASK-05). Status changes are audited. | 403; 404; 409 `stale_record` |
| TASK-API-07 | `POST /tasks/{id}/archive` | Archive (AUD-10) (`TaskService.archive`†) | `record.archive` | – | `TaskView` | – | 403; 409 `invalid_state` |
| TASK-API-08 | `POST /tasks/{id}/restore` | Restore (`TaskService.restore`†) | `record.archive` | – | `TaskView` | – | 403; 409 `invalid_state` |

- `TaskCreate`: `title*`, `description`, `due_at*`, `priority` (default `medium`), `status` (default `pending`), `assignee_id`, `related: {type, id} | null`.
- `TaskUpdate`: the same fields, all optional.
- `TaskView`: the fields above, plus `assignee: UserRef`, `related: RecordLink | null` (`archived: true` gives the AUD-13 marker), `is_overdue`, `completed_at`, `created_by: UserRef`, `allowed_actions`, timestamps.

### 3.8.12 Activities (`/activities`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| ACT-API-01 | `GET /activities` | Timeline of a record (ACT-02, CUST-02, CUST-03) (`ActivityService.timeline`) | Any user (visibility of the record) | `record_type*`, `record_id*`, `type[]`, `combined` (default `true`), `occurred_from`, `occurred_to`. Sort: `-occurred_at` only. | Paged `ActivityView` | `combined=true` adds, for a customer, its contacts' and opportunities' activities (CUST-02) and, for a contact, the activities of the lead it was converted from (CUST-03, LEAD-13). Each included activity is still filtered by its own visibility (R-3). Finding a contact's source lead needs `LeadService.find_by_converted_contact`† (work may call leads, §1.13). | 404 (record) |
| ACT-API-02 | `GET /activities/{id}` | One activity (`ActivityService.get`†) | Any user (visibility) | – | `ActivityView` | – | – |
| ACT-API-03 | `POST /activities` | Log an activity (ACT-01); optionally create a follow-up task (ACT-04); save an AI follow-up draft (AI-26) (`ActivityService.log`†: Section 1 returns only `ActivityView`; the result must also carry the follow-up task) | `record.create`, on a visible record | `ActivityCreate` | 201 `{activity: ActivityView, follow_up_task: TaskView | null}` | Below | 403; 404 (related record); 422 `occurred_in_future`; 422 `linked_record_archived` |
| ACT-API-04 | `PATCH /activities/{id}` | Edit (ACT-03) (`ActivityService.update`) | Creator only | `{type?, subject?, body?, occurred_at?, duration_minutes?, expected_updated_at}` | `ActivityView` | As create. `source` and the related record cannot change (Section 2.5.5). An AI draft stays `type = note`. | 403; 409 `stale_record`; 422 |
| ACT-API-05 | `POST /activities/{id}/archive` | Archive (ACT-03) (`ActivityService.archive`†) | Org Admin; Manager (visible record) | – | `ActivityView` | – | 403; 409 `invalid_state` |
| ACT-API-06 | `POST /activities/{id}/restore` | Restore (`ActivityService.restore`†) | Org Admin; Manager | – | `ActivityView` | – | 403; 409 `invalid_state` |

**`ActivityCreate`:**

- `type*`, `subject*` (1–200), `body` (≤ 10,000);
- `occurred_at` (default now; not in the future, with 60 seconds allowed for clock skew);
- `duration_minutes` (0–1,440; calls and meetings only);
- `related: {type, id}*`;
- `source`: `manual` (default) or `ai_followup_draft`. `ai_followup_draft` requires `type = note` and a related lead (AI-26);
- `follow_up_task: TaskCreate | null`, allowed only for calls and meetings (ACT-04), created in the same transaction.

The confirmation step of AI-26 is in the UI. This endpoint is the user's own action (HLD 9.5). The AI module never calls it.

**`ActivityView`:** the §3.11 fields, plus `related: RecordLink`, `source`, `ai_generated` (`source = ai_followup_draft`, for the AI-C7 label), `created_by: UserRef`, `allowed_actions`, archive and timestamp fields.

### 3.8.13 Dashboard and reporting

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| DASH-API-01 | `GET /dashboard` | Role-scoped metrics (DASH-01 to 03, §9.1) (`ReportingService.dashboard`†) | Any user | `range` = `this_month` (default), `last_month`, `this_quarter`, `this_year` or `custom`; `from`, `to` (with `custom`); `user_id` (Org Admin and Manager only, within scope) | `DashboardView` | `custom`: `from ≤ to`, span ≤ 366 days (D3-25). Ranges are computed in the user's time zone (D1). | 403 (`user_id` sent by an Executive or Viewer); 404 (`user_id` outside scope) |
| DASH-API-02 | `GET /reports/sales-performance` | Sales performance report (DASH-10 to 12) (`ReportingService.sales_performance`†) | `report.performance` (Org Admin, Manager) | Same range parameters. Sort: any column (DASH-11), default `-won_value`. | `{range, rows: [PerformanceRow]}`. One row per user in scope; not paged (bounded by team or organization size). | – | 403 |
| DASH-API-03 | `GET /reports/sales-performance/export` | CSV of the report, DASH-11 (`ReportingService.sales_performance_csv`†) | `report.performance` | As DASH-API-02 | 200 `text/csv`, `Content-Disposition: attachment` | Formula escaping (IMP-08) | 403 |

**`DashboardView`:**

- `range: {from, to, timezone}`, `scope: {kind: organization | team | self | viewer_organization | viewer_team | none, user: UserRef | null}`, `generated_at`;
- `metrics`:
  - `total_leads`, `qualified_leads`, `lead_conversion_rate`;
  - `active_opportunities: {count, value}`, `pipeline_by_stage: [{stage, count, value}]`;
  - `won: {count, value}`, `lost: {count, value}`, `win_rate`;
  - `upcoming_closes: {count, value, next: OpportunitySummary[≤ 10]}` (D3-25);
  - `pending_tasks`, `overdue_follow_ups`;
  - `leads_by_score_category: {high, medium, low, not_scored}`.

Each metric follows its §9.1 definition. Archived records are excluded (DASH-03).

**`PerformanceRow`:** `user: UserRef`, `leads_owned`, `leads_converted`, `won_count`, `won_value`, `lost_count`, `win_rate`, `tasks_completed`, `tasks_on_time_ratio`. Won and lost figures are credited to `owner_at_close` (D2). **No AI field** (DASH-12; T-ARCH check, R-6).

### 3.8.14 Notifications (`/notifications`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| NOTIF-API-01 | `GET /notifications` | Bell list (NOTIF-01) (`NotificationService.list`†) | Any user (own notifications) | `unread_only` (bool). Sort: `-created_at` only. | Paged `NotificationView` | – | – |
| NOTIF-API-02 | `GET /notifications/unread-count` | Unread count (`NotificationService.unread_count`†) | Any user | – | `{unread}` | – | – |
| NOTIF-API-03 | `POST /notifications/{id}/read` | Mark one as read (`NotificationService.mark_read`†) | Any user (own) | – | 204 | Another user's notification returns 404 | – |
| NOTIF-API-04 | `POST /notifications/read-all` | Mark all as read (`NotificationService.mark_all_read`†) | Any user | – | 204 | – | – |

`NotificationView`: `id`, `type` (Section 2.3.8 values), `actor: UserRef | null`, `target: RecordLink | null`, `created_at`, `read_at`.

The target label is resolved **when the list is read**, with the recipient's current visibility (NOTIF-03). A record no longer visible has `visible: false` and `label: null`, and opening it returns 404. This is stricter than VIS-09, because a notification must not reveal a record the user has lost access to (D3-26).

### 3.8.15 CSV import and export (`/imports`, `/exports`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| IMP-API-01 | `POST /imports` | Upload a file and choose the record type (IMP-02 step 1) (`ImportService.upload`†) | `data.import` (Org Admin, Manager) | multipart: `file`, `record_type` (`lead`, `customer`, `contact`) | 201 `ImportView` (`uploaded`, `column_mapping` empty). The worker reads the header row and stores the suggested mapping (step 2); the client polls IMP-API-03. | `.csv`; ≤ 10 MB. The API does not parse the file (HLD 10.2; D3-27, v0.8). Header, encoding, row count (≤ 10,000) and rows are read in the worker; an unreadable file sets `failed` with a `failure_code`. | 403; 413; 415 |
| IMP-API-02 | `PUT /imports/{id}/mapping` | Confirm the mapping; start validation (step 3) (`ImportService.confirm_mapping`†) | Creator | `{column_mapping: {file_column: field | null}}` | 202 `ImportView` with status `validating` (v0.8; G3-6 resolved in Section 2 v0.6). The worker then sets `validated` with counts, or `failed` with a `failure_code`. While `validating`, the counts are null and `report_available` is false. | Fields exist for the record type; no field mapped twice; required fields mapped (names; for leads and contacts, email or phone) | 403; 409 `invalid_state` (allowed only in `uploaded` after the suggested mapping is stored, or in `validated`) |
| IMP-API-03 | `GET /imports/{id}` | Status and counts, polled (`ImportService.get`†) | Creator; Org Admin | – | `ImportView` | – | – |
| IMP-API-04 | `GET /imports/{id}/report` | Signed link to the CSV of invalid and duplicate rows with row number and reason (steps 3, IMP-03) (`ImportService.report_link`†) | Creator | – | `{url, expires_at}` (5 minutes, A-11) | Available after validation and until `files_expire_at` | 409 `invalid_state` |
| IMP-API-05 | `POST /imports/{id}/commit` | Choose duplicate handling and owner; import (steps 4 to 6) (`ImportService.commit`†) | Creator (still holding `data.import`) | `{duplicate_policy: skip | import, owner_id: uuid | null}` | 202 `ImportView` (`importing`) | Status `validated`. Owner within the importer's assign scope and active. `null` only for leads (IMP-02 step 5). Rows saved all or nothing (IMP-05). Leads not scored (IMP-04). | 403; 404 (owner); 409 `invalid_state`; 422 `user_not_active` |
| IMP-API-06 | `POST /imports/{id}/cancel` | Cancel before import (`ImportService.cancel`†) | Creator | – | `ImportView` (`cancelled`) | Status `uploaded` or `validated` | 409 `invalid_state` |
| IMP-API-07 | `GET /imports` | Import history (`ImportService.list`†) | Org Admin (all); Manager (own) | `status[]`. Sort: `-created_at`. | Paged `ImportView` | – | 403 |
| EXP-API-01 | `POST /exports` | Export the visible, non-archived records matching list filters (IMP-06) (`ExportService.create`†) | `data.export` (Org Admin, Manager) | `{record_type: lead | customer | contact | opportunity | task | activity, filters: <that type's list filter>}` | 202 `ExportView` (`queued`) | Filters are validated with the list endpoint's rules; `archived=only` is refused. Matching rows are counted first: more than 50,000 is refused (D3-28). Recorded in the audit trail (IMP-07). `task` and `activity` (v0.8, G3-1) are accepted only while the organization is `closing` (ORG-20); their filters are those of TASK-API-01 and, for activities, `type[]`, `occurred_from` and `occurred_to`. | 403; 404 (filter IDs); 409 `invalid_state` (task or activity export when the organization is not closing); 422 `export_too_large` |
| EXP-API-02 | `GET /exports/{id}` | Status (`ExportService.get`†) | Creator | – | `ExportView` | – | – |
| EXP-API-03 | `GET /exports/{id}/download` | Signed download link, HLD 6.6 (`ExportService.download_link`†) | Creator | – | `{url, expires_at}` | Status `ready` and not expired. The creator check is made before the link is issued. | 409 `invalid_state` |
| EXP-API-04 | `GET /exports` | Own export history (`ExportService.list`†) | Creator | Sort: `-created_at` | Paged `ExportView` | – | – |

**Schemas:**

- `ImportView`: `id`, `record_type`, `status`, `failure_code` (v0.8), `file_name`, `file_size_bytes`, `column_mapping`, `available_fields`, the counts (`total_rows` … `skipped_rows`), `duplicate_policy`, `owner: UserRef | null`, `report_available`, `files_expire_at`, `created_by`, `created_at`, `completed_at`.
- `ExportView`: `id`, `record_type`, `status`, `row_count`, `file_expires_at`, `created_at`, `completed_at`.

**Rules for files:**

- **Cell escaping (IMP-08)** applies to every CSV the system produces, including the import report and the performance report.
- **Closure export (ORG-20).** While the organization is closing, Org Admins can also export tasks and activities (G3-1, resolved in Section 2 v0.6). Outside closure only the four IMP-06 types are exportable. The 50,000-row limit applies to each export; filters such as date ranges split larger data sets.

### 3.8.16 Audit trail (`/audit-log`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| AUD-API-01 | `GET /audit-log` | Search the CRM audit trail (AUD-03) (`AuditService.search`) | `audit.view` (Org Admin) | `actor_user_id`, `record_type[]`, `record_id`, `action[]`, `occurred_from`, `occurred_to`. Sort: `-occurred_at` (default), `occurred_at`. | Paged `AuditEntryView` | – | 403 |

- `AuditEntryView`: `id`, `occurred_at`, `actor: {kind, user: UserRef | null}`, `action`, `record: {type, id}`, `changes: [{field, old, new}]`, `metadata`.
- `record` carries no label, because the record may have been deleted (Section 2.3.9).
- Erased values appear as "Erased" (AUD-20).
- **Security events** (AUD-04) are recorded but have no read endpoint, because the FRD requires none (OQ3-5).

### 3.8.17 AI lead scoring (`/ai/leads/{id}/…`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| AISC-API-01 | `POST /ai/leads/{id}/score` | Re-analyse: enqueue scoring (AI-01, AI-02) (`AIScoringService.request_score`) | `ai.score` and able to edit the lead (AI-02) | – | 202 `{lead_id, ai_score_status: "scoring"}` | Lead not converted or archived (D4). At most once per minute per lead (`ai_scoring_started_at`). AI switch and limit are checked before enqueueing (AI-C6). | 403; 403 `ai_disabled`; 409 `record_read_only` / `record_archived`; 429 `rate_limited` (`Retry-After`); 429 `ai_limit_reached` |
| AISC-API-02 | `GET /ai/leads/{id}/scores` | Score history: date, who requested it (AI-06) (`AIScoringService.history`†: Section 1 returns an unpaged list) | Any user who can see the lead (Viewers: "view scores only") | Sort: `-created_at` | Paged `AIScoreRecordView`. The first item is the latest score, which LEAD-API-04 no longer embeds (K2). | – | – |

**`AIScoreRecordView`:**

- `id`, `score`, `category`;
- `criteria: [{criterion: budget | authority | need | timeline | fit | engagement, rating: strong | partial | weak | unknown, reason}]`;
- `explanation`, `positive_factors`, `negative_factors`, `missing_information`;
- `recommended_action: {type, description}`;
- `model`, `rubric_version`, `prompt_version`, `trigger`, `requested_by: UserRef | null`, `created_at`;
- `ai_generated: true` (AI-C7).

The disclaimer text of AI-07 belongs to the UI.

**Scoring on lead creation.** LEAD-API-03 sets `ai_score_status` to `scoring` (job enqueued), `ai_disabled` (ORG-09) or `limit_reached` (AI-51) **in the same transaction** as the lead. A scoring failure never fails the lead creation (AI-C5).

### 3.8.18 AI follow-up generation

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| AIFU-API-01 | `POST /ai/leads/{id}/follow-up` | Generate (or regenerate) a draft; nothing is stored except the AI log (AI-20 to 25, HLD 9.5) (`FollowUpService.generate`) | `ai.followup` and able to edit the lead (AI-20) | `FollowUpRequest` | 200 `FollowUpDraft` | Lead not converted or archived (AUD-12). One interactive AI request per user at a time (D3-29). | 403; 403 `ai_disabled`; 409 `answer_in_progress`; 429 `ai_limit_reached`; 502 `ai_invalid_response` / `ai_refused`; 503 `ai_unavailable` |
| AIFU-API-02 | `POST /ai/follow-ups/{draft_id}/outcome` | Record the user's explicit choice of Saved, Copied or Discarded and the edit percentage (AI-27) (`FollowUpService.record_outcome`) | The user who generated the draft | `{decision: saved | copied | discarded, edit_percent?: 0–100, activity_id?}` | 204 | Called only after an explicit user action: Save, Copy or Discard. `edit_percent` is required for `saved` and `copied` and optional for `discarded`. `activity_id` is required for `saved` (an activity of that user with `source = ai_followup_draft` on the same lead, stored in `ai_logs.draft_activity_id`) and refused for the other decisions. Recorded once. | 404 (draft of another user); 409 `outcome_already_recorded`; 422 |

- `FollowUpRequest`:
  - `channel: email | call_script`;
  - `purpose: introduction | follow_up_after_meeting | re_engagement | proposal_follow_up | custom`;
  - `tone: formal | friendly | concise`;
  - `extra_instructions` (≤ 500 characters; required when `purpose = custom`, D3-30).
- `FollowUpDraft`: `draft_id` (the AI log entry ID), `subject` (email only, ≤ 150), `body` (≤ 3,000), `next_action` (≤ 300), `model`, `ai_generated: true`.

**Save as draft note (AI-26).** This takes two calls:

1. The client calls ACT-API-03 with `source = ai_followup_draft` and `type = note`, after the user confirms.
2. It then calls AIFU-API-02 with `decision = saved` and the new `activity_id`.

The edit percentage is measured by the client, because the server keeps no copy of the draft (AI-41). It is a client-reported measure for KPI 3.

**Outcome only on an explicit decision (v0.6, K1).** An outcome is recorded only when the user explicitly chooses Save, Copy or Discard:

- If the user selects **Discard**, the client calls AIFU-API-02 with `decision = discarded`, and the server records it like any other outcome.
- If the user closes the editor, navigates away or closes the browser **without** choosing, the client sends nothing. No activity is created, `ai_logs.followup_decision` and `followup_edit_percent` stay empty, and no `discarded` decision is recorded automatically, by the client (for example on page unload) or by any server job.
- KPI 3 reporting therefore counts drafts with an empty decision as "no decision", separately from Discarded.

This follows Section 3 v0.5 (OQ3-4) and the T-API-41 correction. It differs from the FRD §13.3 acceptance criterion ("Closing the editor without saving or copying logs the outcome as Discarded"). The FRD is not changed here: the proposed acceptance wording is **FC-3**, pending the Product Owner (3.14.3). Until FC-3 is decided, this rule is a proposal, not an approved requirement.

### 3.8.19 AI assistant (`/ai/chat`, `/ai/conversations`)

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| AIAS-API-01 | `POST /ai/chat` | Ask a question; stream the answer (AI-30 to 37, HLD 9.6) (`AssistantService.answer`) | `ai.assistant` (any user, Viewers included) | `{conversation_id?, question}` | 200 `text/event-stream` (below) | Question 1–1,000 characters (AI-31). `conversation_id` must belong to the caller (restrictive RLS, Section 2.5.3). One active answer per user (D3-29). | Before the stream opens: 403 `ai_disabled`; 404; 409 `answer_in_progress`; 429 `ai_limit_reached`. After it opens, errors arrive as `error` events. |
| AIAS-API-02 | `GET /ai/conversations` | My conversations (AI-30) (`AssistantService.conversations`) | Any user (own) | Sort: `-last_message_at` | Paged `{id, title, last_message_at, created_at}` | – | – |
| AIAS-API-03 | `GET /ai/conversations/{id}` | Reopen a conversation (`AssistantService.get_conversation`†) | Owner of the conversation | – | `{id, title, messages: [MessageView]}` | Record links are rechecked against **current** visibility (AI-30). Links no longer visible are returned as `visible: false` with no label. | 404 (another user's conversation) |
| AIAS-API-04 | `POST /ai/conversations/{cid}/messages/{mid}/feedback` | Rate an answer (AI-38) (`AssistantService.rate_answer`) | Owner of the conversation | `{rating: helpful | not_helpful, comment?}` | 204 | Assistant messages only. Comment ≤ 1,000. A new rating replaces the earlier one (D3-39: AI-38 does not say whether a rating can change; Section 2 keeps one rating per message). | 404; 422 |

**Event stream of AIAS-API-01.** Each event is a JSON `data:` line:

| Event | Data | When |
|---|---|---|
| `conversation` | `{conversation_id, question_message_id}` | First event. A new conversation is created when `conversation_id` is absent; its title is the first 200 characters of the question (D3-31). |
| `progress` | `{stage: thinking | tool, tool?: <tool name>, tool_calls_used}` | During the tool loop. Only tool names, no arguments or results. |
| `answer` | `{message_id, content, record_links: [RecordLink]}` | After validation (HLD 9.9): display rules and links limited to records returned by tools in this answer and visible to the user. The answer is sent as one validated block, not as unvalidated text fragments (D3-32). |
| `error` | `{code, message, reference_id}` | `ai_unavailable`, `ai_refused`, `ai_invalid_response`, `question_too_broad` (10 tool calls or 60 seconds reached, HLD 9.6), `ai_limit_reached` |
| `done` | `{}` | Last event |

**Assistant rules:**

- The SPA reads the stream with `fetch`, so the bearer header is sent. `EventSource` cannot send headers.
- If the client disconnects, the server stops the loop, settles the token reservation and records the log outcome.
- **The assistant has no write path.** The request has no field that names a tool, an organization or a user. Tools are chosen by the model from the read-only registry (LLD §1.11) and always run with the request's `ctx` (AI-32, AI-33).

`MessageView`: `id`, `role`, `content`, `record_links`, `feedback`, `created_at`.

### 3.8.20 AI administration

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| AIADM-API-01 | `GET /ai/logs` | AI log list (AI-42) (`AILogService.search`†) | `audit.view` (Org Admin) | `feature[]`, `outcome[]`, `user_id`, `started_from`, `started_to`. Sort: `-started_at`. | Paged `AILogSummary` | – | 403 |
| AIADM-API-02 | `GET /ai/logs/{id}` | One entry with its tool calls, AI-40 (`AILogService.get`†) | Org Admin | – | `AILogView` | – | 403 |
| AIADM-API-03 | `GET /ai/feedback-summary` | Helpful and not-helpful counts (AI-38) (`sec.ai_feedback_summary`) | Org Admin | `from`, `to` | `{from, to, helpful, not_helpful}` | `from < to`; span ≤ 13 months | 403 |

- `AILogView`:
  - `id`, `feature`, `user: UserRef | null`, `started_at`, `duration_ms`, `model`, `prompt_version`, `rubric_version`;
  - `input_records`, `input_fields`;
  - `input_tokens`, `output_tokens`, `cache_read_tokens`, `attempts`;
  - `outcome`, `error_code`, `error_detail`;
  - `links: {score_record_id, message_id, draft_activity_id}`;
  - `followup_decision`, `followup_edit_percent`;
  - `tool_calls: [{seq, tool_name, parameters, decision, rejection_reason, row_count, duration_ms}]`.
- It contains no CRM text and no AI output text (AI-41).
- `message_id` is an ID only: an Org Admin cannot open another user's conversation (AI-30).

### 3.8.21 Platform administration (`/platform`)

All platform endpoints require a Super Admin session with MFA (Section 3.5.2). They run as `crm_platform` and never return CRM records (PLAT-06). Every write also writes a `platform_audit` entry in the same transaction (PLAT-07).

| ID | Method and path | Purpose (service) | Permission | Request | Response | Validation | Errors |
|---|---|---|---|---|---|---|---|
| PLAT-API-01 | `GET /platform/organizations` | List organizations (PLAT-02) (`OrganizationPlatformPort.list_organizations`†: filters and sort are added to the Section 1 signature, R-11) | Super Admin | `status[]`, `q` (name). Sort: `name`, `created_at` (default `-created_at`). | Paged `PlatformOrgSummary` `{id, name, created_at, status, user_count, ai_tokens_this_month, ai_monthly_token_limit}`. All fields are always present; none is `null`. | v0.7, L1. The port runs as `crm_platform`. In one statement it reads the existing function `sec.platform_org_overview()` (Section 2.5.6), joined on `id` with `organizations.ai_monthly_token_limit`. It then applies the status and name filters, the sort and the paging. <br>• From the function: `id`, `name`, `created_at`, `status`, `user_count`, `ai_tokens_this_month`. <br>• From the column grant: `ai_monthly_token_limit`. `crm_platform` has `SELECT (id, name, status, status_reason, created_at, ai_monthly_token_limit)` on `organizations` (Section 2.5.5), and a `USING (true)` policy (Section 2.5.3). <br>The function returns counts only and no CRM field value, so `crm_platform` still reads no CRM table (PLAT-06, HLD 6.5). The exact meaning of "AI tokens this month" is the function's (X-5). The cost of computing counts for every organization on each call is OQ3-12. | – |
| PLAT-API-02 | `GET /platform/organizations/{id}` | One organization's platform view (`OrganizationPlatformPort.get_organization`†) | Super Admin | – | `PlatformOrgSummary`, plus `status_reason` | The same read as PLAT-API-01, filtered to one `id`; `status_reason` comes from the column grant. PLAT-API-05 to 07 build their `PlatformOrgSummary` response in the same way (v0.7, L2). Only the `organizations` columns granted to `crm_platform` (Section 2.5.5) are read directly. v0.6, K8: `closure_due_at` removed, because it is not one of them. | – |
| PLAT-API-03 | `POST /platform/organizations` | Create an organization and invite its first Org Admin (PLAT-03) (`OrganizationPlatformPort.create_organization`, then `UserDirectory.invite_first_admin`†) | Super Admin | `{name, business_email, contact_number, default_country, currency, default_timezone, first_admin: {email, full_name}}` | 201 `{organization: PlatformOrgSummary, first_admin_invitation: sent | not_possible}` | §3.1 rules. Transaction 1 (`crm_platform`): `sec.platform_create_organization` inserts the organization with the default AI limit (PLAT-05) and the `platform_audit` entry. Transaction 2 (`crm_app`, `app.org_id` = the new ID, Section 2.5.6): the default stages (OPP-01) are created and the first Org Admin is invited. `crm_platform` has no grant on `pipeline_stages`, so stages cannot be created in transaction 1 (v0.6, K9). If transaction 2 fails, the organization exists without stages or an invitation and PLAT-API-04 repeats it. `not_possible` uses the same wording as AUTH-09. | 422 |
| PLAT-API-04 | `POST /platform/organizations/{id}/first-admin-invitation` | Invite or re-invite the first Org Admin (`UserDirectory.invite_first_admin`†) | Super Admin | `{email, full_name}` | 202 `{first_admin_invitation}` | Only while the organization has no active Org Admin (D3-33). Runs as transaction 2 of PLAT-API-03 and also creates the default stages if they are missing (K9). | 409 `invalid_state` |
| PLAT-API-05 | `POST /platform/organizations/{id}/suspend` | Suspend with a reason (PLAT-04) (`OrganizationPlatformPort.set_status`) | Super Admin | `{reason}` | `PlatformOrgSummary` | Reason 1–500. Status `active`. | 409 `invalid_state` |
| PLAT-API-06 | `POST /platform/organizations/{id}/reactivate` | Reactivate with a reason (PLAT-04) (`OrganizationPlatformPort.set_status`) | Super Admin | `{reason}` | `PlatformOrgSummary` | Reason 1–500. Status `suspended`. | 409 `invalid_state` |
| PLAT-API-07 | `PUT /platform/organizations/{id}/ai-limit` | Set the monthly AI limit (PLAT-05) (`OrganizationPlatformPort.set_ai_limit`) | Super Admin | `{monthly_token_limit}` | `PlatformOrgSummary` | Integer ≥ 0 | – |
| PLAT-API-08 | `GET /platform/settings` | Trial and default AI limits, PLAT-05 (`PlatformSettingsService.get`†) | Super Admin | – | `{trial_ai_monthly_token_limit, default_ai_monthly_token_limit, updated_at, updated_by}` | – | – |
| PLAT-API-09 | `PATCH /platform/settings` | Change them (`PlatformSettingsService.update`†) | Super Admin | `{trial_ai_monthly_token_limit?, default_ai_monthly_token_limit?, expected_updated_at}` | as PLAT-API-08 | ≥ 0 | 409 `stale_record` |
| PLAT-API-10 | `GET /platform/health` | Health page, PLAT-08 (`PlatformHealthService.summary`†) | Super Admin | `window` = `24h` or `30d` | `{window, buckets: [{start, ai_requests, ai_errors, ai_timeouts, jobs_failed, jobs_dead, active_organizations, active_users}], totals}` | – | – |
| PLAT-API-11 | `GET /platform/audit-log` | Platform audit, PLAT-07 (`PlatformAuditService.search`†) | Super Admin | `action[]`, `platform_user_id`, `target_id`, `occurred_from`, `occurred_to`. Sort: `-occurred_at`. | Paged `{id, occurred_at, actor, action, target_type, target_id, reason, details}` | – | – |
| PLAT-API-12 | `GET /platform/me` | The signed-in Super Admin (`PlatformUserService.me`†) | Super Admin | – | `PlatformUserView` `{id, full_name, email, status}` | – | – |

**Not in the API:** there is no endpoint for creating Super Admins (PLAT-01: command-line only), for resetting their passwords or MFA (OQ-1 in Section 2), or for reading any organization's users or CRM data (PLAT-06).

## 3.9 Idempotency and Concurrency

### 3.9.1 Optimistic concurrency (UI-06, HLD 11)

- Every `PATCH` and every state-changing action on a record that a user may have open in a form or on the Kanban board carries `expected_updated_at`. This covers `assign`, `status`, `stage`, `convert`, deactivate and reactivate.
- The service locks the row (`SELECT … FOR UPDATE`) and compares the stored `updated_at` exactly (microseconds). On a mismatch it returns 409 `stale_record` with `details: [{"field": "body.expected_updated_at", "code": "stale_record"}]` and changes nothing. The client reloads (UI-06: "This record was updated by someone else – reload to see the changes").
- Every successful write sets `updated_at` to the transaction time and returns the new value.
- `archive`, `restore`, `erase` and bulk lead actions do not use `expected_updated_at`. Their effect does not depend on field values the user is looking at, and they are validated against the current state (D3-22).
- **Validate under lock (v0.7, L4).** A write is validated against values locked until commit, never against values read earlier without a lock:
  - Record rows are locked `FOR UPDATE`.
  - User rows that a check depends on are locked `FOR SHARE`. These are the target owner or assignee and, for bulk actions, the caller (D3-43).
  - `crm_tenant` has the `UPDATE` grants and policies that these locks require (Section 2.5.3).
- **Lock order (v0.7).** To keep deadlocks rare, every request takes locks in this order:
  1. the `organizations` row;
  2. `users` rows, in ascending `id`;
  3. CRM record rows, one table at a time, in ascending `id`.

  This applies to the single-record actions (LEAD-API-05 to 07) and to bulk actions (LEAD-API-09). PostgreSQL still detects any remaining deadlock. The transaction it aborts is rolled back completely (500), and the client may retry.

### 3.9.2 Idempotency

v1 has **no generic `Idempotency-Key` header**. Supporting it needs a stored key table, which Section 2 does not contain (D3-34). Retried requests are instead made safe as follows:

| Operation | What happens on a retry |
|---|---|
| Reads, `PUT` order and mapping, `PATCH` with `expected_updated_at` | The repeat is either harmless or refused with `stale_record` |
| State transitions (`status`, `stage`, `convert`, `archive`, `restore`, `erase`, closure, suspend) | The second call finds the new state and returns 409 `invalid_transition` or `invalid_state`. Nothing is applied twice. |
| Re-analyse | At most once per minute per lead (AI-02); a repeat returns 429 |
| Import commit | Allowed only from `validated`; a repeat returns 409 `invalid_state`, and rows are never saved twice |
| Export | While the user's earlier export is still `queued` or `building`, a repeat returns 429 `rate_limited` (one export at a time per user, 3.10.1). After it finishes, a repeat creates a second export, which is audited (v0.6, K12). |
| Refresh | The old token is spent. A repeat counts as reuse and revokes the session (AUTH-06). The SPA serializes refresh calls within one tab. Several tabs share one refresh cookie, so two tabs refreshing at the same moment would look like reuse. Coordination between tabs is an open question (OQ3-11). |
| Signup, forgot password, resend, change email | The response is identical. A repeat sends one more email, and earlier unused tokens of the same purpose are invalidated (Section 2.3.2). |
| `POST` create of a CRM record | A retry after a lost response can create a second record. The duplicate check (LEAD-07, CUST-04) warns the user. This is accepted for v1 (D3-34). |
| Follow-up outcome | Recorded once, only on an explicit user choice (409 `outcome_already_recorded` on repeat). Nothing is recorded when the editor or browser closes without a choice (3.8.18). |

### 3.9.3 Long operations (HLD 11)

Scoring, imports and exports return 202 with the resource and its status. Clients poll the resource:

- the lead for `ai_score_status`;
- `GET /imports/{id}`;
- `GET /exports/{id}`.

The suggested poll interval is every 2 seconds for up to 2 minutes, then every 10 seconds. Completion of imports also creates a notification (NOTIF-02). No server push is used for these in v1.

## 3.10 Rate Limiting and Security Considerations

### 3.10.1 Rate limits

FRD and HLD require these limits but set no numbers except AUTH-05 and AI-02. **The numbers below are proposed and need approval (D3-35).**

| Scope | Endpoint(s) | Limit | Where enforced | Source |
|---|---|---|---|---|
| Per IP | `POST /auth/signup` | 5 per hour | Nginx `limit_req` | AUTH-01b, HLD 10.3 |
| Per IP | `POST /auth/login`, `/auth/mfa` | 20 per minute | Nginx; per-IP counting in `auth.login_attempts` (`ip_attempt_count`) | AUTH-05 |
| Per account | Login | 5 failures in 15 minutes → locked 15 minutes | `auth.record_login_attempt` | AUTH-05 |
| Per IP | `/auth/forgot-password`, `/auth/verify-email/resend`, `/auth/change-email` | 5 per hour | Nginx | AUTH-08, HLD 10.3 |
| Per IP | `/ai/*` | 30 per minute | Nginx | HLD 10.3 |
| Per user | Interactive AI (follow-up, assistant) | One request in progress at a time | A transaction-level advisory lock per user, then a check for `ai_logs` rows of the user with an empty request `outcome` started in the last 2 minutes (Section 2.3.10). Older rows with an empty outcome (for example after a crash) do not block the user (v0.6, K13). This is the request outcome, not the follow-up decision, which may stay empty (3.8.18). | D3-29 |
| Per lead | Re-analyse | Once per minute | `leads.ai_scoring_started_at` | AI-02 |
| Per organization | AI tokens | Monthly limit | `ai_usage` reservation | AI-50, AI-51 |
| Per user | Exports | One export `queued` or `building` at a time | `exports` status | HLD 10.3 |
| Per IP | All other `/api` | 300 per minute | Nginx | Protects capacity (HLD 13) |

- **No new table is needed.** Every application limit uses a table that Section 2 already has. HLD 10.3 says application limits are "stored in PostgreSQL", and this design meets that.
- Limited requests return 429 `rate_limited` with `Retry-After`. AI token limits return 429 `ai_limit_reached` (AI-51).

### 3.10.2 Transport and browser security (HLD 10.2)

- HTTPS only, with HSTS.
- The SPA and the API are served from the same origin (Nginx serves the built SPA and proxies `/api`, HLD 12.2). HLD 10.2 "CORS: only the application's own origin" is therefore met by sending **no** CORS headers: same-origin requests need none, and every other origin is refused by the browser. The refresh cookie is `SameSite=Strict` with `Path=/api/v1/auth/refresh` (3.5). If the SPA is ever served from another origin, an allow-list with credentials would be needed (D3-40; v0.6, K18: the v0.5 wording implied that CORS headers were sent).
- Response headers on every API response:
  - `Cache-Control: no-store`, `Vary: Authorization`;
  - `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`;
  - frame protection.
- Content-Security-Policy is set on the SPA (Section 7).
- JSON responses are never served as HTML. The `Content-Type` is always explicit.
- AI text is returned as plain text with limited markup. The SPA renders it under AI-C10; the API never returns HTML.

### 3.10.3 Input handling

- Strict schemas (A2), maximum lengths on every string, and bounded arrays: `lead_ids` ≤ 100, multi-value filters ≤ 50 values, `stage_ids` ≤ 100.
- Text search escapes `%` and `_` (Section 2.6.3). No user value is ever concatenated into SQL (T-ARCH-13).
- Uploaded files are stored in organization-prefixed storage, never executed, and parsed only in the worker, including the header row (D3-27, v0.8).
- Exported CSV cells are escaped (IMP-08).

### 3.10.4 Logging and privacy

- The structured log records method, route template, status, duration, correlation ID, organization ID and user ID.
- Bodies are not logged. Headers are logged without `Authorization`, `Cookie` and `X-CSRF-Token`.
- The **query string is not logged** by the application or by Nginx. Section 8 configures the access-log format accordingly, because `q` may contain an email or phone number (HLD 10.4).
- One-time tokens never appear in URLs (Section 3.8.1).

### 3.10.5 Enumeration resistance

| Where | Measure |
|---|---|
| Signup, forgot password, resend verification, change email | Identical responses (AUTH-01a, AUTH-08) |
| Invitation | "Cannot be invited" without a reason (AUTH-09) |
| Login | One failure code, including for locked accounts, with a dummy password check (AUTH-04) |
| Records | 404 for invisible or malformed IDs (VIS-08) |
| Duplicate warnings | Hidden matches are only counted (D9) |
| Platform | Other principals get 403 on every route |

## 3.11 API Acceptance Test Matrix

These tests extend LLD §1.16–1.17 (`tests/api/`, `tests/isolation/`). They run against the FastAPI app with a real PostgreSQL database (bootstrap and migrations of Section 2) and a fake AI gateway. **None has been run yet**; this is the test design.

| ID | Scenario | Expected | Requirement |
|---|---|---|---|
| T-API-01 | Every route without a token (except the public list) | 401 `authentication_required`, ERR-01 body with `reference_id` | VIS-11, ERR-01 |
| T-API-02 | Every CRM route called by a Super Admin session; every `/platform` route called by an organization user | 403 | PLAT-06 |
| T-API-03 | Bodies and queries containing `organization_id`, `created_by`, `owner_at_close_id`, `ai_score`, `erased_at` or `status` (on create) | 422 `validation_failed`; nothing written | VIS-01, A2 |
| T-API-04 | User of organization A requests each ID-bearing route with an ID of organization B (path and body) | 404; the response is identical to that for a random UUID | VIS-08, VIS-10 |
| T-API-05 | Executive requests another executive's lead: detail, PATCH, assign, convert, history, scores, follow-up | 404 for all | LEAD acceptance, VIS-04 |
| T-API-06 | Viewer calls every write endpoint on a visible record | 403; no change | BR-007, AUTH acceptance |
| T-API-07 | Manager assigns a lead to a user outside the team | 404 `not_found` on `body.owner_id` | LEAD-04 acceptance |
| T-API-08 | Executive claims an unassigned lead; tries to assign it to someone else | Claim 200; other assignment 403 | LEAD-04 |
| T-API-09 | Change a user's role from Manager to Executive; repeat a list call with the same token | The list shrinks on the next request | VIS-11, ORG acceptance |
| T-API-10 | Deactivate a user; next request with the same access token | 401 | AUTH-10 |
| T-API-11 | Suspend an organization; next request by its user | 401; a platform audit entry exists | PLAT-04 |
| T-API-12 | Closing organization: Manager login refused; Org Admin login and export allowed; cancel restores Manager login | As stated | ORG-20, ORG-21 |
| T-API-13 | Signup with an existing email and with a new email | Byte-identical 202 responses; no organization created for the existing email | AUTH-01a |
| T-API-14 | Six failed logins within 15 minutes, then the correct password | 6th and 7th attempts get 401 `invalid_credentials` | AUTH-05 |
| T-API-15 | Used and expired reset tokens | 422 `invalid_token` | AUTH-08 |
| T-API-16 | Refresh token reused after rotation | 401 `invalid_refresh`; the next refresh with the newest token also fails (session revoked) | AUTH-06 |
| T-API-17 | Refresh or logout without `X-CSRF-Token`, or with one from another session | 403 `csrf_failed` | HLD 10.1 |
| T-API-18 | Super Admin login without MFA; with a wrong code; with a reused code | No session; 401 `invalid_mfa` | AUTH-12 |
| T-API-19 | Lead status transitions: every pair from §6.2 | Allowed pairs 200; others 409 `invalid_transition`; Lost without reason 422 | LEAD-06, BR-011 |
| T-API-20 | Convert a Contacted lead; convert a Qualified lead with "create opportunity"; with "Individual buyer" | 409; customer, contact and opportunity owned by the lead owner; contact without a customer | LEAD-10 to 14 acceptance |
| T-API-21 | Conversion where opportunity creation fails (invalid stage) | Nothing created; the lead is still Qualified | LEAD-12 |
| T-API-22 | PATCH a converted lead | 409 `record_read_only` | LEAD-14 |
| T-API-23 | Two users PATCH the same record with the same `expected_updated_at`; Kanban drag with a stale value | Second gets 409 `stale_record` | UI-06 |
| T-API-24 | Duplicate check: email in another case; phone "+91 98765 43210" vs "098765 43210" (country IN); a match not visible to the caller | Warnings; the hidden match is only counted | LEAD-07 acceptance, D9 |
| T-API-25 | Customer with an open opportunity archived | 409 `open_opportunities` | AUD-11 |
| T-API-26 | Contact linked to an archived customer | 422 `linked_record_archived` | CUST-06 acceptance |
| T-API-27 | Customer reassigned A → B with the default option | A's contacts and open opportunities on it move to B; others do not | CUST-07 acceptance |
| T-API-28 | Opportunity with no customer and no contact; negative value; Lost without reason; reopen from Won | 422; 422; 422; `closed_at`, `owner_at_close` and `lost_reason` cleared | OPP acceptance, OPP-12 |
| T-API-29 | Pipeline totals | Equal the sum of visible open opportunities per stage | OPP-11 acceptance |
| T-API-30 | Activity with `occurred_at` in the future | 422 `occurred_in_future` | ACT acceptance |
| T-API-31 | Executive creates a task assigned to another user | 403 | TASK-02 acceptance |
| T-API-32 | My Tasks: Pending task due yesterday vs Completed | Overdue group vs Completed group | TASK-03, TASK-04 acceptance |
| T-API-33 | Manager dashboard | Figures equal the sum of team members' dashboards (filtered by user) | DASH acceptance |
| T-API-34 | Deal won by A, then reassigned to B | Performance report credits A | D2, DASH acceptance |
| T-API-35 | Import of 100 rows with 3 invalid | 97 imported; the report lists the 3 with reasons; importer notified | IMP acceptance |
| T-API-36 | Export containing `=HYPERLINK(` in a note; Manager export | The cell is prefixed with `'`; no record outside the team | IMP-08, IMP-06 acceptance |
| T-API-37 | Export over 50,000 matching rows | 422 `export_too_large` | IMP-06, D3-28 |
| T-API-38 | Re-analyse twice within a minute; on a converted lead; by a Viewer | 429; 409; 403 | AI-02, D4 |
| T-API-39 | AI switched off: create lead; re-analyse; follow-up; chat | Lead created with `ai_disabled`; AI endpoints 403 `ai_disabled`; the fake gateway receives nothing | ORG-09, AI-C6, BR-013 |
| T-API-40 | Usage at 100% of the limit: AI endpoints, and creating a lead | 429 `ai_limit_reached`; lead `limit_reached`; CRM endpoints unaffected | AI-51 acceptance |
| T-API-41 | Follow-up generated; the user then closes the editor (and, separately, the browser tab) **without** choosing Save, Copy or Discard; the client sends no outcome call | No activity is created. The AI log entry of the draft keeps `followup_decision` and `followup_edit_percent` empty. No `discarded` decision is recorded automatically, by the client or by any server job. Revised in v0.6 (K1); depends on FC-3. | AI-26, AI-27; FC-3 (proposed change to the FRD §13.3 acceptance criterion) |
| T-API-42 | Assistant as an Executive: "show all leads in the organization" | Only own and unassigned leads in the answer links; tool-call log entries present | AI-32 acceptance, AI-40 |
| T-API-43 | Assistant answer links to a record not returned by tools; reopening a conversation after losing visibility | Link removed; link shown as not visible | AI-35, AI-30 |
| T-API-44 | Another user's conversation via GET, chat `conversation_id` or feedback | 404 | AI-30 |
| T-API-45 | Erase a lead, then search its email; read its history | No result; history shows "Erased"; an `erase` audit entry exists | AUD-20, AUD-21 acceptance |
| T-API-46 | Notification link to a record no longer visible | `visible: false`, `label: null`; opening returns 404 | NOTIF-03 acceptance |
| T-API-47 | Reassign a lead to another user | Exactly one notification, for the new owner | NOTIF-02 acceptance |
| T-API-48 | Last Org Admin deactivated, or role changed | 409 `last_org_admin` | ORG-03 |
| T-API-49 | Invite an email registered in another organization | 409 `cannot_invite` with no reason | AUTH-09 |
| T-API-50 | Contract: generated OpenAPI vs this section | Every endpoint, method, status code and schema listed here exists, and no unlisted route exists | FRD §19 item 2 |
| T-API-51 | Error bodies for 4xx and 5xx | Contain no stack trace, SQL, path or submitted value; `reference_id` matches the log | ERR-01, ERR-02 |
| T-API-52 | Every response | Carries `Cache-Control: no-store`; the query string is absent from application logs | 3.7, 3.10.4 |
| T-API-53 | Rate limits per Section 3.10.1 | 429 with `Retry-After` | AUTH-01b, HLD 10.3 |
| T-API-54 | Platform: suspend without reason; change AI limit; change settings | 422; `platform_audit` entries with old and new values | PLAT-04, PLAT-05, PLAT-07 |
| T-API-55 | Archived lead requested by an Executive; by a Manager | 404; 200 with `archived_at` | AUD-12, D3-20 |
| T-API-56 | Follow-up generated; the user explicitly selects Discard, so the client calls AIFU-API-02 with `decision = discarded`; then the call is repeated | First call 204: `followup_decision = discarded`, no activity created. Repeat 409 `outcome_already_recorded`. | AI-27; 3.8.18 |
| T-API-57 | Save as draft note: ACT-API-03 with `source = ai_followup_draft`, then AIFU-API-02 `saved` with its `activity_id`; also `saved` without `activity_id`, and with an activity of another lead | 201 and 204, `ai_logs.draft_activity_id` set; 422; 422 | AI-26, AI-27 |
| T-API-58 | Change password, change email and closure request with a wrong current password | 422 `current_password_incorrect`; the session stays valid; nothing changed | AUTH-11, AUTH-13, ORG-20; D3-37 |
| T-API-59 | Second export requested while the first is `queued` | 429 `rate_limited` with `Retry-After`; no second export row | HLD 10.3; 3.9.2 (K12) |
| T-API-60 | Second interactive AI request while one is running; then a request when the only empty-outcome log row is older than 2 minutes | 409 `answer_in_progress`; then accepted | D3-29 (K13) |
| T-API-61 | Bulk status change of 5 leads, one of them not visible and one with an invalid transition | 200: 3 updated; the other two reported with `not_found` and `invalid_transition`; 3 audit entries | LEAD-15; D3-38 (K7) |
| T-API-62 | Org Admin reassigns all records of user A to user B (USR-API-11) | 204; USR-API-10 then shows zero for A; every moved record audited; B notified | ORG-04, NOTIF-02; D3-17 |
| T-API-63 | Lead converted to a contact; LEAD-API-01 with `converted_contact_id` by the lead owner and by an Executive who cannot see the lead | The lead; an empty page | CUST-03, VIS-04; D3-42 (K3) |
| T-API-64 | **Concurrent bulk and single-record changes (v0.7).** Two database connections, with a test-only pause point after the bulk request has taken its locks and another before it takes them. Cases: <br>(a) While Manager M's bulk `assign` is paused before locking, an Org Admin reassigns lead L1 to a user outside M's team (LEAD-API-06) and commits. <br>(b) While a bulk `change_status` to `contacted` is paused before locking, lead L2 is converted (LEAD-API-08) and commits. <br>(c) While a bulk action holds its locks, a single PATCH or assign of a locked lead is sent with the `expected_updated_at` it read before. <br>(d) While a bulk `assign` holds the target user's `FOR SHARE` lock, the Org Admin deactivates that user (USR-API-08). The same deactivation is also committed before the bulk request locks. <br>(e) M's role is changed to Sales Executive, or a team member is moved out of M's team, after M's request context was built but before the bulk request locks. <br>(f) Two bulk requests on overlapping leads, listed in opposite orders. | (a) L1 is reported `not_found` and keeps the Org Admin's owner. <br>(b) L2 is reported `record_read_only` and stays converted. <br>(c) The single request waits, then gets 409 `stale_record`, and the bulk change stands. <br>(d) The deactivation waits until the bulk request commits. When it was committed first, the bulk request gets 422 `user_not_active` and changes nothing. <br>(e) 409 `context_changed`; no lead changed; no audit entry written. <br>(f) Both complete without a deadlock, and the final owner of each lead is the one set by the later commit. <br>In every case: no lead is changed by a caller who was not allowed to change it at commit time; every changed lead has exactly one audit entry for the change; the leads the bulk response reports as `updated` are exactly the leads that changed. | LEAD-04, LEAD-06, LEAD-15, UI-06, VIS-11; D3-38, D3-43 (L4) |
| T-API-65 | **Platform organization list (v0.7).** Two organizations with known numbers of users and known `ai_usage` for the current month. Call PLAT-API-01 with and without `status` and `q`, and PLAT-API-02. | `user_count` and `ai_tokens_this_month` equal the values returned by `sec.platform_org_overview()` for each organization; `ai_monthly_token_limit` equals the stored limit; no field is `null`. The responses contain only the `PlatformOrgSummary` fields. `crm_platform` still has no privilege on `users` or `ai_usage` (T-DB-09). | PLAT-02, PLAT-06, HLD 6.5 (L1) |
| T-API-66 | **Closure export (v0.8).** An Org Admin of a closing organization exports tasks and activities; the same request in an active organization | 202, and the file holds only that organization's visible, non-archived rows; 409 `invalid_state` | ORG-20, IMP-06; G3-1 |
| T-API-67 | **Import states (v0.8).** Upload; poll until the suggested mapping appears; confirm the mapping; cancel while `validating`; upload 10,001 rows; upload a non-UTF-8 file | `uploaded` with empty mapping, then the mapping; `validating`; 409 `invalid_state`; `failed` with `failure_code = too_many_rows`; `failed` with `not_utf8` | IMP-01, IMP-02; D3-27, G3-3, G3-6 |
| T-API-68 | **Account email (v0.8).** Signup, verify, log in; accept an invitation, log in; request an email change to a new address and to a registered address; confirm the change | Logins succeed with no further verification step; identical 202 responses, the confirmation goes to the new address and the notice to the registered one; no job payload holds an address; after confirmation the new email logs in | AUTH-02, AUTH-09, AUTH-13; D3-13, D3-14; G3-7, G3-8 |

## 3.12 Traceability

| Source | Requirement | API design element |
|---|---|---|
| FRD §15, HLD 11 | REST under `/api/v1`, endpoint groups, pagination, 409 on stale updates, async long operations, SSE | 3.2, 3.6, 3.8, 3.9 |
| FRD §16, ERR-01, ERR-02 | Error format and status codes | 3.4; T-API-01, T-API-51 |
| FRD VIS-01, VIS-10, BR-002 | Organization from the authenticated user; IDs checked | A1, A2, A4, 3.7; T-API-03, T-API-04 |
| FRD VIS-02 to VIS-07 | Visibility per role | 3.5.4; services with `VisibilityPolicy`; T-API-05, T-API-07, T-API-42 |
| FRD VIS-08 | Not visible → 404 before 403 | 3.4 order of checks; T-API-04, T-API-05 |
| FRD VIS-09 | Linked records named, open only if visible | `RecordLink` (3.3.4) |
| FRD VIS-11, AUTH-10 | Current role and status on every request | 3.5.2; T-API-09 to T-API-11 |
| FRD §4.1, BR-003, BR-007 | Permission matrix; Viewers read-only | 3.5.4; T-API-06 |
| FRD AUTH-01 to AUTH-13 | Account flows | 3.8.1, 3.8.2; email verification and pending email (Section 2.5.4; G3-7, G3-8); T-API-13 to T-API-18, T-API-68 |
| FRD ORG-01 to ORG-12 | Organization, users, teams, stages, AI settings, usage | 3.8.3 to 3.8.6; T-API-48, T-API-49 |
| FRD ORG-20 to ORG-22 | Closure | ORG-API-06 to 08; task and activity exports while closing (EXP-API-01, G3-1); T-API-12, T-API-66 |
| FRD PLAT-01 to PLAT-08 | Platform console | 3.8.21; T-API-02, T-API-11, T-API-54, T-API-65. PLAT-02 counts come from the existing `sec.platform_org_overview()` (Section 2.5.6), and `ai_monthly_token_limit` from the `crm_platform` column grant (Section 2.5.5) (v0.7, L1). |
| FRD LEAD-01 to LEAD-15, §6.2, §6.3 | Leads, lifecycle, conversion, bulk | 3.8.7; T-API-19 to T-API-24; bulk under row locks (LEAD-API-09, 3.9.1): T-API-61, T-API-64 |
| FRD CUST-01 to CUST-07 | Customers and contacts | 3.8.8, 3.8.9; T-API-25 to T-API-27 |
| FRD OPP-01 to OPP-14 | Stages and opportunities | 3.8.6, 3.8.10; T-API-28, T-API-29 |
| FRD TASK-01 to TASK-07, ACT-01 to ACT-04 | Tasks and activities | 3.8.11, 3.8.12; T-API-30 to T-API-32 |
| FRD DASH-01 to DASH-12 | Dashboard and report | 3.8.13; T-API-33, T-API-34 |
| FRD IMP-01 to IMP-08 | Import and export | 3.8.15: header read in the worker (D3-27), `validating` and `failure_code` (G3-3, G3-6); T-API-35 to T-API-37, T-API-67 |
| FRD NOTIF-01 to NOTIF-03 | Notifications | 3.8.14; T-API-46, T-API-47 |
| FRD AUD-01 to AUD-05, AUD-10 to AUD-13, AUD-20, AUD-21 | Audit, archive, erasure | 3.8.16, archive and erase actions; T-API-25, T-API-45, T-API-55 |
| FRD AI-C1 to AI-C10 | AI common rules | 3.8.17 to 3.8.20; A8; T-API-39, T-API-40 |
| FRD AI-01 to AI-13 | Lead scoring | 3.8.17; T-API-38 |
| FRD AI-20 to AI-28 | Follow-up | 3.8.18; T-API-41, T-API-56, T-API-57 |
| FRD AI-27; FRD §13.3 acceptance ("closing the editor … logs Discarded") | Follow-up outcome | Outcome recorded only on an explicit user choice (3.8.18). The difference from the FRD acceptance wording is proposed FRD change FC-3 (3.14.3), pending the Product Owner. T-API-41, T-API-56 |
| FRD AI-30 to AI-38 | Assistant, read-only, private | 3.8.19; T-API-42 to T-API-44 |
| FRD AI-40 to AI-44 | AI log | 3.8.20 |
| FRD AI-50 to AI-52 | Usage limits | ORG-API-05; 429 `ai_limit_reached`; T-API-40 |
| FRD UI-01, UI-04, UI-06 | Hidden actions, global search, stale record | `allowed_actions`; D3-6; 3.9.1 |
| BRD §8.3, §8.6, §8.7, §8.10, BR-005, BR-006 | No unauthorized data; authorized tools; human approval; no automatic actions | A8; AIAS-API-01 has no write path; AI-26 two-call flow |
| BRD §7 Security; HLD 10.1 to 10.4 | Tokens, CSRF, headers, rate limits, logging | 3.5, 3.10; T-API-16, T-API-17, T-API-52, T-API-53 |
| HLD 4.2, 4.3, 6.3 | Request pipeline, context, RLS context | 3.5.2, 3.7 |
| HLD 4.5, 9.6 | Streaming assistant with a bounded loop | AIAS-API-01 events |
| LLD §1.5 to §1.12 | Contexts, scopes, services, errors | A5, 3.4, service column of 3.8; R-11, R-12 |
| LLD Section 2.5 | Database identities and functions per endpoint | 3.5.2, 3.7, 3.8.21 |
| LLD §1.13 | Module layers and allowed dependencies | 3.8.0 rule; K2 to K4; ports in 3.15.2 (R-15, D3-36); X-1, X-2 |
| LLD §1.9 (R-5) | Event handlers in the same transaction; no savepoints | CUST-API-06, USR-API-11, LEAD-API-09 (D3-38); T-API-61, T-API-62 |
| LLD Section 2.5.3, 2.5.5 | Lock privileges for `crm_tenant` on `leads` and `users`; `crm_platform` column grant on `organizations` | LEAD-API-09 locks (D3-43); PLAT-API-01/02 (`ai_monthly_token_limit`, `status_reason`); T-API-64, T-API-65 |
| LLD Section 2.5.6 | `sec.platform_org_overview()` (owner `crm_fn_platform`, `EXECUTE` to `crm_platform`, T-DB-09, T-DB-21) | PLAT-API-01, PLAT-API-02 via `OrganizationPlatformPort` (v0.7, L1); X-5, X-6 |

## 3.13 Decisions Requiring Approval

The Project Owner, the sole approving authority, approved these with Section 3 on 2026-12-11 (LLD v1.0), except the open decision requests listed in Section 3.13.1, which stay open. D3-1 to D3-35 come from v0.5; D3-17 and D3-29 were clarified in v0.6 without changing their status. D3-36 to D3-42 are new in v0.6. D3-38 was revised in v0.7 and D3-43 is new in v0.7.

| # | Decision | Alternative | Reason |
|---|---|---|---|
| D3-1 | Uniform success envelope `{data, meta, warnings}`. | Bare resources; warnings in headers | Duplicate warnings (LEAD-07) need a place next to the saved record; one shape for every endpoint. |
| D3-2 | Access JWT signed with HS256, with `kid` for rotation. | EdDSA (asymmetric) | One service signs and verifies; no other party verifies tokens in v1. |
| D3-3 | Duplicate warnings: a read-only `duplicate-check` endpoint used by the form, **and** warnings returned on save. Saving is never blocked. | Refuse with 409 until the user confirms | FRD §16: duplicates are warnings, not errors; "the user may continue" (LEAD-07). |
| D3-4 | Business state changes are action endpoints, not `PATCH` fields. | Status and owner in `PATCH` | Separate permission, validation and audit action per change (AUD-01). |
| D3-5 | A malformed path UUID returns 404. | 422 | A malformed ID and a hidden ID look the same (VIS-08). |
| D3-6 | Global search (UI-04) is done by the SPA calling the four list endpoints with `q` and `page_size=5`, and merging. No `/search` endpoint. | A server `/search` endpoint (Section 2.6.3 says results are merged "in the service") | No owning module is needed, and each call applies its own visibility. The Section 2.6.3 wording needs aligning when it is approved (R-13). |
| D3-7 | Exact `total_items` on every list. | No totals, or estimates | The UI needs page counts; confirm in the performance test. |
| D3-8 | Unknown query parameters are rejected (422). | Ignore them | Catches typos and attempts to pass identity parameters (A2). |
| D3-9 | A locked account gets the same `invalid_credentials` response as a wrong password. | A "locked" message | No enumeration (AUTH-04). Users are told in the login screen help text that repeated failures lock the account for 15 minutes. |
| D3-10 | Wrong TOTP codes count as failed login attempts (AUTH-05 lockout). | A separate counter | Protects the 6-digit code from guessing without a new table. |
| D3-11 | The CSRF token is a session-bound HMAC in a readable `__Host-` cookie and is required as a header on refresh and logout. | A token kept only in SPA memory | Survives page reloads; bound to the session. |
| D3-12 | Viewers may change their own profile, password and email, mark notifications read, use the assistant and rate answers. | Viewers write nothing at all | These are not CRM records (BR-007 covers CRM data); the FRD gives every role the assistant and AUTH-11. |
| D3-13 | Accepting an invitation marks the email verified and does not log the user in. | Auto-login | Receiving the link proves the address. A normal login keeps one session-creation path (Section 2.5.4). |
| D3-14 | Changing to an email that is already registered returns the same 202 and sends the new address an "account exists" notice, like AUTH-01a. | Return 409 | AUTH-01a principle: no enumeration. |
| D3-15 | `GET /organization` returns all fields to Org Admins and a summary to other roles. | All fields to everyone | Least exposure; other roles need currency, country, time zone and the AI switch only. |
| D3-16 | Non-admins can list only users in their own visibility scope (`UserSummary`), and all team names. | No user list for non-admins | Needed for owner filters and assignment (LEAD-04, TASK-02); the FRD does not define a user directory for non-admins. |
| D3-17 | Bulk reassignment of a deactivated user's records (ORG-04) is synchronous, in the one request transaction: the `UserRecordsReassignmentRequested` event is handled by each CRM module (v0.6 clarification, K4). | A background job | No new job type or status endpoint; confirm the duration at NFR scale in the performance test (OQ3-7). |
| D3-18 | Teams and stages are returned unpaged. | Paged | Small, bounded sets used to fill drop-downs. |
| D3-19 | When removing a stage, its opportunities can move only to another **Open** stage. | Allow Won or Lost | Moving to Won or Lost would close deals in bulk and require lost reasons. |
| D3-20 | Archived records are returned (detail and `archived=only`) only to users with `record.archive`. Edits to archived records are refused (409 `record_archived`) until they are restored. | Anyone who could see the record before archiving | AUD-12 shows archived records to "users who can restore them". Refusing edits keeps archived data stable. **Refusing edits is a rule the FRD does not state; open decision request for the Project Owner.** |
| D3-21 | Only Org Admins can unassign a lead (set the owner to empty). | Managers too | LEAD-01 lets only Org Admins leave a lead unassigned; LEAD-04 is silent on unassigning. |
| D3-22 | No `expected_updated_at` on archive, restore, erase and bulk lead actions. | Required everywhere | These do not depend on displayed field values; bulk forms have no per-record version. |
| D3-23 | Erasure's second confirmation is the request body repeating the record ID. | A free-text phrase | The double confirmation itself is in the UI (AUD-20); this stops accidental API calls. |
| D3-24 | The owner rule of LEAD-01 is applied to customers, contacts and opportunities: the creator by default, and only Org Admins may choose another active user. | Any assigner may choose an owner at creation | The FRD states the rule for leads only; applied by analogy. **Open decision request for the Project Owner.** |
| D3-25 | Dashboard custom range up to 366 days. `upcoming_closes` returns a count, a value and the next 10 opportunities. | Unlimited range; a full list | Bounded query cost; §9.1 does not say how many to show. |
| D3-26 | Notification targets the user can no longer see get no label. | Show the label as in VIS-09 | NOTIF-03: the link respects visibility when opened. |
| D3-27 | **(revised v0.8)** The API does not parse uploaded CSV files, not even the header row. The worker reads the header, stores the suggested mapping, and the client polls the import (IMP-API-01, IMP-API-03). | v0.5 recommendation: read the header row in the API | Follows HLD 4.1 and 10.2 strictly, so the earlier deviation and its Principal Architect approval are no longer needed. It costs a short wait at IMP-02 step 2 and changes no product behaviour. |
| D3-28 | Exports with more than 50,000 matching rows are refused up front (422), rather than truncated. | Export the first 50,000 rows | A silently incomplete export is worse than a clear refusal; IMP-06 sets the maximum, not what happens above it. |
| D3-29 | One interactive AI request (follow-up or assistant answer) per user at a time. v0.6 clarification (K13): a per-user advisory lock, and only `ai_logs` rows with an empty request outcome started in the last 2 minutes count. | No limit | Protects the token limit and capacity; uses existing `ai_logs` rows. A crashed request does not block the user. |
| D3-30 | Follow-up purpose `custom` requires extra instructions. | Optional | A custom purpose has no meaning without them (AI-21). |
| D3-31 | A conversation title is the first 200 characters of its first question. | An AI-generated title | No extra AI call or data sent. |
| D3-32 | The assistant answer is sent as one validated block after progress events, not as raw text fragments. | Stream raw text | HLD 9.9 requires the links and display rules to be validated before showing; raw fragments could show unvalidated links. Progress events keep the user informed (HLD 4.5). |
| D3-33 | `first-admin-invitation` works only while the organization has no active Org Admin. | Any time | Super Admins must not manage organization users (PLAT-06); PLAT-03 covers only the first admin. |
| D3-34 | No generic `Idempotency-Key` in v1. | Idempotency keys on every `POST` | Needs a new table (Section 2 change). Natural idempotency covers state transitions (3.9.2). |
| D3-35 | The per-IP and per-user rate-limit numbers in 3.10.1. | Other values | Not stated in FRD or HLD; to be tuned in the load test. |
| D3-36 | **(v0.6)** Where an endpoint needs a check in a module above the calling module, the lower module declares a read-only **port** and the higher module implements it (dependency inversion). The ports are `CurrencyUsagePort`, `LeadReferencePort`, `LeadDuplicatePort` and `OpenOpportunityPort` (3.15.2, R-15). | Move the checks into higher modules; or relax the §1.13 layer rule | Keeps the §1.13 import rule without moving business rules out of their owning modules. It changes Section 1 (new interfaces and wiring). **Approved by the Project Owner (LLD v1.0).** |
| D3-37 | **(v0.6)** A wrong *current* password on an authenticated request (change password, change email, closure request) returns 422 `validation_failed` with detail `current_password_incorrect`, not 401. | 401 `invalid_credentials` | A 401 tells the SPA the session is lost and starts a refresh or logout. The FRD sets no status code for this case. |
| D3-38 | **(v0.6, revised v0.7)** Bulk lead actions run in one request transaction: <br>1. They lock the caller's and target user rows `FOR SHARE`. <br>2. They lock the visible requested leads `FOR UPDATE`, in ascending `id`, with the visibility scope in the locking query. <br>3. They validate every locked lead while the locks are held, skip failures and report them. <br>4. They update and audit the rest. <br>An unexpected error, including a deadlock, rolls back the whole batch. | A savepoint per lead; all-or-nothing; validating without locks | The Unit of Work has no savepoints and cannot discard the events of a rolled-back lead (LLD §1.9, R-5). Locking from validation to commit means no lead is changed on the strength of a value another transaction changed in between (T-API-64). LEAD-15 does not say whether a batch may partly succeed. The locking design is approved by the Project Owner (LLD v1.0). **Whether partial success with a per-lead report is acceptable remains an open decision request for the Project Owner.** |
| D3-39 | **(v0.6)** A new rating of an assistant answer replaces the earlier one. | A rating cannot be changed | AI-38 does not say; Section 2 keeps one rating per message (`ai_messages.feedback`). |
| D3-40 | **(v0.6)** The SPA and API are served from one origin, and no CORS headers are sent. | A CORS allow-list with credentials | HLD 12.2 serves the SPA from the Nginx container that proxies the API; HLD 10.2 allows only the application's own origin. |
| D3-41 | **(v0.6)** Public token flows that need both an `auth` function and an organization-scoped change (accepting an invitation, confirming an email change) use two transactions, as stated in 3.7. If the second transaction fails, the token is already spent and the user requests a new link (G3-7, G3-8). | One transaction across `crm_auth` and `crm_app` | Section 2 gives these steps to different database roles; one connection cannot hold both. G3-7 and G3-8 are resolved in Section 2 v0.6 without changing this. |
| D3-42 | **(v0.6)** The lead a contact was converted from is found with the lead filter `converted_contact_id`, not a field of `ContactView`. | A `converted_from_lead` field filled through a port | Customers sit below leads (§1.13), and the filter applies lead visibility. |
| D3-43 | **(v0.7)** Before a bulk lead action, the caller's own `users` row, and the rows of a Manager's team members, are locked `FOR SHARE` and re-read. If role, status or team membership differ from the request context, the whole request is refused with 409 `context_changed`, and the client may retry. | Evaluate the bulk action against the re-read values; or trust the context loaded at the start of the request | The context is loaded before any lock (§1.5). Without the re-check, a role change or team move committed between context load and the bulk write could let up to 100 changes run on rights the caller no longer has (VIS-11). Refusing the request is simpler and safer than re-deriving permissions halfway through it. A new error code (R-12). **Approved by the Project Owner (LLD v1.0).** |

### 3.13.1 Decision status (LLD v1.0)

The Project Owner is the sole approving authority (LLD v1.0). "Approved" means approved by the Project Owner on 2026-12-11 with Section 3. Items marked **Open** are not decided by that approval; each needs an explicit Project Owner decision. No external approval is required for any item.

| Item | Status | Interim behaviour or note | Outstanding action |
|---|---|---|---|
| D3-1 to D3-19, D3-21 to D3-23, D3-25, D3-26, D3-28 to D3-34, D3-39, D3-42 | Approved | – | – |
| D3-27 | Approved; revised to the HLD-compliant option (v0.8) | – | – |
| D3-35, D3-37, D3-40, D3-41 | Approved | D3-35 rate-limit numbers are to be tuned in the load test | Load test (D3-35) |
| D3-36 | Approved | Ports R-15 change Section 1 | Fold into Section 1 (document update) |
| D3-38 | Locking: approved. Partial success: **Open** decision request. | Per-lead results, as specified | Project Owner decision on partial success |
| D3-43 | Approved | – | – |
| D3-20, D3-24 | **Open** decision requests | Rules as written in 3.8 | Project Owner decision |
| FC-3 | **Open** (proposed FRD change) | 3.8.18: outcome only on an explicit choice. Differs from the FRD §13.3 acceptance wording. | Project Owner decision |
| OQ3-1, OQ3-2, OQ3-5, OQ3-6, OQ3-8, OQ3-9, OQ3-10 | Approved with the proposed answers; none adds a feature. OQ3-1 is implemented through G3-3. | – | – |
| OQ3-3 | **Open** decision request | FRD CUST-01 lists filters that contacts lack; no such filter is offered | Project Owner decision |
| OQ3-4 | **Open**; follows FC-3 | As FC-3 | Project Owner decision (with FC-3) |
| OQ3-7, OQ3-11, OQ3-12 | Approved with the proposed answers | Measured in the performance test (OQ3-7, OQ3-12); tabs coordinate in the SPA (OQ3-11) | Performance test (OQ3-7, OQ3-12) |
| G3-1 | Resolved in Section 2 v0.6; approved | Task and activity exports only while closing (closure-only scope as designed) | – |
| G3-2 | Closed: `full_name` stays `NOT NULL` with the provisional name | – | – |
| G3-3, G3-6 | Resolved in Section 2 v0.6; approved | – | – |
| G3-4, G3-5 | Closed while D3-17 and D3-34 hold | – | – |
| G3-7, G3-8 | Resolved in Section 2 v0.6; approved | – | – |
| G3-9 | Withdrawn (v0.7) | – | – |
| R-11, R-12, R-15 | Approved | Section 1 not yet consolidated | Fold into Section 1 (document update) |
| R-13, R-14 | Applied in Section 2 v0.6; approved | – | – |
| X-1 to X-3 | Approved: resolved by the R-15 ports | – | Fold into Section 1 |
| X-4 | Approved: `locale` is removed from `RequestContext` when Section 1 is consolidated | – | Fold into Section 1 |
| X-5 | Resolved in Section 2 v0.6; approved | – | – |
| X-6 | Approved: the composition root builds the port with a `crm_platform` unit of work | – | Fold into Section 1 |

Earlier references in this section to the "Database Owner" or "database owner" mean the role that was named as the Section 2 approver before LLD v1.0. Under v1.0, those decisions belong to the Project Owner.

## 3.14 Open Questions and Gaps

### 3.14.1 Open questions

| # | Question | Proposed answer | Affects |
|---|---|---|---|
| OQ3-1 | Should failure reasons of a whole import (for example more than 10,000 rows, or a non-UTF-8 body) be shown? `imports` has no reason column. | Yes; see G3-3. | IMP-API-03 |
| OQ3-2 | IMP-02 step 3 says invalid rows are "shown" with row number and reason. Is a downloadable report (IMP-API-04) enough for v1, or is an in-page table required? | The report and counts are enough for v1. An in-page table needs either the API reading the report file or a new table. | IMP-API-04 |
| OQ3-3 | CUST-01 lists industry and company-size filters for contacts, but contacts have neither field. Do they mean the contact's customer's industry and size? | Yes; until confirmed, contacts filter by owner, customer and "individual buyers only". | CON-API-01 |
| OQ3-4 | If a user closes the editor or the browser without choosing Save, Copy or Discard, should the follow-up be logged as Discarded? | **No (v0.6, K1):** the decision stays empty and nothing is recorded automatically; an explicit Discard is recorded through AIFU-API-02. KPI 3 counts drafts with no decision separately. This differs from the FRD §13.3 acceptance criterion, so it is raised as FC-3 (3.14.3) and is not approved until the Product Owner decides. | AIFU-API-02, T-API-41, T-API-56, KPI 3 |
| OQ3-5 | Should Org Admins be able to view login and security events (AUD-04)? | Not in v1 (no FRD requirement); add `GET /audit-log/security-events` if wanted. | 3.8.16 |
| OQ3-6 | Can an Org Admin change a team's manager? ORG-05 lists create, rename and delete only. | Not in v1; delete and recreate the team. | TEAM-API-04 |
| OQ3-7 | What is the largest bulk reassignment (ORG-04) to support synchronously? | Measure in the performance test; switch to a job if it exceeds the 15-second statement timeout. | USR-API-11, D3-17 |
| OQ3-8 | Should the sales performance CSV export be recorded in the audit trail like record exports (IMP-07)? | No; it contains aggregates, not records. | DASH-API-03 |
| OQ3-9 | Should a user be able to delete their own assistant conversations? | Not in v1 (FRD gives only 12-month retention). | 3.8.19 |
| OQ3-10 | Should `GET /organization` expose `viewer_scope` to non-admins? | No; only Org Admins need it. | ORG-API-01 |
| OQ3-11 | **(v0.6)** Several browser tabs share one refresh cookie. Two tabs refreshing at the same moment would present the same token twice, which AUTH-06 treats as reuse and answers by revoking the session. How should tabs coordinate? | The SPA lets one tab refresh and shares the new access token with the others (for example through a `BroadcastChannel` and a Web Lock). No server change. If this is not enough, a short grace period for the previous token would change AUTH-06 and needs approval. | AUTH-API-06, T-API-16 |
| OQ3-12 | **(v0.7)** `sec.platform_org_overview()` takes no parameters and returns every organization's counts. PLAT-API-01 filters, sorts and pages after it, so each list call counts users and AI usage for all organizations. Is that acceptable at the expected number of organizations? | Measure in the performance test. If it is too slow, give the function filter and paging parameters (a Section 2 change for the database owner). | PLAT-API-01, X-5 |

**Still open from earlier documents:**

- **FRD open question 4** (trial and default AI limits): PLAT-API-08/09 manage the values, and the database seeds placeholders.
- **Section 2 decisions (status in Section 2.14.1).** AD-1 and AD-2 are approved by the Project Owner (the HLD 6.2 text is not yet amended); PD-1 to PD-7 and FC-1 remain open decision requests for the Project Owner. They affect this section as follows:
  - AD-1: which identity runs worker-only functions;
  - PD-6: editing erased records;
  - PD-5 and PD-7: task visibility in TASK-API-01/04;
  - FC-1: Manager task visibility.

### 3.14.2 Gaps in Section 2 found while writing this section (Section 2 not modified)

| # | Gap | Effect | Proposed Section 2 change |
|---|---|---|---|
| G3-1 | Closure export cannot include tasks and activities. **Reviewed in v0.7:** see the table below. | Resolved in Section 2 v0.6 (v0.8): tasks and activities are exportable while closing | See below |
| G3-2 | `users.full_name` is `NOT NULL`, but AUTH-09 says the invited user sets their name. | The invitation needs a provisional name | Keep `NOT NULL` with the admin-entered provisional name (USR-API-04), which the invitee replaces; or make it nullable while `status = 'invited'`. **Closed (v0.8):** the first option; no Section 2 change. |
| G3-3 | `imports` has no failure-reason column (OQ3-1). | Whole-file failures cannot be explained | Add `failure_code text NULL` with a value set. **Applied in Section 2 v0.6 (2.3.7).** |
| G3-4 | Notification types include no "bulk reassignment finished". | None while D3-17 (synchronous) holds | Only if D3-17 changes to a job. **Closed (v0.8).** |
| G3-5 | No idempotency key store. | None while D3-34 holds | Only if idempotency keys are approved. **Closed (v0.8).** |
| G3-6 | **(v0.6)** No import status for "validation requested". **Reviewed in v0.7:** see below. | Resolved in Section 2 v0.6 (`validating`). Before: after a page reload the client could not tell "not yet mapped" from "validation running". | See below |
| G3-7 | **(v0.6, widened v0.7)** Nothing marks an email as verified. **Reviewed in v0.7:** see below. | Resolved in Section 2 v0.6. Before: users created by signup or invitation could not log in. | See below |
| G3-8 | **(v0.6)** The email job has no permitted source for the new address in an email change. **Reviewed in v0.7:** see below. | Resolved in Section 2 v0.6. Before: the email-change confirmation could not be sent as designed. | See below |
| G3-9 | **Withdrawn in v0.7 (L1).** v0.6 said `crm_platform` had no function returning the PLAT-02 counts. `sec.platform_org_overview()` (Section 2.5.6; owner `crm_fn_platform`, `EXECUTE` to `crm_platform`) returns them. | None. PLAT-API-01 returns the counts. | None |

**Review of the remaining Section 2 gaps (v0.7; status updated in v0.8).** The minimum changes below were made in Section 2 v0.6 (Project Owner Accepted), with these refinements: G3-1 allows the two types for closing organizations only; G3-8 also adds `pending_email_requested_at` for expiry and `auth.get_pending_email` for the email job, and the request decides between the confirmation link and the D3-14 notice (the payload-rule alternative is not used). They are approved by the Project Owner with Sections 2 and 3 (LLD v1.0, 3.16).

| # | Exact database limitation (Section 2 v0.4) | Affected API and service | Minimum proposed Section 2 change | Approver | Status |
|---|---|---|---|---|---|
| G3-1 | The CHECK on `exports.record_type` allows only `lead`, `customer`, `contact` and `opportunity` (2.3.7). An export row for tasks or activities is rejected, and no other export path exists. ORG-20 requires that Org Admins of a closing organization "can download a full export (all record types, activities and tasks)". | EXP-API-01 to 04 during closure (ORG-API-06/07). `ExportService.create`; the dataio export job, which reads tasks and activities through `TaskService` and `ActivityService` (dataio may depend on work, §1.13). | Add `task` and `activity` to the CHECK on `exports.record_type`, using the value-set change of 2.8.3 (`NOT VALID`, validate, drop the old constraint). No new column, grant, policy or function; `crm_tenant` already inserts and updates `exports`. Once approved, Section 3 adds the list filters for these two types. IMP-06 lists only four exportable types, so whether tasks and activities may be exported **outside** closure is a product decision. The recommendation is closure only. | Database owner (schema); Product Owner (export outside closure); Principal Architect | Resolved in Section 2 v0.6 (v0.8) |
| G3-6 | The CHECK on `imports.status` allows `uploaded`, `validated`, `importing`, `completed`, `failed` and `cancelled` (2.3.7). No value means "mapping confirmed, validation queued or running". `column_mapping` is already filled with the suggestion at upload, so its presence cannot show this either. | IMP-API-02 (sets the state), IMP-API-03 (shows it), IMP-API-05 and 06 (state rules). `ImportService.confirm_mapping`, `get`, `commit` and `cancel`; the import validation job. | Add `validating` to the CHECK on `imports.status` (2.8.3 value-set change). IMP-API-02 sets it; the worker changes it to `validated` or `failed`. `crm_tenant` already has `UPDATE` on `status`. No new column. Once approved: cancel and re-mapping while `validating` return 409 `invalid_state`. This changes no user-visible business rule. | Database owner; Principal Architect | Resolved in Section 2 v0.6 (v0.8) |
| G3-7 | `auth.credentials.email_verified_at` is set by **no** function in 2.5.4. `auth.consume_one_time_token` returns the principal, the organization and the new email, and marks the token used; nothing more is specified. No login role has any privilege on `auth` tables. `auth.find_login_credential` returns the verified flag, and login refuses unverified users (AUTH-02). As specified, every user created by signup (AUTH-01) or by invitation (AUTH-09, D3-13) would stay unverified and could never log in. | AUTH-API-02 (`IdentityService.verify_email`), AUTH-API-10 (`accept_invitation`), AUTH-API-04 (`login`). | Specify that `auth.consume_one_time_token` also sets `email_verified_at = now()` on the token's credential when the purpose is `email_verification` or `invitation`, in the same statement that marks the token used. It is the same function, with the same owner (`crm_fn_auth`) and the same grant (`crm_auth`). No new function, column or grant. | Database owner; Security Reviewer | Resolved in Section 2 v0.6 (v0.8) |
| G3-8 | The confirmation link must be sent to the **new** address (AUTH-13), and the job issues the token at send time with `auth.issue_one_time_token(…, new_email)` (`crm_worker`). Three rules leave the job without a permitted source for that address: <br>• job payloads may hold no personal data (2.3.11, D2-16); <br>• `crm_app` has no function that stores a pending address; `auth.set_login_email` changes the login email at once, which AUTH-13 allows only after verification; <br>• the only column for a new address, `one_time_tokens.new_email_normalized`, is written when the token is issued, which is too late. <br>The D3-14 notice to an already-registered new address has the same problem. The notice to the old address can be read from `users`. | AUTH-API-11 (`IdentityService.request_email_change`), AUTH-API-12 (`confirm_email_change`); the `email.send` job for purpose `email_change`. | The minimum change that keeps both the payload rule and the "token issued at send time" rule: <br>• add one nullable column `auth.credentials.pending_email_normalized`; <br>• add one `auth` function, executable by `crm_app` with the same organization and user check as `set_login_email`, that sets it; <br>• `issue_one_time_token` reads the column for `email_change`; <br>• consuming the token clears it. <br>Alternative, not recommended: an exception to the payload rule for `email_change`, which keeps an address in `jobs` for 14 days. | Database owner; Security Reviewer; Principal Architect (only for the payload-rule alternative) | Resolved in Section 2 v0.6 (v0.8) |

### 3.14.3 Proposed FRD change (FRD not modified)

| # | FRD text | Proposed change | Reason | Decision owner | Status |
|---|---|---|---|---|---|
| FC-3 | §13.3 acceptance criterion for AI-26/AI-27: "Closing the editor without saving or copying logs the outcome as Discarded." | "Closing the editor or the browser without choosing Save, Copy or Discard records no outcome and creates no activity. An explicit Discard is logged as Discarded." | A browser cannot reliably report that it was closed, so an automatic Discarded would be recorded only sometimes, and KPI 3 would mix real and assumed discards. Recording only explicit choices keeps the KPI accurate (OQ3-4). AI-27 itself (Saved, Copied or Discarded, with the edit percentage) is unchanged. | Project Owner | **Open decision request.** Until the Project Owner decides it, 3.8.18, T-API-41 and OQ3-4 are a proposal that differs from the FRD acceptance wording. |

FC-1 (Section 2, Manager task visibility) and FC-2 (proposed earlier) remain open decision requests for the Project Owner.

## 3.15 Proposed Refinements to Sections 1 and 2 (not applied)

Section 1 is **not changed** by this document version. R-13, R-14 and X-5 were applied in Section 2 v0.6. The other items are approved by the Project Owner with Section 3 (LLD v1.0) and take effect when Section 1 is next consolidated. Everything Section 3 needs is listed here so that each change can be traced to the endpoints that need it.

| # | Section | Refinement | Detail |
|---|---|---|---|
| R-11 | §1.8 service interfaces | New methods and signature changes used by Section 3 (every † in 3.8) | 3.15.1 |
| R-12 | §1.12 errors | Add the subclasses marked "(new)" in 3.4, each under its parent (`ValidationFailed`, `AuthenticationRequired`, `PermissionDenied`, `Conflict`). | 3.4 |
| R-13 | §2.6.3 global search | Align the wording with D3-6 (results merged in the SPA). **Applied in Section 2 v0.6.** | D3-6 |
| R-14 | Section 2 tables and functions | G3-1, G3-3 and G3-6 to G3-8: **applied in Section 2 v0.6.** G3-2 is closed with no change; G3-9 is withdrawn (v0.7). | 3.14.2 |
| R-15 | §1.8, §1.13 | Dependency-inversion ports, if D3-36 is approved. | 3.15.2 |
| X-1 to X-6 | Sections 1 and 2 | Inconsistencies or unstated points already present in Sections 1 and 2, found by this review (X-5 and X-6 in v0.7). | 3.15.3 |

### 3.15.1 R-11: service-interface traceability

Conventions for all entries: first parameter `ctx` (or `pctx` for platform), DTOs in and out, `@read_only` on reads (§1.8.1). "Changed" means the method exists in Section 1 with a different signature or return type. "New" means Section 1 does not declare it.

**Changed signatures:**

| Module | Method | Change | Used by |
|---|---|---|---|
| leads | `LeadService.assign` | Add `expected_updated_at` | LEAD-API-06 |
| leads | `LeadService.change_status` | Add `expected_updated_at` | LEAD-API-07 |
| leads | `LeadService.convert` | Add `expected_updated_at` | LEAD-API-08 |
| leads | `LeadFilter` (DTO) | Add `converted_contact_id` (D3-42) | LEAD-API-01; ACT-API-01 |
| customers | `CustomerService.assign` | Add `expected_updated_at`; `cascade` keeps its meaning (`reassign_linked`) | CUST-API-06 |
| customers | `ContactService.assign` | Add `expected_updated_at` | CON-API-06 |
| sales | `OpportunityService.assign` | Add `expected_updated_at` | OPP-API-07 |
| sales | `OpportunityService.pipeline_summary` | Add filters (`owner_id[]`, `customer_id`) | OPP-API-02 |
| work | `TaskService.my_tasks` | Add `group` and `PageRequest`; return `Page[TaskView]` | TASK-API-02 |
| work | `ActivityService.log` | Return the activity and the optional follow-up task | ACT-API-03 |
| audit | `AuditService.history` | Add `PageRequest`; return `Page[AuditEntryView]` | LEAD-API-13, OPP-API-10 |
| ai | `AIScoringService.history` | Add `PageRequest`; return `Page[ScoreRecordView]` | AISC-API-02 |
| organization | `OrganizationPlatformPort.list_organizations` | **(v0.7)** Add a filter (`status[]`, name text) and a sort. `OrgPlatformSummary` carries `user_count`, `ai_tokens_this_month` (from `sec.platform_org_overview()`) and `ai_monthly_token_limit` (column grant). | PLAT-API-01 |

**New methods:**

| Module | Methods | Used by |
|---|---|---|
| identity | `IdentityService.signup`, `verify_email`, `resend_verification`, `login`, `verify_mfa`, `request_password_reset`, `reset_password`, `accept_invitation`, `request_email_change`, `confirm_email_change`, `change_password` | AUTH-API-01 to 05, 08 to 12; ME-API-03 |
| identity | `SessionService.refresh`, `logout`, `revoke_all` | AUTH-API-06, 07; USR-API-12 |
| organization | `UserDirectory.list_users`, `invite`, `resend_invitation`, `cancel_invitation`, `update_user`, `deactivate`, `reactivate`, `update_profile`, `request_reassignment` (publishes `UserRecordsReassignmentRequested`), `invite_first_admin` (also creates missing default stages, K9) | USR-API-01, 04 to 09, 11; ME-API-02; PLAT-API-03, 04 |
| organization | `TeamService.list`, `get`, `create`, `rename`, `delete` | TEAM-API-01 to 05 |
| organization | `PipelineService.list_stages`, `add_stage`, `rename_stage`, `reorder_stages`, `remove_stage` (called by sales after it moves the opportunities) | STG-API-01 to 05 |
| organization | `OrganizationService.closure_state` | ORG-API-06 (and the 200 response of ORG-API-07) |
| organization | `OrganizationPlatformPort.get_organization` | PLAT-API-02 |
| leads | `LeadService.history`; `LeadService.find_by_converted_contact` | LEAD-API-13; ACT-API-01 |
| customers | `CustomerService.check_duplicates`, `restore` | CUST-API-02, 08 |
| customers | `ContactService.check_duplicates`, `archive`, `restore` | CON-API-02, 07, 08 |
| sales | `OpportunityService.archive`, `restore`, `history`, `remove_stage` | OPP-API-08 to 10; STG-API-05 |
| work | `TaskService.get`, `my_tasks_summary`, `archive`, `restore` | TASK-API-03, 04, 07, 08 |
| work | `ActivityService.get`, `archive`, `restore` | ACT-API-02, 05, 06 |
| reporting | `ReportingService.dashboard`, `sales_performance`, `sales_performance_csv`, `ownership_summary` | DASH-API-01 to 03; USR-API-10 |
| notifications | `NotificationService.list`, `unread_count`, `mark_read`, `mark_all_read` | NOTIF-API-01 to 04 |
| dataio | `ImportService.upload`, `confirm_mapping`, `get`, `report_link`, `commit`, `cancel`, `list` | IMP-API-01 to 07 |
| dataio | `ExportService.create`, `get`, `download_link`, `list` | EXP-API-01 to 04 |
| ai | `AssistantService.get_conversation` | AIAS-API-03 |
| ai | `AILogService.search`, `get` | AIADM-API-01, 02 |
| platform | `PlatformSettingsService.get`, `update`; `PlatformHealthService.summary`; `PlatformAuditService.search`; `PlatformUserService.me` | PLAT-API-08 to 12 |

**DTO changes made in Section 3 v0.6 (no Section 1 change needed, listed for traceability):** `LeadView.ai` without `latest` (K2); `ContactView` without `converted_from_lead` (K3); `CustomerView` without `open_opportunity_count` and CUST-API-06 without counts (K5); `StageView` without `opportunity_count` (K18); `MeView` without `locale` (K14); PLAT-API-02 without `closure_due_at` (K8). v0.7: `PlatformOrgSummary.user_count` and `ai_tokens_this_month` are always filled, no longer `null` (L1). `LeadService.bulk_update` keeps its Section 1 signature; the locking of D3-38 and D3-43 is inside its implementation. v0.8: `ImportView.failure_code`; `ExportService.create` accepts `task` and `activity` while closing, with no signature change.

### 3.15.2 R-15: dependency-inversion ports (D3-36: approved by the Project Owner, LLD v1.0)

Each port is declared, read-only, in the lower module and implemented in the higher module. The composition root wires them (§1.8.2). No module imports a higher module.

| Port | Declared in | Implemented in | Question it answers | Used by |
|---|---|---|---|---|
| `CurrencyUsagePort` | organization | leads, sales | Does any lead or opportunity of the organization hold a monetary value? (ORG-01 currency lock) | ORG-API-02 |
| `LeadReferencePort` | sales | leads | Is this lead visible to `ctx`, and what is its `RecordLink`? | OPP-API-03, OPP-API-05 (`associated_lead_id`); OPP-API-04 (link) |
| `LeadDuplicatePort` | customers | leads | Which visible leads match this email or phone? (CUST-04 → LEAD-07 rules) | CON-API-02, CON-API-03, CON-API-05 (warnings) |
| `OpenOpportunityPort` | customers | sales | Does this customer have an opportunity in an Open stage? (AUD-11) | CUST-API-07 |

If D3-36 is not approved, the alternatives are: move each check into a module above both (for example an application-level orchestrator), or change the §1.13 layer order. Either would change Section 1.

### 3.15.3 Inconsistencies already present in Sections 1 and 2

These are not caused by Section 3. They are recorded so that the owners of Sections 1 and 2 can correct them when those sections are next revised.

| # | Where | Inconsistency | Proposed resolution |
|---|---|---|---|
| X-1 | §1.8.3 `CustomerService.archive` ("AUD-11 check via sales ref"); Section 2 customers table note ("checked by the sales service, called by the customer service") | The customers module would call sales, which sits above it (§1.13). | `OpenOpportunityPort` (R-15). |
| X-2 | §2.6.2 `ix_contacts__org_email_dup` and `ix_contacts__org_phone_dup` ("duplicate checks across leads **and** contacts"); §1.8.3 `ContactService` | CUST-04 compares contacts with leads, but customers sits below leads. | `LeadDuplicatePort` (R-15). |
| X-3 | §1.3 responsibility matrix and §1.13; stage removal and the currency lock | Organization owns stages and settings, but removing a stage moves opportunities (sales) and the currency lock reads leads and sales. | Stage removal starts in sales (STG-API-05); currency lock through `CurrencyUsagePort`. |
| X-4 | §1.4 `RequestContext.locale`; Section 2.3.1 `users` | The context has a locale, but `users` has no locale column and the FRD defines no language setting. | Remove `locale` from `RequestContext`, or add a column if a language setting is later required. Section 3 exposes no locale (K14). |
| X-5 | **(v0.7)** §2.5.6 `platform_org_overview()`; checklist item 17 and T-DB-21; T-DB-09 | The function is cross-organization and returns name, created date and status as well as counts. Checklist item 17 says cross-organization functions return "only IDs or counts", with `claim_jobs` as the only exception, and T-DB-21 checks signatures against that allow-list. Section 2.5.6 lists T-DB-09 as the function's test, but T-DB-09 checks table privileges, not the function's output. "AI tokens this month" is not defined: it could be `tokens_used` alone or include `tokens_reserved`, and the month is presumably the UTC month (AI-50). | Name the function as a second exception in checklist item 17 and the T-DB-21 allow-list. Its non-count columns are all columns `crm_platform` may already read (2.5.5). Define the value as `tokens_used` of the current UTC month. Add an output test for the function to T-DB-21 or T-DB-28. Until then, T-API-65 checks it through the API. |
| X-6 | **(v0.7)** §1.8.3 `OrganizationPlatformPort` (organization module); §1.14 contract C8; Section 2.15 R-10 | The port takes a `PlatformContext` and must run as `crm_platform`. C8 lets only `g1crm.modules.platform.repository` import the platform engine, and R-10 gives `crm_platform` to the platform module. Section 1 does not say how the organization module's implementation of the port obtains a `crm_platform` session. | The composition root, which may import `g1crm.shared.db.*` under C8, builds the port with a `crm_platform` unit of work. The port's repository uses only that session and never a tenant scope. Or move the implementation into the platform module. This is a Section 1 decision (decided by the Project Owner, LLD v1.0: see Status below). |

**Status (LLD v1.0).** X-5 is resolved in Section 2 v0.6 (2.5.6, checklist item 17, T-DB-21). X-1 to X-4 and X-6 are approved by the Project Owner with the resolutions above (X-6: the composition root option); they still have to be folded into Section 1 (document update).

## 3.16 Approval

**Section:** 3 – API Contracts (v0.8)  
**Status:** **Approved by the Project Owner** (sole approving authority) on 2026-12-11, subject to the open decision requests: D3-20, D3-24, the partial-success part of D3-38, FC-3, OQ3-3 and OQ3-4 (Section 3.13.1), together with the Section 2 open items in Section 2.14.1. These stay open until the Project Owner decides each one. Section 2 (v0.6), on which this section depends, is approved on the same date. External reviewer sign-offs are not applicable (LLD v1.0, "Approval Authority").

**Approval history**

| Date | Version | Authority | Decision |
|---|---|---|---|
| 2026-12-11 | Section 3 v0.8 (LLD v0.9) | Project Owner | Technical recommendations accepted (recorded then as "Project Owner Accepted") |
| 2026-12-11 | Section 3 v0.8 (LLD v1.0) | Project Owner, sole approving authority | **Approved**, subject to the open decision requests above |

**Outstanding actions after approval** (none is an approval):

| Item | Action |
|---|---|
| D3-20, D3-24, D3-38 (partial success), FC-3, OQ3-3, OQ3-4 | Project Owner decision |
| R-11, R-12, R-15; X-1 to X-4, X-6 | Fold into Section 1 when it is next consolidated |
| D3-35; OQ3-7, OQ3-12 | Confirm in the load and performance tests |
| Every T-API test (3.11) | Must pass before the endpoints it covers are accepted; approval of this section does not waive any test |

| Role | Name | Decision | Date |
|---|---|---|---|
| Project Owner (sole approving authority) | – | **Approved (v0.8)**, subject to the open decision requests | 2026-12-11 |
| Principal Architect | – | Not applicable: no separate approver (v1.0) | – |
| Technical Lead | – | Not applicable: no separate approver (v1.0) | – |
| Security Reviewer | – | Not applicable: no separate approver (v1.0) | – |
| Database owner (Principal Database Architect) | – | Not applicable: no separate approver (v1.0) | – |
| Product Owner | – | Not applicable: no separate approver (v1.0); product decisions are taken by the Project Owner | – |

---

# 4. Authentication and Session Design

**Section version:** 0.1 (draft)  
**Status:** **Proposed. Not approved.** Awaiting review by the Project Owner, the sole approving authority. Nothing in this section is in force until the Project Owner approves it. Every decision in it is a proposal (Section 4.17).  
**Scope:** how organization users and Super Admins are registered, verified, authenticated and kept signed in, and how sessions are created, checked, rotated and ended. Covers the `identity` module, its use of the `crm_auth`, `crm_app`, `crm_worker` and `crm_platform` database identities, the `auth.*` functions, rate limiting, lockout, security events, error contracts, concurrency, tests and traceability.  
**Authority:** BRD v1.2, FRD v1.2, HLD v1.1 and LLD Sections 1 to 3 (approved, LLD v1.0) are authoritative. This section implements the approved API contracts of Section 3 (3.5, 3.8.1, 3.8.2) and the approved database design of Section 2 (2.3.2, 2.5.4). It does not change them. Where it needs something they do not provide, the need is recorded as a gap (Section 4.19) or a proposed refinement, not applied.  
**Not in scope:** Python code, migrations, SQL execution, the email delivery service, the CAPTCHA provider, the SPA (Section 7), deployment and secret distribution (Section 8), the job runner itself (Section 5).  
**Sections 1, 2 and 3 are not modified.** Changes this section needs in them are listed in Sections 4.19 and 4.21.

## 4.0 Change Log

| Version | Date | Summary |
|---|---|---|
| 0.1 | 2026-12-11 | First draft for Project Owner review. Detailed authentication and session design; flows and sequence diagrams; database interaction and transaction boundaries; rate limiting and lockout; security events; error contracts; concurrency; tests T-AUTH-01 to T-AUTH-52; decision register D4-1 to D4-24; open questions OQ4-1 to OQ4-10; gaps G4-1 to G4-8 in Section 2 function specifications; proposed Section 1 refinements R-16 to R-19; self-review with inconsistencies Y-1 to Y-12. No approved section is changed. |

## 4.1 Design Principles

| # | Principle | Source |
|---|---|---|
| AU1 | **Tokens prove identity only.** The access token carries the principal ID, the session ID and the expiry. It carries no role, team, organization, status, permission or principal kind. Everything that decides access is read from the database on every request. | FRD VIS-11; HLD 4.2, 10.1; Section 3.5.1 |
| AU2 | **No RLS bypass for authentication.** Pre-authentication lookups go only through the `auth.*` `SECURITY DEFINER` functions of Section 2.5.4, executed by the identity that Section 2 grants them to. No login role reads an `auth` table directly. | HLD 6.4; Section 2.5.4 |
| AU3 | **Session creation is linked to the status check.** A session is created only inside the `crm_app` (or `crm_platform`) transaction that has just read the user's (or Super Admin's) status under a `FOR SHARE` lock, and only from a fresh, unconsumed, successful login attempt. | Section 2.5.4 (C8), AD-2 |
| AU4 | **Organization and platform authentication are separate.** Super Admins are a different principal kind, with their own tables, database identity (`crm_platform`), session rules (MFA, 8 hours) and audit (`platform_audit`). A session of one kind is refused on every route of the other. | FRD PLAT-06, AUTH-12; HLD 6.5 |
| AU5 | **No account enumeration.** Every unauthenticated flow that takes an email address answers identically whether or not the address exists, and does comparable work in both cases. | FRD AUTH-01a, AUTH-04, AUTH-08, AUTH-09 |
| AU6 | **Secrets are never stored or logged in clear.** Passwords are stored only as Argon2id hashes; refresh tokens and one-time tokens only as SHA-256 hashes; TOTP secrets only as ciphertext. None of them, nor any access token, appears in a log, a job payload, an audit entry or a URL sent to the server. | FRD AUTH-03, AUD-04; HLD 10.4; Section 2.3.2, 2.3.11 |
| AU7 | **Every security-relevant event is recorded** in `security_events` (organization users) or `platform_audit` (Super Admins), in the same transaction as the change where one exists. | FRD AUD-04, PLAT-07 |
| AU8 | **Fail closed.** Any error while checking a token, a session, a status or a lock refuses the request. No path grants access when a lookup fails. | BRD §7 Security |

## 4.2 Authentication Architecture

### 4.2.1 Components

```mermaid
flowchart LR
    SPA[SPA: access token in memory] -->|Bearer / cookies| NG[Nginx: TLS, limit_req, X-Real-IP]
    NG --> APIC
    subgraph APIC[api container]
      DEPS[api.deps: authenticate, build context]
      IDR[identity api router]
      IDS[identity service]
      PW[identity domain: password policy, Argon2id, TOTP, token formats]
      AL[identity repository: auth_lookup via crm_auth]
      AT[identity repository: auth_tenant via crm_app unit of work]
      PLP[PlatformLoginPort implemented by platform module, crm_platform unit of work]
    end
    APIC --> PGA[(PostgreSQL: auth.* functions)]
    APIC --> PGT[(PostgreSQL: tenant tables under RLS)]
    APIC --> JOBS[(jobs table)]
    W[worker: email.send, identity.purge_expired] --> PGA
    W --> MAIL[Email provider]
    IDS --> CAP[CAPTCHA provider]
```

| Component | Responsibility | Database identity |
|---|---|---|
| `g1crm.api.deps` | Verifies the access token, loads the session (`auth.get_session`), opens the tenant or platform unit of work, loads the principal state, builds the context (Section 4.6.5). | `crm_auth`, then `crm_app` or `crm_platform` |
| `identity` module, `api` | Routers of Section 3.8.1 and ME-API-03. Cookie and CSRF handling. | – |
| `identity` module, `service` | `IdentityService`, `SessionService` (R-11). Orchestrates every flow in 4.6. | – |
| `identity` module, `domain` | Password policy and normalization, Argon2id wrapper, refresh and one-time token generation and hashing, JWT encoding and checks, CSRF token, TOTP verification. Pure code; no I/O except the hashing thread pool. | – |
| `identity` module, `repository/auth_lookup.py` | Calls the `auth.*` functions granted to `crm_auth` (Section 2.5.4) through the `auth_engine`. | `crm_auth` |
| `identity` module, `repository/auth_tenant.py` | Calls the `auth.*` functions granted to `crm_app` (`create_session`, `email_is_registered`, `create_user_credential`, `set_password`, `revoke_user_sessions`, `set_login_email`, `delete_invited_credential`, `set_pending_email`) on the request's unit-of-work session. | `crm_app` |
| `identity` module, `jobs.py` | `email.send` handlers for the token purposes and `identity.purge_expired`. Calls `auth.issue_one_time_token`, `auth.get_pending_email`, `auth.purge_expired`. | `crm_worker` |
| `identity` module, `handlers.py` | `UserDeactivated` → `auth.revoke_user_sessions(…, 'user_deactivated')`; `OrganizationClosureRequested` → revoke the sessions of every non-admin user (`'org_closed'`). | `crm_app` (same transaction as the change) |
| `PlatformLoginPort` (R-18) | Declared in `identity`, implemented in `platform`: Super Admin status read, `auth.create_platform_session`, platform audit entries for login, logout and failed login. | `crm_platform` |
| `audit` module | Records `security_events` (R-16: `AuditService.record_security_event`†). | `crm_app` |
| `organization` module | User and organization status reads, user activation and email update; `IdentityPort` declared here and implemented by identity (R-17). | `crm_app` |

### 4.2.2 Database identities used by authentication

All of these are defined in Section 2.5.1; this section adds none.

| Identity | Container | What authentication uses it for |
|---|---|---|
| `crm_auth` | api | `find_login_credential`, `record_login_attempt`, `ip_attempt_count`, `rotate_refresh_token`, `get_session`, `revoke_session`, `consume_one_time_token`, `reset_password`, `get_mfa_secret`, `mark_totp_step`. No table privilege. |
| `crm_app` | api | The status-check and session-creation transaction (`auth.create_session`); every organization-scoped write (users, security events, audit entries, jobs) and the `crm_app` `auth.*` functions listed in 4.2.1. Always with `app.org_id` set, and `app.user_id` set where a user is known. |
| `crm_platform` | api | Super Admin status read, `auth.create_platform_session`, `platform_audit` inserts; the CLI's `create_platform_credential` and `set_mfa_secret` (PLAT-01). |
| `crm_worker` | worker | `issue_one_time_token`, `get_pending_email`, `purge_expired`; reading recipient names and addresses under RLS for emails. |

The api container therefore holds three connection pools (`crm_app`, `crm_auth`, `crm_platform`), as R-10 and A-15 already state. The `crm_auth` and `crm_platform` pools are small (proposed 2 to 5 connections each; Section 8 sets the numbers).

### 4.2.3 Request lifecycle

Every request passes the stages below in this order. The order is the order of checks of Section 3.4, specialised for authentication.

| # | Stage | Where | Result on failure |
|---|---|---|---|
| 1 | TLS, HSTS, per-IP `limit_req` | Nginx | 429 `rate_limited` |
| 2 | Correlation ID, security headers, `Cache-Control: no-store` | middleware | – |
| 3 | Route classification: public (3.5.3), CRM (`/api/v1/…`) or platform (`/api/v1/platform/…`) | router dependency | – |
| 4 | Public routes: CSRF check where required (refresh, logout), content type `application/json` | identity router | 403 `csrf_failed`; 415 |
| 5 | Bearer token: signature, `kid`, `alg`, `iss`, `aud`, `typ = access`, `exp` | `api.deps` | 401 `authentication_required` |
| 6 | Session: `auth.get_session(sid)` as `crm_auth`; exists, not revoked, not expired, principal equals `sub` | `api.deps` | 401 `authentication_required` |
| 7 | Principal kind matches the route (user → CRM, platform_user → platform) | `api.deps` | 403 `permission_denied` |
| 8 | Unit of work: `crm_app` with `app.org_id` = session organization and `app.user_id` = user (CRM); or `crm_platform` (platform) | `api.deps` | 500 on database error |
| 9 | Principal state under RLS: user `status`, `role`, `team_id`, `timezone`; organization `status`, settings; team members; viewer scope (R-1). Platform: `platform_users.status`. | organization `UserDirectory` / `PlatformLoginPort` | 401 `authentication_required` |
| 10 | Context: `ContextFactory.for_user` or `for_platform` | `api.deps` | 401 (factory refusal) |
| 11 | Handler → service → repository; commit or roll back | module | per Section 3.4 |

Stages 6 and 8 use two different connections (`crm_auth`, then `crm_app`). A revocation that commits between stage 6 and the end of the request does not affect that request; it affects the next one. This is the "next request" rule of FRD VIS-11 and AUTH-10 (Section 4.13, case C-3).

## 4.3 Credentials and Password Handling

### 4.3.1 Password policy (FRD AUTH-03)

| Rule | Design |
|---|---|
| Normalization | The password is normalized to Unicode NFKC before the policy check and before hashing, on every path that sets or verifies a password (D4-4). |
| Length | 10 to 256 characters after normalization. The upper bound limits hashing cost (Section 3.8.1 login: 1–256). |
| Composition | At least one letter (Unicode category `L*`) and at least one decimal digit (Unicode category `Nd`). No other composition rule. |
| Forbidden characters | NUL and other control characters (Section 3.3.3 text rule). |
| Not allowed | A new password equal to the current one (ME-API-03). |
| Not in v1 | Breached-password list check, password expiry, password history (OQ4-2). |
| Where checked | `identity.domain.passwords` only. Every path that sets a password (signup, reset, accept invitation, change password) calls the same function. |

Error contract: a policy failure is 422 `validation_failed` with `details[].code` `password_too_short`, `password_too_long`, `password_needs_letter` or `password_needs_digit` on the password field. These four detail codes are additions to the Section 3.4 detail-code list (Y-9). The message never repeats the password.

### 4.3.2 Hashing (Argon2id)

| Parameter | Value (D4-3) | Note |
|---|---|---|
| Algorithm | Argon2id, version 0x13 | `ck_credentials__argon2id` requires `$argon2id$` (Section 2.3.2) |
| Memory | 64 MiB (`m = 65536`) | RFC 9106 second recommended option |
| Iterations | 3 (`t = 3`) | |
| Parallelism | 4 (`p = 4`) | |
| Salt | 16 random bytes per hash | Encoded in the PHC string |
| Tag | 32 bytes | |
| Pepper | None (D4-3) | A pepper would need a key that every hash depends on; key loss would lock out every user. |

- **Execution.** Hashing and verification are CPU- and memory-bound and must not block the event loop (HLD 4.1). They run in a dedicated thread pool with at most 4 concurrent operations per API process (256 MiB peak). A request that waits more than 2 seconds for a slot gets 429 `rate_limited` with `Retry-After: 1` (D4-3). This bounds memory and turns a hashing flood into refusals, not an outage.
- **Target cost.** 150 to 400 ms per hash on the production host. If measurement (Section 8 load test) shows otherwise, `t` is adjusted first, then `m`; the change is recorded in this table.
- **Dummy verification.** When no credential exists, or it has no password (invited, not yet accepted), the service verifies the submitted password against a fixed dummy hash created at start-up with the same parameters, so the response time does not reveal whether the account exists (Section 2.5.4 step 2).
- **Parameter upgrade.** When the stored hash uses older parameters, a rehash after successful login needs an `auth` function that replaces the hash without ending sessions. Section 2 has none (G4-5). Until one exists, parameters are not raised after the first production deployment without a planned migration.
- **Comparison.** Argon2 verification is constant-time in the library. All other secret comparisons (CSRF token, token hashes in application code) use `hmac.compare_digest`.

### 4.3.3 Where password checks happen

| Flow | Check | Counts toward lockout (AUTH-05) |
|---|---|---|
| Login (AUTH-API-04) | Verify against `find_login_credential` hash | Yes |
| Super Admin MFA (AUTH-API-05) | TOTP, not a password | Yes, a wrong code counts (D3-10) |
| Change password (ME-API-03), change email (AUTH-API-11), closure request (ORG-API-07) | Current password re-entry | Yes (D4-10) |
| Reset password, accept invitation, signup | New password only (policy check) | No |

## 4.4 Tokens

### 4.4.1 Token catalogue

| Token | Format | Lifetime | Where it lives | Stored on the server |
|---|---|---|---|---|
| Access token | JWT, HS256 | 15 minutes (AUTH-06) | SPA memory; `Authorization: Bearer` | No (stateless; checked against the session row on every request) |
| MFA token | JWT, HS256, `aud = g1crm-mfa`, `typ = mfa` | 120 seconds | SPA memory, between AUTH-API-04 and 05 | No; it names a login attempt that is single-use in the database |
| Refresh token | 32 random bytes, base64url (43 characters) | 7 days, rotated on every use; Super Admin: never beyond the 8-hour session end | Cookie `__Secure-g1_refresh` (`HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth/refresh`) | SHA-256 in `auth.refresh_tokens` |
| CSRF token | `base64url(session_id) "." base64url(HMAC-SHA-256(csrf_key, "csrf" ‖ session_id))` | Life of the session | Cookie `__Host-g1_csrf` (`Secure; SameSite=Strict; Path=/`, readable by the SPA); `X-CSRF-Token` header | No (recomputed) |
| One-time tokens (verification, reset, invitation, email change) | 32 random bytes, base64url (43 characters) | 24 h, 1 h, 7 days, 24 h (Section 2.3.2) | Email link fragment `#token=…`, then request body | SHA-256 in `auth.one_time_tokens` |

All random values come from the operating system CSPRNG (`secrets.token_bytes`).

### 4.4.2 Access token claims

| Claim | Value | Checked |
|---|---|---|
| header `alg` | `HS256` (exactly; `none` and every other value refused) | Yes |
| header `kid` | Key ID in the active key set | Yes; unknown → 401 |
| `iss` | `g1crm` | Yes |
| `aud` | `g1crm-api` | Yes |
| `typ` | `access` | Yes |
| `sub` | Principal ID (user ID or platform user ID) | Must equal the session's principal |
| `sid` | Session ID | Looked up with `auth.get_session` |
| `iat`, `exp` | Issue and expiry times; `exp = iat + 900` | 10 seconds leeway on `exp` and `iat` (D4-5) |

No other claim is issued. No claim other than `sid` and `sub` is used for any decision (AU1). Claims are not encrypted, so nothing confidential is put in them.

### 4.4.3 Signing keys

- Keys are 256-bit random secrets from the secret store (HLD 10.4), loaded at start-up into a key set: one **active** key (signs) and up to two **previous** keys (verify only).
- Rotation: add a new key as active, keep the old key as previous for at least 15 minutes plus leeway (the longest access-token life), then remove it. MFA tokens (120 seconds) are covered by the same window.
- A suspected key compromise: remove the key immediately. Every token it signed is then refused (401), and users refresh to obtain new tokens, which still requires a valid refresh token and session.
- The CSRF HMAC key and the IP-hash key (A-14) are separate secrets with the same rotation rules. Rotating the IP-hash key only resets per-IP counting.

### 4.4.4 MFA token

- Issued by AUTH-API-04 when the principal is a Super Admin and the password check passed. Claims: `iss`, `aud = g1crm-mfa`, `typ = mfa`, `sub` (platform user ID), `att` (login attempt ID), `iat`, `exp = iat + 120`.
- It authorizes exactly one thing: a TOTP check for that attempt. It is never accepted as an access token (`aud` and `typ` differ), and an access token is never accepted as an MFA token.
- Replay is stopped in the database: `auth.create_platform_session` consumes the attempt (`consumed_at`) and requires it to be less than 2 minutes old; `auth.mark_totp_step` refuses a step not greater than the last one used (Section 2.5.4).

### 4.4.5 CSRF token

- Issued with every new session and every refresh (the value depends only on the session ID, so it does not change on refresh).
- Required as `X-CSRF-Token` on `POST /auth/refresh` and `POST /auth/logout` (HLD 10.1, D3-11). The check: the header equals the `__Host-g1_csrf` cookie (double submit), the HMAC is valid, and the embedded session ID is the session being refreshed or logged out.
- For logout the session ID comes from the access token. For refresh it is known only after `auth.rotate_refresh_token` returns; the binding is therefore checked after rotation, and a mismatch revokes the session (D4-12). G4-3 proposes checking it inside the function instead.
- Other endpoints need no CSRF token: they require the bearer header, which a browser never adds to a cross-site request. Public JSON endpoints refuse every content type except `application/json` (415), so a cross-site HTML form cannot reach them (login CSRF).

## 4.5 Sessions

### 4.5.1 Session model

A session is one row of `auth.sessions` (Section 2.3.2): one login on one device, the token family of HLD 10.1. Its refresh tokens are rows of `auth.refresh_tokens`.

| Property | Organization user | Super Admin |
|---|---|---|
| Created by | `auth.create_session` (`crm_app`) | `auth.create_platform_session` (`crm_platform`) |
| Requires | Successful attempt < 2 min old, unconsumed, credential in `current_org_id()` / `current_user_id()` | Successful attempt < 2 min old, unconsumed, TOTP step marked < 2 min ago |
| `expires_at` | 7 days from login, moved to 7 days from each refresh (sliding) | 8 hours from login, never extended (AUTH-12) |
| `mfa_verified_at` | Empty | Set (`ck_sessions__platform_mfa`) |
| `organization_id` | The user's organization | Empty |
| Refresh token expiry | 7 days | `min(7 days, session expires_at)` |
| Checked on every request | `auth.get_session` + user and organization status (4.6.5) | `auth.get_session` + `platform_users.status` |

`last_used_at` is updated by `rotate_refresh_token` only, not on every request (D4-11): a per-request write would add a write to every read request.

### 4.5.2 Session states and revocation reasons

```mermaid
stateDiagram-v2
    [*] --> Active: create_session / create_platform_session
    Active --> Active: rotate_refresh_token (ok)
    Active --> Revoked: logout, password change/reset, admin revoke, token reuse, user deactivated, org closed
    Active --> Expired: now > expires_at
    Revoked --> [*]: purge after 1 day
    Expired --> [*]: purge after 1 day
```

| `revoke_reason` (Section 2.3.2) | Trigger | Function and identity | Security event |
|---|---|---|---|
| `logout` | AUTH-API-07 | `auth.revoke_session` (`crm_auth`) | `logout` |
| `password_change` | ME-API-03: all sessions except the current one | `auth.set_password(…, keep_session_id)` (`crm_app`) | `password_changed` |
| `password_reset` | AUTH-API-09: all sessions | `auth.reset_password` (`crm_auth`) | `password_reset` |
| `admin_revoke` | USR-API-12 (ORG-11) | `auth.revoke_user_sessions` (`crm_app`) | `session_revoked` |
| `token_reuse` | A rotated refresh token presented again (AUTH-06) | `auth.rotate_refresh_token` returns `reused` (`crm_auth`) | `session_revoked` (details `{"reason": "token_reuse"}`) |
| `user_deactivated` | USR-API-08 → `UserDeactivated` handler | `auth.revoke_user_sessions` (`crm_app`, same transaction) | `user_deactivated` (written by the organization module) |
| `org_closed` | ORG-API-07 → `OrganizationClosureRequested` handler, non-admin users | `auth.revoke_user_sessions` per user (`crm_app`, same transaction) | `session_revoked` per user (details `{"reason": "org_closed"}`) |

Suspension (PLAT-04) revokes nothing directly. The next request of each user is refused (401, AUTH-10); the next refresh revokes the session because the organization is not active (Section 3 AUTH-API-06). After reactivation, users log in again (D4-13).

### 4.5.3 Revocation is effective on the next request

Every request checks the session row (stage 6) and the current statuses (stage 9). A revoked session, a deactivated user or a suspended organization is therefore refused on the very next request, whatever the access token's remaining life (FRD VIS-11, AUTH-10). No token blacklist is needed.

## 4.6 Flows

Notation in diagrams: `A` = `crm_auth`, `T` = `crm_app` transaction (with the `app.org_id` and `app.user_id` named), `P` = `crm_platform` transaction, `W` = worker (`crm_worker`). Each `T` and `P` box is one transaction; separate boxes are separate transactions.

### 4.6.1 Organization signup (AUTH-01, AUTH-01a, AUTH-01b; AUTH-API-01)

```mermaid
sequenceDiagram
    participant C as Client
    participant API as identity service
    participant CAP as CAPTCHA provider
    participant A as crm_auth
    participant T as crm_app transaction
    C->>API: POST /auth/signup
    API->>API: schema + password policy (422)
    API->>CAP: verify captcha_token (422 captcha_failed)
    API->>A: auth.find_login_credential(email)
    alt email already registered (user principal)
        API->>API: dummy Argon2id hash (equal work)
        API->>T: org = credential org, user = credential user
        T->>T: INSERT jobs email.send {purpose: signup_account_exists, user_id}
        T-->>API: COMMIT
    else email already registered (platform principal)
        API->>API: dummy Argon2id hash; no email (G4-6)
    else new email
        API->>API: new org_id, user_id (UUIDv7); Argon2id hash
        API->>T: org = new org_id, user = new user_id
        T->>T: sec.create_organization(fields)  [active, trial AI limit]
        T->>T: INSERT users (org_admin, status active)
        T->>T: auth.create_user_credential(user_id, email)
        T->>T: auth.set_password(user_id, hash, NULL)
        T->>T: INSERT pipeline_stages (defaults, OPP-01)
        T->>T: INSERT audit_entries (organization create, user create)
        T->>T: INSERT jobs email.send {purpose: email_verification, user_id}
        T-->>API: COMMIT
    end
    API-->>C: 202 {"status": "accepted"} (identical)
```

- **Identical response.** Both branches return the same 202 body and headers. Both perform one Argon2id operation, so the dominant cost is equal (AU5). Residual timing difference (one transaction with one insert versus one with several) is accepted (RK4-7).
- **Race.** Two signups with the same new email: the second `auth.create_user_credential` fails on `uq_credentials__email`. That transaction is rolled back (nothing is created) and the service continues as in the "already registered" branch: it looks the credential up again and enqueues the notice. The response is still 202.
- **User status.** The signup user is created `active` with `activated_at = now()`. Login is blocked until the email is verified (`email_verified_at`), not by the user status (D4-6).
- **Context.** The transaction uses the authentication context of R-16 (organization = new ID, user = new ID). `sec.create_organization` requires `id = current_org_id()` (Section 2.5.6).
- **Trial AI limit** comes from `platform.platform_settings`, read by `sec.create_organization` itself (Section 2.3.3). Its value is still a placeholder (FRD open question 4).
- **Job payloads** carry the purpose and the user ID only (Section 2.3.11).
- **CAPTCHA.** The provider is not chosen (HLD 18 item 6). The verification call sends the token and the client IP to that provider; this is a privacy dependency (Section 4.20).

### 4.6.2 Email verification and resend (AUTH-02; AUTH-API-02, AUTH-API-03)

```mermaid
sequenceDiagram
    participant W as worker (crm_worker, org of job)
    participant M as Email provider
    participant C as Client
    participant API as identity service
    participant A as crm_auth
    W->>W: raw = random 32 bytes; hash = SHA-256(raw)
    W->>W: auth.issue_one_time_token('email_verification', user_id, hash)
    W->>W: read users.email, full_name (RLS)
    W->>M: send link https://…/verify-email#token=raw
    C->>API: POST /auth/verify-email {token}
    API->>API: format check (43 chars base64url)
    API->>A: auth.consume_one_time_token('email_verification', SHA-256(token))
    A-->>API: principal, organization (email_verified_at set, token used)
    API-->>C: 204
```

- An unknown, used or expired token gives 422 `invalid_token`, one code for all three (Section 3.4).
- Issuing a new token invalidates earlier unused tokens of the same purpose (Section 2.3.2), so "resend" is safe and only the newest link works.
- **Resend (AUTH-API-03):** CAPTCHA, then `auth.find_login_credential(email)` (`crm_auth`). Only if the credential exists, is a `user` principal and is not verified, a `crm_app` transaction with that organization and user enqueues `email.send {purpose: email_verification}`. In every case the response is 202 with the same body.
- No security event is recorded for verification (it is not in AUD-04).

### 4.6.3 Organization user login (AUTH-04, AUTH-05, AUTH-10; AUTH-API-04)

```mermaid
sequenceDiagram
    participant C as Client
    participant API as identity service
    participant A as crm_auth
    participant T as crm_app transaction (org and user of the credential)
    C->>API: POST /auth/login {email, password}
    API->>A: auth.ip_attempt_count(ip_hash, now - 15 min)
    alt over the per-IP threshold
        API-->>C: 429 rate_limited
    end
    API->>A: auth.find_login_credential(email)
    API->>API: Argon2id verify (dummy if no row or no hash)
    API->>API: ok = password correct AND verified AND not locked (D4-1)
    API->>A: auth.record_login_attempt(credential_id or NULL, ip_hash, ok)
    A-->>API: attempt_id, locked_until
    alt not ok
        opt credential exists
            API->>T: INSERT security_events (login_failed; lockout if newly locked)
        end
        API-->>C: 401 invalid_credentials, or 403 email_not_verified (correct password, unverified, not locked)
    else ok
        API->>T: SELECT users … FOR SHARE; SELECT organizations … FOR SHARE
        alt user not active, org suspended/closed, or closing and not Org Admin
            T->>T: INSERT security_events (login_failed, reason account_inactive)
            API-->>C: 403 account_inactive
        else allowed
            T->>T: auth.create_session(attempt_id, SHA-256(refresh), now + 7 days)
            T->>T: INSERT security_events (login)
            T-->>API: COMMIT
            API-->>C: 200 LoginResult; Set-Cookie refresh + csrf
        end
    end
```

Rules:

1. **Order of outcomes.** The password is always verified (or the dummy hash) before any status is revealed. Then:
   - unknown email, wrong password, or a locked account (even with the correct password) → 401 `invalid_credentials` (AUTH-04, AUTH-05, D3-9);
   - correct password, not locked, email not verified → 403 `email_not_verified` (AUTH-02);
   - correct password, verified, not locked, but user or organization not allowed → 403 `account_inactive` (AUTH-10, ORG-20);
   - otherwise → session.
2. **Attempt recording (D4-1).** `succeeded = true` is recorded only when the password is correct, the email is verified and the account is not locked. Every other case is recorded as `false`. Consequences: `auth.create_session` (which requires a successful attempt) can never be reached for an unverified or locked account, even through a coding error; and repeated attempts on an unverified account count toward lockout.
3. **Lockout.** `auth.record_login_attempt` locks the credential for 15 minutes after the 5th failure within 15 minutes (AUTH-05). The 6th attempt is refused even with the correct password (FRD acceptance criterion; T-AUTH-08). Lock details: Section 4.10.
4. **Platform principals** on this endpoint: after a successful password check the response is the MFA challenge of 4.6.4; no session is created here.
5. **Response.** `LoginResult` (Section 3.8.1): `access_token`, `expires_in: 900`, `user: MeView` (including `role` and `permissions`, AUTH-04), `organization: OrganizationSummary`. The values come from the rows read under `FOR SHARE` in the same transaction. They are for display; they are not in the token.
6. **Cookies.** `Set-Cookie` for the refresh token and the CSRF token, attributes as in 4.4.1. They are set only after the transaction commits.
7. **Identity per step** is the table of Section 2.5.4 ("Login sequence for organization users"); this flow adds the per-IP check and the attempt-success rule.

### 4.6.4 Super Admin login and MFA (AUTH-12, PLAT-07; AUTH-API-04, AUTH-API-05)

```mermaid
sequenceDiagram
    participant C as Client
    participant API as identity service
    participant A as crm_auth
    participant P as crm_platform transaction (PlatformLoginPort)
    C->>API: POST /auth/login {email, password}
    API->>A: ip_attempt_count; find_login_credential(email)
    API->>API: Argon2id verify; ok = correct AND not locked
    API->>A: record_login_attempt(credential, ip_hash, ok) → attempt_id
    alt not ok
        API->>P: INSERT platform_audit (login_failed)
        API-->>C: 401 invalid_credentials
    else ok
        API-->>C: 200 {mfa_required: true, mfa_token(att = attempt_id), expires_in: 120}
        C->>API: POST /auth/mfa {mfa_token, code}
        API->>API: verify mfa_token (aud g1crm-mfa, typ mfa, exp)
        API->>A: auth.get_mfa_secret(platform_user_id) → ciphertext, key_version
        API->>API: decrypt (AES-256-GCM); TOTP check, window ±1 step
        alt wrong code
            API->>A: record_login_attempt(credential, ip_hash, false)
            API->>P: INSERT platform_audit (login_failed, reason mfa)
            API-->>C: 401 invalid_mfa
        else right code
            API->>A: auth.mark_totp_step(platform_user_id, step) (refuses reuse)
            API->>P: SELECT platform_users.status … FOR SHARE (must be active)
            P->>P: auth.create_platform_session(attempt_id, SHA-256(refresh), now + 8 h)
            P->>P: INSERT platform_audit (login)
            P-->>API: COMMIT
            API-->>C: 200 access_token, platform_user; Set-Cookie refresh + csrf
        end
    end
```

- **Session isolation.** The session has `principal_kind = 'platform_user'`, no organization, `mfa_verified_at` set and an 8-hour absolute end. Its access token is refused on every CRM route (403, PLAT-06). An organization user's token is refused on every `/platform` route (403).
- **Deactivated Super Admin.** Status `deactivated` → 403 `account_inactive` after the TOTP step; nothing is created.
- **Lock during MFA.** Wrong codes count as failed attempts (D3-10). A lock set during the MFA step must stop a later correct code. Section 2 gives the MFA step no way to read the lock (`get_mfa_secret` and `mark_totp_step` do not return it, and `create_platform_session` does not check it). This is gap **G4-2**, which must be resolved before Super Admin login is implemented.
- **Password reset and MFA reset** for Super Admins exist only in the CLI (OQ-1, approved). `POST /auth/forgot-password` for a platform user's email sends nothing and returns the same 202 (D4-20).

### 4.6.5 Authenticated request (VIS-11, AUTH-10; Section 3.5.2)

```mermaid
sequenceDiagram
    participant C as Client
    participant D as api.deps
    participant A as crm_auth
    participant T as crm_app unit of work
    participant F as ContextFactory
    C->>D: Authorization: Bearer <jwt>
    D->>D: verify alg, kid, signature, iss, aud, typ, exp
    D->>A: auth.get_session(sid)
    A-->>D: principal_kind, principal_id, organization_id, revoked, expires_at
    D->>D: not revoked, not expired, principal_id = sub, kind = route kind
    D->>T: BEGIN; set_config(app.org_id, app.user_id)
    T->>T: users (status, role, team, timezone); organizations (status, settings); team members; viewer scope
    D->>F: for_user(principal, …)
    F-->>D: RequestContext, or refusal → 401
    D-->>C: handler runs in the same transaction
```

- Refusals at this stage are all 401 `authentication_required`, with one message, so a client cannot tell a revoked session from a deactivated user (no state disclosure to a token holder).
- The status read takes no row lock: it is a consistent snapshot. A concurrent change commits before or after the request; either way, the next request sees it.
- The platform variant reads `platform_users.status` through `PlatformLoginPort` in a `crm_platform` unit of work and builds a `PlatformContext`.

### 4.6.6 Refresh (AUTH-06; AUTH-API-06)

```mermaid
sequenceDiagram
    participant C as Client
    participant API as identity service
    participant A as crm_auth
    participant T as crm_app / crm_platform transaction
    C->>API: POST /auth/refresh (cookie refresh, cookie csrf, X-CSRF-Token)
    API->>API: header = cookie; HMAC valid (403 csrf_failed)
    API->>A: auth.rotate_refresh_token(SHA-256(old), SHA-256(new), new_expires_at)
    alt invalid (unknown, expired, session revoked or expired)
        API-->>C: 401 invalid_refresh; clear cookies
    else reused
        Note over A: session revoked (token_reuse)
        API->>T: INSERT security_events (session_revoked, token_reuse) (needs G4-3)
        API-->>C: 401 invalid_refresh; clear cookies
    else ok (session_id, principal)
        API->>API: CSRF session_id = returned session_id (else revoke, 403)
        API->>T: status read (user + organization, or platform user)
        alt not active
            API->>A: auth.revoke_session(session_id, reason)
            API-->>C: 401 authentication_required; clear cookies
        else active
            API-->>C: 200 access_token; Set-Cookie new refresh (+ csrf)
        end
    end
```

- `new_expires_at` is `now + 7 days` for users. For Super Admins the refresh token must never outlive the 8-hour session; G4-3 asks the function to cap it at the session end and never to extend a platform session.
- The status check runs after rotation: rotation first proves possession of the current token; a refused status then revokes the session, so a token that was just rotated cannot be used later.
- Two tabs refreshing at once present the same token; the second is treated as reuse and revokes the session. The approved answer to OQ3-11 is coordination in the SPA (one tab refreshes and shares the token); no server grace period (Section 7 dependency).
- The revoke reason when the user or organization is not active: `user_deactivated` if the user is deactivated, `org_closed` if the organization is closing or closed, `admin_revoke` for a suspended organization (no dedicated reason exists; Y-6).

### 4.6.7 Logout and logout of all devices (AUTH-07, ORG-11; AUTH-API-07, USR-API-12)

| Case | Endpoint | Steps | Result |
|---|---|---|---|
| Logout of this session | `POST /auth/logout` (bearer + CSRF) | Authenticate (4.6.5); CSRF bound to `sid`; `auth.revoke_session(sid, 'logout')` (`crm_auth`); `security_events` `logout` (`crm_app`) or `platform_audit` `logout` (`crm_platform`) | 204; `Set-Cookie` clearing both cookies (refresh cookie cleared with its own `Path`) |
| Org Admin ends all sessions of a user (ORG-11) | `DELETE /users/{id}/sessions` | Org Admin context; user visible; `auth.revoke_user_sessions(user_id, 'admin_revoke')` (`crm_app`); `security_events` `session_revoked` | 204 |
| User ends their own other sessions | No endpoint in the FRD or Section 3. A password change ends the other sessions (AUTH-11). | – | Open question OQ4-1 |
| Logout with an expired access token | The SPA refreshes first; if refresh fails, the session is already unusable and the SPA clears its state. | – | – |

Logout revokes the session row; the session's refresh tokens then fail in `rotate_refresh_token` (AUTH-07: "revokes the session's refresh token").

### 4.6.8 Password change (AUTH-11; ME-API-03)

1. Authenticated request (4.6.5).
2. `auth.find_login_credential(ctx user's login email)` (`crm_auth`); the returned principal must be `ctx.user_id`, else 500 (internal inconsistency; logged).
3. If `locked_until > now()` → 422 `current_password_incorrect` (D4-10). Otherwise Argon2id-verify the current password.
4. Wrong: `auth.record_login_attempt(credential, ip_hash, false)`; security event `login_failed` (details `{"reason": "current_password"}`); 422 `current_password_incorrect`. The session stays valid (T-API-58).
5. Right: policy-check the new password; it must differ from the current one (422 otherwise); hash it.
6. One `crm_app` transaction: `auth.set_password(user_id, new_hash, keep_session_id = ctx.session_id)` (revokes every other session, reason `password_change`); `security_events` `password_changed`. 204.

### 4.6.9 Forgot and reset password (AUTH-08; AUTH-API-08, AUTH-API-09)

```mermaid
sequenceDiagram
    participant C as Client
    participant API as identity service
    participant A as crm_auth
    participant T as crm_app transaction
    participant W as worker
    C->>API: POST /auth/forgot-password {email, captcha_token}
    API->>A: find_login_credential(email)
    opt user principal
        API->>T: org, user of the credential
        T->>T: INSERT jobs email.send {purpose: password_reset, user_id}
    end
    API-->>C: 202 (identical in every case)
    W->>W: issue_one_time_token('password_reset', user_id, hash); send link (1 h)
    C->>API: POST /auth/reset-password {token, new_password}
    API->>API: policy; Argon2id hash
    API->>A: auth.reset_password(SHA-256(token), hash)
    Note over A: consume token, set hash, revoke all sessions (password_reset)
    API->>T: INSERT security_events (password_reset) (needs principal: G4-4)
    API-->>C: 204
```

- A platform-user email sends nothing (OQ-1; D4-20). An unverified user may reset the password; this does not verify the email (D4-21).
- A reset does not clear an active lock (D4-21): `auth.reset_password` is not specified to do so, and AUTH-05 sets a fixed 15-minute lock.
- `auth.reset_password` does all three changes in one transaction (Section 2.5.4), so a reset either fully applies or not at all. The security event is written in a second, `crm_app` transaction. If that second transaction fails, the reset stands and the event is missing; the failure is logged with the correlation ID (RK4-9).

### 4.6.10 Invitation acceptance (AUTH-09; USR-API-04 to 06, AUTH-API-10)

**Invite** (USR-API-04, Org Admin, one `crm_app` transaction):

1. `IdentityPort.email_is_registered(email)` (R-17 → `auth.email_is_registered`). If registered → 409 `cannot_invite`, no reason.
2. `INSERT users` (status `invited`, provisional `full_name`, `invited_by`).
3. `IdentityPort.create_credential(user_id, email)` (→ `auth.create_user_credential`). A unique violation in a race → roll back, 409 `cannot_invite`.
4. Audit entry (`create`, `user`); `jobs` `email.send {purpose: invitation, user_id}`.

**Accept** (AUTH-API-10, public, two transactions, D3-41):

```mermaid
sequenceDiagram
    participant C as Client
    participant API as identity service
    participant A as crm_auth
    participant T as crm_app transaction (org, user from the token)
    C->>API: POST /auth/accept-invite {token, full_name, password}
    API->>API: schema; password policy; Argon2id hash
    API->>A: auth.consume_one_time_token('invitation', SHA-256(token))
    A-->>API: user_id, organization_id (email_verified_at set; token used)
    API->>T: SELECT users … FOR UPDATE (status must be invited)
    T->>T: auth.set_password(user_id, hash, NULL)
    T->>T: UPDATE users SET full_name, status = 'active', activated_at = now()
    T->>T: INSERT audit_entries (update user: status, full_name)
    T-->>API: COMMIT
    API-->>C: 204 (user then logs in)
```

- Cancelled invitation: `auth.delete_invited_credential` deletes the credential and, by cascade, its tokens, so the link gives 422 `invalid_token`.
- If the user is no longer `invited` in transaction T (for example re-invited and already accepted), the request gives 422 `invalid_token`; the token is spent.
- If transaction T fails for any other reason, the token is spent (D3-41) and the Org Admin resends the invitation.
- The organization's status is not checked at acceptance (D4-8). A user of a suspended or closing organization can accept but cannot log in (AUTH-10).

### 4.6.11 Email change (AUTH-13; AUTH-API-11, AUTH-API-12)

**Request** (authenticated):

1. Current-password check as in 4.6.8 steps 2 to 4 (lockout-counted; 422 `current_password_incorrect`).
2. `new_email` format check; it must differ from the current login email (422).
3. One `crm_app` transaction:
   - `registered = auth.email_is_registered(new_email)`;
   - `auth.set_pending_email(user_id, new_email)` (stores the pending address, invalidates earlier `email_change` tokens);
   - `jobs` `email.send {purpose: registered ? email_change_account_exists : email_change_confirm, user_id}`.
4. 202, identical in both cases (D3-14).

The worker reads the pending address with `auth.get_pending_email`. For `email_change_confirm` it issues the token with `auth.issue_one_time_token('email_change', …)` (which copies the pending address into the token) and sends the link to the new address. For `email_change_account_exists` it sends the "account exists" notice to the new address, with no token.

**Confirm** (public, two transactions):

1. `auth.consume_one_time_token('email_change', SHA-256(token))` (`crm_auth`) → user, organization, new email; the pending columns are cleared.
2. `crm_app` transaction (org, user):
   - `auth.set_login_email(user_id, new_email)`; a unique violation (someone registered the address meanwhile) → roll back, 409 `conflict`;
   - `UPDATE users SET email = new_email` (via `UserDirectory.set_email`†);
   - `audit_entries` (`update`, `user`, `changes: [{field: email, old, new}]`);
   - `security_events` `email_changed`;
   - `jobs` `email.send {purpose: email_changed_notice, user_id, audit_entry_id}` (D4-9).
3. 204.

**Notice to the old address.** After the change, `users.email` holds the new address, and job payloads may not contain addresses. The notice job therefore reads the old address from the `changes` of the audit entry named in its payload (an ID, not personal data). No schema change is needed (D4-9).

Sessions are not ended by an email change (not required by AUTH-13).

### 4.6.12 Status-driven session effects

| Event | Immediate effect on sessions | Next request | Next refresh |
|---|---|---|---|
| Role or team change (USR-API-07) | None | New role and visibility apply (VIS-11) | Normal |
| User deactivated (USR-API-08) | All revoked in the same transaction (`user_deactivated`) | 401 | 401 |
| User reactivated (USR-API-09) | None (old sessions stay revoked) | User logs in again | – |
| Organization suspended (PLAT-04) | None | 401 (AUTH-10) | Session revoked, 401 (D4-13) |
| Organization reactivated | None | Sessions not yet refreshed work again; refreshed ones were revoked | – |
| Closure requested (ORG-20) | Non-admin sessions revoked (`org_closed`) | Org Admins continue; others 401 | Org Admins continue |
| Closure cancelled (ORG-21) | None | Non-admins log in again | – |
| Closure purge (ORG-22) | Credentials, sessions and tokens deleted by cascade | 401 | 401 |
| Org Admin ends a user's sessions (ORG-11) | All revoked (`admin_revoke`) | 401 | 401 |

## 4.7 MFA Architecture (Super Admins)

| Item | Design |
|---|---|
| Method | TOTP, RFC 6238: HMAC-SHA-1, 6 digits, 30-second step, T0 = 0 (D4-15). SHA-1 is the algorithm every authenticator app supports; its use in HMAC is not affected by SHA-1 collision attacks. |
| Accepted window | The current step and one step either side (±30 s clock drift). |
| Replay | `auth.mark_totp_step` refuses a step not greater than `last_used_step` (Section 2.3.2). A code is therefore usable once, and a code older than the last used one never. |
| Secret | 160 random bits (RFC 4226 recommendation), generated by the CLI. |
| Storage | `auth.mfa_secrets.secret_ciphertext`: AES-256-GCM, 96-bit random nonce stored with the ciphertext, associated data `platform_user_id ‖ key_version`, key from the secret store (A-14). `key_version` supports rotation: on rotation, the CLI re-encrypts every secret with the new key; the old key stays loaded until done. |
| Decryption | Only in the API process, only during AUTH-API-05; the plaintext is kept in memory for the check and then discarded. Never logged. |
| Enrolment | CLI only (PLAT-01): creates the platform user (`crm_platform`), the credential (`auth.create_platform_credential`), the secret (`auth.set_mfa_secret`), and prints the provisioning URI once to the operator's terminal. A Super Admin without an `mfa_secrets` row cannot log in (Section 2.3.3). |
| Reset | CLI only (OQ-1): a new secret replaces the old one; audited in `platform_audit` (Section 2.11.1 OQ-1). |
| Recovery codes | None in v1 (OQ4-5): recovery is through the CLI and an operator. |
| Brute force | A 6-digit code has 10⁶ values; ±1 step gives 3 valid codes per attempt. Wrong codes count toward the per-account lock (5 per 15 minutes, D3-10) and the per-IP throttle; the MFA token is valid for 120 seconds and bound to one attempt. |
| Organization users | No MFA in v1 (AUTH-12 covers Super Admins only). The design does not prevent adding it later (the `sessions.mfa_verified_at` column exists). |

## 4.8 Super Admin Authentication and Session Isolation

| Control | Implementation | Verified by |
|---|---|---|
| Separate principal kind | `auth.credentials.principal_kind`; `auth.sessions.principal_kind`; `ck_credentials__principal` | T-DB-30, T-AUTH-26 |
| Separate database identity | Platform session and status reads run as `crm_platform` only, which has no CRM table privilege | T-DB-09, T-AUTH-27 |
| Route isolation | `api.deps` compares the session's principal kind with the route kind (stage 7) | T-API-02, T-AUTH-26 |
| MFA always | `ck_sessions__platform_mfa`; `create_platform_session` requires a fresh TOTP step | T-DB-24, T-AUTH-20 |
| 8-hour absolute session | `expires_at` set at creation and never extended (G4-3) | T-AUTH-24 |
| Audit of every login and logout | `platform_audit` `login`, `login_failed`, `logout` (PLAT-07), through `PlatformLoginPort` | T-AUTH-25 |
| No self-service recovery | Forgot-password sends nothing for platform users; reset and MFA reset by CLI | T-AUTH-23 |
| Same browser, both kinds | Both kinds use the same cookie names; a login of one kind replaces the other's cookies, so a browser holds at most one session. Access tokens of the old session stay valid until they expire (≤ 15 minutes) or are refused by kind. | T-AUTH-28 |

## 4.9 Database Interaction and Transaction Boundaries

### 4.9.1 Function use per flow

| Flow | `crm_auth` calls (each its own implicit transaction) | `crm_app` transaction(s) | `crm_platform` transaction | `crm_worker` |
|---|---|---|---|---|
| Signup | `find_login_credential` | One: `sec.create_organization`, users, `create_user_credential`, `set_password`, stages, audit, job — or one: notice job | – | `issue_one_time_token` (verification) |
| Verify email | `consume_one_time_token` | – | – | – |
| Resend verification | `find_login_credential` | One: job (only if unverified user) | – | `issue_one_time_token` |
| Login (user) | `ip_attempt_count`, `find_login_credential`, `record_login_attempt` | One: status `FOR SHARE`, `create_session`, security event — or one: failure security event | – | – |
| Login (Super Admin) | `ip_attempt_count`, `find_login_credential`, `record_login_attempt`, `get_mfa_secret`, `mark_totp_step` (+ `record_login_attempt` on a wrong code) | – | One: status `FOR SHARE`, `create_platform_session`, `platform_audit` — or one: `platform_audit` failure | – |
| Request | `get_session` | The request transaction | The request transaction (platform routes) | – |
| Refresh | `rotate_refresh_token` (+ `revoke_session` on refusal) | One: status read (+ security event on reuse) | One: status read (platform) | – |
| Logout | `revoke_session` | One: security event | One: `platform_audit` | – |
| Change password | `find_login_credential` (+ `record_login_attempt` on failure) | One: `set_password(…, keep)`, security event | – | – |
| Forgot password | `find_login_credential` | One: job (user principals only) | – | `issue_one_time_token` |
| Reset password | `reset_password` | One: security event | – | – |
| Invite | – | One: `email_is_registered`, users, `create_user_credential`, audit, job | – | `issue_one_time_token` |
| Accept invitation | `consume_one_time_token` | One: `set_password`, users update, audit | – | – |
| Change email | `find_login_credential` (+ `record_login_attempt` on failure) | One: `email_is_registered`, `set_pending_email`, job | – | `get_pending_email`, `issue_one_time_token` |
| Confirm email change | `consume_one_time_token` | One: `set_login_email`, users update, audit, security event, job | – | reads audit entry for the old address |
| Admin revoke (ORG-11) | – | One: `revoke_user_sessions`, security event | – | – |
| Purge | – | – | – | `purge_expired` (daily) |

### 4.9.2 Transaction rules

1. **No transaction spans two identities.** `crm_auth`, `crm_app` and `crm_platform` are separate connections. A flow that needs more than one uses separate transactions in a fixed order, and states what happens if a later one fails (4.6.9, 4.6.10, 4.6.11; D3-41).
2. **Order: consume, then apply.** Where a single-use token and an organization-scoped change are both needed, the token is consumed first. A failure afterwards leaves the token spent and nothing applied, which is safe (the user requests a new link). The reverse order could apply a change twice.
3. **Session creation is inside the status-check transaction** (AU3; Section 2.5.4 C8). The `FOR SHARE` locks on the user and organization rows (or the platform user row) are held until commit, so a concurrent deactivation, suspension or role change waits and then revokes or refuses (T-DB-29).
4. **Every tenant transaction sets both settings first** (`app.org_id`, `app.user_id`; Section 2.5.2, R-4), using the authentication context of R-16 when no request context exists yet.
5. **Security events and audit entries** are written in the same transaction as the change they record, except where the change is made by a `crm_auth` function (reset, logout, reuse revocation), where they follow in the next `crm_app` transaction (RK4-9).
6. **Cookies and tokens are issued only after commit.** A rolled-back session creation never reaches the client.
7. **Statement limits.** `crm_app` 15 s, `idle_in_transaction_session_timeout` 30 s (Section 2.5.1). Argon2id work is never done inside an open transaction: the hash is computed before the transaction starts (signup, reset, accept, change password), so no lock is held during hashing.

### 4.9.3 Authentication context (R-16)

Writes made before a request context exists (signup, login status check and session creation, failed-login events, resend, forgot password, accept invitation, confirm email change) need a context for the unit of work and for `AuditService`. Section 1 provides only user, system-job and platform contexts. Proposed (R-16):

- `ContextFactory.for_authentication(organization_id, user_id | None, purpose, correlation_id) → RequestContext` with `ActorKind.AUTHENTICATION` (new), `role = None`, and only the permissions its purpose needs:

| Purpose | Permissions |
|---|---|
| `signup` | `organization.create_by_signup`, `user.create_signup_admin`, `pipeline.create_defaults`, `audit.record`, `jobs.enqueue_email` |
| `login` | `principal.read_status`, `session.create`, `security_event.record` |
| `login_failure` | `security_event.record` |
| `email_request` (resend, forgot password, signup notice) | `jobs.enqueue_email` |
| `token_completion` (accept invitation, confirm email change, reset event) | `user.activate_invited`, `user.set_email`, `audit.record`, `security_event.record`, `jobs.enqueue_email` |

- Its visibility scope is `NONE`: no CRM record is readable through it.
- Only `g1crm.api` (identity routers' dependency) may call `for_authentication`, under the import-linter and AST rules of R-8.
- At the database level `crm_app` still has full tenant rights; the purpose limit is service-enforced (as R-7 states for system jobs).

## 4.10 Rate Limiting, Brute-Force Protection and Lockout

### 4.10.1 Limits

The Section 3.10.1 limits apply unchanged. This section adds the application-level per-IP login throttle and states the lockout algorithm. Numbers are proposals tuned in the load test (D3-35, approved as proposals; D4-14).

| Layer | Scope | Limit | Mechanism | Response |
|---|---|---|---|---|
| Nginx | IP, `/auth/login`, `/auth/mfa` | 20 per minute | `limit_req` | 429 |
| Nginx | IP, `/auth/signup` | 5 per hour | `limit_req` | 429 |
| Nginx | IP, `/auth/forgot-password`, `/auth/verify-email/resend`, `/auth/change-email` | 5 per hour | `limit_req` | 429 |
| Nginx | IP, other public auth routes (`verify-email`, `reset-password`, `accept-invite`, `change-email/confirm`, `refresh`) | 30 per minute (D4-14) | `limit_req` | 429 |
| Application | IP, login and MFA | 30 failed attempts within 15 minutes → refuse before any password check (D4-14) | `auth.ip_attempt_count(ip_hash, now − 15 min)` | 429 `rate_limited`, `Retry-After` = 900 |
| Application | Account | 5 failures within 15 minutes → locked 15 minutes | `auth.record_login_attempt` | 401 `invalid_credentials` |
| Application | Argon2id pool | 4 concurrent per process; 2 s queue | Thread-pool limiter | 429 `rate_limited`, `Retry-After: 1` |
| CAPTCHA | Signup, resend, forgot password | Required | Provider check | 422 `captcha_failed` |

`ip_attempt_count` counts failed attempts only (Section 2.5.4 lists it returning "a number"; G4-1 asks that it count failures). Counting successes too would throttle offices behind one address.

### 4.10.2 Client IP and its hash

- The client IP is taken from the `X-Real-IP` header that Nginx sets from the TCP peer (D4-17). Client-supplied `X-Forwarded-For` values are ignored. The API accepts the header only from the Nginx network (Section 8).
- `ip_hash = HMAC-SHA-256(ip_key, canonical IP)`; IPv6 addresses are reduced to their /64 prefix before hashing, so one host cannot rotate through its own /64 to escape throttling (D4-17).
- No IP address is stored in `security_events` (OQ-5 approved with the safer default).

### 4.10.3 Lockout algorithm (`auth.record_login_attempt`)

Required behaviour (G4-1 asks Section 2 to state it, as it is not specified there):

1. Lock the credential row (`SELECT … FOR UPDATE`) so concurrent attempts are counted one at a time.
2. Insert the attempt.
3. If `succeeded = false` and the credential is **not currently locked**, count failures for the credential since `max(now − 15 min, last lock end)`. If the count is 5 or more, set `locked_until = now + 15 min` and report `newly_locked = true`.
4. While locked, attempts are recorded (they count for the per-IP throttle) but do not extend the lock (D4-2). This keeps the lock at the 15 minutes AUTH-05 states and limits how long an attacker can keep one account locked with a single burst; a sustained attacker is then limited by the per-IP throttle.
5. Return `attempt_id`, `locked_until`, `newly_locked`.

A successful login does not reset the failure count (AUTH-05 counts failures within 15 minutes; D4-2).

### 4.10.4 Brute-force analysis

| Attack | Limit |
|---|---|
| Guess one account's password | 5 guesses per 15 minutes per account (lock), from any number of IPs |
| Spray one password over many accounts from one IP | 30 failures per 15 minutes per IP (application), 20 requests per minute (Nginx) |
| Lock many accounts from one IP (AUTH-05 "so that one source cannot lock out many accounts") | 30 failures per 15 minutes per IP → at most 6 accounts locked per IP per 15 minutes |
| Distributed lockout of one account | Possible by design of a per-account lock (RK4-3); the lock does not extend while active |
| Guess a TOTP code | Counts toward the same account lock; 3 valid codes per step |
| Guess a one-time or refresh token | 256-bit tokens; per-IP Nginx limits |
| Exhaust CPU with long passwords | 256-character limit; Argon2id pool bound; Nginx limits |

## 4.11 Security Event Logging and Audit

### 4.11.1 Organization users: `security_events` (FRD AUD-04)

Written by the `audit` module (`AuditService.record_security_event`†, R-16) in a `crm_app` transaction with `app.org_id` set to the user's organization.

| Event | `event_type` | `user_id` | `actor_user_id` | `details` (codes only) |
|---|---|---|---|---|
| Successful login | `login` | user | – | `{"session_id"}` |
| Failed login, known account | `login_failed` | user | – | `{"reason": "invalid_password" \| "locked" \| "not_verified" \| "account_inactive" \| "current_password"}` |
| Account locked | `lockout` | user | – | `{"locked_until"}` |
| Logout | `logout` | user | – | `{"session_id"}` |
| Password reset | `password_reset` | user | – | `{}` |
| Password changed | `password_changed` | user | – | `{"other_sessions_revoked": n}` (when the function returns it) |
| Session revoked | `session_revoked` | user | Org Admin for ORG-11 | `{"reason": "admin_revoke" \| "token_reuse" \| "org_closed"}` |
| Email changed | `email_changed` | user | – | `{}` (the addresses are in the audit entry, not here) |
| Role changed, deactivated, reactivated | `role_changed`, `user_deactivated`, `user_reactivated` | user | Org Admin | written by the organization module (Section 3 USR-API-07 to 09) |

- Failed logins for unknown emails have no organization and are not recorded (Section 2.3.9); they count only in `auth.login_attempts`.
- Never recorded: passwords, password hashes, tokens, token hashes, TOTP codes, secrets, `Authorization` or `Cookie` headers, IP addresses (OQ-5), email addresses.
- Retention: 24 months (`sec.apply_log_retention`; AUD-05).
- **Read access:** no endpoint in v1 (OQ3-5, approved answer).

### 4.11.2 Super Admins: `platform_audit` (FRD PLAT-07)

| Event | `action` | `details` |
|---|---|---|
| Login | `login` | `{"session_id"}` |
| Failed login (password or MFA), known platform user | `login_failed` | `{"reason": "invalid_password" \| "locked" \| "mfa" \| "account_inactive"}` |
| Logout | `logout` | `{"session_id"}` |

Written through `PlatformLoginPort` as `crm_platform` (append-only, Section 2.3.3); kept 24 months.

### 4.11.3 Application log

Every authentication outcome is also written to the structured log with the correlation ID, route template, outcome code, principal ID when known, and `ip_hash` (never the IP). The redaction filter of HLD 10.4 removes `password`, `current_password`, `new_password`, `token`, `code`, `mfa_token`, `access_token`, `refresh`, `Authorization`, `Cookie`, `X-CSRF-Token` and email values. A unit test feeds each request schema with marker values and asserts that none appears in the log output (T-AUTH-45).

## 4.12 Error Handling and API Response Contracts

The endpoint contracts are those of Section 3.8.1 and 3.8.2 (approved); this section does not change them. Authentication outcomes map to them as follows.

| Situation | Status, code | Endpoints | Notes |
|---|---|---|---|
| Unknown email, wrong password, locked account | 401 `invalid_credentials` | AUTH-API-04 | One message for all three |
| Correct password, email not verified, not locked | 403 `email_not_verified` | AUTH-API-04 | Only after a correct password |
| Correct password, user or organization not allowed | 403 `account_inactive` | AUTH-API-04, 05 | Only after a correct password (and TOTP for Super Admins) |
| Wrong, reused or expired TOTP; expired or invalid MFA token | 401 `invalid_mfa` | AUTH-API-05 | |
| Refresh token unknown, expired, reused, or session revoked | 401 `invalid_refresh` | AUTH-API-06 | Cookies cleared |
| Refresh valid but user or organization not active | 401 `authentication_required` | AUTH-API-06 | Session revoked; cookies cleared |
| Missing or wrong CSRF token, or bound to another session | 403 `csrf_failed` | AUTH-API-06, 07 | |
| Missing, malformed or expired access token; revoked or expired session; inactive user or organization | 401 `authentication_required` | Every non-public route | |
| Principal kind does not match the route | 403 `permission_denied` | CRM and platform routes | |
| One-time token unknown, used or expired; invitation cancelled; invited user no longer invited | 422 `invalid_token` | AUTH-API-02, 09, 10, 12 | |
| Wrong current password on an authenticated request | 422 `validation_failed` / `current_password_incorrect` | ME-API-03, AUTH-API-11, ORG-API-07 | Session stays valid (D3-37) |
| Password policy | 422 `validation_failed` / `password_*` detail codes (4.3.1) | Signup, reset, accept, change | Detail codes are new (Y-9) |
| CAPTCHA failed | 422 `captcha_failed` | AUTH-API-01, 03, 08 | |
| New email registered by someone else between request and confirmation | 409 `conflict` | AUTH-API-12 | |
| Per-IP or per-endpoint limit; hashing pool full | 429 `rate_limited` + `Retry-After` | All auth routes | |
| Database or provider failure | 500 `internal_error` / 503 `external_service` | All | `reference_id` only (ERR-02) |

**Response rules specific to authentication:**

- Every auth response carries `Cache-Control: no-store` (Section 3.7).
- `WWW-Authenticate: Bearer error="invalid_token"` accompanies 401 `authentication_required` on bearer routes (RFC 6750), with no description text.
- Responses of the enumeration-resistant endpoints (signup, resend, forgot password, change email) have the same status, body, headers and cookie behaviour in every branch (T-AUTH-02, T-AUTH-14).
- The SPA treats 401 `authentication_required` on a normal route as "refresh once, then retry once"; 401 `invalid_refresh` or a second 401 as "sign in again" (Section 7 dependency).

## 4.13 Concurrency and Revocation Scenarios

| # | Scenario | Outcome | Mechanism | Test |
|---|---|---|---|---|
| C-1 | User deactivated while their login transaction holds `FOR SHARE` | Deactivation waits for the login to commit, then revokes all sessions including the new one; the next request is refused | Row locks (AU3); `UserDeactivated` handler | T-DB-29, T-AUTH-30 |
| C-2 | Organization suspended right after login | Next request 401; next refresh revokes the session | Per-request status read | T-DB-29, T-AUTH-31 |
| C-3 | Session revoked while a request is in progress | That request completes; the next one is refused | Stage 6 is a point-in-time check | T-AUTH-32 |
| C-4 | Two refreshes with the same token (two tabs, or a retry after a lost response) | The first rotates; the second is reuse and revokes the session; the user signs in again | `rotate_refresh_token` | T-API-16, T-AUTH-33 |
| C-5 | Refresh concurrent with logout | Whichever commits first wins; if logout first, refresh gives 401 `invalid_refresh`; if refresh first, logout revokes the session and the new refresh token fails later | Session row state | T-AUTH-34 |
| C-6 | Password reset while the user has active sessions | All sessions revoked in the reset transaction; open tabs fail on the next request | `reset_password` | T-AUTH-15 |
| C-7 | Two concurrent consumptions of the same one-time token | Exactly one succeeds; the other gets 422 `invalid_token` | `consume_one_time_token` updates `used_at` only where it is empty (single statement) | T-AUTH-35 |
| C-8 | Invitation accepted while the Org Admin cancels it | Either the credential is deleted first (accept gives 422) or the token is consumed first (cancel then finds the user active: 409 `invalid_state`) | Credential delete cascades to tokens; user row status | T-AUTH-36 |
| C-9 | Five concurrent wrong passwords for one account | Counted one at a time; exactly one `lockout` event | Credential row lock in `record_login_attempt` (G4-1) | T-AUTH-09 |
| C-10 | Two MFA submissions with the same correct code | One session; the second gets 401 `invalid_mfa` | `mark_totp_step` monotonic; attempt consumed once | T-AUTH-21 |
| C-11 | Two signups with the same new email | One organization; the other request still gets 202 and the notice is sent | `uq_credentials__email`; rollback | T-AUTH-03 |
| C-12 | Email change confirmed while another account registers the same address | Exactly one holds it; the confirmation gets 409 `conflict` | `uq_credentials__email` | T-AUTH-41 |
| C-13 | Role change during a bulk action | Covered by D3-43 (409 `context_changed`) | Section 3 | T-API-64 |
| C-14 | Closure requested while non-admins are signed in | Their sessions revoked in the same transaction; next request 401 | `OrganizationClosureRequested` handler | T-API-12, T-AUTH-37 |
| C-15 | Same user logs in on two devices | Two independent sessions; logout on one does not affect the other | One session per login | T-AUTH-38 |

## 4.14 Sequence Diagram Index

| Flow | Diagram |
|---|---|
| Component view | 4.2.1 |
| Signup | 4.6.1 |
| Email verification | 4.6.2 |
| Organization user login | 4.6.3 (and Section 2.5.4) |
| Super Admin login and MFA | 4.6.4 |
| Authenticated request | 4.6.5 |
| Refresh | 4.6.6 |
| Session states | 4.5.2 |
| Forgot and reset password | 4.6.9 |
| Invitation acceptance | 4.6.10 |
| Email change | 4.6.11 (steps) |

## 4.15 Security Acceptance Tests

These extend T-DB (Section 2.9), T-ARCH (Section 1.17) and T-API (Section 3.11). They run against the FastAPI app with a database built by the bootstrap script and migrations, a fake email sender, a fake CAPTCHA verifier and a controllable clock. **None has been run; this is the test design.**

| ID | Scenario | Expected | Requirement |
|---|---|---|---|
| T-AUTH-01 | Signup, verify, log in | Organization `active` with trial limit; default stages; Org Admin `active`; login succeeds after verification and is refused (403 `email_not_verified`) before it | AUTH-01, AUTH-02 |
| T-AUTH-02 | Signup with a registered user email, a registered platform email and a new email | Identical status, body, headers and cookies; no organization created for the registered ones; one notice for the registered user email | AUTH-01a; G4-6 |
| T-AUTH-03 | Two concurrent signups with the same new email | One organization, one credential; both 202 | AUTH-01a; C-11 |
| T-AUTH-04 | Signup with a failing CAPTCHA; 6th signup from one IP in an hour | 422 `captcha_failed`; 429 | AUTH-01b |
| T-AUTH-05 | Password policy: 9 characters; no digit; no letter; 257 characters; NFKC-equivalent forms | 422 with the matching detail code; a password set in one normal form logs in with the other | AUTH-03; D4-4 |
| T-AUTH-06 | Stored hashes | Every `password_hash` starts with `$argon2id$v=19$m=65536,t=3,p=4$`; no password text in the database, logs or jobs | AUTH-03; T-DB-30 |
| T-AUTH-07 | Login timing: unknown email vs known email with wrong password (1,000 samples each) | Median difference below 10% of the hashing time | AUTH-04 |
| T-AUTH-08 | Five wrong passwords, then the correct one (within 15 minutes); then after the lock ends | 6th: 401 `invalid_credentials`; after 15 minutes: success | AUTH-05 acceptance |
| T-AUTH-09 | Five concurrent wrong passwords | Lock set once; exactly one `lockout` event | AUTH-05; C-9; G4-1 |
| T-AUTH-10 | Attempts during a lock | Lock end unchanged (not extended) | D4-2; G4-1 |
| T-AUTH-11 | 31 failures for different accounts from one IP within 15 minutes | 31st request: 429 before any password check | AUTH-05; D4-14 |
| T-AUTH-12 | `X-Forwarded-For` sent by the client | Ignored; throttling uses the peer address | D4-17 |
| T-AUTH-13 | Access token tampering: changed `sub`, `alg: none`, `alg: RS256`, unknown `kid`, wrong `aud`, `typ: mfa`, expired, MFA token used as access token | 401 for all | AUTH-06; 4.4.2 |
| T-AUTH-14 | Forgot password for a user email, a platform email and an unknown email | Identical 202; one reset email (user only) | AUTH-08; D4-20 |
| T-AUTH-15 | Reset with a valid token while two sessions are active; reuse the token; token after 1 hour | 204, both sessions refused on the next request; 422; 422 | AUTH-08 acceptance |
| T-AUTH-16 | Verification token after 24 hours; resend twice, use the first link | 422; 422 (only the newest works) | AUTH-02 |
| T-AUTH-17 | Access token issued, then role changed / user deactivated / session revoked | Next request reflects the change or is refused, before the token expires | VIS-11, AUTH-10 |
| T-AUTH-18 | Refresh: valid; rotated token reused; after the session expired; with an inactive user | New tokens; 401 `invalid_refresh` and session revoked; 401; 401 and session revoked | AUTH-06 |
| T-AUTH-19 | Refresh and logout without CSRF header; with another session's CSRF value; refresh with a CSRF value bound to another session | 403 `csrf_failed`; the session is revoked in the last case | HLD 10.1; D4-12 |
| T-AUTH-20 | Super Admin: password only; wrong code; code from two steps ago; correct code | No session; 401 `invalid_mfa`; 401; session with `mfa_verified_at` | AUTH-12 acceptance |
| T-AUTH-21 | Same correct code submitted twice concurrently; same MFA token reused | One session; 401 | AUTH-12; C-10 |
| T-AUTH-22 | Five wrong codes, then a correct code with a new MFA token | 401 (locked) | D3-10; G4-2 |
| T-AUTH-23 | Super Admin password reset through the API | Not possible (202, no email) | OQ-1 |
| T-AUTH-24 | Super Admin session at 8 hours with refreshes every 10 minutes | Refused after 8 hours; refresh token expiry never beyond the session end | AUTH-12; G4-3 |
| T-AUTH-25 | Super Admin login, failed login, logout | `platform_audit` entries `login`, `login_failed`, `logout` | PLAT-07 |
| T-AUTH-26 | Super Admin token on CRM routes; user token on platform routes | 403 | PLAT-06 |
| T-AUTH-27 | Platform login path | No query by `crm_platform` touches a CRM table (statement log) | PLAT-06; HLD 6.5 |
| T-AUTH-28 | User and Super Admin logins in the same browser | The later login's cookies replace the earlier ones | 4.8 |
| T-AUTH-29 | Login of a user of a suspended, closing (non-admin), closed organization; deactivated user | 403 `account_inactive` after a correct password; 401 `invalid_credentials` with a wrong one | AUTH-10, ORG-20 |
| T-AUTH-30 | Login vs concurrent deactivation (two connections) | As C-1 | C8; T-DB-29 |
| T-AUTH-31 | Suspension after login | As C-2 | AUTH-10 |
| T-AUTH-32 | Revocation during a slow request | That request completes; the next is refused | VIS-11 |
| T-AUTH-33 | Two tabs refresh at once without SPA coordination | Session revoked; documented behaviour | AUTH-06; OQ3-11 |
| T-AUTH-34 | Refresh and logout concurrently (both orders) | As C-5 | AUTH-07 |
| T-AUTH-35 | Same one-time token consumed concurrently | One success, one 422 | C-7 |
| T-AUTH-36 | Accept invitation vs cancel (both orders) | As C-8 | AUTH-09 |
| T-AUTH-37 | Closure request with a Sales Manager signed in | Manager's next request 401; Org Admin continues | ORG-20 |
| T-AUTH-38 | Two devices, logout on one | Other device unaffected | AUTH-07 |
| T-AUTH-39 | Accept invitation: valid; expired (7 days); cancelled; with a weak password | 204 then login works without another verification; 422; 422; 422 | AUTH-09; D3-13 |
| T-AUTH-40 | Change password: wrong current (5 times), right current | 422 each time, then the account is locked; after the lock, success and other sessions revoked, current session kept | AUTH-11; D4-10 |
| T-AUTH-41 | Email change: to a new address; to a registered address; confirm; confirm after another account took the address | Identical 202; confirmation to the new address, notice to the registered one; login with the new email; old address notified; 409 | AUTH-13; D3-14; D4-9 |
| T-AUTH-42 | Org Admin ends a user's sessions | All revoked; `session_revoked` event with actor | ORG-11 |
| T-AUTH-43 | Security events for each row of 4.11.1 | One event each, with the listed `details` keys and nothing else | AUD-04 |
| T-AUTH-44 | Security events, audit entries, job payloads and logs scanned for passwords, tokens, token hashes, TOTP codes, IPs and (in payloads) email addresses | None found | AUD-04; 2.3.11; OQ-5 |
| T-AUTH-45 | Log redaction with marker values in every auth request field | No marker in the log | HLD 10.4 |
| T-AUTH-46 | Argon2id pool saturation (20 concurrent logins on one process) | At most 4 hashing at once; excess 429 after 2 s; no memory growth beyond the bound | D4-3 |
| T-AUTH-47 | Public JSON auth endpoints with `text/plain` or form content types | 415 | Login CSRF (4.4.5) |
| T-AUTH-48 | Every auth response | `Cache-Control: no-store`; refresh cookie attributes exactly as 4.4.1 | Section 3.7, 3.5.1 |
| T-AUTH-49 | Key rotation: token signed by the previous key within 15 minutes; after removal | Accepted; 401 | 4.4.3 |
| T-AUTH-50 | Architecture: only `identity.repository.auth_lookup` uses the `auth_engine`; only the platform module implements `PlatformLoginPort`; `for_authentication` called only from the identity router dependency | lint-imports and AST tests pass | C8; R-16, R-18 |
| T-AUTH-51 | `purge_expired` | Removes rows per Section 2.7.5 only | 2.7.5 |
| T-AUTH-52 | Access token contents | Only the claims of 4.4.2; no role, team, organization or kind | AU1; VIS-11 |

## 4.16 Traceability

| Source | Requirement | Section 4 element | Tests |
|---|---|---|---|
| BRD FR-01 | Signup, invitations, login, logout, reset, hashing, JWT rotation, lockout, no enumeration, Super Admin MFA, deactivated users refused | 4.3 to 4.8 | T-AUTH-01 to 42 |
| BRD §7 Security | Secure hashing; JWT rotation and revocation; rate limiting; secrets | 4.3, 4.4, 4.5, 4.10 | T-AUTH-06, 13, 18, 46 |
| BRD §5.1 | Super Admin MFA and audit | 4.6.4, 4.7, 4.8, 4.11.2 | T-AUTH-20 to 28 |
| FRD AUTH-01, 01a, 01b | Signup, no enumeration, abuse protection | 4.6.1 | T-AUTH-01 to 04 |
| FRD AUTH-02 | Verification, 24 h, resend | 4.6.2 | T-AUTH-16 |
| FRD AUTH-03 | Password policy, hashing, never logged | 4.3 | T-AUTH-05, 06, 45 |
| FRD AUTH-04 | Login, same failure message | 4.6.3, 4.12 | T-AUTH-07, 29 |
| FRD AUTH-05 | Lockout, per-IP throttling | 4.10 | T-AUTH-08 to 12 |
| FRD AUTH-06 | 15-min access, 7-day rotated refresh, reuse revokes | 4.4, 4.6.6 | T-AUTH-13, 18, 33 |
| FRD AUTH-07 | Logout | 4.6.7 | T-AUTH-34, 38 |
| FRD AUTH-08 | Reset | 4.6.9 | T-AUTH-14, 15 |
| FRD AUTH-09 | Invitations | 4.6.10 | T-AUTH-36, 39 |
| FRD AUTH-10, VIS-11 | Status on every request | 4.2.3, 4.6.5, 4.6.12 | T-AUTH-17, 29 to 32 |
| FRD AUTH-11 | Profile password change ends other sessions | 4.6.8 | T-AUTH-40 |
| FRD AUTH-12 | Super Admin TOTP, 8 hours | 4.6.4, 4.7 | T-AUTH-20 to 24 |
| FRD AUTH-13 | Email change | 4.6.11 | T-AUTH-41 |
| FRD ORG-11 | End all sessions of a user | 4.6.7 | T-AUTH-42 |
| FRD ORG-20 | Closing: only Org Admins log in | 4.6.3, 4.6.12 | T-AUTH-29, 37 |
| FRD PLAT-01, PLAT-06, PLAT-07 | CLI accounts; no CRM access; platform audit | 4.7, 4.8, 4.11.2 | T-AUTH-25 to 27 |
| FRD AUD-04, AUD-05 | Security events, retention | 4.11 | T-AUTH-43, 44 |
| FRD ERR-01, ERR-02 | Error format | 4.12 | T-API-51 |
| HLD 4.2, 4.3 | Request pipeline and context | 4.2.3, 4.6.5, 4.9.3 | T-AUTH-17 |
| HLD 6.2, 6.4, 6.5 | Database roles; pre-auth functions; platform separation | 4.2.2, 4.9 | T-AUTH-27, 50 |
| HLD 10.1 to 10.4 | Tokens, CSRF, rate limiting, secrets, logging | 4.4, 4.10, 4.11.3 | T-AUTH-19, 45, 47 to 49 |
| LLD Section 1 (§1.4, §1.5, §1.14 C8, R-1, R-4, R-7, R-8, R-10) | Contexts, request sequence, engines | 4.2, 4.9.3; R-16 to R-19 | T-AUTH-50 |
| LLD Section 2.3.2, 2.5.4, 2.7.5 | `auth` tables and functions; login sequence; purge | 4.5, 4.6, 4.9, 4.10.3; G4-1 to G4-8 | T-DB-24, 29, 30, 34; T-AUTH-51 |
| LLD Section 3.4, 3.5, 3.8.1, 3.8.2, 3.10 | Error codes, tokens and cookies, auth endpoints, rate limits | 4.4, 4.12, 4.10 | T-API-13 to 18, 58, 68 |

## 4.17 Decision Register (proposed; none approved)

| # | Decision | Alternative | Reason | Status |
|---|---|---|---|---|
| D4-1 | A login attempt is recorded as successful only when the password is correct, the email is verified (user principals) and the account is not locked. | Record password correctness only | `create_session` requires a successful attempt; this makes it unreachable for unverified or locked accounts, independently of the service code. | Proposed |
| D4-2 | Attempts during a lock do not extend it; a successful login does not reset the failure count. | Extend on every failure; reset on success | AUTH-05 states a fixed 15-minute lock and counts failures in 15 minutes. | Proposed; needs G4-1 |
| D4-3 | Argon2id `m=64 MiB, t=3, p=4`, 16-byte salt, 32-byte tag, no pepper; at most 4 concurrent hashes per process; 2 s queue, then 429. | OWASP minimum (`m=19 MiB, t=2, p=1`); a pepper | RFC 9106 recommended option; bounded memory and CPU under attack. Tuned in the load test. | Proposed |
| D4-4 | Passwords are NFKC-normalized; 10–256 characters; at least one Unicode letter and one decimal digit. | No normalization; ASCII-only classes | Same password typed on different devices must match; FRD sets only the minimum rule. | Proposed |
| D4-5 | Access token: HS256, `kid`, claims of 4.4.2 only, 10 s leeway; MFA token with its own `aud` and `typ`. | Asymmetric signatures | One service signs and verifies (D3-2, approved). | Proposed (refines D3-2) |
| D4-6 | The signup Org Admin is created `active`; login waits for email verification. | Create `invited` and activate at verification | Verification is a `crm_auth` step with no tenant transaction; one gate (`email_verified_at`) is enough. | Proposed |
| D4-7 | The "account exists" signup notice is enqueued in the existing account's organization after a `crm_auth` lookup, with a dummy hash for equal work. | Send synchronously | Job payload rule (no addresses); response timing. | Proposed |
| D4-8 | Invitation acceptance does not check the organization's status. | Refuse for non-active organizations | No contract change needed (Section 3 lists only `invalid_token`); login is still refused (AUTH-10). | Proposed |
| D4-9 | The old-address notice of an email change reads the old address from the email-change audit entry named in the job payload. | A new column for the previous address | No schema change; payload holds only IDs. | Proposed |
| D4-10 | A wrong current password on an authenticated request counts as a failed login attempt; a locked account fails current-password checks. | Separate or no counting | A stolen access token must not allow unlimited password guessing. | Proposed |
| D4-11 | `sessions.last_used_at` is updated on refresh only. | On every request | Avoids a write on every read request. | Proposed |
| D4-12 | The CSRF token is bound to the session; a refresh whose CSRF token names another session revokes the session. | Double submit only | Detects a cookie mix-up or injection; G4-3 moves the check before rotation. | Proposed |
| D4-13 | Suspension revokes nothing at once; refresh during suspension revokes the session, so users sign in again after reactivation. | Revoke all sessions at suspension | Matches the approved AUTH-API-06 contract and needs no platform-to-tenant write. | Proposed |
| D4-14 | Per-IP login throttle 30 failures per 15 minutes (application), plus the Nginx limits of 4.10.1, including 30 per minute on the other public auth routes. | Other numbers | Not set by the FRD; tuned in the load test with D3-35. | Proposed |
| D4-15 | TOTP: SHA-1, 6 digits, 30 s, ±1 step; 160-bit secret; AES-256-GCM with AAD. | SHA-256 TOTP; wider window | Authenticator compatibility; replay stopped by `mark_totp_step`. | Proposed |
| D4-16 | Authentication context `ActorKind.AUTHENTICATION` with purpose-limited permissions (R-16). | Use system-job contexts | Pre-authentication writes need an organization and user without a full user context. | Proposed (Section 1 change) |
| D4-17 | Client IP from Nginx `X-Real-IP` only; IPv6 hashed by /64; HMAC with a separate key. | Trust `X-Forwarded-For` | Spoofed headers would defeat throttling. | Proposed |
| D4-18 | Identity reaches organization-level user operations through organization's public services, and organization reaches credentials through an `IdentityPort` declared in organization and implemented by identity (R-17). | Move credential work into organization | Keeps the §1.13 layers; same pattern as D3-36 (approved). | Proposed (Section 1 change) |
| D4-19 | Super Admin login and status reads go through a `PlatformLoginPort` declared in identity and implemented by platform, wired with a `crm_platform` unit of work (R-18). | Identity imports the platform engine | Contract C8 and table ownership (`platform_audit` belongs to platform). | Proposed (Section 1 change) |
| D4-20 | Forgot password for a platform-user email sends nothing. | Send a notice | OQ-1 (approved): platform passwords are reset only by the CLI. | Proposed |
| D4-21 | Password reset neither verifies the email nor clears a lock. | Do both | Not specified by AUTH-08 or Section 2; least change. | Proposed |
| D4-22 | All refusals at per-request authentication are 401 `authentication_required` with one message. | Distinct codes | No state disclosure to a token holder (Section 3.4). | Proposed |
| D4-23 | Every request makes one `crm_auth` call and one `crm_app` (or `crm_platform`) transaction; no cache of session or status. | Cache session state for a few seconds | VIS-11 requires the next request to see changes. Cost confirmed in the load test (RK4-6). | Proposed |
| D4-24 | Revoke reason for a session refused at refresh because the organization is suspended: `admin_revoke`. | Add a reason value | No new value without a Section 2 change (Y-6). | Proposed |

## 4.18 Open Questions

| # | Question | Proposed answer | Affects |
|---|---|---|---|
| OQ4-1 | Should users be able to end all their other sessions themselves ("log out of all devices")? Neither the FRD nor Section 3 has an endpoint. | Not in v1. A password change ends other sessions (AUTH-11); an Org Admin can end a user's sessions (ORG-11). Adding it needs an FRD and Section 3 change. | 4.6.7 |
| OQ4-2 | Should new passwords be checked against a breached-password list? | Not in v1; it is not an FRD requirement and an online check would send password-derived data to a third party. A local list could be added later. | 4.3.1 |
| OQ4-3 | Should organization-user sessions have an absolute maximum life? With sliding 7-day refresh, an active session never ends. | Not in v1 (AUTH-06 sets none). A 30-day absolute limit would need an FRD change. | 4.5.1, RK4-8 |
| OQ4-4 | Should there be a limit on concurrent sessions per user? | No limit in v1. | 4.5 |
| OQ4-5 | Super Admin recovery codes? | Not in v1; recovery by CLI (OQ-1). | 4.7 |
| OQ4-6 | Should repeated reset, verification or email-change emails to one address be throttled per account (email bombing)? Per-IP limits do not stop a distributed attacker. | Yes, at most one email of each purpose per account per 60 seconds; needs G4-7. | 4.10, RK4-2 |
| OQ4-7 | Should failed logins of unknown emails be visible anywhere? | No (no organization; Section 2.3.9). Aggregates in the health page only if PLAT-08 is extended. | 4.11 |
| OQ4-8 | Which CAPTCHA and email providers? | Open (HLD 18 item 6); the choice must meet the privacy review (PD-3 dependency). | 4.6.1, 4.20 |
| OQ4-9 | Should MFA be offered to organization users? | Not in v1 (AUTH-12 covers Super Admins only). | 4.7 |
| OQ4-10 | Should an Org Admin see a user's active sessions (device, last use)? | Not in v1; no FRD requirement, and it would need IP or user-agent storage (OQ-5). | 4.6.7 |

## 4.19 Gaps and Proposed Refinements to Approved Sections (not applied)

### 4.19.1 Gaps in Section 2 function specifications

Each is a clarification or extension of an approved `auth` function or flow. None removes a control. Each needs a Project Owner decision before revision `0004_identity` is written.

| # | Gap | Effect if not resolved | Proposed minimum change |
|---|---|---|---|
| G4-1 | `auth.record_login_attempt` and `auth.ip_attempt_count` are specified only by their outputs. Concurrency (row lock), lock extension, the counting window and whether `ip_attempt_count` counts failures only are not stated. | Concurrent failures may be counted wrongly; locks could be extended indefinitely; offices behind one IP throttled by successful logins. | State the algorithm of 4.10.3; add `newly_locked` to the result; `ip_attempt_count` counts failures only. |
| G4-2 | During the Super Admin MFA step no function reports or enforces the credential lock: `get_mfa_secret` and `mark_totp_step` do not return `locked_until`, and `create_platform_session` (like `create_session`) does not check it. | A lock set by wrong TOTP codes within the 2-minute window would not stop a later correct code. | `create_platform_session` and `create_session` refuse when the credential is locked; `create_session` also refuses an unverified credential (defence in depth for D4-1); `mark_totp_step` returns `locked_until`. **Required before Super Admin login is implemented.** |
| G4-3 | `auth.rotate_refresh_token`: (a) on `reused` it does not return the principal and organization needed for the security event; (b) user-session sliding expiry and the platform 8-hour cap are not specified; (c) it cannot check the CSRF session binding before consuming the token. | (a) No `session_revoked` event for token reuse; (b) a Super Admin refresh token could outlive the session, or a user session could expire at 7 days from login; (c) binding is checked only after rotation. | Return principal and organization on `reused`; extend `sessions.expires_at` for user sessions only, cap refresh expiry at session expiry for platform sessions; add `p_expected_session_id` and refuse without consuming on mismatch. |
| G4-4 | `auth.reset_password` does not return the principal and organization. | No `password_reset` security event (AUD-04). | Return them. |
| G4-5 | No function replaces a password hash without ending sessions. | Argon2id parameters cannot be raised by rehash-on-login. | Add `auth.upgrade_password_hash(credential_id, old_hash, new_hash)` for `crm_auth` (compare-and-set). Deferred until a parameter change is needed. |
| G4-6 | The AUTH-01a notice cannot be sent when the registered email belongs to a Super Admin: there is no organization for a tenant job, and only the scheduler may create platform jobs. | AUTH-01a not met for platform emails (no notice is sent). | Either a narrow `sec.enqueue_signup_notice(credential_id)` for `crm_app` that inserts one `platform.signup_notice` job, or accept the deviation for platform emails (Project Owner decision). |
| G4-7 | No per-account throttle on emailed tokens. | Email bombing of one address (OQ4-6). | `auth.issue_one_time_token` refuses (and the job skips) when a token of the same purpose was issued for the credential less than 60 seconds ago. |
| G4-8 | Section 2.5.4 does not list which `auth` function the closure password re-entry (ORG-20) and the change-email / change-password current-password checks use. | None functionally (they use `find_login_credential`), but the function's grant to `crm_auth` is the only path, which must stay true. | State it in 2.5.4. |

### 4.19.2 Proposed refinements to Section 1

| # | Section 1 item | Refinement |
|---|---|---|
| R-16 | §1.4 contexts, `ContextFactory`; §1.8.3 `AuditService` | `ActorKind.AUTHENTICATION` and `ContextFactory.for_authentication` (4.9.3); `AuditService.record_security_event(ctx, event)`†. |
| R-17 | §1.3, §1.13 (organization below identity) | `IdentityPort` declared in organization, implemented by identity: `email_is_registered`, `create_credential`, `delete_invited_credential`, `revoke_user_sessions`, `confirm_password` (used by USR-API-04 to 06, USR-API-12 and ORG-API-07). |
| R-18 | §1.14 C8, R-10, X-6 | `PlatformLoginPort` declared in identity, implemented in platform, built by the composition root with a `crm_platform` unit of work: `read_platform_user_status`, `create_platform_session`, `record_platform_auth_event`. |
| R-19 | §1.8.3 `UserDirectory` | New methods `create_signup_admin`†, `activate_invited_user`†, `set_email`†, `load_principal_state`† (the R-1 status read, also used by login). |

## 4.20 Risks and Dependencies

### 4.20.1 Risks

| # | Risk | Likelihood / impact | Mitigation |
|---|---|---|---|
| RK4-1 | Hashing flood exhausts CPU or memory | Medium / high | Nginx limits, per-IP throttle, 256-character limit, bounded Argon2id pool with 429 (D4-3) |
| RK4-2 | Email bombing through resend, forgot password, change email | Medium / medium | Per-IP limits, CAPTCHA; per-account throttle needs G4-7 |
| RK4-3 | Targeted lockout of one account from many IPs | Medium / medium | Inherent in AUTH-05; lock not extended (D4-2); alerts on lockout bursts (Section 8) |
| RK4-4 | JWT signing key leak | Low / high | Secret store, rotation, immediate removal; every request still needs a live session row |
| RK4-5 | MFA encryption key leak | Low / high | Separate key, key versions, CLI re-encryption; TOTP still needs the password |
| RK4-6 | Two database round trips per request affect the 500 ms p95 | Low / medium | Small dedicated `crm_auth` pool; indexed lookups; load test (D4-23) |
| RK4-7 | Residual timing differences reveal registered emails | Low / low | Equal hashing work in all branches; T-AUTH-07 |
| RK4-8 | Sliding sessions never end for active users | Medium / low | 15-minute access tokens; status checked per request; OQ4-3 |
| RK4-9 | A security event is lost when the event transaction fails after a `crm_auth` change (reset, logout, reuse) | Low / low | Logged with correlation ID; change itself is safe |
| RK4-10 | Two-tab refresh races sign users out | Medium / low | SPA coordination (OQ3-11, Section 7) |
| RK4-11 | CAPTCHA provider receives client IPs | – / privacy | Provider choice in the privacy review (PD-3, OQ4-8) |

### 4.20.2 Dependencies on unresolved or pending items

| Item | Status | How Section 4 depends on it |
|---|---|---|
| PD-3 (erasure scope; data protection laws) | Open; go-live blocker | Retention of organization users' personal data after deactivation (users are not covered by AUD-20); the old email kept in an audit entry (D4-9); CAPTCHA and email providers' processing of IPs and addresses; whether OQ-5 is revisited. Section 4 adds no personal data store. |
| OQ-5 (IP storage) | Approved: no IP stored | 4.10.2 and 4.11 store only a keyed hash in `login_attempts`, 24 h. |
| AD-1 (identity split) | Approved; HLD 6.2 text not yet amended | `crm_worker` issues tokens; `crm_app` never does. |
| OQ-6 (managed PostgreSQL) | Open | Role membership options and `SECURITY DEFINER` ownership needed by every `auth` function. |
| HLD 18 item 6 (email and CAPTCHA providers) | Open | Signup, resend, forgot password, email change cannot run end-to-end until chosen. |
| FRD open question 4 (trial AI limit) | Open | Signup sets the placeholder trial limit. |
| D3-35 rate-limit numbers | Approved as proposals; load test | 4.10.1 numbers. |
| OQ3-11 (multi-tab refresh) | Approved answer (SPA coordination) | Section 7 must implement it (RK4-10). |
| G4-1 to G4-8; R-16 to R-19 | Proposed here | Required before identity implementation; G4-2 before Super Admin login. |
| Section 5 (jobs) | Not started | `email.send` purposes and retry rules. |
| Section 7 (frontend) | Not started | Token in memory, fragment tokens, refresh coordination, 401 handling. |
| Section 8 (operations) | Not started | Secrets (A-14, A-15), Nginx config, `X-Real-IP` trust, key rotation procedure, pool sizes. |
| Backend implementation | Not started for identity | Only health endpoints and organization ORM models exist (commit `e87aa04`); no `auth` schema migration exists. |

## 4.21 Technical Self-Review and Inconsistencies with Approved Sections

### 4.21.1 Self-review checklist

| Check | Result |
|---|---|
| No role, team, organization or permission in tokens | Met (4.4.2, AU1) |
| Authoritative state loaded from the database on every request | Met (4.2.3, 4.6.5) |
| No `auth` table read by a login role; only the granted functions used, each by its granted identity | Met (4.2.2, 4.9.1); every function named appears in Section 2.5.4 with the identity used here |
| No RLS bypass; every tenant write with `app.org_id` set | Met (4.9.2 rule 4) |
| Organization and platform authentication separated | Met (4.8); depends on R-18 |
| Approved API contracts unchanged | Met, except the four new password detail codes (Y-9), which add details under the existing `validation_failed` code |
| Open decisions of Sections 2 and 3 left open | Met: PD-1 to PD-7, FC-1 to FC-3, OQ-4, OQ-6, D3-20, D3-24, D3-38 (partial success), OQ3-3, OQ3-4 untouched |
| No security requirement weakened | Met, with one known shortfall that needs a decision: AUTH-01a for Super Admin emails (G4-6) |
| No approval claimed | Met: status "Proposed" throughout |

### 4.21.2 Inconsistencies and points to resolve

| # | Where | Inconsistency | Proposed resolution |
|---|---|---|---|
| Y-1 | §1.14 C8 and R-10 vs Section 2.5.4 (`create_platform_session` executed by `crm_platform`) and AUTH-API-05 | The identity module must create Super Admin sessions as `crm_platform`, but C8 lets only the platform module use the platform engine, and `platform_audit` belongs to platform. | R-18 `PlatformLoginPort` (D4-19), like X-6. |
| Y-2 | §1.8.3 `AuditService.record(ctx, …)` and §1.4 contexts vs pre-authentication writes | Login failures, signup and token completions write security events and audit entries before any `RequestContext` exists. | R-16 authentication context (D4-16). |
| Y-3 | §1.13 layers vs Section 3 USR-API-04 to 06, ORG-API-07 | Organization (below identity) must create and delete credentials, check registration and confirm passwords, which are identity's `auth` functions. | R-17 `IdentityPort` (D4-18). |
| Y-4 | Section 2.5.4 `record_login_attempt`, `ip_attempt_count` | Algorithm and concurrency unspecified. | G4-1. |
| Y-5 | Section 2.5.4 session functions vs AUTH-05 and D3-10 | Locks are not enforced at session creation; the MFA step cannot read the lock. | G4-2. |
| Y-6 | Section 2.3.2 `revoke_reason` values vs suspension at refresh (Section 3 AUTH-API-06) | No reason value fits "organization suspended". | Use `admin_revoke` (D4-24), or add `org_suspended` in a Section 2 change. |
| Y-7 | Section 2.5.4 `rotate_refresh_token` vs Section 2.3.2 `sessions.expires_at` ("7 days from the last refresh"; "8 hours from login") | Which call extends the session, and the platform cap, are not specified. | G4-3. |
| Y-8 | FRD AUTH-01a vs Section 2.3.11 (platform jobs only from the scheduler; payloads without addresses) | No permitted way to email the "account exists" notice to a Super Admin address. | G4-6 (decision). |
| Y-9 | Section 3.4 detail-code list vs 4.3.1 | Password policy failures need detail codes not listed in 3.4. | Add `password_too_short`, `password_too_long`, `password_needs_letter`, `password_needs_digit` to the 3.4 list (additive, under `validation_failed`). |
| Y-10 | HLD 6.2 (`crm_app` used by API and worker; `crm_auth` "login and token lookups") vs Section 2 / this section (worker uses `crm_worker`; sessions created by `crm_app`) | Known (AD-1, AD-2, approved); the HLD 6.2 text is not yet amended. | Amend HLD 6.2 (outstanding document update). |
| Y-11 | §1.5 diagram (`load_principal` via `crm_auth` returns role and team) vs R-1 and this section | Known; R-1 (approved) takes precedence. | Fold R-1 into Section 1. |
| Y-12 | Section 2.5.4 vs the email-change old-address notice (AUTH-13) | After confirmation, no column holds the previous address, and payloads may not carry it. | D4-9 (audit entry), no schema change; or a Section 2 column if the Project Owner prefers. |

None of these inconsistencies is resolved by this draft. Each is listed for the Project Owner's decision.

## 4.22 Approval

**Section:** 4 – Authentication and Session Design (v0.1, draft)  
**Status:** **Proposed – pending review by the Project Owner** (sole approving authority). Not approved. No decision in Section 4.17, gap in 4.19.1, refinement in 4.19.2 or resolution in 4.21.2 is in force until the Project Owner decides it.

| Role | Name | Decision | Date |
|---|---|---|---|
| Project Owner (sole approving authority) | – | Pending | – |

---

# 5. Background Jobs

**Section version:** 0.1 (draft)  
**Status:** **Proposed. Not approved.** Awaiting review by the Project Owner, the sole approving authority. Nothing in this section is in force until the Project Owner approves it. Every decision in it is a proposal (Section 5.22).  
**Scope:** the durable background-job system of G1 Smart CRM. This covers:

- the queue, the worker and the scheduler, and what each is responsible for;
- every job type, its payload contract and its versioning;
- how jobs are enqueued, claimed, run, retried, recovered and retired;
- tenant context, acting-user context and permission revalidation inside jobs;
- the database transactions, row-level security and database identities that jobs use;
- AI jobs, email, notifications, imports, exports and maintenance;
- cancellation, operator controls, observability, security and retention;
- tests, traceability, decisions, open questions, gaps, risks and implementation readiness.

**Out of scope:** prompt, rubric and schema texts for AI (Section 6); container, secret, pool-size and alerting infrastructure (Section 8); the email and CAPTCHA provider choice (HLD 18 item 6).

**How to read this section.**

- **Approved** means stated in an approved document: BRD v1.2, FRD v1.2, HLD v1.1, or LLD Sections 1 to 3, including the refinements R-1 to R-15 approved with them. The source is cited each time.
- **Proposed** means new in this section. Every proposal is listed in the decision register (5.22), and nothing proposed is in force until the Project Owner approves it.
- **Section 4 and Section 7 are drafts.** This section names them only as dependencies. Where a job depends on a Section 4 proposal (the `email.send` purposes, for example), the dependency is stated, and nothing here treats the proposal as approved.
- Where an approved document is contradicted, or is silent on something a job needs, this section records a gap (5.24). It does not change the approved text.

## 5.0 Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-12 | First draft for Project Owner review. Background-job design built on the approved PostgreSQL queue of HLD 8 and LLD Sections 1.10, 2.3.11 and 2.5.6. Contents: principles JP1 to JP12; components and identities; job-type catalogue and payload contracts; enqueueing, claiming, lifecycle, retries, idempotency, leases and dead jobs; scheduler; tenant and acting-user context; transactions and RLS; AI, email, notification, import, export and maintenance workflows; operator controls; observability; security; tests T-JOB-01 to T-JOB-40; decisions D5-1 to D5-24; open questions OQ5-1 to OQ5-9; gaps G5-1 to G5-16; proposed Section 1 refinements R-20 to R-23; risks RK5-1 to RK5-14. No approved section is changed. |

## 5.1 Scope, Sources and Principles

### 5.1.1 What is already approved

The background-job design is not new. The approved documents already fix its main shape:

| Item | Approved design | Source |
|---|---|---|
| Queue | Rows in `public.jobs`, claimed with `SELECT … FOR UPDATE SKIP LOCKED`. No Redis, Celery or other broker. | HLD 8.1, ADR-05 |
| Processes | The API, the worker and the scheduler run the same image with different entry points. The scheduler is a single instance and only inserts periodic jobs. | HLD 2.2, 8.1, 12.2; LLD 1.10 |
| Interfaces | `JobQueue.enqueue`, `JobRunner.run_forever` and `run_one`, `JobHandler`; handlers in `<module>/jobs.py`, mapped in `g1crm/worker/registry.py` | LLD 1.10 |
| Table | `public.jobs`: status `queued`, `running`, `succeeded`, `dead`, `cancelled`; `attempts`, `max_attempts` (default 5), `run_after`, `locked_by`, `lease_expires_at`, `last_error`, `dedupe_key`, `is_ai`, `payload` (IDs and options only, ≤ 8 KB) | LLD 2.3.11 |
| Queue functions | `sec.claim_jobs`, `complete_job`, `fail_job`, `extend_lease` (`crm_worker`); `sec.orgs_needing`, `enqueue_maintenance_job`, `enqueue_platform_job` (`crm_scheduler`); `sec.assert_running_job` (job binding) | LLD 2.5.6, R-2 |
| Identities | `crm_app` (API), `crm_worker` (worker), `crm_scheduler` (scheduler, no table rights) | LLD 2.5.1, AD-1 (option a approved), D2-21 |
| Tenant context | The job row holds the organization and an optional acting user. The runner loads the principal fresh, and runs the work in a separate transaction with `app.org_id` and `app.user_id` set. | FRD VIS-12; HLD 6.6; LLD 1.5, 1.10, 2.5.6, R-4 |
| System job scopes | Least-privilege permission sets per job type | LLD R-7 |
| Same-transaction enqueue | A job enqueued by a request or an event handler is committed atomically with the change | LLD 1.9, R-5 |
| Retries and dead jobs | Exponential backoff; dead after the maximum attempts; dead jobs shown on the health page; 5 attempts and a 5-minute lease by default | HLD 8.1; LLD A-12 |
| AI fairness | Per-organization AI concurrency limit in `claim_jobs` | HLD 8.1; LLD 2.5.6 |
| Retention | Finished jobs kept 14 days | LLD A-7, 2.7.4 |

HLD 18 item 1 left "job queue library or in-house implementation" to the LLD. Sections 1 and 2 already define the queue as in-house functions, and this section confirms that choice (D5-1).

### 5.1.2 Sources and their status

| Source | Status | Used for |
|---|---|---|
| BRD v1.2 §7 (Reliability, Availability, Security, Data Protection) | Approved | Retries, AI failure isolation, retention, availability |
| FRD v1.2: VIS-11, VIS-12, AI-01 to AI-12, AI-C4 to AI-C6, AI-40 to AI-52, IMP-01 to IMP-08, NOTIF-01 to NOTIF-03, AUD-05, ORG-09, ORG-20 to ORG-22, PLAT-08, AUTH-01 to AUTH-13 | Approved | Job behaviour |
| HLD v1.1: 2.2, 4.3, 6.2, 6.6, 7.6, 8, 9.3, 9.4, 9.10, 10.4, 12.2, 13.3, 14, 18 | Approved | Architecture |
| LLD Section 1 (with R-1 to R-15) | Approved | Interfaces, contexts, events |
| LLD Section 2 (v0.6) | Approved | Table, functions, roles, retention |
| LLD Section 3 (v0.8) | Approved | Endpoints that enqueue jobs; polling; rate limits |
| LLD Section 4 (v0.1) | **Draft** | Only as a dependency: `email.send` purposes, `identity.purge_expired`, the authentication context (R-16) |
| LLD Section 7 (v0.4) | **Draft** | Only as a dependency: email link paths (7.4.3, G7-2), polling behaviour |

### 5.1.3 Principles

| # | Principle | Source |
|---|---|---|
| JP1 | **PostgreSQL is the only queue.** No broker, cache or second datastore is added. | HLD 8.1, ADR-05 |
| JP2 | **A job is enqueued in the transaction that causes it**, so it exists only if the change commits. | LLD 1.9, R-5 |
| JP3 | **Delivery is at least once.** Every handler is safe to run more than once, and becomes a no-op when its work is already done or no longer wanted. | HLD 8.1 ("idempotent") |
| JP4 | **Database work and job completion commit together.** A handler's final database change and `sec.complete_job` are in one transaction, so a job that loses its lease cannot also record its work (5.8.2). | Proposed (D5-7) |
| JP5 | **No transaction is open during an external call** (Claude, email provider, file storage). | Proposed (D5-6); Section 2.5.1 timeouts |
| JP6 | **Organization and acting user come from the job row, never from the payload.** | HLD 6.6; LLD 2.5.6 |
| JP7 | **Permissions are reloaded when the job runs, and again in every later unit of work** of the same job. Nothing granted at enqueue time is trusted at run time. | FRD VIS-11, VIS-12; LLD T-SEC-04 |
| JP8 | **A System job has only the permissions its type declares.** | LLD R-7 |
| JP9 | **Payloads carry IDs and options only.** No personal data, CRM text, secrets, tokens or addresses. | LLD 2.3.11, D2-16 |
| JP10 | **A job that cannot finish leaves its domain record in a terminal, truthful state**, for example a failed import, never one stuck in "running". | Proposed (D5-7) |
| JP11 | **Claude never touches PostgreSQL**, and jobs add no AI write path beyond the approved score. | HLD AR-1, AR-5 |
| JP12 | **Everything a job does is observable** without logging personal data. | HLD 10.4, 14 |

## 5.2 Job Architecture and Responsibilities

### 5.2.1 Components

```mermaid
flowchart LR
    subgraph API[api container: crm_app]
      SVC[Module services]
      JQ[JobQueue.enqueue]
    end
    subgraph SCH[scheduler container: crm_scheduler]
      TICK[Scheduler loop]
      LOCK[(Advisory lock connection)]
    end
    subgraph WK[worker container: crm_worker]
      RUN[JobRunner]
      HB[Heartbeat]
      REG[Job registry: JobSpec per type]
      H[Module handlers: modules/*/jobs.py]
      GW[AI Gateway]
      FS[FileStore]
      EM[EmailSender]
    end
    DB[(PostgreSQL: public.jobs + sec queue functions)]
    CL[Claude API]
    MAIL[Email provider]
    OBJ[(File storage)]

    SVC --> JQ -->|INSERT under RLS, same transaction| DB
    TICK -->|sec.orgs_needing, sec.enqueue_*| DB
    LOCK -.->|pg_try_advisory_lock| DB
    RUN -->|sec.claim_jobs| DB
    HB -->|sec.extend_lease| DB
    RUN --> REG --> H
    H -->|tenant units of work, RLS| DB
    H --> GW --> CL
    H --> FS --> OBJ
    H --> EM --> MAIL
```

### 5.2.2 Responsibilities

| Component | Responsibility | Identity | Must not |
|---|---|---|---|
| `JobQueue` (`g1crm/shared/jobs/api.py`) | Insert a job row in the caller's unit of work; set organization and acting user from the context; set `is_ai`, `max_attempts` and the payload version from the type's `JobSpec` | `crm_app` or `crm_worker` (tenant insert under RLS) | Enqueue `platform.*` or `maintenance.*` types (refused by `ck_jobs__platform_type` and the RLS policy, Section 2.3.11) |
| `JobRunner` (`g1crm/worker/runner.py`) | Claim jobs; build contexts; run handlers with a heartbeat; record success, retry or dead; run compensation | `crm_worker` | Read tenant data in the claim transaction (Section 2.5.6) |
| Heartbeat (`g1crm/worker/heartbeat.py`, proposed) | Extend the lease of each running job; abort the handler when the lease is lost | `crm_worker`, separate connection | Change anything but the lease |
| Job registry (`g1crm/worker/registry.py`) | One `JobSpec` per type: payload model, context mode, System permissions, retry policy, organization-status policy, handler, compensation | – | Be imported by `g1crm.api` (import-linter, R-10) |
| Handlers (`<module>/jobs.py`) | Do the work through the module's own services | `crm_worker` | Import another module's repository (HLD 2.4) |
| Scheduler (`g1crm/scheduler/main.py`) | Hold the single-instance lock; enqueue periodic jobs through the `sec` functions only | `crm_scheduler` | Read or write any table (it has no table rights, Section 2.5.1) |
| AI Gateway | Call Claude with the HLD 9.3 client policy | No database access of its own (HLD 9.2) | Hold a database connection or a transaction (JP5) |
| `FileStore` (shared, HLD 2.4) | Read and write objects under `orgs/<organization_id>/…`; delete them | Storage credentials (worker and API) | Accept a key from a payload (keys come from the domain row, 5.19.1) |
| `EmailSender` (shared) | Send one message through the provider | Provider credentials (worker only) | Log addresses or bodies (HLD 10.4) |

### 5.2.3 Queue implementation (HLD 18 item 1)

**Proposed decision D5-1: in-house, on the approved `sec` queue functions.** No queue library is used.

| Option | Assessment |
|---|---|
| (a) In-house runner over `sec.claim_jobs`, `complete_job`, `fail_job` and `extend_lease` (recommended) | Already specified by Sections 1.10 and 2.5.6, approved. Keeps the identity split (AD-1): the worker never needs table rights on `jobs`, and the API cannot claim or complete jobs. About 500 lines of code. |
| (b) A PostgreSQL queue library (for example Procrastinate, PGQueuer) | Each brings its own tables or claim SQL and expects direct table rights. That conflicts with D2-13 (status only through `sec` functions), the column grants of Section 2.5.5 and the job binding of D2-25. Adapting one would mean forking it. |
| (c) Celery, RQ or Dramatiq with a broker | Adds Redis or RabbitMQ (rejected by ADR-05), and loses same-transaction enqueueing (JP2). |

### 5.2.4 Module ownership of job types

The prefix of a job type is a namespace, not always the owning module. The registry states the owner explicitly.

| Type | Owning module (`jobs.py`) | Calls services of |
|---|---|---|
| `leads.score` | ai (`modules/ai/jobs.py`, Section 1.2.1) | leads, work, organization, notifications (events) |
| `email.send` | identity (Section 4.2.1, draft) | organization (recipient lookup) |
| `dataio.import` | dataio | leads, customers, organization, audit, notifications (events) |
| `dataio.export` | dataio | leads, customers, sales, work, audit, notifications (events) |
| `maintenance.stuck_scoring` | ai | leads |
| `maintenance.overdue_tasks` | work | notifications (events) |
| `maintenance.retention` | audit (owner of retention, HLD 2.4) | ai, notifications |
| `maintenance.expired_files` | dataio | – |
| `maintenance.abandoned_ai_reservations` | ai | – |
| `platform.closure_purge` | organization | – (`sec.purge_organization`) |
| `platform.jobs_purge` | shared (worker) | – (`sec.purge_finished_jobs`) |
| `platform.audit_purge` | platform | – (`sec.purge_platform_audit`) |
| `platform.health_rollup` | platform | – (`sec.rollup_health_metrics`) |
| `identity.purge_expired` | identity | – (`auth.purge_expired`); **cannot be enqueued as specified (G5-1)** |

## 5.3 Job Types, Payload Contracts and Versioning

### 5.3.1 Job-type catalogue

"Context" is the context mode of 5.13.1. "Policy" names a retry policy of 5.7.3. Every type below is in HLD 8.2 or in an approved LLD section; this section adds no job type.

| Type | Trigger | Enqueued by | Context | `is_ai` | Policy | Dedupe key | Source |
|---|---|---|---|---|---|---|---|
| `leads.score` | Lead created through the form; Re-analyse | `LeadCreated` handler (LEAD-API-03 transaction); AISC-API-01 | System (`lead_created`) or acting user (`reanalyse`) | Yes | P-AI | none (ticket guard, 5.15.2) | HLD 8.2; AI-01; R-7 |
| `email.send` | Signup, resend, invitation, reset, email change | Identity flows (Section 4, draft) | System | No | P-EMAIL | none | HLD 8.2; D2-16; R-7 |
| `dataio.import` | Upload; mapping confirmed; commit | IMP-API-01, IMP-API-02, IMP-API-05 | Acting user (importer) | No | P-DATA | `<org>:import:<import_id>:<phase>` | HLD 8.2; IMP-01 to IMP-05; R-7 |
| `dataio.export` | Export requested | EXP-API-01 | Acting user (exporter) | No | P-DATA | `<org>:export:<export_id>` | HLD 8.2; IMP-06 to IMP-08; R-7 |
| `maintenance.stuck_scoring` | Every minute | Scheduler | System | No | P-MAINT | `<org>:stuck_scoring:<minute>` | HLD 8.2; AI-10; R-7 |
| `maintenance.overdue_tasks` | Every 5 minutes | Scheduler | System | No | P-MAINT | `<org>:overdue_tasks:<5-minute slot>` | HLD 8.2; NOTIF-02; R-7 |
| `maintenance.retention` | Daily | Scheduler | System | No | P-MAINT | `<org>:retention:<UTC date>` | HLD 7.6, 8.2; AUD-05, AI-43, NOTIF-01; R-7 |
| `maintenance.expired_files` | Hourly | Scheduler | System | No | P-MAINT | `<org>:expired_files:<UTC hour>` | HLD 6.6, 8.2; Section 2.7.4 |
| `maintenance.abandoned_ai_reservations` | Every 5 minutes (proposed) | Scheduler | System | No | P-MAINT | `<org>:abandoned_ai:<5-minute slot>` | Section 2.3.10, A-10; R-7 |
| `platform.closure_purge` | Daily, per due organization | Scheduler | Platform | No | P-PURGE | `closure_purge:<organization_id>` | HLD 8.2; ORG-22; Section 2.7.3 |
| `platform.jobs_purge` | Daily | Scheduler | Platform | No | P-PLAT | `jobs_purge:<UTC date>` | Section 2.7.4, A-7 |
| `platform.audit_purge` | Daily | Scheduler | Platform | No | P-PLAT | `audit_purge:<UTC date>` | PLAT-07; Section 2.7.4 |
| `platform.health_rollup` | Every 5 minutes | Scheduler | Platform | No | P-PLAT | `health_rollup:<bucket_start>` | HLD 8.2; PLAT-08 |
| `identity.purge_expired` | Daily | – (G5-1) | Platform | No | P-PLAT | `auth_purge:<UTC date>` | Section 2.7.5 |

Dedupe keys of organization jobs start with the organization ID followed by `:`, as `ck_jobs__dedupe_scoped` requires (Section 2.3.11). Platform keys have no organization.

### 5.3.2 Payload contracts

Every payload is a frozen Pydantic model that forbids unknown fields. The fields shown are the complete contract of version 1.

```python
# g1crm/shared/jobs/payloads.py   (proposed; interfaces only)

class JobPayload(BaseModel):
    """Base of every job payload. IDs and options only (Section 2.3.11, JP9)."""
    model_config = ConfigDict(extra="forbid", frozen=True)
    v: int = 1                                   # payload schema version (5.3.4)
    cid: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{8,64}$")
        # correlation ID of the request that enqueued the job (5.18.1). None for scheduler jobs.

class ScoreLeadPayload(JobPayload):              # leads.score
    lead_id: UUID
    trigger: Literal["lead_created", "reanalyse"]
    ticket: AwareDatetime                        # = leads.ai_scoring_started_at written with the job (5.15.2)

class EmailPurpose(StrEnum):                     # Section 4 draft (4.6); see 5.16.1
    EMAIL_VERIFICATION = "email_verification"
    SIGNUP_ACCOUNT_EXISTS = "signup_account_exists"
    PASSWORD_RESET = "password_reset"
    INVITATION = "invitation"
    EMAIL_CHANGE_CONFIRM = "email_change_confirm"
    EMAIL_CHANGE_ACCOUNT_EXISTS = "email_change_account_exists"
    EMAIL_CHANGED_NOTICE = "email_changed_notice"

class EmailSendPayload(JobPayload):              # email.send
    purpose: EmailPurpose
    user_id: UUID                                # recipient; the address is looked up at send time
    audit_entry_id: UUID | None = None           # email_changed_notice only (Section 4 draft, D4-9)

class ImportPayload(JobPayload):                 # dataio.import
    import_id: UUID
    phase: Literal["read_header", "validate", "commit"]

class ExportPayload(JobPayload):                 # dataio.export
    export_id: UUID                              # filters live in exports.filters, not in the payload

class MaintenancePayload(JobPayload):            # every maintenance.* type
    pass                                         # the organization is the job row's; payload is '{}'

class ClosurePurgePayload(JobPayload):           # platform.closure_purge
    organization_id: UUID                        # read by sec.purge_organization (Section 2.5.6)

class HealthRollupPayload(JobPayload):           # platform.health_rollup
    bucket_start: AwareDatetime                  # aligned to 5 minutes, in the past

class PlatformPayload(JobPayload):               # platform.jobs_purge, platform.audit_purge
    pass
```

### 5.3.3 Payload rules

| Rule | Enforcement |
|---|---|
| IDs, enumerated options and timestamps only. No name, email, phone, CRM text, file content, token, secret or URL. | Approved rule (Section 2.3.11). **Service-enforced:** the models above admit nothing else; T-JOB-31 scans every model for free-text `str` fields. |
| At most 8,192 bytes | **DB-enforced** (`pg_column_size(payload) <= 8192`, Section 2.3.11) |
| A payload never decides the organization, the acting user or a file key | The runner takes organization and acting user from the job row. Handlers read file keys from the domain row under RLS (5.19.1). |
| Unknown fields are refused | `extra="forbid"`. An unparseable payload is a permanent error: the job goes dead with `invalid_payload` (5.7.1). |
| Every ID in a payload is re-resolved under RLS and the job's context before use | A record of another organization is invisible (RLS), so the job ends as obsolete (5.8.3). |

### 5.3.4 Versioning and rolling releases

HLD 12.3 replaces the api and worker instances one at a time, so old and new code run side by side during a release.

**Proposed decision D5-4:**

1. **Payload versions.** Each `JobSpec` lists the versions it accepts. A worker accepts the current version and the one before it. A release that changes a payload shape adds version `n+1` and keeps parsing `n`.
2. **Two-step introduction.** A new job type, or a new payload version, is first shipped in a release whose workers can handle it but whose API does not enqueue it. A later release starts enqueueing it. This rule removes the need for a type filter in `sec.claim_jobs` (G5-12).
3. **Removing a type or version.** The API stops enqueueing it in release N. Workers keep the handler until no queued, running or retrying job of that type or version is left. The queue statistics of 5.18.2 show this.
4. **Unknown type or version.** If a worker claims a job it cannot handle, it does not run it. It calls `fail_job` with `unknown_job_type` or `unsupported_payload_version` and a 5-minute retry delay, and raises an alert (5.18.3). When the attempts run out, the job goes dead and is visible to operators.
5. **Migrations.** A migration that changes `jobs` follows the safe migration rules of Section 2.8.3 (backward compatible with the previous release).

## 5.4 Enqueueing and Transactional Consistency

### 5.4.1 `JobQueue` interface

The approved signature (Section 1.10) is unchanged. This section specifies its behaviour.

```python
# g1crm/shared/jobs/api.py   (signature approved in Section 1.10; behaviour proposed here)

class JobQueue(Protocol):
    async def enqueue(self, ctx: RequestContext, job_type: JobType, payload: JobPayload, *,
                      run_after: datetime | None = None, dedupe_key: str | None = None) -> UUID | None: ...
        # 1. spec = registry_view[job_type]; refuse platform.* and maintenance.* types (ProgrammingError).
        # 2. Validate the payload against spec.payload_model and spec.current_version.
        # 3. INSERT INTO public.jobs (organization_id, acting_user_id, type, is_ai, payload,
        #        max_attempts, run_after, dedupe_key)
        #    VALUES (ctx.organization_id, <acting user>, …)            -- under RLS, in ctx's unit of work
        #    ON CONFLICT (type, dedupe_key) WHERE dedupe_key IS NOT NULL DO NOTHING
        #    RETURNING id;
        # 4. Return the new ID, or None when an identical dedupe key already exists.
        # acting_user_id = ctx.user_id for USER actors; NULL for SYSTEM actors. A dedupe key must
        # start with f"{ctx.organization_id}:" (ck_jobs__dedupe_scoped).
```

- **Return type.** The approved signature returns `UUID`. Returning `None` on a dedupe hit is a proposed refinement (R-23). The alternative is returning the existing job's ID, but that needs a second query, and no caller uses the ID.
- **Columns written.** Only the columns listed in step 3. `status`, `attempts`, `locked_by` and `lease_expires_at` are left to their defaults: the tenant role has no `INSERT` on them (Section 2.5.5, "jobs" row of the sensitive-fields table).
- **`is_ai` and `max_attempts`** come from the registry, never from the caller. The database cannot tell a correct `is_ai` from a wrong one, so this is **service-enforced** (RK5-11).
- **`run_after`** defaults to `now()`. Callers use it only for deliberate delays.

### 5.4.2 Same-transaction enqueue

```mermaid
sequenceDiagram
    participant C as Client
    participant API as api (crm_app)
    participant S as Module service
    participant U as UnitOfWork
    participant DB as PostgreSQL
    participant W as worker (crm_worker)
    C->>API: POST /leads (LEAD-API-03)
    API->>U: begin(org, user): set_config app.org_id, app.user_id
    API->>S: create lead
    S->>DB: INSERT leads (ai_score_status = 'scoring', ai_scoring_started_at = now())
    S->>U: publish LeadCreated
    U->>U: commit(): flush, dispatch events (R-5)
    U->>DB: ai handler: INSERT jobs leads.score {lead_id, trigger, ticket}
    U->>DB: COMMIT (lead and job together)
    API-->>C: 201 lead (Scoring)
    W->>DB: sec.claim_jobs (sees the job only after COMMIT)
```

- If the request rolls back, the job never existed. If it commits, the job exists. No outbox table or two-phase protocol is needed (JP2).
- A worker can claim a job within milliseconds of the commit. Handlers must therefore not assume that anything the API does after its commit has happened.
- Event handlers that enqueue jobs run in the same transaction (Section 1.9, R-5). A job enqueued by a job handler (for example none in v1) follows the same rule inside the handler's unit of work.

### 5.4.3 Deduplication

| Situation | Mechanism |
|---|---|
| Scheduler restart in the same period | `dedupe_key` per period; `uq_jobs__type_dedupe` (Section 2.6.2) makes the second insert a no-op |
| Repeated API call that would enqueue a second job for the same import phase or export | Section 3 state rules already refuse the repeat (409 `invalid_state`, 3.9.2). The dedupe key adds a database guard. |
| Re-analyse twice for one lead | Refused within a minute (AI-02). A later Re-analyse replaces the ticket, and the earlier job becomes obsolete (5.15.2). No dedupe key, so the later request is not lost. |
| Emails | No dedupe key: a resend is deliberately a new email (Section 3.9.2) |

Dedupe keys stay unique until the finished job is purged after 14 days (A-7). Every key above contains an ID or a period, so it is never legitimately reused within 14 days.

### 5.4.4 Who may enqueue what

| Identity | Path | May enqueue | Enforcement |
|---|---|---|---|
| `crm_app` | `JobQueue.enqueue` (RLS insert) | Ordinary tenant types of its own organization | **DB:** RLS `WITH CHECK` on organization and the `maintenance.` prefix; `ck_jobs__platform_type`. **Service:** registry. |
| `crm_worker` | `JobQueue.enqueue` inside a handler's unit of work | Same as `crm_app` | Same |
| `crm_scheduler` | `sec.enqueue_maintenance_job`, `sec.enqueue_platform_job` | The fixed `maintenance.*` and `platform.*` lists | **DB:** the functions validate the type against their fixed lists (Section 2.5.6) |
| Any other | – | Nothing | No grant |

Platform-wide and destructive jobs can therefore be created only by the scheduler (Section 2.5.6, D2-25).

## 5.5 Claiming and Worker Concurrency

### 5.5.1 Worker loop

```python
# g1crm/worker/runner.py   (behaviour proposed; class approved in Section 1.10)

class JobRunner:
    async def run_forever(self) -> None: ...
        # loop until shutdown is requested:
        #   free = self.slots.free()
        #   if free == 0: await self.slots.wait_for_free(); continue
        #   jobs = await self.claim(min(free, 20))            # sec.claim_jobs(worker_id, n, ai_per_org)
        #   for job in jobs: self.slots.start(self.run_one(job))
        #   if not jobs: await sleep(idle_interval + jitter)  # 1 s ± 0.25 s (D5-2)
        #   else: continue immediately (the queue may hold more)

    async def claim(self, n: int) -> list[ClaimedJob]: ...
        # One short crm_worker transaction with no tenant context: SELECT * FROM sec.claim_jobs(...).
        # Committed before any handler starts (Section 2.5.6).
```

- **Worker ID.** `<hostname>:<pid>:<random 8 hex>`, generated at process start. It is written to `jobs.locked_by` and compared by `complete_job`, `fail_job` and `extend_lease`. A restarted process gets a new ID, so it can never complete a job claimed by its previous incarnation.
- **Polling, not LISTEN/NOTIFY (D5-2).** One claim query per idle second per worker is negligible at HLD 13.1 scale (two workers). It keeps scoring latency within the 30-second target (BRD §7 Performance). `LISTEN` needs a session-level connection, which the transaction-pooling mode of HLD 6.3 does not provide. It can be added later without changing any contract.

### 5.5.2 Slots and claim sizing

| Setting | Proposed value | Reason |
|---|---|---|
| Slots per worker (concurrent jobs) | 8 | Jobs are mostly I/O-bound and async (HLD 4.1). CPU-bound steps (CSV parsing) run in a thread pool of 2, so they cannot block the event loop. |
| Claim batch | Free slots, at most 20 (the `claim_jobs` limit) | A worker never claims more than it can start at once, so no claimed job waits behind a busy slot while its lease runs. |
| `ai_per_org` | 2 | HLD 8.1 fairness. Two workers can briefly exceed it by one each (the soft limit of Section 2.5.6), so at most 4 AI jobs per organization run at once. |
| Database pool per worker | Slots + 2 (claim and heartbeat) = 10 connections | Each running job holds at most one connection at a time (JP5). Section 8 confirms the numbers against the database limit. |

These numbers are tuned in the load test (OQ5-1).

### 5.5.3 Per-organization AI limit

`sec.claim_jobs` counts running AI jobs of the job's organization with an unexpired lease, and skips AI jobs of organizations at the limit (Section 2.5.6). Consequences:

- An organization that enqueues many scoring jobs, for example by creating leads quickly through the form, waits for its own jobs. Other organizations' jobs are claimed first.
- Imports do not score (IMP-04), so imports cannot flood the AI queue.
- The total number of concurrent Claude calls is at most workers × slots (16), bounded further by the Anthropic account's rate limits (HLD 13.1). A 429 from Anthropic is handled inside the scoring job (5.15.4).

### 5.5.4 Ordering and fairness

- **Order.** Jobs are claimed in `run_after` order. There is no ordering guarantee between two jobs, even of one type and one organization. Handlers must not assume one.
- **Non-AI fairness.** HLD 8.1 requires fairness for AI jobs only. A heavy non-AI load from one organization (for example several 10,000-row imports at once) can delay other organizations' non-AI jobs. Section 3 already limits exports to one per user at a time (3.10.1). Imports are bounded by IMP-01 sizes. The residual risk is RK5-4, and the queue-age alert (5.18.3) detects it.

### 5.5.5 Connections and transactions in the worker

| Step | Connection | Transaction | Tenant context |
|---|---|---|---|
| Claim | Pool | One short transaction | None |
| Heartbeat | Pool (its own connection per beat) | One statement | None |
| Handler unit of work | Pool | One per unit of work | `app.org_id`, `app.user_id` (5.12.2) |
| External call (Claude, email, storage) | **None held** | None (JP5) | – |
| Complete, retry or dead | Inside the handler's final unit of work, or a dedicated one | See 5.8.2 and 5.10.1 | As the job |

`idle_in_transaction_session_timeout = 30s` (Section 2.5.1) would abort any transaction left open during an external call. JP5 is therefore also a correctness rule, not only a performance rule.

## 5.6 Job Lifecycle and State Transitions

### 5.6.1 States

```mermaid
stateDiagram-v2
    [*] --> queued: enqueue (crm_app / crm_worker RLS insert, or scheduler sec function)
    queued --> running: sec.claim_jobs (run_after <= now)
    running --> succeeded: sec.complete_job (same transaction as the work)
    running --> queued: sec.fail_job with retry delay (attempts < max_attempts)
    running --> dead: sec.fail_job permanent, or attempts exhausted
    running --> running: sec.claim_jobs after lease expiry (crashed worker; attempts + 1)
    queued --> cancelled: operator cancel (proposed, G5-6)
    dead --> queued: operator requeue (proposed, G5-6)
    succeeded --> [*]: purged after 14 days
    dead --> [*]: purged after 14 days
    cancelled --> [*]: purged after 14 days
```

### 5.6.2 Transitions

| From | To | Caller | Function | Condition | Sets |
|---|---|---|---|---|---|
| – | `queued` | API, worker | RLS insert (5.4.1) | Policy and checks of 2.3.11 | Defaults: `attempts = 0`, `run_after` |
| – | `queued` | Scheduler | `sec.enqueue_maintenance_job`, `sec.enqueue_platform_job` | Fixed type lists | As above |
| `queued` | `running` | Worker | `sec.claim_jobs` | `run_after <= now()`; AI limit | `attempts + 1`, `locked_by`, `lease_expires_at = now() + 5 min` |
| `running` (lease expired) | `running` | Another worker | `sec.claim_jobs` | `lease_expires_at < now()` | Same as above: new owner, `attempts + 1` |
| `running` | `running` | Owner's heartbeat | `sec.extend_lease` | `locked_by = worker_id` | `lease_expires_at = now() + 5 min` |
| `running` | `succeeded` | Owner | `sec.complete_job` | `locked_by = worker_id`, status `running` | `finished_at`, clears lease |
| `running` | `queued` | Owner | `sec.fail_job` (retry) | `locked_by = worker_id`; `attempts < max_attempts` | `run_after = now() + delay`, `last_error`, clears lease |
| `running` | `dead` | Owner | `sec.fail_job` (permanent or exhausted) | as above | `finished_at`, `last_error` |
| `queued` | `cancelled` | Operator | `sec.cancel_job` (**proposed, G5-6**) | Status `queued` | `finished_at`, `last_error = 'cancelled:<reason code>'` |
| `dead` | `queued` | Operator | `sec.requeue_dead_job` (**proposed, G5-6**) | Status `dead`, not yet purged | `attempts = 0`, `run_after = now()`, `finished_at = NULL` |

A `running` job is never cancelled directly. To stop one, an operator stops its work at the domain level (5.17.1) or waits for it to finish.

### 5.6.3 Run outcomes

The runner classifies each run. Outcomes are recorded in logs and metrics (5.18). Only `succeeded` and `dead` are stored as job statuses.

```python
# g1crm/shared/jobs/outcome.py   (proposed)

class JobOutcome(StrEnum):
    DONE = "done"                 # work committed with complete_job → succeeded
    OBSOLETE = "obsolete"         # nothing to do (guard failed); complete_job → succeeded
    RETRY = "retry"               # fail_job with a delay → queued
    DEAD = "dead"                 # fail_job permanent or exhausted → dead (after compensation)
    LEASE_LOST = "lease_lost"     # handler aborted; the job belongs to another worker now
    SHUTDOWN = "shutdown"         # worker stopping; fail_job with delay 0 → queued
```

## 5.7 Retry Policies, Backoff and Maximum Attempts

### 5.7.1 Error classification

```python
# g1crm/shared/jobs/errors.py   (proposed; subclasses of the Section 1.12 hierarchy)

class JobError(Exception):
    code: str                         # short code stored in jobs.last_error (≤ 2,000 chars, no data)

class RetryableJobError(JobError): ...
    # Transient: database serialization failure or deadlock, connection loss, provider 5xx/429,
    # storage timeout. Retried with backoff until max_attempts.

class PermanentJobError(JobError): ...
    # Retrying cannot help: invalid payload, unknown record type, provider says "address invalid".
    # Goes dead at once (after compensation).

class ObsoleteJob(Exception): ...
    # Not an error: the guard of 5.8.3 found the work done, cancelled or superseded.
```

| Raised or caught | Class | Result |
|---|---|---|
| `ObsoleteJob` | – | `complete_job`; outcome `obsolete` |
| `RetryableJobError`; `sqlalchemy` `OperationalError` with SQLSTATE `40001`, `40P01`, `57P01`, `08*`; asyncio timeout in a storage or email call | Retryable | `fail_job` with backoff |
| `PermanentJobError`; payload `ValidationError`; `PermissionDenied` from a reloaded context (5.13.3) | Permanent | Compensation, then `fail_job` permanent → `dead` |
| `NotFound` for the job's main record | Obsolete | The record was erased, purged or never visible: `complete_job` |
| Any other exception | Retryable, with code `unexpected:<ExceptionClass>` | Retried; goes dead when attempts run out |

AI failures (timeout, invalid response, refusal, limit) are **not job errors**. They are domain outcomes of the scoring job: the lead shows Failed, Limit reached or AI disabled, and the job succeeds (5.15).

### 5.7.2 Backoff

```text
delay(attempt) = min(cap, base × 2^(attempt − 1)) × U(0.5, 1.0)      -- "equal jitter"
attempt = jobs.attempts of the run that failed (1 for the first run)
```

Jitter spreads retries after a shared outage (for example the email provider), so recovering services are not hit by every job at once.

### 5.7.3 Policies

| Policy | Types | `max_attempts` | `base` | `cap` | Total wait before dead (approx.) | Reason |
|---|---|---|---|---|---|---|
| P-AI | `leads.score` | 3 | 10 s | 30 s | ≤ 40 s | AI-10 fails a lead after 2 minutes in Scoring. Claude retries happen inside the job (HLD 9.3). Job retries only cover infrastructure failures. |
| P-EMAIL | `email.send` | 6 | 60 s | 15 min | ≈ 30 min | HLD 13.3: email jobs retry with backoff. A newer token is issued per attempt (5.16.1), so a late email is still valid. |
| P-DATA | `dataio.import`, `dataio.export` | 3 | 30 s | 5 min | ≈ 1.5 min | Transient database or storage errors. The user can retry from the UI after a failure. |
| P-MAINT | `maintenance.*` | 5 (column default) | 60 s | 10 min | ≈ 15 min | The next period runs the same scan, so a dead maintenance job loses nothing permanent. |
| P-PLAT | `platform.jobs_purge`, `audit_purge`, `health_rollup`, `identity.purge_expired` | 5 (column default) | 5 min | 30 min | ≈ 1 h | Next day or next bucket repeats the work. |
| P-PURGE | `platform.closure_purge` | 5 (column default) | 10 min | 1 h | ≈ 2.5 h | ORG-22. A dead purge raises a critical alert (5.18.3). |

The scheduler's functions do not take `max_attempts`, so scheduler-created jobs use the column default of 5 (Section 2.3.11). The P-MAINT, P-PLAT and P-PURGE policies are chosen to match it, so no Section 2 change is needed.

### 5.7.4 Contracts of the completion functions

Section 2.5.6 names `complete_job`, `fail_job` and `extend_lease` with parameters `(job_id, worker_id, …)` and leaves the rest open. This section proposes the exact contracts. They are **Section 2 refinements** (gap G5-4), not changes made here.

```sql
-- Proposed contracts (Section 2 refinement G5-4; owner crm_fn_queue, EXECUTE crm_worker)
sec.complete_job(p_job_id uuid, p_worker text) RETURNS void
  -- Raises SQLSTATE 'G1J01' (lease_lost) unless status = 'running' AND locked_by = p_worker.
  -- Sets status 'succeeded', finished_at = now(), clears locked_by and lease_expires_at.

sec.fail_job(p_job_id uuid, p_worker text, p_error text, p_retry_delay interval) RETURNS text
  -- Raises 'G1J01' unless status = 'running' AND locked_by = p_worker.
  -- p_error: '^[a-z0-9_:.]{1,100}$' (a code, never a message with data).
  -- p_retry_delay NULL → 'dead'. attempts >= max_attempts → 'dead'.
  -- Otherwise → 'queued' with run_after = now() + p_retry_delay (0 ≤ delay ≤ 1 day).
  -- Sets last_error = p_error; clears the lease; sets finished_at when dead. Returns the new status.

sec.extend_lease(p_job_id uuid, p_worker text) RETURNS timestamptz
  -- Raises 'G1J01' unless status = 'running' AND locked_by = p_worker.
  -- Sets lease_expires_at = now() + interval '5 minutes'; returns it.

sec.claim_jobs(p_worker text, p_max int, p_ai_per_org int)
  -- Approved (Section 2.5.6). Proposed addition: also return max_attempts, so the runner's
  -- exhausted-attempts check (5.9.4) does not depend on the registry matching the column.
```

All three accept being called inside a tenant transaction (`app.org_id` set): they are `SECURITY DEFINER` functions owned by `crm_fn_queue`, whose policy on `jobs` is `USING (true)` (Section 2.5.3). This is what makes atomic completion possible (5.8.2).

## 5.8 Idempotency and Duplicate Execution

### 5.8.1 Delivery guarantee

Delivery is **at least once** (JP3). A job can run more than once in these cases:

1. A worker crashes, or loses its database connection, after doing work but before completing the job. The lease expires and another worker claims it.
2. A worker is alive but cannot renew its lease in time (a long pause, a network partition). The job is reclaimed while the first run is still going.
3. An operator requeues a dead job (proposed, G5-6).

The design makes database effects happen **exactly once** (5.8.2). Effects outside the database happen **at least once**, and 5.8.4 shows why each is safe to repeat.

### 5.8.2 Atomic completion (D5-7)

For every handler, the **last unit of work** that changes tenant or platform data also calls `sec.complete_job(job_id, worker_id)` before it commits:

```python
# Inside a handler (shape only)
async with jc.unit_of_work() as uow:          # tenant transaction, app.org_id set (5.12.2)
    ...                                       # final writes through module services
    await jc.complete(uow)                    # SELECT sec.complete_job(:job_id, :worker_id)
# COMMIT: the work and 'succeeded' are stored together, or neither is.
```

- If the lease was lost and another worker owns the job, `complete_job` raises `lease_lost`. The whole transaction rolls back, so the first run's final writes are never stored. Only the run that still owns the lease can commit.
- If the database is unreachable at commit time, neither the work nor the completion is stored. The retry repeats the work, and the guard of 5.8.3 decides whether anything is left to do.
- A handler that writes nothing (an obsolete job) calls `jc.complete` in a unit of work of its own.

This is a fencing token in the database: `locked_by` changes when a job is reclaimed, and every write path checks it in the same transaction.

### 5.8.3 Guards per job type (D5-10)

Each handler starts by checking that its work is still wanted. The check reads the domain row inside the unit of work that will change it, with a row lock where two runs could race.

| Type | Guard (checked under RLS, row locked `FOR UPDATE` where marked †) | When the guard fails |
|---|---|---|
| `leads.score` | Lead exists and is visible to the context; `ai_score_status = 'scoring'`; `ai_scoring_started_at = payload.ticket` † | Obsolete. A newer Re-analyse, AI-10 expiry or a finished earlier run has superseded this one. |
| `email.send` | Recipient user row exists in the job's organization | Obsolete (for example a cancelled invitation deleted the invited user, Section 2.5.3). |
| `dataio.import` `read_header` | Status `uploaded` and `column_mapping` empty † | Obsolete (cancelled, already read) |
| `dataio.import` `validate` | Status `validating` † | Obsolete |
| `dataio.import` `commit` | Status `importing` † | Obsolete (already completed, or failed) |
| `dataio.export` | Status `queued` or `building` † | Obsolete (already ready, failed or expired) |
| `maintenance.stuck_scoring` | Per lead: still `scoring` and `ai_scoring_started_at < now() − 2 min` (in the `UPDATE … WHERE`) | Lead skipped |
| `maintenance.overdue_tasks` | Per task: overdue (TASK-04) and `overdue_notified_for IS DISTINCT FROM due_at` (in the `UPDATE … WHERE`) | Task skipped. NOTIF-02 "once per due date" is enforced by the same statement that marks it. |
| `maintenance.retention`, `expired_files`, `abandoned_ai_reservations` | Each delete or release is conditional on age or state | Nothing to do |
| `platform.closure_purge` | `sec.purge_organization`: returns early when the closure row already exists (Section 2.5.6) | Storage deletion still runs (idempotent) |
| `platform.health_rollup` | `sec.rollup_health_metrics` upserts one bucket (Section 2.5.6) | Same result again |
| `platform.jobs_purge`, `audit_purge`, `identity.purge_expired` | Age conditions | Nothing to do |

The row lock (†) also stops two concurrent runs of the same job, in the lease-loss case, from both passing the guard: the second waits, then sees the first run's committed state, or the first run's `complete_job` fails and rolls back.

### 5.8.4 Effects outside the database

| Effect | Repeat behaviour | Why it is acceptable |
|---|---|---|
| Claude call (scoring) | A repeat run calls Claude again, and the tokens are counted again (AI-50: "including retries") | Happens only when the database fails after the call, or the lease is lost. Bounded by P-AI (3 attempts) and AI-10. The usage limit still applies. RK5-2. |
| Email | A repeat run sends a second email with a newly issued token. The newer token invalidates the older one (Section 2.3.11). | The user can always use the newest link. If the second send fails permanently after the first was delivered, the delivered link no longer works. The user can request a new one (resend, forgot password). RK5-1. |
| File write (export, import report) | Keys are deterministic: `orgs/<org>/exports/<export_id>/export.csv`, `orgs/<org>/imports/<import_id>/report.csv`. A repeat overwrites the same object. | No duplicate files. The object is referenced only after the final unit of work commits its key. |
| File delete (purge jobs) | Deleting a missing object succeeds | Idempotent by nature |

## 5.9 Leases, Heartbeat and Crash Recovery

### 5.9.1 Lease model

| Item | Value | Source |
|---|---|---|
| Lease length at claim | 5 minutes | Section 2.5.6 (`claim_jobs`), A-12 |
| Heartbeat interval | 60 seconds (proposed, D5-9) | Five heartbeats per lease, so one or two missed beats do not lose the lease |
| Extension per heartbeat | 5 minutes from `now()` (proposed contract, 5.7.4) | – |
| Clock | The database clock (`now()`) for every lease decision | Worker clocks never decide a lease |

### 5.9.2 Heartbeat

```python
# g1crm/worker/heartbeat.py   (proposed)

class Heartbeat:
    """Keeps one job's lease alive and aborts its handler if the lease is lost."""
    async def __aenter__(self) -> Self: ...      # starts a background task
    async def __aexit__(self, *exc: object) -> None: ...   # stops it
    # Every 60 s: SELECT sec.extend_lease(:job_id, :worker_id) on its own pooled connection.
    # On 'lease_lost' (G1J01): set self.lost = True and cancel the handler task.
    # On a database error: retry after 10 s; after 3 consecutive failures (≥ 90 s), cancel the
    # handler task. The lease still has ≥ 2 minutes left, so the handler stops before another
    # worker can claim the job.
```

- **Handler cancellation** raises `CancelledError` inside the handler. An open unit of work rolls back. An in-flight external call is abandoned. Claude and email calls are not cancelled at the provider, so 5.8.4 applies.
- **Long database statements.** `sec.purge_organization` can run up to 30 minutes (its own `statement_timeout`, Section 2.7.3). The heartbeat keeps its lease alive from a separate connection. Without it, another worker would reclaim the job after 5 minutes and block on the organization row lock (5.16.7).
- **CPU-bound steps** (CSV parsing) run in a thread pool, so the event loop, and with it the heartbeat, keeps running (5.5.2).

### 5.9.3 Lost lease

A run whose lease is lost can no longer commit (5.8.2). The runner logs `job.lease_lost` (5.18.1) and does not call `fail_job`, because the job now belongs to another worker.

### 5.9.4 Crash and failure scenarios

| # | Scenario | What happens | Test |
|---|---|---|---|
| CR-1 | Worker process killed during a handler | The open unit of work is rolled back by PostgreSQL when the connection closes. The lease expires within 5 minutes; another worker claims the job (`attempts + 1`). The guard decides what is left to do. | T-JOB-10 |
| CR-2 | Worker killed after `complete_job` committed | Nothing to recover | – |
| CR-3 | Worker killed between an external call and the final unit of work | Repeat per 5.8.4 | T-JOB-11 |
| CR-4 | A job crashes the worker every time (poison job, for example memory exhaustion on a malformed file) | Each crash consumes one attempt at claim. At the claim after the last allowed attempt, the runner sees `attempts > max_attempts` before running the handler, and takes the dead path (5.10.1) without running it. | T-JOB-12 |
| CR-5 | Database failover or connection loss | In-flight units of work fail; handlers raise retryable errors; `fail_job` itself may fail, in which case the lease expires (CR-1). Claims resume when the database is back. | T-JOB-13 |
| CR-6 | Worker paused longer than the lease (stop-the-world pause, network partition) | Another worker claims the job. The first run's commit fails with `lease_lost` and rolls back (5.8.2). | T-JOB-14 |
| CR-7 | All workers down | Jobs wait in the queue (HLD 13.3). No job is lost. See G5-9 for the scoring display. | T-JOB-15 |
| CR-8 | Scheduler down | Periodic jobs stop; queued and ad-hoc jobs still run. Missed periods are not backfilled, except health buckets (5.11.3). Alert (5.18.3). | T-JOB-16 |
| CR-9 | Two schedulers started | The second cannot take the advisory lock and stays idle. Dedupe keys would stop double inserts anyway. | T-JOB-17 |

### 5.9.5 Graceful shutdown

On `SIGTERM` (container stop or rolling release, HLD 12.3):

1. Stop claiming.
2. Wait up to 50 seconds for running handlers to finish (Compose `stop_grace_period: 60s` in Section 8).
3. For each handler still running: cancel it, then call `fail_job(job_id, worker_id, 'worker_shutdown', interval '0')`. The job is queued again at once and consumes one attempt.
4. Close the pools and exit.

A job interrupted by more releases than its `max_attempts` would go dead. This is unlikely, and the operator can requeue it (G5-6). A non-consuming release would need a new function and is not proposed.

## 5.10 Dead Jobs and Permanent Failures

### 5.10.1 Dead path (D5-7, D5-24)

```mermaid
sequenceDiagram
    participant R as JobRunner
    participant U as Unit of work (crm_worker, app.org_id = job org, System context)
    participant DB as PostgreSQL
    R->>R: permanent error, or attempts exhausted (CR-4)
    R->>U: begin
    U->>DB: spec.on_dead(ctx, payload): mark the domain record failed (5.10.2)
    U->>DB: sec.fail_job(job_id, worker_id, code, NULL) → 'dead'
    U->>DB: COMMIT (compensation and 'dead' together)
    R->>R: log job.dead; metric; alert rule (5.18.3)
```

- Compensation and the `dead` status commit together. If the transaction fails, the job is still `running` with a lease. When the lease expires, it is reclaimed with `attempts > max_attempts`, and the dead path runs again (CR-4). A job therefore cannot reach `dead` with its domain record still showing "in progress" (JP10).
- Compensation runs with a **System** context limited to the type's compensation permissions. It must not depend on the acting user, who may be the reason for the failure (for example a deactivated importer).
- Platform jobs have no tenant context. Their dead path is `fail_job` alone, in a transaction without `app.org_id`.

### 5.10.2 Compensation per type

| Type | Compensation (guarded, so it changes nothing if the record moved on) | User-visible result |
|---|---|---|
| `leads.score` | If the lead is still `scoring` with the job's ticket: `ai_score_status = 'failed'`. The previous valid score is unchanged (AI-06). | "Failed", with Retry (AI-07) |
| `email.send` | None | No email. Every email flow can be repeated by the user (resend, forgot password, re-invite, new email change). |
| `dataio.import` | If the import is still in the job's phase status: `status = 'failed'`, `failure_code = 'internal_error'` (or `not_permitted`, if G5-11 is approved); files kept until `files_expire_at` | Import shows Failed (IMP-API-03) |
| `dataio.export` | If the export is `queued` or `building`: `status = 'failed'`; delete the object at the deterministic key | Export shows Failed. The one-export-at-a-time limit (3.10.1) is released, so the user can export again. |
| `maintenance.*` | None | The next period repeats the work |
| `platform.*` | None | Critical alert for `closure_purge` (5.18.3) |

### 5.10.3 Visibility of dead jobs

- **Users** never see jobs. They see the domain status (lead, import, export), which compensation keeps truthful.
- **Super Admins** see counts of failed and dead jobs per 5-minute bucket on the health page (PLAT-08, PLAT-API-10). The count definition has a gap (G5-8).
- **Operators** see dead jobs through logs and alerts (5.18), and through the proposed CLI (5.17.2). Dead jobs are deleted with other finished jobs after 14 days (A-7), so they must be dealt with within 14 days (OQ5-4, RK5-7).

### 5.10.4 Permanent failures that are not dead jobs

Most AI and email problems are designed **not** to become dead jobs:

| Problem | Result |
|---|---|
| Claude invalid output after one schema retry (AI-C4), timeout, refusal, `max_tokens` | Scoring job succeeds with the lead `failed` and the AI log outcome set (AI-40) |
| AI switched off (ORG-09) or limit reached (AI-51) | Scoring job succeeds with `ai_disabled` or `limit_reached` |
| Recipient row gone | `email.send` is obsolete |
| Import file not UTF-8, too many rows, unreadable header, no rows | Import `failed` with its `failure_code` (Section 2.3.7); the job succeeds |

## 5.11 Scheduling and Periodic Jobs

### 5.11.1 Scheduler process

```python
# g1crm/scheduler/main.py   (approved in Section 1.10 and R-2; behaviour proposed)

class Scheduler:
    async def run_forever(self) -> None: ...
        # 1. Open ONE dedicated session-mode connection as crm_scheduler (not through a
        #    transaction pooler). SELECT pg_try_advisory_lock(<fixed 64-bit key>).
        #    If false: another scheduler holds it; sleep 15 s and try again (stand-by).
        # 2. Every 15 s (tick):
        #    a. Check the lock connection is alive (SELECT 1). If it is lost, the lock is gone:
        #       stop ticking and go back to step 1.
        #    b. now = SELECT now()  -- database clock (D5-16)
        #    c. For each periodic definition whose period started since the last tick, or whose
        #       period is current and not yet enqueued (see 5.11.3):
        #         maintenance: for org in sec.orgs_needing(kind):
        #                         sec.enqueue_maintenance_job(type, org, f"{org}:{key}")
        #         platform:    sec.enqueue_platform_job(type, payload, key, run_after)
        #       Duplicate keys are no-ops (uq_jobs__type_dedupe).
```

- `crm_scheduler` has no table rights (Section 2.5.1). Advisory locks need no table privilege, so the lock works with that identity.
- **Session-mode connection.** An advisory lock taken with `pg_try_advisory_lock` belongs to the database session. Behind a transaction-mode pooler (HLD 6.3), the session could change between statements and the lock would be meaningless. The scheduler's lock connection must therefore be direct or session-pooled (dependency on Section 8; RK5-6).
- **What happens to a duplicate key** in `sec.enqueue_*` (insert ignored, or an error) is not stated in Section 2.5.6. The proposed contract is "insert ignored, returns NULL" (G5-4).

### 5.11.2 Periodic catalogue

| Type | Period | Selection | Dedupe key (after the organization prefix for maintenance) | Run as |
|---|---|---|---|---|
| `maintenance.stuck_scoring` | 1 minute | `orgs_needing('stuck_scoring')` | `stuck_scoring:<YYYY-MM-DDTHH:MM>` | Worker, System |
| `maintenance.overdue_tasks` | 5 minutes | `orgs_needing('overdue_tasks')` | `overdue_tasks:<slot start>` | Worker, System |
| `maintenance.abandoned_ai_reservations` | 5 minutes | `orgs_needing('abandoned_ai_reservations')` | `abandoned_ai:<slot start>` | Worker, System |
| `maintenance.expired_files` | 1 hour | `orgs_needing('expired_files')` | `expired_files:<YYYY-MM-DDTHH>` | Worker, System |
| `maintenance.retention` | Daily, 02:00 UTC | `orgs_needing('retention')` | `retention:<YYYY-MM-DD>` | Worker, System |
| `platform.closure_purge` | Daily, 03:00 UTC | `orgs_needing('closure_due')`, one job per due organization | `closure_purge:<organization_id>` | Worker, platform |
| `platform.jobs_purge` | Daily, 04:00 UTC | – | `jobs_purge:<YYYY-MM-DD>` | Worker, platform |
| `platform.audit_purge` | Daily, 04:10 UTC | – | `audit_purge:<YYYY-MM-DD>` | Worker, platform |
| `platform.health_rollup` | 5 minutes, for the bucket that just ended | – | `health_rollup:<bucket_start>` | Worker, platform |
| `identity.purge_expired` | Daily, 04:20 UTC | – | `auth_purge:<YYYY-MM-DD>` | **Cannot be enqueued as specified (G5-1)** |

- Times are spread so the daily jobs do not start together. All times are UTC. Retention ages are defined in UTC days, so no local-time scheduling is needed.
- The closure purge key has no date, so one organization gets at most one purge job while finished jobs are kept. If that job goes dead, the next day's tick cannot enqueue it again until the dead job is purged or requeued (G5-6). This is deliberate: a failing purge needs an operator, not daily automatic repeats.

### 5.11.3 Missed ticks and catch-up

| Type group | After a scheduler outage |
|---|---|
| Scans of current state (`stuck_scoring`, `overdue_tasks`, `abandoned_ai_reservations`, `expired_files`, `retention`, purges) | Only the current period is enqueued. The scan finds everything that became due while the scheduler was down, so nothing is lost. |
| `platform.health_rollup` | Each tick enqueues the last 12 bucket starts (1 hour). Existing keys are no-ops, so buckets missed in the last hour are filled. Older gaps stay empty, and the health page shows them as gaps (OQ5-6). |

### 5.11.4 Time

- Lease, schedule and retention decisions use the database clock (`now()`). Application hosts only measure intervals (heartbeat, idle sleep).
- `now()` is the transaction start time. Long transactions that compare ages use `clock_timestamp()` where the difference matters (the stuck-scoring threshold is 2 minutes, so it does not).

## 5.12 Organization Isolation and Tenant Context

### 5.12.1 Claim and work are separate transactions

The claim transaction has no tenant context and reads only the `jobs` row through `sec.claim_jobs` (Section 2.5.6). The handler's work happens afterwards in tenant transactions. The claim transaction therefore never touches tenant data, and the work never touches another organization's rows.

### 5.12.2 Tenant unit of work for a job

Every handler unit of work for an organization job begins exactly like a request (Section 2.5.2, R-4):

```sql
SELECT set_config('app.org_id',  :job_organization_id, true),
       set_config('app.user_id', :acting_user_id_or_empty, true);
```

| Rule | Enforcement |
|---|---|
| The organization is the job row's `organization_id`. A payload cannot change it. | Runner code (JP6); RLS filters everything else (**DB**) |
| `app.user_id` is the acting user for acting-user jobs, and empty for System jobs | Runner code. With an empty user, the restrictive conversation policies return nothing (Section 2.3.10). |
| `UnitOfWork` refuses to begin without an organization (Section 2.5.2) | **Service** |
| Composite foreign keys stop any write that links to another organization's row | **DB** (Section 2.1.4) |

### 5.12.3 Platform jobs

`platform.*` jobs have no organization (`ck_jobs__platform_type`). They run in plain `crm_worker` transactions without `app.org_id`, and do exactly one thing: call their job-bound `sec` function with the job ID (Section 2.5.6, R-7). Every tenant table returns zero rows to them through RLS. The only cross-organization access is inside the function, limited by its owner's policies and column grants.

### 5.12.4 Organization status at run time (D5-17)

Organization status can change between enqueue and run. Each type declares what it does:

| Type | `active` | `suspended` | `closing` | Purged |
|---|---|---|---|---|
| `leads.score` | Run | Obsolete without calling Claude (`ai_score_status` set to `failed`) | As suspended (non-admin users cannot use the CRM; no new form leads can be created) | Job deleted by cascade |
| `email.send` | Run | Run, subject to the purpose rules of Section 4 (draft) | Run, subject to Section 4 | Job deleted |
| `dataio.import` | Run | Fails permanently with compensation (AUTH-10: the importer is refused) | Runs only if the importer is an active Org Admin (AUTH-10, ORG-20), otherwise as suspended | Job deleted |
| `dataio.export` | Run | As import | As import. Task and activity exports require `closing` (G3-1); otherwise they fail. | Job deleted |
| `maintenance.*` | Run | Run (retention and file expiry must continue; stuck scoring and overdue scans are harmless) | Run | Job deleted |
| `platform.closure_purge` | – | – | Run when due (function rechecks) | – |

The acting-user rows follow the request rule of Section 3.5.2 step 3, so a job never does more for a user than that user's next request could. OQ5-3 asks whether acting-user jobs of a suspended organization should fail or wait for reactivation.

## 5.13 Acting-User Context and Permission Revalidation

### 5.13.1 Context modes (D5-5)

Section 1.10 step 2 chooses the context by the presence of `acting_user_id`: a user if one is stored, otherwise System. That conflicts with approved R-7 in two cases (G5-3):

- `leads.score` for a lead created through the form runs as **System**, although the creator is stored as the acting user. The creator is needed for `ai_score_records.requested_by` (AI-06).
- `email.send` runs as **System** (R-7), but the Section 4 draft enqueues it in an authentication context that carries the recipient's user ID. Loading that recipient as a principal would fail for invited and unverified users.

The proposed rule is that **the job type decides the context mode**. `acting_user_id` is then used for attribution, and for revalidation only when the mode says so.

| Mode | Built by | Permissions | Visibility scope | Used by |
|---|---|---|---|---|
| `ACTING_USER` | `ContextFactory.for_user` with the principal reloaded from the database at run time (Section 1.5 path, R-1) | The user's current role (FRD §4.1) | The user's current `VisibilityScope` | `dataio.import`, `dataio.export`, `leads.score` (trigger `reanalyse`) |
| `SYSTEM` | `ContextFactory.for_system_job(organization_id, org, allowed = spec.system_permissions, …)` | Only the type's declared set (R-7) | `OrgScope(SYSTEM_JOB)` where declared | `leads.score` (trigger `lead_created`), `email.send`, `maintenance.*`, compensation (5.10.1) |
| `PLATFORM` | None: no `RequestContext` is built | Calls one `sec` function | – | `platform.*`, `identity.purge_expired` |

### 5.13.2 Runner algorithm

```python
# g1crm/worker/context.py   (proposed, R-21/R-22)

async def build_context(job: ClaimedJob, spec: JobSpec, payload: JobPayload,
                        uow: UnitOfWork) -> RequestContext | None:
    match spec.context_mode(payload):
        case ContextMode.PLATFORM:
            return None
        case ContextMode.SYSTEM:
            org = await organizations.snapshot(uow, job.organization_id)   # under RLS
            spec.org_status_policy.check(org.status, actor=None)           # 5.12.4
            return factory.for_system_job(job.organization_id, org,
                                          allowed=spec.system_permissions,
                                          correlation_id=payload.cid or f"job:{job.id}")
        case ContextMode.ACTING_USER:
            if job.acting_user_id is None:
                raise PermanentJobError("acting_user_missing")
            principal = await users.load_principal(uow, job.acting_user_id)  # current role, status, team
            org = await organizations.snapshot(uow, job.organization_id)
            spec.org_status_policy.check(org.status, actor=principal)
            # for_user refuses deactivated users and organizations the user may not use (AUTH-10),
            # exactly as for a request (Section 3.5.2 step 3).
            return factory.for_user(principal, team_members, viewer_scope, org,
                                    correlation_id=payload.cid or f"job:{job.id}")
```

- `ContextFactory.for_user` is approved (Section 1.4). It takes a `Principal` with an optional `session_id`. A job has no session, so `session_id = None`, which the approved type already allows.
- R-8 keeps `ContextFactory` importable only by `g1crm.api.deps` and `g1crm.worker.runner`. `g1crm/worker/context.py` is part of the runner package, so the R-8 contract must name it (R-22).

### 5.13.3 Revalidation rules (D5-21)

| Moment | What is reloaded | On failure |
|---|---|---|
| Start of the first unit of work | Full context (5.13.2) | `PermissionDenied` or the factory's refusal is **permanent**: compensation, then dead (T-SEC-04) |
| Start of every later unit of work of the same job | Full context again | Same. Example: an exporter whose `data.export` permission is removed while the file is being written gets a failed export, not a ready one. |
| Each record read | The service applies the current `VisibilityScope` | Records no longer visible are left out (export) or reported as not found (import owner check) |
| Retry of the job | Everything is rebuilt from the job row | – |

Reloading costs a few indexed reads per unit of work. That is small next to the work, and it is the only way to honour VIS-11 inside a job that runs for minutes.

### 5.13.4 Examples

| Change between enqueue and run | Result |
|---|---|
| Importer deactivated | Import fails (`not_permitted` or `internal_error`, G5-11). Nothing is imported. |
| Importer's role changed from Manager to Sales Executive | `data.import` is gone: the import fails |
| Manager moved to another team before the export runs | The export contains the new team's records only (the current scope). IMP-06 "visible" is evaluated at build time. |
| Re-analysing user loses edit rights to the lead | `leads.score` (reanalyse) fails permanently. The lead becomes `failed` (compensation). |
| Lead creator deactivated before the form-create scoring runs | Scoring still runs (System mode, R-7). `requested_by` keeps the creator for AI-06. |

### 5.13.5 Proposed Section 1 refinements

| # | Section 1 item | Refinement |
|---|---|---|
| R-20 | §1.10 `JobHandler`, `JobRunner.run_one` | Handlers receive a `JobContext` that can open several units of work (5.14.3), instead of one `ServiceContainer` bound to one transaction. Completion is done by the handler's final unit of work (5.8.2). |
| R-21 | §1.10 `g1crm/worker/registry.py` | The registry maps each type to a `JobSpec` (5.14.3): payload model and versions, context mode, System permissions (R-7), retry policy, organization-status policy, handler, compensation. The context mode comes from the spec, not from the presence of `acting_user_id`. |
| R-22 | §1.4 `ContextFactory`, R-8 contract | `g1crm.worker.context` is added to the packages allowed to import `ContextFactory`. `for_system_job` also receives the job ID for the correlation ID. |
| R-23 | §1.10 `JobQueue.enqueue` | Returns `UUID | None` (`None` on a dedupe hit). Sets `is_ai` and `max_attempts` from the registry. |

## 5.14 Database Transactions, RLS and Role Boundaries

### 5.14.1 Identity for each step

| Step | Identity | Grants used | RLS |
|---|---|---|---|
| Enqueue from the API | `crm_app` | `INSERT` on `jobs` (tenant, own organization) | Tenant policy |
| Enqueue from the scheduler | `crm_scheduler` | `EXECUTE` on `sec.enqueue_*`, `sec.orgs_needing` | Inside the functions (owner `crm_fn_queue`) |
| Claim, heartbeat, complete, fail | `crm_worker` | `EXECUTE` on the queue functions | Inside the functions |
| Tenant work | `crm_worker` (inherits `crm_tenant`) | Tenant grants (Section 2.5.5) | Tenant policies with the job's organization |
| Score application | `crm_worker` | `EXECUTE` on `sec.apply_ai_score` | `crm_fn_score` policies |
| Retention, purge, rollup | `crm_worker` | `EXECUTE` on the job-bound functions | Function owners' policies; job binding (D2-25) |
| Token issue and pending email read | `crm_worker` | `EXECUTE` on `auth.issue_one_time_token`, `auth.get_pending_email` (Section 4 draft lists them as `crm_worker` functions) | `crm_fn_auth` |
| Session and token purge | `crm_worker` | `EXECUTE` on `auth.purge_expired` (Section 2.7.5) | `crm_fn_auth` |

`crm_worker` can do nothing in the database that a job type does not need, with one known exception. Its tenant rights are the same as the API's, so the per-type least privilege of R-7 is **service-enforced** (R-7 states this). RK5-10 covers a compromised worker.

### 5.14.2 Transaction rules

| # | Rule | Reason |
|---|---|---|
| TX1 | No transaction is open during a call to Claude, the email provider or file storage (JP5) | `idle_in_transaction_session_timeout = 30s` (Section 2.5.1); row locks must not be held for external latency |
| TX2 | Each unit of work is short: target under 5 seconds, except the import commit (5.16.3) and the export read snapshot (5.16.4) | Lock and connection time |
| TX3 | Statement timeout is the `crm_worker` setting, 5 minutes (Section 2.5.1). Long functions set their own (closure purge, 30 minutes). | Approved settings |
| TX4 | Batched deletes and updates commit per batch of 5,000 rows (Section 2.7.4); notification fan-out per batch of 500 tasks (5.16.2) | Section 2.7.4 rule; short locks |
| TX5 | Locks are taken in a fixed order: domain row first, then `jobs` through `complete_job` at the end | Avoids deadlocks between handlers and the queue |
| TX6 | A deadlock or serialization failure is retryable (5.7.1) | PostgreSQL resolves it by aborting one transaction |
| TX7 | Each unit of work rebuilds the context (5.13.3) | JP7 |

### 5.14.3 Handler interface (R-20, R-21)

```python
# g1crm/shared/jobs/spec.py   (proposed)

class ContextMode(StrEnum):
    ACTING_USER = "acting_user"
    SYSTEM = "system"
    PLATFORM = "platform"

@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int
    base: timedelta
    cap: timedelta

class JobContext(Protocol):
    """Given to a handler for one run of one job."""
    job_id: UUID
    job_type: JobType
    organization_id: UUID | None
    attempt: int
    correlation_id: str

    def unit_of_work(self) -> AbstractAsyncContextManager[JobUnitOfWork]: ...
        # Opens a crm_worker transaction with the job's tenant context and a freshly built
        # RequestContext (5.13.2). Platform jobs get a transaction without tenant context.

    async def complete(self, uow: JobUnitOfWork) -> None: ...
        # SELECT sec.complete_job(job_id, worker_id) inside uow (5.8.2). Must be the last call.

    def lease_lost(self) -> bool: ...

class JobUnitOfWork(Protocol):
    ctx: RequestContext | None          # None for platform jobs
    services: ServiceContainer          # module services bound to this transaction (Section 1.8.2)
    session: AsyncSession               # only for sec function calls in platform handlers

class JobHandler[P: JobPayload](Protocol):
    async def __call__(self, jc: JobContext, payload: P) -> None: ...

class DeadJobCompensation[P: JobPayload](Protocol):
    async def __call__(self, uow: JobUnitOfWork, payload: P) -> None: ...

@dataclass(frozen=True, slots=True)
class JobSpec[P: JobPayload]:
    type: JobType
    owner_module: str
    payload_model: type[P]
    current_version: int
    accepted_versions: frozenset[int]
    context_mode: Callable[[P], ContextMode]
    system_permissions: frozenset[Permission]          # R-7 declaration (SYSTEM mode)
    compensation_permissions: frozenset[Permission]    # used by on_dead (5.10.1)
    is_ai: bool
    retry: RetryPolicy
    org_status_policy: OrgStatusPolicy                 # 5.12.4
    handler: JobHandler[P]
    on_dead: DeadJobCompensation[P] | None
```

### 5.14.4 What is enforced where

| Guarantee | DB-enforced | Service-enforced |
|---|---|---|
| A job's work stays in its organization | RLS with `app.org_id`; composite FKs | The runner sets `app.org_id` from the job row |
| Only the scheduler creates `platform.*` and `maintenance.*` jobs | Insert policy, `ck_jobs__platform_type`, function type lists | – |
| Destructive functions only run for a matching running job | Job binding (`sec.assert_running_job`) | – |
| Only the lease owner can complete or fail a job | `locked_by` check in the functions | – |
| Work and completion commit together | Same transaction | Handlers call `jc.complete` last (T-JOB-08, code review rule) |
| A System job uses only its declared permissions | – | `RequestContext.require` (R-7) |
| `is_ai` and `max_attempts` are set correctly | – | Registry (RK5-11) |
| Payload holds no personal data | Size limit only | Models (T-JOB-31) |
| Lead score equals a validated record | `sec.apply_ai_score` (Section 2.5.5) | Validation before insert (AI-06) |

## 5.15 AI Jobs: Concurrency and Quota Interactions

### 5.15.1 Scoring job (`leads.score`)

```mermaid
sequenceDiagram
    participant R as Runner (crm_worker)
    participant U1 as Unit of work 1
    participant GW as AI Gateway (no DB)
    participant C as Claude API
    participant U2 as Unit of work 2
    R->>U1: begin (context per trigger, 5.13.1)
    U1->>U1: guard: lead visible, status scoring, started_at = ticket (FOR UPDATE)
    U1->>U1: organization ai_enabled? (ORG-09) — no: status ai_disabled, ai_log ai_disabled, complete
    U1->>U1: reserve estimated tokens in ai_usage (AI-50) — no row: status limit_reached, ai_log, complete
    U1->>U1: insert ai_logs row (outcome empty, reserved_tokens)
    U1->>U1: build scoring input through lead and work services (AI-03 fields only)
    U1-->>R: COMMIT (reservation visible to other requests)
    R->>GW: score(input, prompt and rubric version) — 30 s per call, SDK retries 2, schema retry 1 (HLD 9.3)
    GW->>C: structured output request
    C-->>GW: result or error
    GW-->>R: validated result, or failure (invalid, timeout, refusal, max_tokens, 429/529/5xx)
    R->>U2: begin (context rebuilt)
    U2->>U2: guard again (FOR UPDATE)
    alt guard holds and result valid
        U2->>U2: insert ai_score_records (requested_by = acting user)
        U2->>U2: LeadService.record_ai_score → sec.apply_ai_score (R-9); status scored, stale false
    else guard holds and AI failed
        U2->>U2: status failed (AI-06: previous score unchanged)
    else guard fails (superseded, archived, converted)
        U2->>U2: nothing on the lead (obsolete)
    end
    U2->>U2: settle usage: reserved → actual tokens incl. retries (AI-50); thresholds (AI-52)
    U2->>U2: complete ai_logs row (outcome, tokens, duration, score_record_id)
    U2->>U2: sec.complete_job
    U2-->>R: COMMIT
```

- Prompt, rubric and schema content belong to Section 6. This section fixes only where the call happens and what is stored.
- The usage reservation, the settlement and the AI log follow Section 2.3.10 and HLD 9.10 exactly. Section 5 adds only their placement in two units of work.
- A lead that was archived or converted after the job was enqueued is not scored: AUD-12 excludes archived records from AI features, and AI-02 excludes converted leads. Unit of work 1 sets the status to `failed` and completes, without calling Claude (D5-12).

### 5.15.2 Ticket guard (D5-12)

The enqueuing transaction writes `ai_score_status = 'scoring'` and `ai_scoring_started_at = now()` (Section 3.8.17), and puts the same timestamp in the payload as `ticket`. A job may change the lead only while both still hold. This gives four properties:

1. **Last request wins.** A Re-analyse a minute later writes a new `ai_scoring_started_at` and a new job. The older job finds a different ticket and becomes obsolete.
2. **AI-10 is respected.** After 2 minutes, `maintenance.stuck_scoring` sets the lead to `failed`. A late run then finds status `failed` and changes nothing. A score never appears silently after the user was told it failed.
3. **Duplicate runs** of one job cannot store two score records: the second run's guard in unit of work 2 waits on the row lock, then sees `scored`.
4. **No extra column** is needed. The ticket reuses `ai_scoring_started_at`, which AI-02 and AI-10 already need.

A valid result that arrives after the guard failed is not stored as a score record. Its tokens are still settled and its AI log row records the outcome (OQ5-7 asks whether AI-06 requires storing it).

### 5.15.3 Quota interactions

| Situation | Behaviour | Source |
|---|---|---|
| Limit already reached when the lead is created | The lead is saved with `limit_reached`, and no job is enqueued | Section 3.8.17 |
| Limit reached between enqueue and run | Unit of work 1's reservation fails: lead `limit_reached`, AI log `limit_reached`, job succeeds. No Claude call. | AI-51 |
| AI switched off between enqueue and run | Lead `ai_disabled`, AI log `ai_disabled`, no Claude call | ORG-09, BR-013 |
| Limit reset at month start | Leads in `limit_reached` are **not** re-scored by any job | AI-12, FRD decision D3 |
| Settlement crosses 80 % or 100 % | The settlement statement sets `notified_80_at` or `notified_100_at` once per month and publishes `AILimitThresholdReached`. Notifications to Org Admins are created in the same unit of work. In a System context, this needs `notifications.create` in the `leads.score` declaration, which R-7 does not include (G5-5). | AI-52, NOTIF-02 |
| Worker crash after reservation | The AI log row keeps `reserved_tokens` with no outcome. `maintenance.abandoned_ai_reservations` releases it after 15 minutes (A-10) and marks the log `error` / `abandoned`. | Section 2.3.10 |

### 5.15.4 Claude errors inside a job

| Gateway result (HLD 9.3) | Lead | AI log outcome | Job |
|---|---|---|---|
| Valid result | `scored` | `success` | Succeeds |
| Schema invalid twice (AI-C4), `max_tokens`, refusal | `failed` | `invalid_response` (refusal: `error_code = 'refusal'`) | Succeeds |
| Timeout after SDK retries | `failed` | `timeout` | Succeeds |
| 429 or 529 after SDK retries | `failed` | `error` (`http_429`, `http_529`) | Succeeds |
| 5xx after SDK retries | `failed` | `error` | Succeeds |

Job-level retries are not used for Claude errors. The SDK already retries twice within the 2-minute AI-10 window (HLD 9.3). A job retry would need a new ticket, which only a user's Re-analyse may create (AI-12 and FRD decision D3: no automatic re-scoring).

### 5.15.5 Timing against AI-10

| Step | Worst case |
|---|---|
| Queue wait (claim interval, busy slots) | ≤ 5 s normally; more under load (queue-age alert, 5.18.3) |
| Unit of work 1 | < 1 s |
| Claude: 3 calls × 30 s (one call plus 2 SDK retries), plus one schema retry | Can exceed 2 minutes in the worst case |
| Unit of work 2 | < 1 s |

The worst case can pass the 2-minute AI-10 limit. The lead then becomes `failed` through `maintenance.stuck_scoring`, and the late result is discarded by the guard (5.15.2). This matches AI-10 literally. The HLD 9.3 client settings (SDK retries "within the 2-minute limit") should be tuned so that the normal worst case fits (Section 6 dependency).

### 5.15.6 Conformance with the AI architecture rules

| Rule | How jobs keep it |
|---|---|
| AR-1: Claude never accesses PostgreSQL | The gateway has no connection. It receives the input built by unit of work 1 and returns a result. No transaction is open during the call (JP5). |
| AR-2: tools run through module services | Scoring uses no tools (HLD 9.3: structured outputs). Its input is built through lead and work services. |
| AR-3: organization isolation on every job | 5.12 |
| AR-4: output validated before it is stored | Validation in the gateway and scoring service (HLD 9.9); only valid records are inserted (AI-06) |
| AR-5: no AI write path except scores | The only write is the score record and `sec.apply_ai_score`. Recommended actions are never executed (AI-C9). |
| AI-C5: failures never block the non-AI action | The lead is committed before the job runs. A scoring failure changes only the score status. |

## 5.16 Email, Notifications, Imports, Exports and Other Workflows

### 5.16.1 Email (`email.send`)

**Scope.** Only account emails are sent (BRD FR-15; FRD AUTH). The purposes and their triggers are those of the Section 4 draft. This section defines how they run, not whether they exist.

| Purpose (Section 4 draft) | Trigger | Recipient address read at send time | Token issued at send time |
|---|---|---|---|
| `email_verification` | Signup (AUTH-01); resend (AUTH-02) | `users.email` of the recipient (RLS) | Yes, `email_verification` (24 h) |
| `signup_account_exists` | Signup with a registered email (AUTH-01a) | `users.email` | No |
| `password_reset` | Forgot password (AUTH-08) | `users.email` | Yes, `password_reset` (1 h) |
| `invitation` | Invite or resend (AUTH-09) | `users.email` of the invited user | Yes, `invitation` (7 days) |
| `email_change_confirm` | Email change (AUTH-13) | Pending address, `auth.get_pending_email` | Yes, `email_change` (24 h, A-6) |
| `email_change_account_exists` | Email change to a registered address (D3-14) | Pending address | No |
| `email_changed_notice` | Email change confirmed (AUTH-13) | Old address from the audit entry named in the payload (Section 4 draft, D4-9) | No |

**Run sequence (D5-13):**

```mermaid
sequenceDiagram
    participant R as Runner (System context, R-7)
    participant U1 as Unit of work 1 (crm_worker, app.org_id = job org)
    participant P as Email provider
    participant U2 as Unit of work 2
    R->>U1: begin
    U1->>U1: guard: recipient user exists (else obsolete)
    U1->>U1: read the address (users, auth.get_pending_email, or the audit entry)
    U1->>U1: auth.issue_one_time_token(purpose, …) when the purpose has a token
    U1-->>R: COMMIT (the token must exist before the link can be clicked)
    R->>R: render subject and body from the purpose's template
    R->>P: send (timeout 15 s)
    alt accepted
        R->>U2: begin; sec.complete_job; COMMIT
    else transient (timeout, 429, 5xx)
        R->>R: fail_job with backoff (P-EMAIL)
    else rejected (invalid address, 4xx other than 429)
        R->>R: fail_job permanent → dead (no compensation)
    end
```

- **Token per attempt.** Tokens are stored only as hashes (Section 2.3.2), so a retry cannot resend the earlier token. Each attempt issues a new one, which invalidates the earlier unused token of the same purpose (Section 2.3.11). The newest email always works (RK5-1).
- **No provider idempotency key across attempts.** Each attempt carries a different token. A provider that dropped the second message as a duplicate would leave the user with an invalidated link only.
- **Links.** `<public base URL><path>#token=<token>`. The base URL is a setting (Section 8). The paths are those proposed in Section 7.4.3 (draft): `/verify-email`, `/reset-password`, `/accept-invitation`, `/confirm-email-change`. The token is in the fragment (Section 3.8.1). This is dependency G7-2 of Section 7.
- **Content.** Templates are code, versioned with the release. They contain no CRM data. Names inserted into a template (the recipient's or the organization's) are escaped for HTML. Every link points to the application's own origin.
- **Send-time preconditions** beyond "the recipient exists" (for example: send no reset email to a deactivated user) are Section 4 rules. They are enforced by Section 4's identity service and by `auth.issue_one_time_token`. This section does not define them.
- **Never logged:** addresses, tokens, links, subjects and bodies. Logged: job ID, purpose, outcome, provider response class and provider message ID (5.18.1).
- **Provider.** Not chosen (HLD 18 item 6). The worker depends only on `EmailSender.send(message) -> ProviderReceipt`, raising `RetryableJobError` or `PermanentJobError`. The provider choice blocks production, not this design.
- **Super Admin addresses.** AUTH-01a for an email that belongs to a Super Admin cannot be served by an organization job (Section 4 gap G4-6). This section adds no platform email job for it.
- **Closure email.** HLD 8.2 lists "closure" as an email trigger, but no FRD requirement defines a closure email (G5-13). None is designed.

### 5.16.2 Notifications

Notifications are in-app rows (NOTIF-01). Most are created by event handlers in the transaction of the change, not by jobs (Section 1.9). Jobs create them in four places:

| Notification (`notifications.type`) | Created by | Recipient | Rule |
|---|---|---|---|
| `task_overdue` | `maintenance.overdue_tasks` | Assignee | NOTIF-02: once per due date. One `UPDATE tasks SET overdue_notified_for = due_at … WHERE … overdue_notified_for IS DISTINCT FROM due_at RETURNING …` and the matching notification inserts, in the same transaction, per batch of 500 tasks. Overdue means status `pending` or `in_progress` with `due_at < now()` (TASK-04). Archived tasks are skipped (AUD-12). |
| `import_finished` | `dataio.import` commit (event `ImportFinished`) | Importer | NOTIF-02; OQ5-2 asks whether a failed import also notifies |
| `large_export` | `dataio.export` final unit of work (event `LargeExportCreated`) | Every active Org Admin except the exporter | IMP-07, NOTIF-02: more than 5,000 rows "made by someone else" |
| `ai_limit_80`, `ai_limit_100` | Usage settlement in `leads.score` (event `AILimitThresholdReached`) | Every active Org Admin | AI-52: once per month each (`ai_usage.notified_*_at`). G5-5 for the System permission. |

- Notifications store no text (D2-11), so jobs copy no record name or personal data into them.
- Overdue notifications are created whatever the assignee's status. The FRD does not say otherwise (OQ5-5).

### 5.16.3 Import (`dataio.import`) (D5-15)

One job type with three phases, matching the three asynchronous steps of IMP-02 and Section 3.8.15. Each phase is enqueued by the endpoint that starts it, in the same transaction as the status change.

| Phase | Enqueued by (status set in the same transaction) | Work | Final unit of work |
|---|---|---|---|
| `read_header` | IMP-API-01 (`uploaded`) | Read the file from storage outside any transaction. Check UTF-8, read the header row, count rows (≤ 10,000, IMP-01), and suggest a mapping by column name (IMP-02 step 2). CSV parsing runs in the thread pool. | Guard (`uploaded`, mapping empty) †; store `column_mapping` and `total_rows`, or `failed` with `failure_code` (`not_utf8`, `unreadable_header`, `too_many_rows`, `no_rows`); complete |
| `validate` | IMP-API-02 (`validating`) | Read the file again. Validate each row against the record type's field rules. Check duplicates by LEAD-07 and CUST-04 rules, in the organization (through the leads and customers duplicate-check services, `OrgScope(DUPLICATE_CHECK)`) and within the file. Write the report CSV of invalid and duplicate rows to the deterministic key, with IMP-08 escaping. | Guard (`validating`) †; counts, `skipped_report_key`, `validated`; complete |
| `commit` | IMP-API-05 (`importing`) | None outside the transaction except reading the file | One unit of work (IMP-05, all or nothing), described below |

**Commit unit of work:**

1. Rebuild the importer's context. Require `data.import` (5.13.3).
2. Guard: status `importing`, locked `FOR UPDATE`.
3. Re-check the chosen owner: active, and within the importer's assign scope (IMP-02 step 5). If not: `failed` (`internal_error` or `not_permitted`, G5-11).
4. Re-validate every row against current data. Duplicates are re-checked, because records may have been created since validation, and `duplicate_policy` is applied.
5. Insert the valid rows through the owning module's service (`LeadService`, `CustomerService`, `ContactService` import methods, R-11). Each record gets its audit entry (AUD-01). Imported leads get source "Import" unless a source column is mapped (IMP-04), and are **not** scored (no `leads.score` job).
6. Write the import's audit entry (IMP-07): user, record type, row count.
7. Set `completed`, the counts and `completed_at`. Publish `ImportFinished`, which creates the notification.
8. `sec.complete_job`, then COMMIT.

- At most 10,000 rows in one transaction, under the 5-minute `crm_worker` statement timeout (TX3). Each statement is a batch insert, not one statement for all rows. If the measured duration approaches the limit, the batch size is tuned. All-or-nothing (IMP-05) must not be traded for speed.
- A failure anywhere in the commit rolls everything back. The retry finds `importing` and repeats it. The dead path sets `failed` (5.10.2).
- Concurrent edits: inserts do not lock existing CRM rows. Duplicate checks read committed data, so a record created concurrently by a user could still be duplicated. Duplicates are warnings, not errors (FRD §16), so this is accepted (RK5-13).

### 5.16.4 Export (`dataio.export`) (D5-14)

| Step | Unit of work | Detail |
|---|---|---|
| 1 | Unit of work 1 | Rebuild the exporter's context; require `data.export`. Guard `queued` †; set `building`; commit. For `task` and `activity` exports, the organization must still be `closing` (Section 3.8.15, G3-1); otherwise `failed`. |
| 2 | Read snapshot | One read-only `REPEATABLE READ` transaction with a server-side cursor. It reads the records matching `exports.filters` through the owning module's export method, with the exporter's **current** `VisibilityScope`, archived records excluded (IMP-06, AUD-12). Rows stream to the file (IMP-08 escaping), uploaded in parts to the deterministic key. Each fetch is a statement, so the transaction is never idle for 30 seconds. More than 50,000 rows means `failed`, never a truncated file (D3-28). |
| 3 | Final unit of work | Rebuild the context; require `data.export` again. Guard `building` †. Set `ready`, `row_count`, `storage_key`, `completed_at`, `file_expires_at = now() + 24 h`. If `row_count > 5,000`, publish `LargeExportCreated` (5.16.2). `sec.complete_job`; commit. |

- The audit entry of IMP-07 is written by EXP-API-01 at request time (Section 3.8.15). The job does not write a second one.
- The read snapshot holds no locks that block writers, and it is read-only. If its upload fails, the retry restarts from step 2 and overwrites the same key.
- Downloads are signed links issued by EXP-API-03 after its own creator check (HLD 6.6). The worker issues no links.

### 5.16.5 Scoring maintenance

| Type | Work | Permissions (R-7) |
|---|---|---|
| `maintenance.stuck_scoring` | `UPDATE leads SET ai_score_status = 'failed' WHERE ai_score_status = 'scoring' AND ai_scoring_started_at < now() − 2 min` through `LeadService.expire_scoring` (AI-10). The previous score stays (AI-06). | `leads.expire_scoring` |
| `maintenance.abandoned_ai_reservations` | For `ai_logs` rows with no outcome and `started_at < now() − 15 min` (A-10): subtract `reserved_tokens` from `ai_usage.tokens_reserved` of their month; set `reserved_tokens = 0`, `outcome = 'error'`, `error_code = 'abandoned'`. One statement per log row, or one batch statement, in one transaction, so a release is never applied twice. | `ai.release_reservations` |

The abandoned-reservation release also covers interactive AI requests (follow-up and assistant) that crashed in the API, because they use the same reservation rows (Section 2.3.10).

### 5.16.6 Retention and file purge

| Type | Work | Batch and idempotency |
|---|---|---|
| `maintenance.retention` | `sec.apply_log_retention(job_id)` (security events > 24 months, AI logs > 12 months, conversations past retention, Section 2.7.4); then `DELETE FROM notifications WHERE created_at < now() − 90 days` under RLS (NOTIF-01) | Section 2.7.4 requires batches of 5,000 per statement. The job calls the function repeatedly until it reports zero rows, one transaction per call. Whether the function deletes one batch per call is unclear in Section 2 (G5-16). |
| `maintenance.expired_files` | For imports and exports with `files_expire_at < now()` (or `file_expires_at`) and a key set: delete the objects (outside any transaction), then clear the keys and set exports to `expired` (Section 2.7.6) | A failed delete keeps its key, and the next hour retries (Section 2.7.6) |

### 5.16.7 Platform jobs

| Type | Steps | Notes |
|---|---|---|
| `platform.closure_purge` | T1: `sec.purge_organization(job_id)` (job binding; rechecks the due date; deletes by cascade; up to 30 min); after commit: delete the storage prefix `orgs/<organization_id>/`; T2: `sec.complete_job` | Section 2.7.3. A retry sees the closure row, returns at once, and deletes the prefix again (idempotent). The heartbeat keeps the lease during T1 (5.9.2). |
| `platform.jobs_purge` | `sec.purge_finished_jobs(job_id)`, then complete, in one transaction | Finished jobs older than 14 days (A-7), including dead and cancelled jobs |
| `platform.audit_purge` | `sec.purge_platform_audit(job_id)`, then complete | PLAT-07: 24 months |
| `platform.health_rollup` | `sec.rollup_health_metrics(job_id, bucket_start)`, then complete | PLAT-08. Count definitions: G5-8. |
| `identity.purge_expired` | `auth.purge_expired()`, then complete | Section 2.7.5. Cannot be enqueued as specified (G5-1). |

The jobs purge deletes its own finished predecessors, never itself, because a running job is not finished.

## 5.17 Cancellation and Administrative Controls

### 5.17.1 Cancellation through the domain

v1 has no user-facing job cancellation. Users cancel the **domain action**, and the job's guard turns the queued job into a no-op:

| User action | Domain change | Queued job |
|---|---|---|
| Cancel an import (IMP-API-06, in `uploaded` or `validated`) | Import `cancelled` | `read_header` finds `cancelled`: obsolete. No validate or commit job exists in those states. |
| Re-analyse again later | New ticket | The older scoring job becomes obsolete |
| Cancel an invitation (AUTH-09) | Invited user deleted | `email.send` finds no recipient: obsolete |
| Cancel organization closure (ORG-21) | Organization `active` | No purge job is enqueued for a non-due organization. An already queued purge is refused by `sec.purge_organization` (status recheck) and goes dead with an alert. |

An export cannot be cancelled in v1 (Section 3 has no endpoint). It is bounded by 50,000 rows and one per user at a time.

### 5.17.2 Operator controls (proposed; G5-6)

Section 2 defines the status `cancelled` but no function that sets it, and no way to requeue a dead job. Without them, an operator could act only through the trusted administrative role, which bypasses RLS (Section 2.5.1). That is not acceptable for routine operations.

**Proposed** (a Section 2 change, decided by the Project Owner):

| Function | Owner | `EXECUTE` | Effect | Called by |
|---|---|---|---|---|
| `sec.cancel_job(job_id, reason_code)` | `crm_fn_queue` | `crm_worker` | `queued` → `cancelled`; `last_error = 'cancelled:<code>'` | `g1crm.cli jobs cancel` in the worker container |
| `sec.requeue_dead_job(job_id)` | `crm_fn_queue` | `crm_worker` | `dead` → `queued`, `attempts = 0`, `run_after = now()` | `g1crm.cli jobs requeue` |
| `sec.list_dead_jobs(since)` | `crm_fn_queue` | `crm_worker` | Job ID, type, organization ID, attempts, `last_error`, times. No payload. | `g1crm.cli jobs dead` |
| `sec.queue_stats()` | `crm_fn_queue` | `crm_worker` | Aggregates only (G5-7, 5.18.2) | Worker metrics; CLI |

- Every CLI call writes a structured log entry with the operator's name (from the CLI argument and the host account) and the reason. Super Admins have no job controls: they are not operators of the infrastructure, and PLAT-06 keeps them away from organization data.
- Requeueing a `platform.closure_purge` job re-runs a destructive function. The function still rechecks the due date (Section 2.5.6).
- **Emergency stop.** Stop the worker containers. Jobs wait safely in the queue (HLD 13.3). Pausing a single job type would need a type filter in `claim_jobs` (G5-12, OQ5-9).

## 5.18 Observability, Structured Logs, Metrics and Alerting

### 5.18.1 Structured log events

Logs are JSON with the correlation ID (HLD 10.4, 14). Every job log line carries `job_id`, `job_type`, `organization_id` (absent for platform jobs), `attempt`, `worker_id` and `correlation_id`. The correlation ID is `payload.cid` when the job was enqueued by a request, otherwise `job:<job_id>`. That links a job to the request that caused it (D5-18).

| Event | Extra fields | Level |
|---|---|---|
| `job.enqueued` (API or worker) | `run_after`, `dedupe_hit` | debug |
| `job.claimed` | `queue_wait_ms` (`now() − run_after`) | info |
| `job.succeeded` | `outcome` (`done` / `obsolete`), `duration_ms` | info |
| `job.retry_scheduled` | `error_code`, `retry_in_ms` | warning |
| `job.dead` | `error_code`, `compensated` | error |
| `job.lease_lost` | `held_ms` | warning |
| `job.heartbeat_failed` | `consecutive_failures` | warning |
| `job.unknown_type` | – | error |
| `scheduler.lock_acquired`, `scheduler.lock_lost` | – | info / error |
| `scheduler.tick` | `enqueued_count`, `tick_ms` | debug |
| `email.sent` | `purpose`, `provider_message_id` | info |

**Never logged:** payload values other than IDs, email addresses, tokens, links, file contents, CRM field values, prompt or output text (AI-41), and exception messages that could contain data. Only exception classes and codes are logged (`last_error` has the same rule, Section 2.3.11). The logging filter of HLD 10.4 is a second barrier.

### 5.18.2 Metrics

The metrics stack is chosen in Section 8. Proposed names and labels follow. **No organization or user ID is used as a label**, because of cardinality and privacy (D5-19).

| Metric | Type | Labels | Source |
|---|---|---|---|
| `jobs_runs_total` | counter | `type`, `outcome` | Worker |
| `jobs_run_duration_seconds` | histogram | `type` | Worker |
| `jobs_queue_wait_seconds` | histogram | `type` | Worker (at claim) |
| `jobs_queued`, `jobs_running`, `jobs_dead` | gauge | `type` | `sec.queue_stats()` (**proposed, G5-7**) every 30 s |
| `jobs_oldest_queued_age_seconds` | gauge | `type` | `sec.queue_stats()` |
| `jobs_lease_lost_total`, `jobs_heartbeat_failures_total` | counter | `type` | Worker |
| `jobs_worker_slots_busy` | gauge | – | Worker |
| `scheduler_last_tick_timestamp` | gauge | – | Scheduler |
| `scheduler_has_lock` | gauge (0/1) | – | Scheduler |
| `email_send_total` | counter | `purpose`, `result` | Worker |
| `ai_scoring_total` | counter | `outcome` (the AI log outcome) | Worker |

Without G5-7, `crm_worker` cannot count queued jobs across organizations: RLS shows it only the organization set in its transaction. Queue depth and age, the main signals of HLD 14, would then not be measurable.

### 5.18.3 Alerts

| Alert | Condition (proposed thresholds, tuned in staging) | Severity |
|---|---|---|
| Dead job | Any `job.dead` in the last 15 minutes | Warning; **critical** for `platform.closure_purge` |
| Scoring backlog | `jobs_oldest_queued_age_seconds{type="leads.score"} > 30` for 5 minutes (BRD: scoring within 30 s) | Warning |
| Queue backlog | Oldest queued job of any other type older than 10 minutes | Warning |
| No worker | Queued jobs > 0 and no claim for 2 minutes | Critical |
| Scheduler stopped | `scheduler_last_tick_timestamp` older than 3 minutes, or no instance has the lock | Critical |
| Lease loss | `jobs_lease_lost_total` increases by more than 3 in 15 minutes | Warning |
| Email failing | More than 20 % of `email_send_total` failing over 15 minutes | Warning |
| Unknown job type | Any `job.unknown_type` | Warning (release-order error, 5.3.4) |

Alert routing and the on-call channel are Section 8 items.

### 5.18.4 Platform health page

PLAT-08 shows "failed background jobs" for 24 hours and 30 days, from `platform.health_metrics.jobs_failed` and `jobs_dead` (Section 2.3.3). How those two counts are computed from `jobs` is not defined, and with the current columns it cannot be (G5-8). The page contains no job details, payloads or organization names.

## 5.19 Security, Sensitive Payload Handling and Retention

### 5.19.1 Threats and controls

| # | Threat | Control | Enforced by |
|---|---|---|---|
| S1 | A job reads or writes another organization's data | `app.org_id` from the job row; RLS; composite FKs | **DB** + runner |
| S2 | A compromised API inserts a crafted job (for example `email.send` for an arbitrary user, or a forged payload) | Tenant inserts are limited to the caller's organization and ordinary types (**DB**). Handlers re-derive everything from the database: recipients, addresses, file keys, filters and permissions. A forged job can make the worker do only what the API itself could already do in that organization. | DB + service |
| S3 | A forged job triggers destructive or platform-wide work | Only the scheduler's functions create `platform.*` and `maintenance.*` jobs; destructive functions are job-bound (D2-25) | **DB** |
| S4 | A job acts on stale permissions | Context rebuilt at run time and in every unit of work (5.13.3) | Service (T-SEC-04, T-JOB-20) |
| S5 | A System job exceeds its purpose | Declared permission sets (R-7) | Service (T-ARCH-08 extended, T-JOB-22) |
| S6 | Personal data or secrets in payloads, `last_error` or logs | Models admit IDs only; codes only in `last_error`; log rules (5.18.1); logging filter (HLD 10.4) | Service + size limit (DB) |
| S7 | Path traversal or cross-organization file access | Keys are built by code from the domain row (`orgs/<organization_id>/<kind>/<id>/<name>`), never from input or payloads. Storage credentials are scoped to the bucket. | Service; storage policy (Section 8) |
| S8 | Malicious CSV upload (formula injection, oversized fields, malformed encoding, CSV bombs) | Parsed only in the worker (HLD 10.2, D3-27); 10 MB and 10,000 rows (IMP-01); per-field length limits from Section 3 validation; strict UTF-8; IMP-08 escaping in every CSV the system writes | Service |
| S9 | Email header or content injection | Addresses come from the database and were validated on entry; template values are escaped; no user-supplied subject or body | Service |
| S10 | Prompt injection through lead text in scoring | AI-C3 and HLD 9.7 (wrapping, validation, no tools). Section 6 defines the prompts. | Service |
| S11 | Duplicate execution doubles a database effect | Atomic completion and guards (5.8) | DB (`locked_by` check) + service |
| S12 | Queue flooding by one organization | Per-user export limit (3.10.1); IMP-01 sizes; AI fairness (5.5.3); queue-age alerts | Service + DB |
| S13 | The worker identity is compromised | It cannot create platform or maintenance jobs, cannot run destructive functions without a scheduler-created job (D2-25), and has no `BYPASSRLS` (Section 2.5.1). It does hold full tenant rights (RK5-10). | DB |

### 5.19.2 Data a job may hold

| Place | May contain | Must not contain |
|---|---|---|
| `jobs.payload` | IDs, enumerated options, timestamps, the correlation ID | Names, emails, phones, CRM text, file content, tokens, secrets, URLs |
| `jobs.last_error` | Error codes (`^[a-z0-9_:.]{1,100}$`) | Exception messages, SQL, stack traces, values |
| Worker memory during a run | Records read through services; the recipient address while sending; the issued token until the email is handed to the provider | – (nothing persisted outside the database and file storage) |
| Temporary local files | None. CSV data streams between storage and memory. | Any personal data on local disk |

### 5.19.3 Retention

| Data | Kept | Mechanism | Source |
|---|---|---|---|
| Finished jobs (succeeded, dead, cancelled) | 14 days | `platform.jobs_purge` | A-7 |
| Queued and running jobs | Until finished | – | – |
| Jobs of a purged organization | Deleted with it | `ON DELETE CASCADE` (Section 2.3.11) | ORG-22 |
| Import and export files | 24 hours | `maintenance.expired_files` | HLD 6.6 |
| Orphaned files (written, never referenced) | Not covered by any job | G5-15 | – |
| Worker logs | Section 8 retention policy | – | HLD 14 |

## 5.20 Testing Strategy, Failure Simulations and Acceptance Tests

### 5.20.1 Test levels

| Level | Scope | Runs |
|---|---|---|
| Unit | Payload models, backoff, error classification, registry completeness, guard logic with fakes | Every commit |
| Integration (real PostgreSQL with the Section 2 roles) | Queue functions, enqueue under RLS, runner with real units of work, each handler with a fake gateway, a fake email sender and an in-memory file store | Every commit |
| Fault injection | Kill, pause and disconnect scenarios of 5.9.4, using test hooks in the runner (enabled only in test settings) | Every commit (fast subset) and nightly (full) |
| Load | Queue throughput, claim latency and fairness at HLD 13.1 scale; the import commit at 10,000 rows; the export at 50,000 rows; the closure purge at NFR size (OQ-9) | Before release in staging (Section 8 load test plan, HLD 18 item 8) |
| Security | Payload content scan, RLS inside jobs, job binding, worker privileges | Every commit |

Existing approved tests stay valid and are reused: T-DB-17 (claiming), T-DB-21 (EXECUTE matrix), T-DB-23 (job binding), T-DB-26 (scheduler enqueue), T-SEC-04 (deactivated acting user), T-ARCH-08 (System job scopes).

### 5.20.2 Failure simulations

| Simulation | How | Expected |
|---|---|---|
| Kill the worker mid-handler | `SIGKILL` the worker process at a test hook inside each handler phase | Lease expiry, reclaim, guard; no double database effect (T-JOB-10, 11) |
| Freeze the worker past its lease | Block the event loop (test hook) for 6 minutes | Reclaimed; the frozen run's commit fails with `lease_lost` (T-JOB-14) |
| Database restart | Restart PostgreSQL during runs | Retries; no lost or duplicated work (T-JOB-13) |
| Claude failures | Fake gateway returning timeout, 429, 529, invalid JSON, refusal, `max_tokens` | Statuses and AI log outcomes of 5.15.4 (T-JOB-24) |
| Email provider failures | Fake sender returning timeout, 5xx, 429 and permanent rejection | Backoff, then success or dead (T-JOB-27) |
| Storage failures | Fake file store failing reads, writes and deletes | Retries; keys stay set until deletion succeeds (T-JOB-29) |
| Poison payload | Insert a job with an invalid payload (test-only identity) | Dead with `invalid_payload`, compensated (T-JOB-05) |
| Scheduler outage and double start | Stop the scheduler for 20 minutes; start two | Catch-up per 5.11.3; one lock holder (T-JOB-16, 17) |

### 5.20.3 Acceptance tests

**None of these tests has been run. They are the test design.**

| # | Test | Expected | Requirement |
|---|---|---|---|
| T-JOB-01 | Enqueue inside a request that then rolls back | No job row exists | JP2, Section 1.9 |
| T-JOB-02 | Enqueue in a committed request | The job is claimable only after commit, with the request's organization and acting user | VIS-12 |
| T-JOB-03 | `crm_app` inserts a `maintenance.*` job, a `platform.*` job, or a job of another organization | Each refused by the database | Section 2.3.11, D2-26 |
| T-JOB-04 | Same dedupe key twice | One row; `enqueue` returns `None` the second time | 5.4.3 |
| T-JOB-05 | Payload with an unknown field, a wrong version or an unparseable body | Dead with `invalid_payload` or `unsupported_payload_version` after the retries of 5.3.4; domain record compensated | 5.3.3, 5.3.4 |
| T-JOB-06 | Two workers claim concurrently from 1,000 queued jobs | Every job claimed exactly once | HLD 8.1; T-DB-17 |
| T-JOB-07 | An organization with 10 queued scoring jobs and `ai_per_org = 2` | At most 2 running per worker claim cycle (soft limit 2 + number of workers); other organizations' jobs are not delayed | HLD 8.1 |
| T-JOB-08 | `complete_job` called with another worker's ID inside a work transaction | The transaction rolls back; the work is not stored | 5.8.2 |
| T-JOB-09 | Handler raises a retryable error | Status `queued`, `run_after` within the backoff bounds of 5.7.2, `last_error` is a code | 5.7 |
| T-JOB-10 | Worker killed during each handler's first unit of work | Reclaimed after the lease; exactly one final effect | 5.9.4 CR-1 |
| T-JOB-11 | Worker killed after an external call and before the final unit of work | Scoring: one score record at most; email: a second email whose link works; export: one file | 5.8.4 |
| T-JOB-12 | A job that crashes the worker on every run | Dead after `max_attempts`, without running the handler on the last claim; compensated | CR-4 |
| T-JOB-13 | Database restart during runs | All jobs eventually succeed or go dead; no duplicate effect | CR-5 |
| T-JOB-14 | Worker frozen past its lease | Second worker completes the job; the first run's commit fails with `lease_lost` | CR-6 |
| T-JOB-15 | All workers stopped for 10 minutes | Jobs wait; nothing lost; scoring display per the decision on G5-9 | HLD 13.3 |
| T-JOB-16 | Scheduler stopped 20 minutes, then restarted | Current-period jobs enqueued; health buckets of the last hour filled; no duplicates | 5.11.3 |
| T-JOB-17 | Two scheduler instances | Exactly one holds the lock; no duplicate jobs | Section 1.10 |
| T-JOB-18 | Scheduler lock connection killed | The scheduler stops ticking and re-acquires the lock or stands by | 5.11.1 |
| T-JOB-19 | Organization job's tenant transaction | `current_setting('app.org_id')` equals the job's organization; another organization's rows are invisible; no setting survives on the pooled connection | VIS-12; T-DB-05 |
| T-JOB-20 | Importer deactivated, or role changed to Sales Executive, between commit request and run | Import failed; no rows saved | VIS-11, T-SEC-04 |
| T-JOB-21 | Manager moved to another team between export request and build | Export contains only the new scope's visible, non-archived records | IMP-06, VIS-11 |
| T-JOB-22 | A System job calls a service outside its declared permissions | `PermissionDenied` | R-7 |
| T-JOB-23 | Re-analyse twice (more than a minute apart) before the first job runs | Only the second job changes the lead; the first is obsolete | AI-02, 5.15.2 |
| T-JOB-24 | Each Claude failure of 5.15.4 | Lead status, AI log outcome and previous score as specified; the job succeeds | AI-06, AI-07, AI-40 |
| T-JOB-25 | Limit reached, and AI switched off, between enqueue and run | `limit_reached` / `ai_disabled`; no Claude call; usage unchanged | AI-51, ORG-09, BR-013 |
| T-JOB-26 | Scoring finishes after 2 minutes | `maintenance.stuck_scoring` already set `failed`; the late result is not stored; tokens settled | AI-10 |
| T-JOB-27 | Email provider down for 10 minutes, then back | Email sent after retries; only the newest token works | HLD 13.3 |
| T-JOB-28 | Import of 100 rows with 3 invalid (FRD IMP acceptance) | 97 imported, report lists 3 with reasons, importer notified, audit entry written, no lead scored | IMP-02 to IMP-05, IMP-07 |
| T-JOB-29 | Import commit fails at row 9,000 | No row saved; retry or failed status | IMP-05 |
| T-JOB-30 | Export with a note starting `=HYPERLINK(`; export of 6,000 rows by a Manager | Cell escaped; Org Admins (not the Manager) notified | IMP-07, IMP-08 |
| T-JOB-31 | Scan every payload model and a week of staging job rows | No free-text field; no email, phone or token pattern in payloads, `last_error` or job logs | 5.19.2, Section 2.3.11 |
| T-JOB-32 | Task overdue, scanned twice; due date changed and passes again | One notification, then one more after the change | NOTIF-02 |
| T-JOB-33 | Settlement crosses 80 % twice in one month | One `ai_limit_80` notification per Org Admin | AI-52 |
| T-JOB-34 | Crash after a token reservation | Reservation released after 15 minutes; log `abandoned` | A-10 |
| T-JOB-35 | Retention on data older and newer than each limit | Only expired rows deleted, in batches; conversations by `last_message_at` (OQ-7) | AUD-05, AI-43, NOTIF-01 |
| T-JOB-36 | Expired files, with a failing delete | Deleted and keys cleared; the failing one retried next hour with its key kept | HLD 6.6 |
| T-JOB-37 | Closure purge of a due organization; repeated; and with closure cancelled | Purged once (ORG-22 acceptance: no CRM row found); repeat is a no-op; cancelled organization refused and alerted | ORG-21, ORG-22 |
| T-JOB-38 | Worker receives `SIGTERM` with jobs running | Finishes within 50 s or requeues them with `worker_shutdown` | 5.9.5 |
| T-JOB-39 | Older worker claims a job of a type it does not know | Not run; retried after 5 minutes; alert | 5.3.4 |
| T-JOB-40 | Dead-path compensation for each type with a compensation | Domain record terminal (`failed`); job `dead` in the same transaction | JP10 |

## 5.21 Traceability

| Requirement | What it needs | Where in Section 5 | Tests |
|---|---|---|---|
| BRD §7 Reliability (transaction management, AI failure isolation) | Retries, atomic completion, AI failures as domain outcomes | 5.7, 5.8, 5.15 | T-JOB-08 to 14, 24 |
| BRD §7 Availability and Recovery | Jobs survive worker and database restarts | 5.9 | T-JOB-10 to 15 |
| BRD §7 Performance (scoring within 30 s) | Claim latency, AI fairness | 5.5, 5.18.3 | T-JOB-07 |
| BRD §7 Data Protection; HLD 10.4 | No personal data in payloads or logs; retention | 5.3.3, 5.18.1, 5.19 | T-JOB-31, 35 |
| FRD VIS-11, VIS-12; BR-002, BR-003 | Organization and current permissions in every job | 5.12, 5.13 | T-JOB-19 to 22 |
| FRD AI-01, AI-02, AI-06, AI-07, AI-10, AI-12 | Scoring job | 5.15 | T-JOB-23, 24, 26 |
| FRD AI-C4, AI-C5, AI-C6, ORG-09, BR-013 | AI checks and failure isolation | 5.15.3, 5.15.4 | T-JOB-24, 25 |
| FRD AI-40, AI-41, AI-50 to AI-52 | AI logs, usage, thresholds | 5.15.3, 5.16.2, 5.16.5 | T-JOB-33, 34 |
| FRD IMP-01 to IMP-08 | Import and export jobs | 5.16.3, 5.16.4 | T-JOB-28 to 30 |
| FRD NOTIF-01, NOTIF-02 | Overdue scan, job notifications, 90-day retention | 5.16.2, 5.16.6 | T-JOB-32, 35 |
| FRD AUD-05, AI-43, PLAT-07 | Retention jobs | 5.16.6, 5.16.7 | T-JOB-35 |
| FRD ORG-20 to ORG-22 | Closure export and purge | 5.12.4, 5.16.4, 5.16.7 | T-JOB-37 |
| FRD PLAT-08 | Failed job counts on the health page | 5.18.4 | – (G5-8) |
| FRD AUTH-01, AUTH-01a, AUTH-02, AUTH-08, AUTH-09, AUTH-13 | Account emails (purposes from the Section 4 draft) | 5.16.1 | T-JOB-27 |
| HLD 6.6, 8.1, 8.2; ADR-05; HLD 18 item 1 | Queue design and job types | 5.1, 5.2, 5.3, 5.5 | T-JOB-06 |
| HLD 9.3, 9.4, 9.10; AR-1 to AR-5 | AI job flow and rules | 5.15 | T-JOB-24 to 26 |
| HLD 13.3 | Degradation behaviour | 5.9.4, 5.15.4 | T-JOB-15, 27 |
| HLD 14 | Metrics and alerts | 5.18 | – (G5-7) |
| LLD 1.9, R-5 | Same-transaction enqueue | 5.4.2 | T-JOB-01, 02 |
| LLD 1.10, R-2, R-4, R-7, R-8 | Runner, scheduler, contexts, System scopes | 5.5, 5.11, 5.13 | T-JOB-17, 22 |
| LLD 2.3.11, 2.5.6, D2-13, D2-16, D2-25, D2-26 | Table, functions, binding | 5.4.4, 5.6, 5.7.4, 5.14 | T-JOB-03, 08; T-DB-17, 21, 23, 26 |
| LLD 2.7.3 to 2.7.6, A-7, A-10, A-12 | Retention, purge, defaults | 5.7.3, 5.16.5 to 5.16.7 | T-JOB-34 to 37 |
| LLD 3.8.15, 3.8.17, 3.9.2, 3.9.3, 3.10.1, D3-27, D3-28 | Endpoints that enqueue; polling; limits | 5.3.1, 5.16.3, 5.16.4 | T-JOB-28 to 30 |

## 5.22 Decision Register (proposed; none approved)

| # | Decision | Alternative | Reason | Status |
|---|---|---|---|---|
| D5-1 | In-house runner over the approved `sec` queue functions; no queue library or broker (HLD 18 item 1) | A PostgreSQL queue library; Celery or RQ with a broker | Keeps D2-13, D2-25 and the identity split; ADR-05 rejects a broker | Proposed |
| D5-2 | Polling claim loop: 1 s ± 0.25 s when idle, immediate re-claim when jobs were found; no `LISTEN/NOTIFY` in v1 | `LISTEN/NOTIFY` wake-up | Negligible load at HLD 13.1 scale; `LISTEN` needs a session connection that the pooling mode of HLD 6.3 does not give | Proposed |
| D5-3 | Payloads are frozen Pydantic models with `extra="forbid"`, a version `v` and an optional correlation ID `cid` | Free-form JSON | Makes JP9 checkable; supports versioning and log correlation | Proposed |
| D5-4 | Versioning: workers accept the current and the previous payload version; a new type or version is handled by one release before it is enqueued; unknown types are retried after 5 minutes and alerted | A type filter in `claim_jobs` (Section 2 change) | No schema change; rolling releases stay safe | Proposed |
| D5-5 | The job type decides the context mode (acting user, System, platform); `acting_user_id` is attribution unless the mode is acting user (R-21) | Infer the mode from `acting_user_id` (Section 1.10 step 2) | Needed to implement approved R-7 for `leads.score` and `email.send` (G5-3) | Proposed (Section 1 change) |
| D5-6 | Handlers may open several units of work; no transaction is open during an external call (R-20) | One transaction per job (Section 1.10) | `idle_in_transaction_session_timeout = 30s`; the usage reservation must be committed before the Claude call (G5-2) | Proposed (Section 1 change) |
| D5-7 | Atomic completion: the final unit of work calls `sec.complete_job`; the dead path runs compensation and `fail_job` in one transaction | Complete in a separate transaction after the work | Database effects exactly once even when a lease is lost; no domain record left "in progress" (JP4, JP10) | Proposed |
| D5-8 | Backoff `min(cap, base × 2^(n−1)) × U(0.5, 1)` with the per-type policies of 5.7.3 | Fixed delays; no jitter | Spreads retries after shared outages; fits AI-10 and the email expectations of HLD 13.3 | Proposed |
| D5-9 | Heartbeat every 60 s extends the lease to 5 minutes; three failed beats or a lost lease cancel the handler | No heartbeat (lease only) | The 30-minute closure purge and long imports would otherwise be reclaimed while running | Proposed |
| D5-10 | Every handler begins with a domain guard (5.8.3); a failed guard completes the job as obsolete | Rely on the queue alone for exactly-once | The queue guarantees at least once only | Proposed |
| D5-11 | 8 slots per worker; claim batch = free slots (≤ 20); `ai_per_org = 2`; 10 database connections per worker; CSV parsing in a 2-thread pool | Other numbers | Initial values for HLD 13.1 scale, tuned in the load test (OQ5-1) | Proposed |
| D5-12 | Scoring: the ticket guard on `ai_scoring_started_at`; Claude failures are domain outcomes, never job retries; archived or converted leads are set to `failed` without a Claude call; a late valid result is not stored | Job-level retries of Claude calls; store late results | AI-10 and AI-12 (no automatic re-scoring); AUD-12; AI-02 | Proposed |
| D5-13 | Email is delivered at least once; a token is issued and committed per attempt before the send; no provider idempotency key across attempts | Reuse one token across attempts | Tokens are stored hashed only (Section 2.3.2), so a token cannot be resent; the newest link always works | Proposed |
| D5-14 | Export reads in one read-only `REPEATABLE READ` snapshot with a cursor; more than 50,000 rows at build fails the export; permissions are rechecked before `ready`; task and activity exports recheck `closing` | Page-by-page reads in separate transactions; truncation | A consistent file; D3-28; VIS-11; G3-1 | Proposed |
| D5-15 | Import is one job type with three phases; the commit phase rechecks permission, owner and duplicates and saves everything in one transaction | Three job types; checks only at validation | Matches IMP-02 and IMP-05; R-7 names one `dataio.import` type | Proposed |
| D5-16 | Scheduler: session advisory lock on a dedicated direct connection, ticks every 15 s, database clock, period-keyed dedupe, no backfill except the last hour of health buckets | Lock through the pooler; backfill all periods | A pooled lock is unsafe; state scans make backfill unnecessary | Proposed |
| D5-17 | Organization-status policy per job type (5.12.4) | One rule for all jobs | Retention must continue for suspended organizations; acting-user jobs must follow AUTH-10 | Proposed |
| D5-18 | Correlation: `payload.cid` from the enqueuing request, otherwise `job:<id>`, on every job log line | A new `jobs` column | Links job logs to requests without a schema change | Proposed |
| D5-19 | Job metrics carry no organization or user label; queue depth comes from `sec.queue_stats()` (G5-7) | Per-organization labels | Cardinality and privacy | Proposed |
| D5-20 | Graceful shutdown: stop claiming, 50 s drain, then `fail_job` with delay 0 and code `worker_shutdown` | Let leases expire | Faster recovery after releases | Proposed |
| D5-21 | The context is rebuilt at the start of every unit of work of a job | Build once per job | VIS-11 for jobs that run for minutes | Proposed |
| D5-22 | Job notifications: overdue tasks in batches of 500 with the marking update in the same transaction; large-export notifications to every active Org Admin except the exporter; AI thresholds to every active Org Admin | – | NOTIF-02, IMP-07, AI-52 | Proposed |
| D5-23 | Deterministic file keys per import and export; the export dead path deletes its object; an object-store lifecycle rule as a backstop (Section 8) | Random keys | Retries overwrite rather than duplicate; limits orphans (G5-15) | Proposed |
| D5-24 | A dead `platform.closure_purge` raises a critical alert and is never re-enqueued automatically | Automatic daily repeat | A failing destructive job needs an operator | Proposed |

## 5.23 Open Questions

| # | Question | Impact | Options | Recommendation | Blocks |
|---|---|---|---|---|---|
| OQ5-1 | Are 8 slots per worker, `ai_per_org = 2` and a 1-second idle poll right for the target load? | Latency, fairness and database connections | Tune in the load test | Start with D5-11, measure in staging (HLD 18 item 8) | Production sizing (not implementation) |
| OQ5-2 | NOTIF-02 says "Your import finished". Should a **failed** import also notify the importer? | A user who leaves the page may not learn that a commit failed | (a) Completed only (FRD-literal); (b) completed and failed after the commit phase | (b): "finished" covers both outcomes for the user, and `notifications.type` already has `import_finished` (the view shows the import's status). Needs no schema change. | No |
| OQ5-3 | Should acting-user jobs of a **suspended** organization fail at once, or wait until reactivation? | A suspended organization's pending import or export | (a) Fail with compensation (AUTH-10 logic); (b) keep retrying until reactivated | (a): consistent with refusing every request of those users; the user can repeat the action after reactivation | No |
| OQ5-4 | Is 14 days long enough to keep **dead** jobs? They are purged with other finished jobs (A-7). | An unnoticed dead job disappears | (a) 14 days with alerts; (b) 30 days for dead jobs (changes `sec.purge_finished_jobs`) | (a), relying on the dead-job alert (5.18.3) | No |
| OQ5-5 | Should overdue notifications be created for **deactivated** assignees? | Useless rows for users who cannot log in | (a) FRD-literal: always; (b) skip inactive users | (a): the FRD sets no exception, and the 90-day retention removes them | No |
| OQ5-6 | How far back should missed health buckets be filled after a scheduler outage? | Gaps on the PLAT-08 page | 1 hour (D5-16); 24 hours; none | 1 hour; a longer gap is itself an incident to report | No |
| OQ5-7 | AI-06 says each valid result is saved as a score record. Must a valid result that arrives **after** its job was superseded (5.15.2) still be stored? | Score history completeness versus a surprising late score | (a) Discard, log the outcome (D5-12); (b) store as history only, without applying it to the lead | (a): the lead had already moved on (a newer request, AI-10 failure, archive or conversion) | No |
| OQ5-8 | Should bounces or complaints from the email provider be recorded? | Undeliverable addresses keep receiving emails | No FRD requirement exists | Not in v1; revisit with the provider choice (HLD 18 item 6) | No |
| OQ5-9 | Do operators need to pause one job type without stopping all workers? | Incident handling | (a) Stop workers (v1); (b) add a type filter to `claim_jobs` and a pause setting (G5-12) | (a) for v1 | No |

## 5.24 Gaps, Inconsistencies and Proposed Refinements (not applied)

Nothing in this table is applied to Sections 1 to 4, the HLD or the FRD. Each item needs a Project Owner decision. "Implementation" means the item blocks writing the affected code. "Production" means it blocks go-live, not development.

| # | Where | Issue | Impact | Options | Recommendation | Blocks | Decides |
|---|---|---|---|---|---|---|---|
| G5-1 | LLD 2.7.5 versus 2.3.11 and 2.5.6 | The daily job `identity.purge_expired` cannot be created. As a platform-wide job it needs an empty organization, but `ck_jobs__platform_type` allows that only for `platform.*` types. Only the scheduler creates periodic jobs, and its functions accept only the fixed `platform.*` and `maintenance.*` lists. `crm_scheduler` has no table rights to insert anything else. | Expired sessions, tokens and login attempts are never purged (Section 2.7.5) | (a) Rename the type to `platform.auth_purge` and add it to the fixed platform list of `sec.enqueue_platform_job`; the handler calls `auth.purge_expired()`. (b) Purge in another daily job. | (a): one constant in a function's list; no new grant | Implementation of the purge | Project Owner (Section 2 change) |
| G5-2 | LLD 1.10 (`run_one`: one unit of work per job) versus Section 2.5.1 timeouts, HLD 9.10 and AI-C5 | One transaction per job cannot span a Claude call of up to about 90 s (`idle_in_transaction_session_timeout = 30s`), and the usage reservation must be committed before the call so concurrent requests see it. Email and file jobs have the same issue. | AI, email, import and export handlers cannot be written as Section 1.10 specifies | (a) Multi-unit-of-work handlers (R-20, D5-6); (b) raise the idle timeout for the worker (still blocks reservation visibility) | (a) | Implementation | Project Owner (Section 1 refinement R-20) |
| G5-3 | LLD 1.10 step 2 versus R-7 | Section 1.10 chooses a user context when `acting_user_id` is set. R-7 runs form-created `leads.score` and `email.send` as System although both can carry a user ID. For `email.send`, loading an invited or unverified recipient as the principal would fail. | Wrong context, or failing email jobs | (a) Context mode per type (R-21, D5-5); (b) enqueue those jobs without an acting user (loses AI-06 "who requested") | (a) | Implementation | Project Owner (Section 1 refinement R-21) |
| G5-4 | LLD 2.5.6 | `complete_job`, `fail_job` and `extend_lease` are specified only as `(job_id, worker_id, …)`. Not defined: the retry delay, the permanent-failure flag, the error format, what happens on a wrong worker (error or no-op), and what `sec.enqueue_*` does with a duplicate dedupe key. `claim_jobs` does not return `max_attempts`. | The runner cannot be implemented against a defined contract | Adopt the contracts of 5.7.4 and 5.11.1 (duplicate key: insert ignored, returns NULL) | Adopt as proposed | Implementation | Project Owner (Section 2 change) |
| G5-5 | LLD R-7 (`leads.score` permissions) versus AI-52 | A System-context scoring job that crosses 80 % or 100 % of the limit must create Org Admin notifications through the `AILimitThresholdReached` handler, but R-7 does not give `leads.score` `notifications.create`. | AI-52 notifications are refused for form-created leads, or the event is dropped | Add `notifications.create` to the `leads.score` declaration | Add it | Implementation of AI-52 in jobs | Project Owner (R-7 amendment) |
| G5-6 | LLD 2.3.11, 2.5.6 | Status `cancelled` exists but no function sets it. No function requeues a dead job or lists dead jobs. Operators' only path would be the trusted administrative role, which bypasses RLS. | No safe operator control | Add `sec.cancel_job`, `sec.requeue_dead_job` and `sec.list_dead_jobs` (5.17.2) for `crm_worker`, used by a CLI | Add them | Production | Project Owner (Section 2 change) |
| G5-7 | HLD 14 versus LLD 2.5.3 | HLD 14 requires queue depth, age and dead-job metrics. `crm_worker` sees `jobs` only for the organization in its transaction (RLS), and no function returns aggregates. | Queue-age and backlog alerts cannot be built | Add `sec.queue_stats()` (owner `crm_fn_queue`, `EXECUTE crm_worker`): counts by type and status and the oldest queued age by type; no organization IDs | Add it | Production | Project Owner (Section 2 change) |
| G5-8 | LLD 2.3.3 (`health_metrics.jobs_failed`, `jobs_dead`) versus 2.3.11 | `jobs` has no failure timestamp and keeps no record of failed attempts that were retried. A 5-minute "failed jobs" count cannot be computed. | The PLAT-08 failed-job figures are undefined | (a) Define `jobs_failed` as jobs that became `dead` in the bucket (`finished_at`), and `jobs_dead` as all dead jobs at the end of the bucket; no schema change. (b) Add a `last_failed_at` column and count retried failures. | (a) | No (PLAT-08 wording) | Project Owner |
| G5-9 | HLD 13.3 ("Worker down: scoring shows Scoring, then Failed after 2 minutes") | The change to Failed is made by a worker job (`maintenance.stuck_scoring`). With every worker down, leads stay in Scoring until a worker returns. | The HLD statement holds only while a worker runs | (a) Accept, and alert on "no worker" (5.18.3); (b) the API shows `failed` when `scoring` is older than 2 minutes (a Section 3 view change) | (a); correct the HLD 13.3 wording | No | Project Owner |
| G5-10 | HLD 2.2 and 12.2 (temporary file **volume**) versus LLD A-2 (S3-compatible **object storage**) | The documents disagree on where import and export files live. Section 5 uses a `FileStore` port that fits both. | Deployment and credentials differ | Section 8 chooses; Section 5 is unaffected | Decide in Section 8 | Production | Project Owner |
| G5-11 | LLD 2.3.7 (`imports.failure_code`) | No value fits "the importer lost permission, was deactivated, or the chosen owner is no longer valid". Values: `too_many_rows`, `not_utf8`, `unreadable_header`, `no_rows`, `internal_error`. | The import shows `internal_error`, which is misleading | (a) Add `not_permitted` (value-set change, Section 2.8.3); (b) use `internal_error` | (a); interim (b) with the real reason in the job log | No | Project Owner (Section 2 change) |
| G5-12 | LLD 2.5.6 (`claim_jobs`) | No type filter: a worker can claim a type it cannot run (rolling releases), and one type cannot be paused. | Unknown types consume attempts | (a) The release rule of D5-4; (b) add `p_types text[]` | (a) for v1 | No | Project Owner |
| G5-13 | HLD 8.2 ("Send email: … closure") versus FRD ORG-20 to ORG-22, BRD FR-15 | HLD lists a closure email; no FRD requirement defines one, and the BRD limits email to account emails. | None, unless a closure email is wanted | (a) No closure email in v1; (b) an FRD change defining it | (a) | No | Project Owner |
| G5-14 | HLD 8.2 and LLD 1.10 ("only inserts the periodic jobs listed in HLD 8.2") | HLD 8.2 omits the periodic jobs added by Section 2 (`maintenance.abandoned_ai_reservations`, `platform.jobs_purge`, `platform.audit_purge`, the identity purge) and uses descriptive names, not type names. | Documents disagree on the scheduler's job list | Align HLD 8.2 and Section 1.10 with 5.11.2 (document update) | Align | No | Project Owner |
| G5-15 | LLD 2.7.4, 2.7.6 | An object written before its key is committed (worker crash, dead job) has no key in the database, and `maintenance.expired_files` never deletes it. Personal data could stay in storage indefinitely. | Retention breach for orphaned files | Deterministic keys and dead-path deletion (D5-23), plus a storage lifecycle rule deleting `orgs/*/imports/*` and `orgs/*/exports/*` objects after 48 hours (Section 8) | Both | Production | Project Owner |
| G5-16 | LLD 2.5.6 (`apply_log_retention`) versus 2.7.4 (batches of 5,000) | It is not stated whether the function deletes one batch per call (the job repeats calls) or loops internally in one transaction (long locks). | The retention job's loop and lock time | Specify one batch per table per call, returning counts | As recommended | Implementation of retention | Project Owner (Section 2 clarification) |

**Proposed Section 1 refinements** R-20 to R-23 are in 5.13.5. Like the earlier refinements, they would take effect when Section 1 is next consolidated, after approval.

**Earlier gaps this section depends on but does not change:** G4-6 (AUTH-01a notice for Super Admin addresses), G4-7 and OQ4-6 (per-account email throttling), G7-2 (email link paths), OQ-4 (import and export metadata retention), OQ-9 (closure purge duration), PD-3 (erasure scope; files and emails processed by providers).

## 5.25 Risks and Dependencies

### 5.25.1 Risks

| # | Risk | Likelihood / impact | Mitigation |
|---|---|---|---|
| RK5-1 | A repeated email run sends a second message; if the second send fails permanently, the first, delivered link is already invalid | Low / low | Token per attempt (D5-13); users can request again; email failure alert |
| RK5-2 | A database failure after a Claude call makes the retry call Claude again, consuming tokens twice | Low / low | P-AI limits attempts; usage limit applies; abandoned reservations released |
| RK5-3 | A long pause or partition causes two concurrent runs of one job | Low / medium | Heartbeat; `locked_by` fencing; atomic completion; guards with row locks |
| RK5-4 | One organization's heavy non-AI jobs delay other organizations | Medium / low | IMP-01 and export limits; queue-age alert; per-organization fairness can be added to `claim_jobs` later |
| RK5-5 | The scheduler stops, so periodic work stops (AI-10 failures, overdue notifications, retention, purges) | Low / medium | Compose restart; scheduler alerts; state scans catch up (5.11.3) |
| RK5-6 | The scheduler's advisory lock goes through a transaction pooler and two schedulers run | Low / low | Dedicated session connection (D5-16); dedupe keys make double runs harmless |
| RK5-7 | A dead job goes unnoticed and is purged after 14 days | Medium / medium | Dead-job alert; operator CLI (G5-6); OQ5-4 |
| RK5-8 | Orphaned files keep personal data beyond 24 hours | Low / medium | D5-23; lifecycle rule (G5-15) |
| RK5-9 | Payload contract drift breaks jobs during a rolling release | Medium / low | D5-4 versioning and release order; T-JOB-39 |
| RK5-10 | A compromised worker identity misuses its full tenant rights | Low / high | No `BYPASSRLS`; no platform or maintenance job creation; job binding; container credentials limited to the worker (A-15) |
| RK5-11 | A job is enqueued with a wrong `is_ai`, bypassing AI fairness | Low / low | Registry sets it; T-JOB-07; code review rule |
| RK5-12 | High update churn bloats `jobs` and slows claiming | Medium / low | Partial indexes (Section 2.6.2); daily purge; autovacuum settings for `jobs` (Section 8) |
| RK5-13 | Import commit races with concurrent user edits and creates duplicates | Low / low | Duplicates are warnings (FRD §16); duplicates re-checked in the commit |
| RK5-14 | Anthropic account rate limits are shared by all organizations, and many scoring jobs fail under load | Medium / medium | `ai_per_org`; SDK retries; prompt caching (HLD 9.3); load test; failure alert |

### 5.25.2 Dependencies

| Item | Status | How Section 5 depends on it |
|---|---|---|
| Section 4 (authentication) | Draft, not approved | `email.send` purposes, send-time rules, `auth.issue_one_time_token` and `auth.get_pending_email` use, the authentication context (R-16), `identity.purge_expired` |
| Section 6 (AI) | Not started | Prompt, rubric and schema versions; token estimates for reservations; client tuning so scoring fits AI-10 (5.15.5) |
| Section 7 (frontend) | Draft, not approved | Email link paths (7.4.3, G7-2); polling of scoring, import and export status (3.9.3) |
| Section 8 (operations) | Not started | Pool sizes, stop grace period, the scheduler's session connection, metrics and alert routing, file storage choice (G5-10), lifecycle rule (G5-15), autovacuum settings, load test |
| AD-1 (identity split) | Approved; HLD 6.2 text not yet amended | `crm_worker` and `crm_scheduler` |
| OQ-6 (managed PostgreSQL) | Open | Function owners and session connections |
| HLD 18 item 6 (email provider) | Open | `EmailSender` implementation; production email |
| FRD open question 4 (AI limits) | Open | Placeholder limits affect when scoring jobs hit `limit_reached` |
| PD-3 (erasure scope; data protection laws) | Open; go-live blocker | Data in import and export files and emails sent through the provider |
| OQ-4 (import and export metadata retention) | Open | Whether a job deletes old `imports` and `exports` rows |
| Backend implementation | Not started for jobs | No `jobs` migration and no worker code exist yet |

## 5.26 Implementation Readiness

| Area | Readiness | Blocked by |
|---|---|---|
| Queue functions (claim, complete, fail, extend, enqueue) | Ready once the contracts are approved | G5-4 |
| Runner, heartbeat, registry, contexts | Ready once the Section 1 refinements are approved | R-20, R-21, R-22 (G5-2, G5-3) |
| Scheduler | Ready, except the identity purge | G5-1; Section 8 session connection |
| `leads.score` | Design ready | R-20; G5-5 for AI-52; Section 6 prompts and schemas |
| `email.send` | Not ready | Section 4 approval; email provider (HLD 18 item 6); G7-2 paths |
| `dataio.import`, `dataio.export` | Design ready | R-20; G5-11 (optional); file storage choice (G5-10) for deployment |
| Maintenance jobs | Ready | G5-16 for retention batching |
| Platform jobs | Ready, except the identity purge | G5-1 |
| Operator controls and queue metrics | Not ready | G5-6, G5-7 |
| Health page job counts | Needs a definition | G5-8 |

**Assessment.** The queue core (5.4 to 5.11) can be implemented as soon as G5-4 and R-20 to R-22 are approved. Those are small changes that close gaps in approved text, and none of them changes product behaviour. The email path cannot start before Section 4 is approved. Production go-live additionally needs G5-6, G5-7 and G5-15, the email provider, the file storage decision and the open items PD-3 and OQ-6.

## 5.27 Self-Review

| Check | Result |
|---|---|
| Approved architecture kept: PostgreSQL queue, `SKIP LOCKED`, single scheduler, same image, module boundaries | Met (5.1.1, 5.2, D5-1) |
| `JobQueue`, `JobRunner`, `JobHandler` and scheduler interfaces respected | Met, with proposed refinements R-20 to R-23 recorded, not applied (5.13.5) |
| No Redis, Celery, RabbitMQ or other infrastructure | Met (D5-1, D5-2) |
| Organization isolation, forced RLS, roles and tenant context | Met (5.12, 5.14); every identity used is in Section 2.5.1 |
| No stale permissions | Met: context rebuilt per unit of work (5.13.3, D5-21) |
| Claude never touches PostgreSQL; no new AI write path | Met (5.15.6) |
| Approved decisions of Sections 1 to 3 unchanged | Met: every conflict is a gap (G5-1 to G5-16) or a proposed refinement (R-20 to R-23) |
| Section 4 and Section 7 treated as drafts | Met: named only as dependencies (5.1.2, 5.25.2) |
| No invented BRD or FRD requirement | Met: no new job type, notification, email purpose or product behaviour. The closure email of HLD 8.2 is recorded as G5-13, not designed. |
| Every unresolved issue has an ID, impact, options, a recommendation and a blocking statement | Met (5.23, 5.24) |
| Separate registers for decisions, questions, gaps, risks, tests and traceability | Met (5.22, 5.23, 5.24, 5.25.1, 5.20.3, 5.21) |
| Interfaces, data shapes, state and sequence diagrams | Met (5.3.2, 5.6.1, 5.4.2, 5.10.1, 5.14.3, 5.15.1, 5.16.1) |
| Failure scenarios and concurrency | Met (5.8, 5.9.4, 5.20.2) |
| No code, SQL execution, migration or database operation | Met: interfaces and proposed contracts only; nothing executed |
| No approval claimed | Met: status "Proposed" throughout |

## 5.28 Approval

**Section:** 5 – Background Jobs (v0.1, draft)  
**Status:** **Proposed – pending review by the Project Owner** (sole approving authority). Not approved. No decision in 5.22, answer in 5.23, resolution in 5.24 or refinement in 5.13.5 is in force until the Project Owner decides it.

| Role | Name | Decision | Date |
|---|---|---|---|
| Project Owner (sole approving authority) | – | Pending | – |

---

# 7. Frontend Architecture

**Section version:** 0.4 (draft)  
**Status:** **Proposed. Not approved.** Awaiting review by the Project Owner, the sole approving authority. Nothing in this section is in force until the Project Owner approves it. Every decision in it is a proposal (Section 7.18).  
**Scope:** the single-page application (SPA) of G1 Smart CRM. This covers:

- technology and folder structure;
- application shell and routing;
- design system;
- API client and error handling;
- server and client state;
- the authentication integration boundary;
- permission-aware rendering;
- forms and data tables;
- accessibility and responsive design;
- browser security, including the Content-Security-Policy that Section 3.10.2 assigns to this section;
- error, loading, empty and offline states;
- testing, performance and bundle size;
- build and deployment integration;
- traceability, decisions, open questions, risks and dependencies.

**Authority:** BRD v1.2, FRD v1.2, HLD v1.1 and LLD Sections 1 to 3 (approved, LLD v1.0) are authoritative.

- This section consumes the approved API contracts of Section 3. It defines no endpoint, request or response.
- Section 4 (authentication and session design) is a **draft and not approved**. Where this section depends on it, the dependency is stated, and nothing in Section 4 is treated as decided.

**Not in scope:**

- backend code;
- screen-by-screen designs of CRM modules (built module by module after approval);
- Nginx configuration, TLS, secret distribution and CI infrastructure (Section 8);
- AI prompt and output grammar (Section 6);
- job behaviour (Section 5).

**Baseline:** the UI Step 1 foundation in `frontend/` (Section 7.22). This section describes it as built and proposes how it grows; it does not change it.

**Sections 1 to 4 are not modified.** Changes this section needs in them, or in the BRD, FRD or HLD, are listed in Section 7.20.

## 7.0 Change Log

| Version | Date | Summary |
|---|---|---|
| 0.1 | 2026-12-12 | First draft for Project Owner review. Frontend architecture over the UI Step 1 foundation. Contents: principles FE1 to FE12; technology and module ownership; shell and routing; design system; API client and error mapping; state boundaries; the authentication integration boundary pending Section 4; permission-aware rendering; forms and tables; accessibility; CSP and browser storage; UI states; testing (T-UI-01 to T-UI-34); performance with a measured bundle analysis; build and deployment integration; traceability. Registers: decision register D7-1 to D7-26; open questions OQ7-1 to OQ7-12; gaps G7-1 to G7-7; risks RK7-1 to RK7-10. Also included: the investigation of the HydrateFallback test warning and the bundle-size warning, with proposed fixes (not applied). No approved section is changed. |
| 0.2 | 2026-12-12 | Corrections after the Project Owner's review of v0.1. (1) Organization membership: FRD open question 5 is open with a proposed answer and no recorded decision, so the single-organization behaviour is marked provisional (7.9.1; D7-27; G7-8; dependency in 7.21.2); no organization-switching API or screen is designed. (2) CSRF: the value lives only in the API-set, browser-managed `__Host-g1_csrf` cookie; the SPA reads it only to fill `X-CSRF-Token` and never copies it to storage or application state (FE4, 7.8.6, 7.12.2, D7-15, T-UI-18, T-UI-36). (3) Cross-tab principal change: detection, token gating, transition order and the minimum broadcast message set (new 7.8.7; 7.7.4, 7.8.2, 7.8.3, 7.8.5; D7-28; RK7-11; T-UI-35). The approved OQ3-11 answer is kept; no endpoint or server grace period is added. |
| 0.3 | 2026-12-12 | Same principal, new session. Every sign-in creates a new session (Section 2.5.4, AUTH-API-04), but no approved response identifies the session to the SPA, and the SPA reads neither `sid` nor the CSRF value for detection. 7.8.7 now lists the cases it detects and those it does not, adds a `signed-in` message, and runs the full transition on every known sign-in and on possibly missed messages. A `csrf_failed` logout is handled as a session change (D7-29). The gap is recorded as G7-9 and the decision needed as OQ7-13, with risk RK7-12 and test T-UI-37. T-UI-35 and D7-28 are adjusted, and 7.7.4, 7.8.3 and 7.8.5 are aligned. No endpoint, response field or server behaviour is added. |
| 0.4 | 2026-12-12 | Detection timing. A change of principal is detected when the tab receives the relevant message or makes its next refresh and checks the principal; detection is not immediate when messages are missed. An active tab that misses messages detects the change no later than its first request after its current access token expires: at most 15 minutes after the change (AUTH-06), plus the clock leeway that Section 4 proposes. Back-forward cache and resume handling are unchanged. The detection table, the residual case, 7.8.5, RK7-11 and T-UI-35 are aligned. No contract, endpoint or token reading is added. |

## 7.1 Design Principles

| # | Principle | Source |
|---|---|---|
| FE1 | **The API is the only authority.** The SPA never decides access, visibility or business rules. Hiding an action (UI-01) is a convenience. Every rule is enforced again by the API, and the SPA is correct only if the API refuses what it should. | HLD 5, 2.3; LLD 3.1 A3, `allowed_actions` note in 3.8.7 |
| FE2 | **Contracts come only from LLD Section 3.** Each endpoint function and schema in the SPA is copied from the 3.8 catalogue and names its endpoint ID. Nothing is invented or inferred. Unknown response fields are ignored. | LLD 3.2, 3.8 |
| FE3 | **Identity and organization come only from the session.** The SPA never sends an organization ID or an acting-user ID, never puts an organization in a URL, and never caches data across sessions. | LLD 3.1 A1, FRD VIS-01 |
| FE4 | **Tokens live in memory only.** Access, MFA and one-time tokens are held only in JavaScript memory. The SPA writes no token, personal data or CRM record to `localStorage`, `sessionStorage`, IndexedDB, the Cache API, a service worker or a cookie. The refresh and CSRF cookies are set by the API and managed by the browser (7.12.2). | HLD 10.1, ADR-08 |
| FE5 | **One origin, no third-party runtime.** Scripts, styles, fonts, images and API calls come from the application's own origin. No CDN, analytics or external widget is loaded at run time. | HLD 10.2, LLD 3.10.2, D3-40 |
| FE6 | **Untrusted text stays text.** CRM fields and AI output are rendered as text through React's escaping. HTML is never injected. AI text uses only the restricted formatting of AI-C10. | FRD AI-C10, HLD 9.7 layer 4 |
| FE7 | **Server state has one owner.** Data from the API lives only in the TanStack Query cache. It is not copied into component or global stores. | – |
| FE8 | **Errors are visible and traceable.** Every failure shows a plain-language message and, when the API sent one, the reference ID. | FRD UI-03, ERR-01 |
| FE9 | **Accessible by default.** WCAG 2.1 level AA is a build requirement, not a later pass. | BRD §7 Usability, FRD UI-07 |
| FE10 | **Feature modules are isolated.** A feature module uses another only through that module's public entry, mirroring the backend module boundaries. | HLD 2.4 |
| FE11 | **No write is repeated by the client.** Mutations are never retried or queued automatically, because v1 has no idempotency keys. | LLD 3.9.2, D3-34 |
| FE12 | **No mock data in the product.** Screens show only API data, or an honest empty, waiting or unavailable state. Test fixtures never ship in the bundle. | Project instruction (UI Step 1) |

## 7.2 Architecture and Technology Decisions

### 7.2.1 Architecture

The SPA is a client-rendered React application built into static files. It runs from the same origin as the API:

- **Production:** Nginx serves `dist/` and proxies `/api` (HLD 12.2).
- **Development:** the Vite development server proxies `/api` to the backend.

There is no server-side rendering and no Node.js process in the production topology.

```mermaid
flowchart LR
    subgraph Browser
      UI[Pages and feature components]
      RQ[TanStack Query cache]
      AC[API client: envelope, ERR-01, auth hook]
      AU[Session holder: access token in memory]
    end
    NG[Nginx: SPA files, CSP and headers, /api proxy]
    API[API service /api/v1]
    UI --> RQ --> AC
    AC --> AU
    AC -->|same origin| NG --> API
```

### 7.2.2 Technology

Status values:

- **Implemented** means present in UI Step 1.
- **Proposed** means not installed. It is added with the first feature that needs it, after approval of this section.

| Concern | Choice | Status | Reason |
|---|---|---|---|
| Language | TypeScript 6.0. The `strict` family is on, plus `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitOverride`, `noImplicitReturns`, `noPropertyAccessFromIndexSignature`, `noUnused*`, `noFallthroughCasesInSwitch`, `erasableSyntaxOnly` and `verbatimModuleSyntax`. | Implemented | FRD §19 consistency; type errors caught before review |
| UI library | React 19.3 | Implemented | HLD 3 (React + TypeScript) |
| Build | Vite 8 (Rolldown), output target `es2023`, no production source maps | Implemented | Fast builds; static output for Nginx; the BRD browser list supports ES2023 |
| Styling | Tailwind CSS 4.3 with design tokens in `src/index.css` | Implemented | Approved UI direction |
| Components | shadcn/ui source copied into `src/components/ui`, built on Radix primitives (`radix-ui`), with icons from `lucide-react` | Implemented (button, sheet) | Accessible primitives (focus trap, keyboard, ARIA) owned as source |
| Routing | React Router 8.5 data router (`createBrowserRouter`), library mode | Implemented | Nested layouts, error elements, lazy routes, `useBlocker` |
| Server state | TanStack Query 5 | Implemented (defaults only) | Caching, invalidation, polling (3.9.3), cancellation |
| Validation | Zod 4 | Implemented (transport schemas) | Runtime checks of API responses; form schemas |
| Forms | React Hook Form with `@hookform/resolvers` (Zod) | Proposed | Uncontrolled inputs; field errors (UI-02) |
| Client state | React state and context; Zustand only under the criterion in 7.7.3 | Proposed (Zustand not installed) | Most state is server state or URL state |
| Fonts | Inter variable, bundled locally (`@fontsource-variable/inter`) | Implemented | No third-party font host (FE5) |
| Unit and component tests | Vitest 5, Testing Library, jsdom | Implemented | – |
| End-to-end and accessibility tests | Playwright and axe-core | Proposed | Real browsers (BRD browser list); CSP enforced; WCAG checks |
| Lint and format | ESLint 10 `strictTypeChecked` and `stylisticTypeChecked`, react-hooks, react-refresh, zero warnings; Prettier with Tailwind class sorting | Implemented | – |
| Accessibility lint | `eslint-plugin-jsx-a11y` | **Not available**: it supports ESLint ≤ 9 | Interim controls in 7.11.4 |
| Dates, numbers and money | `Intl.DateTimeFormat` and `Intl.NumberFormat`; no date or money library | Proposed | The time zone comes from `MeView.timezone`; money stays a decimal string (7.6.5) |
| Kanban drag and drop | Not chosen | OQ7-2 | Needs a keyboard alternative (7.11) |
| AI text rendering | An in-house restricted renderer | Proposed (D7-17) | AI-C10; the grammar depends on Section 6 (G7-4) |

**Not used:**

- server-side rendering or React Server Components;
- CSS-in-JS runtimes, because they inject styles and conflict with the CSP;
- global stores for server data;
- service workers;
- web storage for data;
- third-party analytics, error trackers, CDNs or font hosts;
- `EventSource`, which cannot send the bearer header (3.8.19).

## 7.3 Folder Structure and Module Ownership

### 7.3.1 Structure

```
frontend/
  index.html                 One same-origin module script; no inline script
  public/                    Static files copied as-is (favicon)
  src/
    main.tsx                 Entry: fonts, global CSS, StrictMode, <App/>
    index.css                Design tokens and base styles (7.5.2)
    app/                     Composition root: providers, route table, navigation registry, query client
    config/env.ts            Validated build-time environment (7.16.2)
    lib/                     Framework-free shared code
      api/                   Transport: contract.ts, errors.ts, client.ts (7.6)
      auth/                  Session holder and refresh coordination (7.8). Empty until Section 4 is approved.
      format/                Date, time, money and label helpers (proposed)
      utils.ts               cn() class helper
    components/
      ui/                    shadcn/ui primitives, owned source (7.5.3)
      layout/                AppShell, SidebarNav, PageHeader, PageContainer, ...
      feedback/              StatusPanel and the error, empty and loading states (7.13)
      data/                  DataTable, Pagination, FilterBar, RecordLink, Money, DateTime (proposed)
      forms/                 FormField and form error summary (proposed)
      ai/                    AiGenerated label, AiText renderer (proposed)
    features/<module>/       One folder per backend module (7.3.2), added when the module is built
      api.ts                 Endpoint functions, schemas, query keys (copied from LLD 3.8)
      labels.ts              Display labels for enumeration values (LLD 3.1 A10)
      routes.tsx             The module's lazy route objects
      components/            Module screens and components
      index.ts               Public entry for other modules
    pages/                   Cross-cutting pages: ScreenStatusPage, NotFoundPage, RouteErrorPage
    test/                    Test setup and test utilities (never imported by src)
```

### 7.3.2 Feature modules and ownership

Feature modules follow the backend modules of HLD 2.4, so an FRD requirement, an endpoint and a screen have one owner.

| Frontend module | Backend module (HLD 2.4) | Screens (FRD §17.1) | API (LLD 3.8) |
|---|---|---|---|
| `features/auth` | identity | Sign up, log in, MFA, verify email, forgot and reset password, accept invitation, confirm email change | 3.8.1 |
| `features/profile` | identity, organization | Profile | 3.8.1 (AUTH-API-11), 3.8.2 |
| `features/organization` | organization | Settings: organization, users, teams, pipeline stages, AI settings and usage, close organization | 3.8.3 to 3.8.6 |
| `features/leads` | leads | Leads list, lead detail, lead conversion | 3.8.7 |
| `features/customers` | customers | Customers list and detail; contacts list and detail | 3.8.8, 3.8.9 |
| `features/sales` | sales | Opportunities list, pipeline (Kanban), opportunity detail | 3.8.10 |
| `features/work` | work | My tasks, tasks list; activities on record pages | 3.8.11, 3.8.12 |
| `features/reporting` | reporting | Dashboard, sales performance report | 3.8.13 |
| `features/notifications` | notifications | Notifications panel | 3.8.14 |
| `features/dataio` | dataio | Import wizard, exports | 3.8.15 |
| `features/audit` | audit | Audit trail (settings), record history | 3.8.16, LEAD-API-13 |
| `features/ai` | ai | Score panel, follow-up editor, assistant panel, AI log | 3.8.17 to 3.8.20 |
| `features/platform` | platform | Platform console (separate shell, 7.4.2) | 3.8.21 |

**Dependency rules** (enforced with ESLint `no-restricted-imports`, which needs no new dependency):

1. `lib/` and `components/` never import from `features/`, `pages/` or `app/`.
2. A feature imports another feature only through its `index.ts`, never its internal files.
3. `features/platform` imports no CRM feature, and no CRM feature imports `features/platform` (PLAT-06).
4. `components/ui` contains no data fetching. Only feature components call queries and mutations.
5. Nothing under `src/` imports from `src/test/` or from a `*.test.*` file, so test fixtures can never ship (FE12).

`src/app/screens.ts` stays the navigation registry. When a module is built, its entry's route element changes from `ScreenStatusPage` to the module's lazy routes.

## 7.4 Application Shell and Routing

### 7.4.1 Router

- The data router is created once in `App` with `createBrowserRouter(routes, { basename })`. Tests reuse the same `routes` array with `createMemoryRouter`. Both are implemented.
- **Lazy routes.** Every feature route is a lazy route object (`lazy: () => import(...)`), so feature code is not in the entry chunk (7.15).
- **Initial-load fallback.** The root route gets a `HydrateFallback` element: an accessible full-page loading indicator. React Router renders it while the first route's lazy module or loader is pending (7.14.5).
- **Error elements.** Each layout route has an `errorElement`:
  - a render or loader error shows `RouteErrorPage` with the reference ID (implemented at the root);
  - an API 404 inside a page shows the not-found state of 7.13.
- **Chunk load failures.** A lazy import that fails after a deployment, because the old chunk no longer exists, is caught by the error element. It offers a reload and does not show a generic error (7.16.4).
- **Loaders and queries.** Loaders are used only to gate a route (session present, 7.8) and to start prefetching with `queryClient.ensureQueryData`. Components read data with TanStack Query. Loaders never hold data outside the query cache (FE7).

### 7.4.2 Shells

| Shell | Paths | Contents | Status |
|---|---|---|---|
| Public layout | Account flows (7.4.3) | Centred card, brand, no navigation | Proposed; blocked by Section 4 |
| Organization workspace (`AppShell`) | `/dashboard`, `/leads`, … (`SCREENS`) | Navy sidebar from `lg`; menu sheet below `lg`; top bar with search (UI-04), notifications (NOTIF-01), assistant (AI-30) and user menu | Implemented as foundation, without the top-bar items, which need a session |
| Platform console | `/platform/...` | Separate layout and navigation; never renders CRM routes | Proposed; blocked by Section 4 (Super Admin MFA) |

**Shell selection** follows the principal kind of the session (7.8.5):

- An organization user who opens `/platform/...` sees the not-found page, and a Super Admin who opens a CRM path sees the same. The API refuses both anyway (PLAT-06, 3.4).
- The organization status shown in the shell comes from `OrganizationSummary.status`. While the organization is `closing`, only Org Admins can sign in (ORG-20). The shell then shows a closure banner and links to the closure export.

### 7.4.3 Frontend routes

Frontend routes are SPA paths, not API paths. The account-flow paths are proposed here because the emails of Sections 4 and 5 must link to them (G7-2).

| Path | Screen | Notes |
|---|---|---|
| `/` | Redirect to `/dashboard` | Implemented |
| `/dashboard`, `/leads`, `/customers`, `/contacts`, `/opportunities`, `/tasks`, `/reports`, `/imports`, `/settings`, `/profile` | Workspace screens | Implemented as status pages (UI Step 1) |
| `/leads/:id`, `/customers/:id`, `/contacts/:id`, `/opportunities/:id` | Record detail | A path ID that is not a UUID shows the not-found state without calling the API. The API answers 404 for the same input (3.2, D3-5). |
| `/opportunities/pipeline` | Kanban | OQ7-2 |
| `/settings/{organization,users,teams,stages,ai,ai-usage,ai-log,audit,closure}` | Settings pages | Org Admin |
| `/signup`, `/login`, `/forgot-password` | Account flows | Public |
| `/verify-email`, `/reset-password`, `/accept-invitation`, `/confirm-email-change` | Email link targets | The token is in the fragment `#token=…` (3.8.1) |
| `/platform`, `/platform/organizations`, `/platform/organizations/:id`, `/platform/health`, `/platform/audit`, `/platform/settings` | Platform console | Super Admin |
| `*` | Not found | Implemented |

**Reserved paths.** The SPA defines no route under `/api`, `/assets`, `/healthz` or `/readyz`. Nginx routes those (7.16.3).

### 7.4.4 URL state

- List state is kept in search parameters, so the back button and shared links work:
  - page, page size and sort;
  - enumeration filters, ID filters and date ranges.
- Multi-value filters repeat the parameter, as in the API (3.6).
- **`q` is never written to the SPA URL** (D7-12). It may hold an email address or phone number (3.10.4), and the address bar ends up in browser history and synchronised profiles. `q` lives in component state, and leaving the list clears it.
- Record IDs (UUIDs) may appear in SPA paths. No other personal data does (3.1 A9).

### 7.4.5 Navigation behaviour

- Each page renders one `h1`, and its document title is set with the React 19 `<title>` element (implemented in `PageHeader`).
- After a client-side navigation, focus moves to the main content region. Focus is not moved on the first load. A polite live region announces the new page title (7.11).
- Scroll restoration uses the router's `ScrollRestoration`.
- Forms with unsaved changes block navigation with a confirmation (`useBlocker`, D7-24).
- Navigation entries are filtered by permission and by the AI switch (7.9). In UI Step 1 every entry is shown, because no session exists.

## 7.5 Component Hierarchy and Design System

### 7.5.1 Layers

```mermaid
flowchart TB
    T[Design tokens: index.css] --> P[Primitives: components/ui]
    P --> C[Composites: layout, feedback, data, forms, ai]
    C --> F[Feature components: features/*/components]
    F --> R[Route pages]
```

| Layer | May | May not |
|---|---|---|
| Tokens | Define colour, radius, elevation and font | Contain component styles |
| Primitives (`components/ui`) | Wrap Radix with styling and variants | Fetch data; know CRM concepts |
| Composites | Combine primitives; take data as props | Call the API or TanStack Query |
| Feature components | Call queries and mutations; map API data to composites | Import another feature's internals |
| Pages | Compose feature components for a route | Contain business logic |

### 7.5.2 Tokens and visual rules

- **Tokens.** Tokens are CSS variables in `:root`, mapped to Tailwind utilities with `@theme inline` (implemented):
  - surfaces: background `#f5f7fb`, card `#ffffff`;
  - sidebar: navy `#0b1630`;
  - primary `#1d4ed8`;
  - muted text `#556070`;
  - destructive `#b91c1c`;
  - ring `#3b82f6`;
  - two elevation levels and a 0.625 rem base radius.
- **Contrast.** Every text pair meets WCAG AA. The computed ratios are recorded in `index.css`, for example 6.38:1 for muted text on white and 6.20:1 for muted sidebar text. The focus ring is drawn at full opacity because 3.43:1 is the minimum non-text contrast available.
- **Recomputation.** Any token change recomputes the ratios. Proposed: a unit test computes them from the token values (T-UI-25).
- **Theme.** Light theme only, as approved. There is no dark theme in v1.
- **Spacing and type.** Spacing uses Tailwind's 4 px scale. Page padding is 16, 24 or 40 px by breakpoint. The type scale is `text-xs` to `text-2xl`, and there is one `h1` per page.
- **Icons.** Icons come from `lucide-react`. They are decorative (`aria-hidden`) next to a visible text label. An icon-only button has an `aria-label`.
- **Motion.** Motion is limited to opacity and position transitions under 300 ms. Under `prefers-reduced-motion`, animations and transitions are effectively removed (implemented).

### 7.5.3 Primitives (shadcn/ui)

- Primitives are added with the shadcn CLI and committed as source. Each addition is reviewed for three things:
  - the `cn` import is `@/lib/utils`, because the CLI once rewrote it to an unrelated npm package `cn`, which was removed in UI Step 1;
  - focus rings are opaque;
  - no new runtime dependency has been added without review.
- The `react-refresh/only-export-components` rule is relaxed for `components/ui` only.

### 7.5.4 Required composites

These implement requirements, so every feature must use them instead of local variants.

| Composite | Behaviour | Requirement |
|---|---|---|
| `RecordLink` | Shows `label`. It is a link only when `visible` is true. When `visible` is false it is plain text, and when `label` is null as well it reads "Record not available". It marks archived records. | VIS-09, NOTIF-03, D3-26 |
| `UserName` | Renders `UserRef.full_name`, or "Unassigned" for a null owner | LEAD-04 |
| `Money` | Formats the decimal string with the organization currency; never converts to a number (7.6.5) | 3.3.3, FRD §3.1 |
| `DateTime`, `DateOnly` | Formats in `MeView.timezone`. Dates (`YYYY-MM-DD`) are shown without time-zone shifting. | FRD 1.4, D1 |
| `AiGenerated` | The "AI-generated" label on every AI output | AI-C7 |
| `AiText` | The restricted renderer of 7.12.5 | AI-C10 |
| `ErrorState`, `ReferenceId` | Plain message and the reference ID, which can be copied | UI-03, ERR-01 |
| `StaleRecordDialog` | Shows the FRD text "This record was updated by someone else – reload to see the changes", with a Reload action | UI-06 |
| `DuplicateWarning` | Lists `visible_matches` as `RecordLink`s and shows only the count for `hidden_match_count`; the user may continue | LEAD-07, CUST-04, D9 |
| `ConfirmDialog` | Destructive actions. Erasure requires a second confirmation, and the request repeats the record ID (`confirm_record_id`). | AUD-20, D3-23 |
| `DataTable`, `Pagination`, `FilterBar` | Server-driven tables (7.10.3) | LEAD-05 |
| `FormField`, `FormErrorSummary` | Label, hint and field error with ARIA wiring; a summary that takes focus on submit | UI-02, UI-07 |
| `StatusPanel` | Centred state message (implemented) | – |

## 7.6 API Client Architecture and Error Handling

### 7.6.1 Layers

| Layer | Location | Responsibility | Status |
|---|---|---|---|
| Transport | `lib/api/client.ts` | Behaviour: <br>• base path `/api/v1` and same-origin `fetch`; <br>• `Accept: application/json`; a JSON body with its content type; <br>• `credentials: 'same-origin'`, `cache: 'no-store'`, `redirect: 'error'`. <br>Path checks: a path must start with `/`, must not repeat `/api/`, and must not contain `..`. <br>Query values: arrays repeat the parameter. <br>Validation: the success envelope, then `data` against the endpoint schema. <br>Errors: ERR-01 parsing into `ApiError`, with a fallback that keeps `X-Request-ID`. <br>Aborts are passed through. | Implemented |
| Auth hook | `lib/auth` plugged into the transport | Attach the bearer token from memory; handle 401 by refreshing (7.8) | Interface proposed; **not implemented until Section 4 is approved** |
| Endpoint functions | `features/<module>/api.ts` | One function per catalogue row, named and commented with its ID (for example `LEAD-API-01`). Each has typed parameters, the request body type and the response schema copied from 3.8. | Proposed |
| Query hooks | `features/<module>/` | Query keys, `useQuery` and `useMutation` wrappers, invalidation | Proposed |

The transport is created with an injectable `fetch` (`createApiClient(fetchFn)`), which is how tests run without a network or a mock library (7.14.3).

### 7.6.2 Response parsing rules

- **Envelope.** `data` is required, `warnings` is an array, and `meta` is present only on paged lists (3.3.2). Implemented.
- **Unknown fields.** Unknown response fields are ignored: the schemas are not strict (3.2).
- **Enumerations in responses** are parsed leniently (D7-4):
  - a value outside the known set is kept as its raw string and shown with an "Unknown value" label;
  - the response is not rejected.
  - Reason: 3.2 allows the API to add enumeration values after announcing them, and a whole screen must not fail on an additive change.
  - Enumerations in **requests** are strict.
- **Non-JSON or invalid bodies** become `client_unexpected_response`, with the `X-Request-ID` header as the reference ID. Implemented.
- **Status codes.** A 204 is accepted only where the catalogue says 204, through `requestNoContent`. Implemented.

### 7.6.3 Error mapping

`ApiError` carries `status`, `code`, `details[]` and `referenceId`. Codes produced by the client (`client_network_error`, `client_unexpected_response`) are never confused with API codes. Implemented.

| API outcome (3.4) | SPA behaviour |
|---|---|
| 401 `authentication_required` | Session flow (7.8.4). Pending Section 4. |
| 401 `invalid_credentials`, `invalid_mfa` | One neutral form-level message. The field values are kept, except the password and the code. |
| 403 `permission_denied` | "You do not have permission to do this." The SPA refetches `MeView` and the record, because the role may have changed (VIS-11). The hidden actions then update. |
| 403 `ai_disabled` | Refetch the organization summary; AI controls disappear (ORG-09). |
| 403 `email_not_verified`, `account_inactive` | Specific sign-in messages, with a link to resend the verification where relevant (AUTH-02) |
| 403 `csrf_failed`, 401 `invalid_refresh` | Sign in again (Section 4 draft 4.12) |
| 404 `not_found` | The not-found state. Its text is the same whether the record does not exist or is not visible (VIS-08). |
| 409 `stale_record` | `StaleRecordDialog` (UI-06) |
| 409 `context_changed` | "Your access changed while this was being prepared. Try again." (D3-43) |
| 409 other `conflict` codes | A message per code, for example `record_read_only` or `last_org_admin` |
| 413, 415 | File messages in the import wizard (IMP-01) |
| 422 `validation_failed` | Field errors from `details[]` (7.10.2). Details that match no field go into the form summary. |
| 422 `invalid_token` | The link is invalid or expired; offer to request a new one |
| 422 `captcha_failed` | Ask the user to complete the check again |
| 429 `rate_limited` | Show the wait from `Retry-After`. Never retried automatically. |
| 429 `ai_limit_reached` | "Limit reached" (AI-51) |
| 502 `ai_invalid_response`, `ai_refused`; 503 `ai_unavailable` | AI error message with a Retry button where the FRD allows it (AI-07); the rest of the screen keeps working (AI-C5) |
| 503 `external_service`, 500 `internal_error` | Generic message with the reference ID |
| `client_network_error` | Offline or unreachable state (7.13.4) |
| `client_unexpected_response` | Generic message with the `X-Request-ID` value |

**Messages.**

- The UI owns its texts for the codes above.
- For any other code it shows the API's `message`. That is a fixed text per code that never echoes input (3.4), so it is safe to display.
- Stack traces and raw error objects are never shown (ERR-02). `RouteErrorPage` shows neither, which is tested.

### 7.6.4 Special transports

| Case | Design | Source |
|---|---|---|
| Assistant stream (AIAS-API-01) | Read with `fetch` and the response body's `ReadableStream`, through a small `text/event-stream` parser. Each `data:` line is validated against the event schema. The parser stops at `done` or `error`. Leaving the panel or cancelling aborts the request, and the server settles usage (3.8.19). Before the stream opens, errors use the normal mapping. | 3.8.19, D3-32, HLD 4.5 |
| CSV upload (IMP-API-01) | `FormData` with `file` and `record_type`. The client sets no `Content-Type` header, so the browser sets the multipart boundary. Size and extension are checked before upload for feedback only; the API still decides. | 3.3.1, IMP-01 |
| Report CSV (DASH-API-03) | `fetch` with the bearer header. The response becomes a `Blob`, which is saved through a temporary object URL that is revoked straight away. It cannot be a plain link, because the bearer header is required. | 3.8.13 |
| Signed links (IMP-API-04, EXP-API-03) | The SPA navigates to `url` only when `new URL(url, location.origin).origin === location.origin`. Otherwise it shows an error. The URL format is not specified yet (G7-3). | HLD 6.6 |
| Long operations | Polling with TanStack Query `refetchInterval`: every 2 seconds for 2 minutes, then every 10 seconds. Polling stops at a terminal status and pauses while the tab is hidden. | 3.9.3 |

### 7.6.5 Data types

- **Timestamps** are kept exactly as received, as strings. `expected_updated_at` is sent back unchanged (D7-5).
  - Converting it to a JavaScript `Date` would truncate microseconds to milliseconds.
  - The exact comparison of 3.9.1 would then fail with `stale_record` on every save.
  - `Date` is used only for display.
- **Money** stays a decimal string that matches `^\d{1,12}(\.\d{1,2})?$` (D7-6).
  - Display: `Intl.NumberFormat` formats the string directly, without converting it to `Number`.
  - Input: the input is validated as text.
  - The SPA does no arithmetic on money. Totals come from the API (DASH-API-01).
- **Dates** (`YYYY-MM-DD`) are calendar dates in the user's time zone (D1). They are never built from `new Date()` in the browser's time zone; the SPA uses `MeView.timezone`.
- **IDs** are opaque strings. The SPA checks the UUID form only to skip a request that would return 404.

## 7.7 Server State and Client State

### 7.7.1 TanStack Query (server state)

**Defaults.** These are implemented:

- No retry for a 4xx `ApiError`. Other failures are retried at most twice.
- `staleTime` 30 seconds.
- Mutations are never retried (FE11).

These are proposed:

- refetch on window focus;
- `gcTime` 5 minutes;
- no persistence plugin, ever (FE4).

**Query keys** follow the pattern `[module, entity, kind, params]`, for example:

- `['leads', 'lead', 'list', {status, page, sort}]`;
- `['leads', 'lead', 'detail', id]`;
- `['session', 'me']`.

Each module's `api.ts` exports a key factory, so invalidation is precise.

**After a write:**

- The response (a `…View` with the new `updated_at`) replaces the detail entry with `setQueryData`.
- Affected lists are invalidated.
- Writes that change other modules' data invalidate those modules' keys through their public `index.ts`. For example, a conversion touches leads, customers, contacts and opportunities.

**Optimistic updates** are allowed only where a refusal is easy to undo and clearly shown:

- marking notifications as read;
- a Kanban card move, which is rolled back on 409 or 422 and shows the UI-06 dialog for `stale_record`.

No other write is optimistic.

**Cancellation.** Superseded requests are aborted through the `signal` TanStack Query passes, for example when search input changes or the user leaves a page.

### 7.7.2 Session-derived state

- `MeView` (ME-API-01) and the organization summary (ORG-API-01) are queries under `['session', …]`. They hold:
  - the user;
  - the time zone;
  - `permissions` (UI-01);
  - the currency;
  - `ai_enabled` (ORG-09);
  - the organization status.
- They are refetched:
  - on window focus;
  - after a 403;
  - after any write to the user's own profile.
- **The access token is not React or Query state.** It is held by the session holder in `lib/auth`, a small module-level store read through `useSyncExternalStore` (7.8). Pending Section 4.

### 7.7.3 Client state

| State | Where |
|---|---|
| Open dialogs, menus, sheet (implemented), form inputs | Component state |
| List page, size, sort and filters | URL search parameters (7.4.4) |
| Search text `q` | Component state |
| Assistant panel open, current conversation ID | React context in `AppShell` |
| Unsaved form data | React Hook Form state; never persisted |

**Zustand** is added only when state must be shared by components with no common parent below `AppShell`, updated frequently, and kept outside the URL, and a context would cause measurable re-render cost (D7-8). No such state is known for v1.

### 7.7.4 Cache isolation

- The query cache is cleared (`queryClient.clear()`) on sign-in, sign-out, a session ending (401 after refresh), any change of principal and any other session change a tab detects (7.8.7).
- On a change of principal the order is fixed (7.8.7): protected routes are unmounted first, then in-flight queries are cancelled, then the cache is cleared, and only then is the new principal's data fetched. A tab therefore never renders a previous principal's data, including after it receives, from its own refresh or from another tab, a token of another principal's session. A new session of the **same** principal cannot always be detected with the approved contracts; the cases are listed in 7.8.7 (G7-9).
- Each request records the session generation (7.8.7) in which it started. A result that arrives after the generation has changed is discarded and never written to the cache.
- Nothing is persisted, so closing the tab leaves no CRM data in the browser. API responses carry `Cache-Control: no-store` (3.7 item 8).

## 7.8 Authentication Integration Boundary (pending Section 4)

**Nothing in this subsection is implemented.** The current client sends no `Authorization` header. Every CRM screen stays a status page until the Project Owner approves Section 4.

### 7.8.1 What is approved and what is not

| Item | Source | Status |
|---|---|---|
| Access token in memory only; refresh token in an `HttpOnly` cookie | HLD 10.1, ADR-08, 3.5.1 | Approved |
| Bearer header on API calls | 3.5.1 | Approved |
| CSRF: readable cookie `__Host-g1_csrf`, sent as `X-CSRF-Token` on refresh and logout | 3.5.1, D3-11 | Approved |
| Page reload calls `POST /auth/refresh` | 3.5.1 | Approved |
| Refresh calls serialized within one tab | 3.9.2 | Approved |
| Tabs coordinate refresh in the SPA: one tab refreshes and shares the token, for example with `BroadcastChannel` and a Web Lock; no server grace period | OQ3-11 | Approved answer |
| One-time tokens arrive in the URL fragment `#token=…` and are posted in the body | 3.8.1 | Approved |
| A wrong current password is 422 `current_password_incorrect`, not 401 | D3-37 | Approved |
| "401 `authentication_required`: refresh once, retry once; `invalid_refresh` or a second 401: sign in again" | Section 4 draft 4.12 | **Proposed (not approved)** |
| Login, MFA, cookie behaviour, session lifetimes, Super Admin flows | Section 4 draft | **Proposed (not approved)** |
| How the SPA implements all of the above | This section, 7.8.2 to 7.8.6 | **Proposed** |

### 7.8.2 Session holder (interface only)

```ts
// lib/auth/session.ts: proposed interface; not implemented until Section 4 is approved.
export interface SessionHolder {
  /** Current access token, from memory only. */
  getAccessToken(): string | null
  /** Principal key of the current session (7.8.7), or null. Never derived from the token. */
  getPrincipalKey(): string | null
  /** Single-flight refresh within the tab, serialized across tabs (7.8.3). */
  refresh(): Promise<'refreshed' | 'signed_out'>
  /** POST /auth/logout with X-CSRF-Token, then clear memory, cache and other tabs. */
  signOut(): Promise<void>
  /** Called when the session ends for any reason. */
  subscribe(listener: (state: SessionState) => void): () => void
}
```

The transport's auth hook asks the holder for the token before each request. It hands 401 responses to the holder. Nothing else in the SPA touches tokens or cookies.

### 7.8.3 Refresh coordination (implements OQ3-11)

1. **Within a tab:** one refresh promise is shared by every request that needs it (single flight). The refreshed token is released to waiting requests only after the principal check of 7.8.7.
2. **Across tabs:** each refresh runs inside an exclusive Web Lock (`navigator.locks.request('g1crm-refresh', …)`).
   - The refresh cookie is shared, and each rotation replaces it before the response resolves. Refreshes that run one after another therefore never present a spent token.
   - Serializing them is enough to avoid the AUTH-06 reuse revocation (Section 4 draft C-4, T-AUTH-33).
3. **Sharing:** after a refresh, the tab posts the new access token and its expiry on a `BroadcastChannel`.
   - A tab waiting for the lock uses that token if it arrived after the waiting tab's own request started, and skips its own refresh.
   - The channel is same-origin and in memory, so the token still never reaches storage.
   - The message also carries the principal key of 7.8.7. A tab adopts a token shared after a refresh only when the key equals its own. Otherwise, and for every token shared after a sign-in, it runs the transition of 7.8.7.
4. **Sign-out** is also broadcast. Every tab clears its token and query cache and shows the sign-in screen. The messages and their permitted contents are listed in 7.8.7.
5. **Browser support.** Web Locks and `BroadcastChannel` are available in the current two versions of Chrome, Edge, Firefox and Safari (BRD §7 Usability).
6. **Proactive refresh** before expiry (for example at 80 % of `expires_in`, only while the tab is visible) is OQ7-5. The reactive path above is always present.

### 7.8.4 Request and 401 handling

```mermaid
sequenceDiagram
    participant C as Component
    participant T as Transport
    participant H as Session holder
    participant API as API
    C->>T: request
    T->>H: getAccessToken()
    T->>API: call with Bearer
    API-->>T: 401 authentication_required
    T->>H: refresh() (single flight, Web Lock)
    H->>API: POST /auth/refresh + X-CSRF-Token
    alt refreshed
        API-->>H: 200 access_token
        T->>API: retry once
        API-->>T: response
        T-->>C: result or error
    else invalid_refresh, csrf_failed or second 401
        H-->>T: signed_out
        T-->>C: session ended (cache cleared, sign-in screen)
    end
```

- Writes are retried after a refresh only when the first attempt was refused at authentication (401). The API refuses authentication before doing any work (3.4 order of checks), so the retry cannot apply a write twice.
- After a session ends, the sign-in screen keeps the current path as a return path. The path is validated as a same-app relative path: it starts with `/` and not with `//`.

### 7.8.5 Account flows (screens blocked by Section 4)

- **Fragment tokens.** On `/verify-email`, `/reset-password`, `/accept-invitation` and `/confirm-email-change`, the SPA reads `#token=` once. It removes the fragment from the address bar with `history.replaceState` before rendering the page (D7-11), and keeps the token in memory until it is posted.
- **Passwords.** Password fields use the `autocomplete` values `current-password` and `new-password`, so password managers work. Passwords are never kept after submit.
- **Password policy hint.** The hint shows the approved rule only: at least 10 characters, a letter and a number (AUTH-03). Section 4's normalization proposal (D4-4) is not assumed.
- **Super Admin MFA.** The MFA token (Section 4 draft) is kept in memory between the password and code steps. A reload discards it, so the user starts again.
- **Principal kind.** The login response says whether the principal is an organization user or a Super Admin (AUTH-API-04). The SPA opens the matching shell (7.4.2). Section 4's draft says one browser holds one session of either kind (4.8). If another tab signs in, as the other kind, as another user or as the same user, the shared refresh cookie then belongs to that new session, so this tab's next refresh would return a token of the new session. A change of principal is detected when the tab receives the relevant session message or makes its next refresh and checks the principal. This is not immediate if the tab misses messages; 7.8.7 gives the maximum delay. The tab then switches as 7.8.7 describes, without rendering its cached data with the new token. A new session of the same principal is detected only in the cases that 7.8.7 lists (G7-9).
- **CAPTCHA.** Signup, resend verification and forgot password need a CAPTCHA (AUTH-01b). The provider is not chosen. Its effect on the CSP is gap G7-1.

### 7.8.6 What the SPA never does

- It never stores a token or a password anywhere but JavaScript memory.
- It never copies the CSRF value. The value lives only in the readable `__Host-g1_csrf` cookie, which the API sets and the browser manages (3.5.1, D3-11). The session holder reads that cookie only while it builds a `POST /auth/refresh` or `POST /auth/logout` request, puts the value in the `X-CSRF-Token` header, and keeps no copy after that request: not in `localStorage`, `sessionStorage`, IndexedDB, the Cache API, React or TanStack Query state, a module variable, a `BroadcastChannel` message or a log. The SPA never writes, renews or deletes the cookie; only the API does (7.12.2).
- It never reads the refresh cookie, which is `HttpOnly`.
- It never decodes the access token to make decisions, including principal or session detection (7.8.7). The token holds no role or organization (3.5.1).
- It never sends an organization or user ID to identify itself (3.1 A1).

### 7.8.7 Principal and session changes across tabs

**Why it is needed.** The refresh cookie is shared by every tab of the browser (3.5.1). When any tab signs in, as the same user, another user or the other principal kind, the cookie then belongs to the new session. The next refresh in **any** tab returns an access token of that new session. The refresh response carries only `access_token` and `expires_in` (AUTH-API-06), so a tab cannot tell from the response alone whose token it received. This subsection makes sure that no tab renders data of one principal while it holds a token of another. It detects every change of principal, but not always immediately. A tab detects the change when it receives the relevant message or when it makes its next refresh and checks the principal. A tab that misses messages detects the change at that refresh (see "Detection delay" below). It does **not** detect every new session of the same principal, because the approved contracts give the SPA no way to tell such sessions apart; see "Same principal, new session" below.

It refines the approved OQ3-11 answer (one tab refreshes and shares the new token; no server grace period) and uses only approved endpoints. It adds no endpoint, no server behaviour and no grace period. Like the rest of 7.8, it is not implemented until Section 4 is approved (D7-28).

**Terms.**

- *Principal key:* the principal kind and ID of the tab's current session, written `user:<id>` or `platform_user:<id>`. It is taken from `MeView.id` (ME-API-01) or `PlatformUserView.id` (PLAT-API-12), never by decoding the access token (7.8.6).
- *Principal key:* it identifies the principal, not the session. Two sessions of one principal have the same key.
- *Session generation:* a counter in the tab's memory, increased by one on every sign-in, sign-out, change of principal and other detected session change. It is never broadcast.

**Detection.** A tab detects a change when one of these happens:

1. **Message:** it receives a `token` message whose principal key differs from its own (a change of principal), or any `signed-in` message (a new session, whatever its principal key).
2. **Own refresh:** after every successful refresh, the tab calls the "me" endpoint of its current principal kind with the new token, before it releases the token to any waiting request. A different `id` is a change. A 403 `permission_denied` means the principal kind changed (PLAT-06); the tab then calls the other kind's "me" endpoint to learn the new principal. This check does not depend on messages, so it also covers a tab that missed one.
3. **Back-forward cache or resumed page:** the page is restored from the back-forward cache (`pageshow` with `persisted`), or the browser reports that a frozen page has resumed (the Page Lifecycle `resume` event, where supported). The tab may have missed messages, including a `signed-in` message. It treats this as a possible session change: it runs the transition below, then refreshes and runs check 2.
4. **Sign-out:** it receives a `signed-out` message, or its own refresh fails. It follows the sign-out path of 7.8.4.

**Gating.** Between a refresh and its check, the session holder is in the state `verifying`. `getAccessToken()` returns nothing, requests that need a token wait, and no query result is written. Waiting requests are released with the new token only after the check passes.

**Transition order on a change of principal or a detected session change.** The tab takes these steps in this order:

1. The session holder enters the state `switching` and stops handing out tokens.
2. The session gate at the top of the router replaces the protected route tree (the workspace or the platform shell) with a neutral full-page "Your session changed" loading state. It renders nothing from the query cache. Protected components are unmounted before the next step.
3. The session generation is increased. In-flight queries are cancelled (`queryClient.cancelQueries()`). Requests waiting for a token are rejected with a client "session changed" error and are not retried. Results of requests already sent, including mutations, are discarded when they arrive (7.7.4).
4. The query cache is cleared (`queryClient.clear()`). Other session-scoped memory is reset: the assistant panel context, unsaved form state, the stored return path and any MFA token.
5. The tab adopts the new token (from the message, or by refreshing under the Web Lock) and fetches the new principal's "me" view.
6. It navigates, replacing the history entry, to the home of the new principal's shell: `/dashboard` or `/platform`. It does not keep the previous path, which may name a record of the previous principal. When the principal key is unchanged, it stays on the current path instead, which names a record of the same principal; that data is fetched again.
7. The gate mounts the protected routes again for the new principal.

If step 5 finds no valid session, the tab follows the sign-out path of 7.8.4.

**Messages.** The `BroadcastChannel` named `g1crm-session` carries only these messages:

| Message | Payload | Sent when |
|---|---|---|
| `signed-in` | Message version, access token, its expiry time, principal key | A tab has signed in: AUTH-API-04 or AUTH-API-05 created a session |
| `token` | Message version, access token, its expiry time, principal key | A tab has refreshed and passed check 2 |
| `signed-out` | Message version | A tab has signed out, or has found that the session ended |

- Nothing else is broadcast: no name, email, role, permission, organization data, CRM record, query data, CSRF value, return path or URL.
- The principal ID in the key is already the `sub` claim of the access token that the approved OQ3-11 answer shares. The key adds no new data to the channel; it lets a receiving tab decide without an extra API call.
- A receiving tab always runs the transition for a `signed-in` message, even when the principal key equals its own, because every sign-in creates a new session. It adopts a `token` message without the transition only when the key equals its own.
- Each message is validated on receipt. Malformed messages are ignored. A well-formed message of a type or version this tab does not know (for example, from a newer SPA during a deployment) may report a sign-in. The tab therefore treats it as a possible session change: it does not adopt any token from it, and it runs the transition and refreshes under the Web Lock.
- The channel is same-origin and in memory; nothing reaches storage (7.12.2).

**Detection delay (residual case).**

- **When messages arrive.** A tab that receives the `signed-in` or `token` message detects a change of principal when it handles that message.
- **When messages are missed.** A tab can miss messages, for example while it is a throttled background tab or if delivery fails. Such a tab keeps using its own access token until a request is refused or the token expires. It then refreshes and runs check 2, and switches if the principal changed (RK7-11).
- **Maximum delay for an active tab.** An access token lives at most 15 minutes (AUTH-06). An active tab that misses messages therefore detects the change no later than its first API request after its current token expires. That is at most 15 minutes after the change, plus the clock leeway that Section 4 proposes for token expiry (10 seconds, D4-5).
- **An idle tab.** A tab that makes no request shows no newly fetched data. It detects the change at its next request.
- **During the delay.** The tab shows only its own principal's data, and it can fetch more of it with that principal's still-valid token. It never uses the new principal's token before check 2 passes, so it never shows the earlier principal's data under the new principal's token.
- **Faster paths are unchanged.** A back-forward cache restore, or a resume that the browser reports, runs the transition and check 2 at once (detection 3). Proactive refresh (OQ7-5), if adopted, would only shorten the delay.
- **Same principal.** If only the session changed, the tab may not detect it (below).

**Same principal, new session (G7-9, OQ7-13).** The following evidence comes from the approved contracts:

- **A sign-in always creates a new session.**
  - AUTH-API-04 "create[s] a session". The login sequence of Section 2.5.4 calls `auth.create_session`.
  - A successful login attempt creates at most one session (Section 2.3.2, `auth.login_attempts.consumed_at`). Each session has its own ID (`auth.sessions.id`, the access token's `sid`).
  - The Section 4 draft agrees: "one session per login" (4.13 C-15).
  - A same-user sign-in in another tab therefore never reuses the existing session.
- **Nothing approved says whether that sign-in ends the browser's earlier session.** The Section 4 draft says it does not: the new login replaces the browser's cookies, and the old session's access tokens stay valid until they expire (4.8). This is a draft, and it is not resolved here.
- **No approved response identifies the session to the SPA.** These responses carry no session identifier:
  - `LoginResult` (AUTH-API-04) and the AUTH-API-05 response;
  - the AUTH-API-06 response (`access_token`, `expires_in`);
  - `MeView` (ME-API-01) and `PlatformUserView` (PLAT-API-12).
- **The session ID appears only where the SPA may not use it.** It is in the token's `sid` claim, which the SPA does not read (7.8.6). The CSRF cookie value is derived from it (an HMAC of the session ID, 3.5.1), but the SPA reads that value only to fill `X-CSRF-Token` (7.8.6).

With the approved contracts, a tab therefore cannot tell two sessions of the same principal apart. Section 7 does not claim to detect every session change. The cases are:

| Case | Detected | How |
|---|---|---|
| A different principal: another user, or the other kind | Yes, but not always immediately | When the tab handles a message with a different key. Otherwise at check 2 on the tab's next refresh: for an active tab, at most 15 minutes after the change, plus leeway ("Detection delay"). A back-forward cache restore or a reported resume triggers check 2 at once. |
| The same principal signs in in this tab | Yes | The tab made the sign-in; the cache is cleared (7.7.4) |
| The same principal signs in in another tab, and this tab receives the `signed-in` message | Yes | Detection 1 |
| As above, but this tab missed the message, and the browser reports a back-forward cache restore or a resume | Yes, as a possible change | Detection 3 |
| As above, but this tab missed the message and the browser reports nothing | **No** | – |
| A sign-out and a new sign-in by the same principal elsewhere in the browser, while this tab missed both messages | **No** | – |
| A logout attempted from this tab while it still holds the earlier session's token | Yes, when the logout is refused | 403 `csrf_failed` (interim rule 3) |

**What an undetected case means.**

- The tab keeps showing the same principal's data, fetched under the earlier session.
- It never shows another principal's data, because every token change is still verified by check 2.
- Every request carries one token, and the API authorizes it against that token's session (3.5.2).
- The tab uses the earlier session's access token until it expires (at most 15 minutes). Its next refresh then moves it to the new session without detecting the change.
- Data that the user expected a sign-out to remove can still be shown in that tab (RK7-12).

**Interim behaviour (D7-29), until OQ7-13 is decided:**

1. **Every known sign-in is a new session.** The signing-in tab clears its cache before rendering (7.7.4). Every tab that receives `signed-in` runs the full transition, even when the principal key is unchanged. Same-principal data is therefore never kept across a sign-in that a tab knows about.
2. **Possibly missed messages cause the same transition.** This applies to detection 3 and to unknown message types or versions.
3. **A refused logout is a detected session change.** A logout from a tab that still holds the earlier session's token is refused with 403 `csrf_failed`, because the CSRF value must match the session (3.5.1; Section 4 draft 4.6.7). The tab then:
   1. runs the transition;
   2. refreshes under the Web Lock and runs check 2;
   3. if the principal is unchanged, repeats the logout once with the new token, which signs out the browser's current session;
   4. if the principal differs, does not sign out that principal's session; it shows the new principal's shell with a "Your session changed" notice.

   If any of these steps fails, the tab clears its local state and shows the sign-in screen.
4. **No new data is broadcast and no token claim is read.** The messages stay as listed above. Cache isolation between principals and the transition order are unchanged.

**What would close the gap.** One Project Owner decision (OQ7-13), choosing one of:

- **(a) A change to the approved Section 3 contracts** that gives the SPA an opaque session reference, for example in the AUTH-API-04, AUTH-API-05 and AUTH-API-06 responses. It need not be the session ID itself. The SPA would compare references after every sign-in and refresh, and 7.8.6 would stay unchanged.
- **(b) A decision that the SPA may compare the whole CSRF cookie value, without parsing it, as a session marker.**
  - This needs no API change.
  - It relaxes the rule of 7.8.6 that the cookie is read only to fill `X-CSRF-Token`.
  - A change of the server's CSRF key would also change the value. That would cause a false detection, which is the safe direction.
- **(c) Acceptance of residual risk RK7-12** as stated.

A Section 4 decision on whether a new sign-in revokes the browser's earlier session (the 4.8 row) would shorten the time the earlier session's tokens stay valid. On its own, it would not let the SPA tell the sessions apart.

## 7.9 Organization Isolation and Permission-Aware Rendering

### 7.9.1 Isolation

- The organization is the session's organization. The SPA sends no organization identifier (3.1 A1). It has no organization selector and no organization-switching screen. No endpoint in Section 3 offers one, and none is designed here.
- **This behaviour is provisional (D7-27).** It rests on FRD §20.2 open question 5, "Can a user belong to more than one organization?".
  - The FRD lists it as an open question with the proposed answer "No in v1 (email is unique on the platform)". The FRD approval note says that open questions keep their proposed answers unless changed later.
  - FRD §3.2 ("A user belongs to one organization") and the platform-wide unique login email (`uq_credentials__email`, Section 2.3.2) are consistent with that answer.
  - No Project Owner decision on the question itself is recorded in the FRD or the LLD. This section therefore does not treat one organization per user as approved (G7-8).
  - If the Project Owner decides otherwise, membership and organization switching need FRD, Section 3 and Section 4 changes before any frontend design.
- The SPA never includes `organization_id` or other server-controlled fields in a request, because the API rejects them (3.1 A2). Form schemas omit them, and request types do not contain them.
- All visibility is the API's: lists, search, dashboards, notifications and assistant links contain only what the API returned.
- The SPA does not filter results itself and never infers that hidden records exist. The one exception is duplicate warnings, which show a count only (D9).
- Cache isolation follows 7.7.4.

### 7.9.2 Rendering rules (UI-01: hidden, not disabled)

| Control | Shown when | Source |
|---|---|---|
| Navigation entry: Reports | `permissions` includes `report.performance` | 3.5.4 |
| Navigation entry: Import; export buttons | `data.import`; `data.export` | 3.5.4 |
| Navigation entry: Settings; audit trail; AI log | `org.administer`; `audit.view` | 3.5.4 |
| "New" buttons on lists | `record.create` | 3.5.4 |
| Record actions (edit, assign, convert, archive, restore, erase, rescore, follow-up) | The action is in the record's `allowed_actions` | 3.8.7 and the other `…View` schemas |
| Bulk lead actions | Org Admin or Sales Manager role (LEAD-API-09) | 3.8.7 |
| Any AI control (score panel actions, follow-up, assistant) | `ai_enabled` is true and the AI permission or allowed action is present | ORG-09, 3.5.4 |
| Viewer | No write control is rendered; the exceptions of 3.5.4 (own profile, notifications, assistant and feedback) remain | BR-007, D3-12 |

- **Permission names** are used exactly as in 3.5.4. The SPA keeps one typed list of them. An unknown permission in `MeView` is ignored, and a missing one hides the control.
- **No permission data:** while `MeView` is loading or failed, permission-gated controls are not rendered.
- **Changes take effect quickly.** Permissions change on the API's next request (VIS-11). The SPA refetches `MeView` on focus and after any 403, so hidden actions follow within one interaction. A stale UI can at most show a control that the API then refuses.

### 7.9.3 Global search (UI-04, D3-6)

- The search runs only from 2 characters and accepts up to 100 (3.6). It runs 300 ms after typing stops.
- It calls the four list endpoints (leads, customers, contacts, opportunities) in parallel with `q` and `page_size=5`. Each response is shown in its own group, and nothing is merged across groups or re-ranked.
- A new keystroke aborts the previous calls.
- One failed group shows an error in that group only.
- `q` is never put in the SPA URL (7.4.4).

## 7.10 Forms, Validation and Data Tables

### 7.10.1 Forms

- **Library.** React Hook Form with a Zod resolver (proposed). One schema per form is built from the endpoint's request schema in 3.8 and the field rules of FRD §3 and Section 2.3.
- **Client checks are for feedback only.** The API validates everything again (FE1).
- **Field rules.** The rules reproduced in the browser are required fields, lengths, formats (email, IANA time zone, money pattern, UUIDs) and cross-field rules (for example "email or phone").
  - Rules that need stored data are left to the API: duplicates, visibility and transitions.
- **Lengths.**
  - Text is trimmed before length checks, because the API trims (3.3.3).
  - Lengths are counted in Unicode code points (`[...value].length`), which is how the API counts characters (D7-25). JavaScript's `length` counts UTF-16 units and would wrongly reject text with emoji or other non-BMP characters.
- **PATCH.** Only fields the user changed are sent (`PATCH` semantics, 3.3.3). Clearing a nullable field sends `null`. `expected_updated_at` is echoed exactly (7.6.5).
- **Submission.** While a mutation is pending, the submit button is disabled and shows progress (D7-26). There are no idempotency keys (D3-34), so a double click must not create two records.
- **Duplicates.** Lead, contact and customer forms call the duplicate-check endpoint (LEAD-API-02, CUST-API-02) before saving. The result is shown with `DuplicateWarning`, and the user may continue (LEAD-07). Warnings returned on save are shown the same way.
- **Unsaved changes.** A dirty form blocks navigation with a confirmation (`useBlocker`), and the `beforeunload` prompt is used for tab close.
- **Follow-up editor.** The editor records an outcome only when the user explicitly chooses Save, Copy or Discard, never on close or unload (3.8.18). This depends on the open FC-3 decision (G7-7).
- **Money inputs** are text inputs with `inputmode="decimal"` (7.6.5).
- **Phone numbers** are free text. The API normalizes them with the organization's country (D6).

### 7.10.2 Validation errors (UI-02)

- **Mapping.** `details[].field` paths map to form fields:
  - `body.contact.email` becomes `contact.email`;
  - `query.*` maps to filter controls.
  - A detail that matches no field goes into the form summary.
- **Display.** Each error shows next to its field. The input gets `aria-invalid` and `aria-describedby`. On submit, focus moves to the error summary, which links to each field.
- **Detail codes** have UI texts, for example `email_or_phone_required` and `current_password_incorrect`. When a detail code has no text, the detail's `message` is shown (3.4).

### 7.10.3 Data tables

- **Server-driven.** Lists are paged by the API, with `page`, `page_size` (25, 50 or 100) and one `sort` field (3.6). The SPA never sorts or filters a page locally.
- **Build.** The table is a semantic `<table>`:
  - sortable headers are buttons with `aria-sort`;
  - a caption names the list;
  - the row count comes from `meta.total_items`.
- No table library is needed (D7-23). With at most 100 rows, no virtualization is needed either.
- **Empty pages.** A page past the end returns empty `data` with correct `meta` (3.6). The table shows "No results on this page" and a link to the last page.
- **Filters** use the endpoint's filter names. The values shown come from labels (LLD 3.1 A10), and the values sent are the database values.
- **Bulk selection** (LEAD-15, at most 100 leads) selects from the current page only (OQ7-8).
  - The result lists each lead's outcome from `BulkResult`.
  - Whether partial success is acceptable is the open D3-38 decision. The UI shows per-lead outcomes in either case.
- **Small screens.** Below the `md` breakpoint, rows are shown as stacked cards with the same actions. The table semantics remain for wider screens.
- **Kanban** (OPP pipeline, OQ7-2):
  - each card move sends `expected_updated_at`;
  - every drag must have a keyboard and screen-reader alternative, a "Move to stage" menu (WCAG 2.1.1);
  - a refused move rolls back with the UI-06 dialog or the error message.

## 7.11 Accessibility and Responsive Design

### 7.11.1 Standard

The standard is WCAG 2.1 level AA (BRD §7 Usability, FRD UI-07). The measures below are mandatory for every screen.

| Area | Measure | WCAG |
|---|---|---|
| Structure | Landmarks (`nav` "Main", `main`, `header`); one `h1`; headings in order; lists and tables with semantic elements | 1.3.1, 2.4.6 |
| Bypass | Skip link to `#main-content` (implemented) | 2.4.1 |
| Keyboard | Everything operable by keyboard; Radix primitives for dialogs, menus and sheets (focus trap, Escape, focus return); a Kanban keyboard alternative | 2.1.1, 2.1.2 |
| Focus | Visible, opaque focus ring (3.43:1 minimum); focus moved to `main` after navigation; focus moved to the first error on submit | 2.4.3, 2.4.7, 1.4.11 |
| Contrast | Ratios computed and recorded (7.5.2) | 1.4.3, 1.4.11 |
| Names | Every control has an accessible name; icon-only buttons use `aria-label`; the current page link has `aria-current="page"` (implemented) | 4.1.2, 2.4.4 |
| Forms | Labels, hints, errors tied with `aria-describedby`; an error summary | 3.3.1, 3.3.2, 3.3.3 |
| Status messages | Polite live regions for save results, scoring status, assistant progress, search result counts and polling outcomes. The assistant announces "answering" and then the validated answer as one block (D3-32), never fragments. | 4.1.3 |
| Reflow and zoom | No horizontal scrolling at 320 CSS px except data tables; usable at 200 % zoom; text spacing overrides do not clip content | 1.4.10, 1.4.4, 1.4.12 |
| Motion | `prefers-reduced-motion` honoured (implemented) | 2.3.3 (AAA, adopted) |
| Timing | Session refresh is silent. A forced sign-in keeps the return path. A warning before the 8-hour Super Admin session end is OQ7-10. | 2.2.1 |
| Language | `lang="en"` (implemented) | 3.1.1 |

### 7.11.2 Responsive design

- **Requirement.** FRD UI-05 and the BRD require desktop and tablet. The approved UI direction adds mobile, which this design supports as well (D7-21). No FRD change is needed, because mobile support adds to the requirement.
- **Breakpoints** (Tailwind defaults):

  | Range | Layout |
  |---|---|
  | Below 640 px (mobile) | Single column; menu sheet; tables as cards |
  | 640 to 1023 px (tablet) | Wider content; menu sheet |
  | 1024 px and above (desktop) | Fixed navy sidebar of 256 px (implemented) |
  | 1280 px | Maximum content width 1280 px (`max-w-7xl`, implemented) |

- The minimum supported width is 320 CSS px (WCAG 1.4.10).
- Touch targets are at least 40 by 40 CSS px.
- **Browsers:** the latest two versions of Chrome, Edge, Firefox and Safari (BRD §7). The `es2023` build target and the Web APIs used (Web Locks, `BroadcastChannel`, `Intl.NumberFormat` string formatting, `ReadableStream`) are within that range. The E2E browser matrix verifies them (7.14.4).

### 7.11.3 Testing accessibility

- **Component tests** query by role and accessible name, so a missing name fails the test. This is implemented for the shell: skip link, `aria-current`, and the named dialog.
- **E2E tests** run axe-core on every route in every shell, and a violation fails the build (proposed, T-UI-24).
- **Manual checks** are run before each release that changes a screen:
  - keyboard only;
  - NVDA with Firefox and Chrome;
  - VoiceOver with Safari, desktop and iPad;
  - 200 % zoom;
  - 320 px width.

### 7.11.4 Interim controls for the missing lint plugin

`eslint-plugin-jsx-a11y` does not support ESLint 10. Until it does:

- role-based queries in component tests;
- axe-core in E2E tests;
- a `no-restricted-syntax` rule against positive `tabIndex` and `autoFocus` (proposed);
- the manual checks above.

The plugin is added when it supports ESLint 10, or ESLint is held at 9 if the Project Owner prefers (OQ7-11 covers the related tooling).

## 7.12 Security, CSP, Browser Storage and Sensitive Data

### 7.12.1 Content-Security-Policy

LLD 3.10.2 assigns the CSP to this section, and HLD 10.2 sets its minimum: scripts and images from the application's own origin only, and no inline scripts. Nginx sends it as a response header on the SPA document (Section 8 configures it).

The proposed policy (D7-14):

```
default-src 'none';
script-src 'self';
style-src 'self' 'nonce-{per-response}';
img-src 'self';
font-src 'self';
connect-src 'self';
manifest-src 'self';
frame-src 'none';
frame-ancestors 'none';
form-action 'self';
base-uri 'none';
object-src 'none';
upgrade-insecure-requests
```

- **Scripts.** `script-src 'self'` with no `'unsafe-inline'` or `'unsafe-eval'`. The built `index.html` has one same-origin module script and no inline script (verified in UI Step 1).
- **Styles.** The built CSS is a same-origin file. Radix dialogs (the mobile menu sheet) lock scrolling through `react-remove-scroll`, which inserts a `<style>` element at run time. A policy without a nonce blocks it, and scroll locking then silently fails. The proposal:
  - Vite's `html.cspNonce` option writes a placeholder nonce into the built HTML and a `csp-nonce` meta tag.
  - Nginx replaces the placeholder per response (for example with `$request_id`, through `sub_filter`) and sends the same value in the header.
  - At start-up the SPA passes the nonce to `get-nonce` (`setNonce`), which `react-style-singleton` reads for the inserted element.
  - Style attributes set through the DOM style API, as React does, are not affected by `style-src`.
  - **To be verified in E2E with the policy enforced (T-UI-20).** If the nonce route is rejected, the alternative is `style-src 'self' 'unsafe-inline'`. It is weaker, but within HLD 10.2, which constrains only scripts and images. That choice needs Project Owner approval.
- **Images and fonts.** Self only. AI and CRM text never produces `<img>` (7.12.5). Icons are inline SVG elements created by React, which `img-src` does not govern.
- **Connections.** `connect-src 'self'` covers the API, the assistant stream and polling. No other origin is contacted.
- **Frames.** No frames, and the SPA cannot be framed (`frame-ancestors 'none'`).
- **Gap: CAPTCHA.** Most CAPTCHA widgets load the provider's script and frame, which `script-src 'self'` forbids. The provider choice must be reconciled with HLD 10.2 (G7-1, OQ7-1). The CSP is not weakened in advance.
- **Reporting.** No report endpoint exists in Section 3, so none is configured (G7-5, OQ7-6).
- **Trusted Types.** `require-trusted-types-for 'script'` is a candidate defence where browsers support it (OQ7-7). It is not part of the proposed policy until it is tested.

**Other headers on the SPA document** (Section 8 configures them):

- HSTS;
- `X-Content-Type-Options: nosniff`;
- `Referrer-Policy: no-referrer`, as on the API (3.10.2);
- `Permissions-Policy` denying camera, microphone, geolocation, payment and USB;
- `Cache-Control: no-cache` for `index.html` (7.16.3).

### 7.12.2 Browser storage

Two kinds of browser storage are distinguished:

- **Browser-managed cookies**, set by the API with `Set-Cookie`: the refresh cookie and the CSRF cookie of 3.5.1. The browser stores and sends them. The SPA does not create, change or delete them.
- **JavaScript-managed storage**, which the SPA itself would write: `localStorage`, `sessionStorage`, IndexedDB, the Cache API, service workers, and cookies written through `document.cookie`. The SPA uses none of these.

| Data | Where it lives | Never in |
|---|---|---|
| Access token, MFA token, one-time token from an email link | JavaScript memory (session holder, page state) | Web storage, IndexedDB, URL after load, logs |
| Refresh token | `HttpOnly` cookie, set by the API and managed by the browser | Readable by the SPA |
| CSRF token | The readable `__Host-g1_csrf` cookie, set by the API and managed by the browser (3.5.1, D3-11). The SPA reads it only when it sends `POST /auth/refresh` or `POST /auth/logout`, to fill `X-CSRF-Token`, and keeps no copy after that request (7.8.6). | Web storage, IndexedDB, the Cache API, application state (React, TanStack Query, module variables), `BroadcastChannel` messages, logs, URLs. The SPA never writes or deletes the cookie. |
| API data | TanStack Query memory cache, cleared on sign-out (7.7.4) | Persistent storage; service worker caches |
| UI preferences | None in v1 | – |

- `localStorage`, `sessionStorage`, IndexedDB, the Cache API and service workers are not used in v1 (D7-15).
- An ESLint `no-restricted-globals` / `no-restricted-properties` rule (proposed) stops accidental use, including writes to `document.cookie`. Reading `document.cookie` is allowed only in the session holder, for the CSRF value. Adding storage later requires a reviewed allow-list with no personal data.

### 7.12.3 Sensitive data handling

- **Console.** No personal data, tokens or response bodies are written to the console. The lint rule `no-console` already allows only `warn` and `error`, and those calls must not include request or response data.
- **Telemetry.** There are no third-party analytics, session replay or error-tracking services in v1 (D7-16). They would send CRM data to a third party, which needs the privacy review (PD-3), and client error reporting has no endpoint (G7-5).
- **URLs.** `q` is not put in SPA URLs (7.4.4). One-time tokens are removed from the address bar on load (7.8.5). The no-referrer policy prevents URL leakage to other sites.
- **Source maps** are not published in production (`build.sourcemap: false`, implemented). Generating private maps for decoding errors is OQ7-6.
- **Clipboard.** The Clipboard API is written only by an explicit user action, for example Copy on a follow-up draft (AI-27).

### 7.12.4 Rendering untrusted content

- **Text.** All CRM fields are rendered as React text children.
- **No HTML injection.** `dangerouslySetInnerHTML` is banned by an ESLint `no-restricted-syntax` rule (proposed). There is no exception for CRM or AI content.
- **External links.** The only one is the customer `website` field, which the database restricts to `^https?://` (Section 2.3). The SPA checks the scheme again before rendering a link. The link uses `rel="noopener noreferrer"` and `target="_blank"`, and its visible text is the URL.
- **Internal links** are built from `RecordLink` type and ID through a route map, never from text.
- **Redirects.** Open redirects are prevented by the return-path check of 7.8.4.

### 7.12.5 AI output (AI-C7, AI-C10, HLD 9.7 layer 4)

- **Renderer.** `AiText` is a small in-house renderer for the formatting AI-C10 allows (D7-17): paragraphs, lists and bold.
  - It parses text into React elements. It never produces HTML strings and never renders images or raw HTML.
  - The exact input grammar of assistant `content` is not specified in Section 3 (G7-4). Section 6 must define it, and the renderer follows that definition.
- **Links** in AI output come only from the answer's `record_links`, which the API validates (3.8.19). They are rendered through `RecordLink`. Any URL inside the text is shown as plain, non-clickable text.
- **Labelling.** Every AI output is labelled "AI-generated" (AI-C7). The score panel shows the AI-07 note.
- **Acceptance.** A lead whose notes contain a markdown image pointing to an external site does not make the browser load it (FRD §13.4 acceptance). This is tested in E2E with the CSP enforced and in a component test of `AiText` (T-UI-21).

## 7.13 Error, Loading, Empty and Offline States

### 7.13.1 Loading

| Level | Behaviour |
|---|---|
| Application start and lazy route load | `HydrateFallback` and route-level pending UI: a centred spinner with "Loading" text for screen readers |
| Page data | Skeletons with the final layout size, to avoid layout shift; `aria-busy` on the region |
| Actions | The button shows progress and is disabled while pending (7.10.1) |
| Long operations | The status from polling (3.9.3), with plain text: Scoring, Validating, Importing, Building export |
| Assistant | Progress events shown as "Thinking" or "Looking up …" with the tool name only, as the API sends (3.8.19) |

Loading indicators appear only after 300 ms, so fast responses do not flash.

### 7.13.2 Empty

The SPA cannot tell these cases apart from the API alone, so the texts stay neutral:

- **No records yet:** the text, plus a create action if `record.create` is present.
- **No results for these filters:** the text, plus "Clear filters".
- **Nothing visible:** for example a Viewer with team scope and no team (VIS-05). This uses the same neutral text as "no records". The SPA does not claim that records exist.

The UI Step 1 status pages are a fourth case, "not available yet". It is used only for screens that are not built.

### 7.13.3 Errors

- **Page queries.** A failed query shows `ErrorState` with the message, the reference ID and Retry. A 404 shows the not-found state.
- **Mutations.** A failed mutation keeps the user's input and shows the error next to the form or in the dialog.
- **Rendering.** A render failure in a route shows `RouteErrorPage` with the reference ID when the error is an `ApiError` (implemented, tested).
- **AI failures** stay inside the AI panel, and the rest of the page works (AI-C5).

### 7.13.4 Offline and unreachable

- `navigator.onLine` and the `online` and `offline` events drive a banner: "You are offline. Changes cannot be saved until the connection returns."
- **Queries.** TanStack Query's online manager pauses queries while offline and refetches when the connection returns.
- **Mutations** are never queued (FE11, D7-9). Mutations use `networkMode: 'always'`, so an offline save fails at once with `client_network_error` instead of waiting and running later. The user retries explicitly.
- **No offline mode.** The SPA does not work offline, because no data is stored (FE4).

### 7.13.5 Session and organization states

- **Session ended** (401 after refresh): every tab shows the sign-in screen with a neutral message. The return path is kept. Pending Section 4.
- **Organization suspended or closed, user deactivated:** the next request gets 401 (AUTH-10, VIS-11) and the same neutral sign-in message. Section 4's draft gives one 401 code for all causes (D4-22), so the SPA does not distinguish them.
- **Organization closing:** a banner for Org Admins with the closure due date and the export link (ORG-20, ORG-API-06).

## 7.14 Testing Strategy

### 7.14.1 Levels

| Level | Tool | Scope | Status |
|---|---|---|---|
| Unit | Vitest | Pure code: API client, error mapping, schemas, formatters, label maps, permission helpers, path checks | Implemented for the client and query defaults |
| Component | Vitest, Testing Library, jsdom | Components and pages with role queries; the router with `createMemoryRouter` and the shared `routes` | Implemented for the shell, routes and error page |
| Integration | Vitest with a fake `fetch` injected into `createApiClient` | A feature end to end inside the SPA: route, queries, mutations, error mapping, cache invalidation, using LLD 3.8 response shapes | Proposed (first module) |
| End to end | Playwright | The production build, served with the Nginx headers including the CSP. The browsers are Chromium, Firefox and WebKit, at desktop (1440), tablet (834) and mobile (390) sizes. CRM flows run against the backend in CI or staging with seeded data, once the backend exists. | Proposed |
| Accessibility | axe-core in Playwright; role queries | Every route in every shell | Proposed |

### 7.14.2 Rules

- **Queries.** Tests query by role and accessible name, never by CSS class or test ID, unless no accessible name can exist.
- **Fixtures.** Fixtures are built from the LLD 3.8 schemas in `src/test/` and never imported by application code (7.3.2 rule 5). They are test data, not product data (FE12).
- **Console output.** An unexpected `console.error` or `console.warn` fails the test (proposed in `src/test/setup.ts`, D7-19). Warnings such as the HydrateFallback warning (7.14.5) are then fixed instead of ignored. A test that expects an error, for example the route error tests, silences the console explicitly. The existing tests already do so.
- **Coverage.** The FRD sets 80 % line coverage for backend services only (§19). For the frontend, 80 % line coverage is proposed for `src/lib` and `features/*/api.ts`, measured with Vitest's V8 provider (OQ7-11).
- **CI order:** `format:check`, `lint`, `typecheck`, `test`, `build`, size budget (7.15.2 item 4), then E2E.

### 7.14.3 Why there is no mock server library

The transport takes a `fetch` function, so tests replace the network without Mock Service Worker. This needs no dependency. Tests also cannot accidentally intercept real traffic in development. MSW can be reconsidered if E2E needs network stubbing, which it should not, because E2E uses the real backend.

### 7.14.4 Frontend acceptance tests

These extend T-DB, T-API, T-ARCH and T-AUTH. **None of T-UI-07 to T-UI-37 has been run; they are the test design.** T-UI-01 to T-UI-06 correspond to tests that already pass in UI Step 1.

| # | Test | Expected | Requirement |
|---|---|---|---|
| T-UI-01 | Envelope parsing | `data`, `meta` and `warnings` returned; unknown fields ignored; a missing `data` refused | 3.2, 3.3.2 |
| T-UI-02 | ERR-01 parsing | Code, details and reference ID kept; a non-JSON error keeps `X-Request-ID` | ERR-01, UI-03 |
| T-UI-03 | Transport options | Same origin, `no-store`, `redirect: 'error'`, no `Authorization` before Section 4 | 3.7, 3.2, D3-40 |
| T-UI-04 | Route table | `/` redirects to the dashboard; unknown paths show not found; status pages contain no table | FE12 |
| T-UI-05 | Shell accessibility | Skip link target, `aria-current`, named mobile dialog that closes after navigation | UI-07 |
| T-UI-06 | Route error page | Reference ID shown; raw message and stack never shown | UI-03, ERR-02 |
| T-UI-07 | Lenient response enumerations | An unknown enumeration value renders with the fallback label; the page does not fail | 3.2, D7-4 |
| T-UI-08 | Timestamp echo | `expected_updated_at` with microseconds is sent back byte-for-byte | 3.9.1, D7-5 |
| T-UI-09 | Money | Decimal strings are formatted without conversion; invalid input is refused before submit | 3.3.3, D7-6 |
| T-UI-10 | Stale record | 409 `stale_record` shows the FRD text and Reload | UI-06 |
| T-UI-11 | Field errors | `details[].field` maps to the field; focus moves to the summary | UI-02 |
| T-UI-12 | Hidden actions | With and without each permission and allowed action, controls are absent, not disabled | UI-01 |
| T-UI-13 | 403 refresh | A 403 refetches `MeView`; controls update | VIS-11 |
| T-UI-14 | AI switch | With `ai_enabled` false, no AI control is rendered | ORG-09 |
| T-UI-15 | Not visible means not found | A 404 detail shows the same text as a missing record | VIS-08 |
| T-UI-16 | `RecordLink` | `visible: false` is not a link; `label: null` reads "Record not available" | VIS-09, NOTIF-03, D3-26 |
| T-UI-17 | Duplicate warning | Visible matches as links, hidden matches as a count only | LEAD-07, D9 |
| T-UI-18 | No storage | After sign-in and use, `localStorage`, `sessionStorage`, IndexedDB and the Cache API hold no token or CRM data, and the only cookie readable by script is the API-set CSRF cookie | HLD 10.1, FE4 |
| T-UI-19 | Fragment removal | After an email link opens, the address bar and history contain no token | 3.8.1, D7-11 |
| T-UI-20 | CSP enforced | All routes load and work with the 7.12.1 policy, with zero violations, including the mobile menu scroll lock | HLD 10.2, D7-14 |
| T-UI-21 | AI safe display | HTML, script, image markdown and external links in AI text render as text; no external request is made | AI-C10, §13.4 acceptance |
| T-UI-22 | Search URL | Searching never puts `q` in the SPA URL or history | 3.10.4, D7-12 |
| T-UI-23 | Cache cleared | Signing out and in as another user shows none of the first user's data | FE3, 7.7.4 |
| T-UI-24 | Accessibility scan | axe-core finds no violation on any route and viewport | UI-07 |
| T-UI-25 | Contrast | Token pairs meet the 7.5.2 ratios | UI-07 |
| T-UI-26 | Refresh single flight | Five concurrent 401s cause one refresh and five retries | 3.9.2 |
| T-UI-27 | Cross-tab refresh | Two tabs with an expired token refresh without session revocation | OQ3-11, T-AUTH-33 |
| T-UI-28 | Sign-out broadcast | Signing out in one tab signs out the others | 7.8.3 |
| T-UI-29 | Double submit | A double click on Save sends one request | D3-34, D7-26 |
| T-UI-30 | Offline save | An offline save fails immediately and is not sent later | FE11, D7-9 |
| T-UI-31 | Assistant stream | Events are parsed in order; `error` and `done` end the stream; leaving the panel aborts the request | 3.8.19 |
| T-UI-32 | Follow-up outcome | Closing the editor without a choice sends no outcome | 3.8.18 (FC-3 open) |
| T-UI-33 | Chunk load failure | A missing lazy chunk offers a reload | 7.16.4 |
| T-UI-34 | Responsive | Navigation, forms and lists work at 390, 834 and 1440 px and at 200 % zoom | UI-05, D7-21 |
| T-UI-35 | Cross-tab principal change: tab A is signed in as user X with cached lists open. Tab B signs in as user Y; separately, as a Super Admin; separately, again as X. Also with the channel disabled, so that tab A can detect a change only at its own refresh. | For Y and the Super Admin: with the channel, tab A switches when it handles the message. Without the channel, it switches at its first request after its access token expires, at most 15 minutes after the change, plus leeway; until then it shows only X's data under X's token. In both cases tab A shows the session-changed state, never renders X's cached data with the new token, clears its cache, and lands on the new principal's shell home. For X again, with the channel: tab A runs the same transition, clears its cache and stays on its current path (D7-29). For X again, without the channel: the change is not detected, as 7.8.7 states (G7-9). Requests waiting during the change are not retried. Every channel message contains only the fields listed in 7.8.7. | OQ3-11, FE3, D7-28, D7-29 |
| T-UI-36 | CSRF value handling: sign in, refresh and sign out; inspect requests, storage, channel messages and console output | The CSRF value appears only in the `X-CSRF-Token` header of the refresh and logout requests, never in web storage, IndexedDB, the Cache API, a channel message or a log; the SPA never writes `document.cookie` | 3.5.1, D3-11 |
| T-UI-37 | Same principal, new session: tab A is signed in as X with cached lists open; a new tab B opens `/login` and signs in as X. Repeat with tab A frozen and resumed, with tab A restored from the back-forward cache, and with a well-formed message of an unknown type. Then, with tab A holding the earlier session's token, sign out from tab A. | Tab A runs the transition and clears its cache in every case that 7.8.7 marks as detected. The logout either signs out the browser's current session (same principal) or switches with a notice (different principal). No token claim and no CSRF value is used for detection. | D7-29, G7-9 |

### 7.14.5 Investigation: HydrateFallback warning

**Observation.** Running the tests with full output prints `No 'HydrateFallback' element provided to render during initial hydration` once, from `src/pages/RouteErrorPage.test.tsx`. All 37 tests pass. The default reporter hides the message unless output is shown.

**Cause.**

- The test builds a memory router whose only route throws from a `loader`.
- When a data router starts with a loader that has not finished, React Router renders the route's `HydrateFallback` while it waits. With none defined, it warns.
- The production routes in `src/app/routes.tsx` have no loaders or lazy routes, so the application does not trigger the warning today. It will once lazy routes (7.15.3) or loaders (7.4.1) are added.

**Proposed fixes (not applied):**

1. **Test.** Throw from a component's render instead of a loader. This is the failure the current production routes can actually have. Alternatively, give the test route `HydrateFallback: () => null`. Either removes the warning without changing what the test checks: the reference ID is shown and the raw message is not.
2. **Application.** When the first lazy route or loader is added, give the root route a `HydrateFallback` (the start-up loading state of 7.13.1) in the same change.
3. **Guard.** Make unexpected console warnings fail tests (7.14.2), so the next warning of this kind cannot pass silently.

## 7.15 Performance, Lazy Loading and Bundle Size

### 7.15.1 Targets (proposed)

The BRD and FRD set no frontend performance numbers; the BRD's 500 ms p95 applies to API responses. The proposed targets (D7-18) are measured on the production build:

| Measure | Target |
|---|---|
| Initial JavaScript (entry and shared chunks needed by the first workspace route) | ≤ 200 kB gzip |
| Any lazy route chunk | ≤ 75 kB gzip |
| Largest Contentful Paint | ≤ 2.5 s, on a mid-range laptop with a throttled "Fast 4G" profile |
| Interaction to Next Paint | ≤ 200 ms |
| Cumulative Layout Shift | ≤ 0.1 |

### 7.15.2 Investigation: bundle-size warning

**Observation.** `npm run build` warns that one chunk is larger than 500 kB after minification. The chunk is `index-*.js` at 516.21 kB, 160 kB gzip. It is Vite's default `chunkSizeWarningLimit`, not an error.

**Measurement.** The build was repeated with source maps into a scratch directory, outside `frontend/`. Each minified byte was attributed to its source package through the map:

| Package | Minified size | Share |
|---|---|---|
| react-dom | 201.8 KiB | 40.1 % |
| react-router | 94.0 KiB | 18.7 % |
| zod | 76.5 KiB | 15.2 % |
| tailwind-merge | 28.8 KiB | 5.7 % |
| @tanstack/query-core | 24.2 KiB | 4.8 % |
| Application source (`src/`) | 15.9 KiB | 3.2 % |
| Radix primitives and `react-remove-scroll` (dialog, focus scope, dismissable layer, presence, slot, context, utils) | ≈ 30 KiB | ≈ 6 % |
| react, scheduler, lucide-react (2 icons per screen) | ≈ 18.5 KiB | ≈ 3.7 % |
| **Total** | **502.6 KiB** (516 kB) | |

**Cause.**

- Everything is in one chunk: there are no lazy routes and no vendor chunks yet.
- The application's own code is only 3 %. The libraries the foundation must have (React DOM, the router, Query, Zod) make up about 437 KiB.
- Route splitting alone will therefore not remove the warning while all vendor code stays in the entry chunk.
- Inter's seven `woff2` subsets are emitted as assets. The browser downloads only the subsets whose `unicode-range` matches the text shown (Latin for English UI text), so they do not affect the JavaScript size.

**Proposed fixes (not applied), in order:**

1. **Route-level lazy loading** for every feature route (7.4.1), with the root `HydrateFallback` (7.14.5). This keeps feature code out of the entry chunk as modules are added. Today's saving is small, because the features do not exist yet.
2. **Vendor chunk groups** through the Rolldown code-splitting options that the warning names (`build.rolldownOptions.output`):
   - React and React DOM;
   - the router;
   - TanStack Query;
   - Zod.
   Each chunk falls below 500 kB, so the warning disappears without raising the limit. Library chunks also stay cached across releases that change only application code. Total bytes do not change. The exact option names are verified against the installed Vite 8 when this is implemented.
3. **Zod footprint** (OQ7-3).
   - `zod/mini`, which ships with the installed zod 4.6.7, is tree-shakable. It would remove most of the 76.5 KiB.
   - Cost: a different, functional API from the form schemas.
   - Decide at the first feature, by measurement.
4. **Budgets in CI.** Add a `size` script with no new dependency: Node's `zlib` reads `dist/assets` and fails when 7.15.1 is exceeded. Only after the budget check exists, set `chunkSizeWarningLimit` to match it. **Raising the limit on its own is not a fix** and is not proposed.

### 7.15.3 Runtime performance

- **Lists** are at most 100 rows. No virtualization.
- **Search and polling.** Search is debounced (7.9.3). Polling pauses in hidden tabs (7.6.4).
- **Prefetching.** A record's detail query may be prefetched on hover or focus of its link (`queryClient.prefetchQuery`). This is optional and measured.
- **Memoization** is used only where profiling shows re-render cost. There is no global memoization policy.
- **Fonts.** Fonts use `font-display: swap` (the fontsource default). Preloading the Latin subset is evaluated against LCP (OQ7-12).

## 7.16 Build, Environment Configuration and Deployment Integration

### 7.16.1 Build

- **Commands.** `npm ci`, then `npm run build`, which runs `tsc -b && vite build`. The output in `dist/` is static files with content-hashed asset names. Implemented.
- **Node.** The required Node version is `>=22.12` (`engines`). CI pins one LTS version, chosen in Section 8.
- **Build once, deploy everywhere** (D7-20). The same `dist/` is promoted from staging to production. Nothing in it depends on the environment, because the API is always same-origin `/api/v1`.

### 7.16.2 Environment configuration

- `src/config/env.ts` validates Vite's built-in values (`MODE`, `DEV`, `PROD`, `BASE_URL`) at start-up (implemented).
- **No `VITE_` variable is defined**, and none may hold a secret, because everything in the bundle is public.
- **`G1CRM_DEV_API_PROXY_TARGET`** is read only by the development server's proxy (`loadEnv` with the `G1CRM_` prefix) and never reaches the bundle. Local `.env` files are git-ignored; `.env.example` documents the variable.
- **Local development cookies.** The approved cookie names use the `__Host-` and `__Secure-` prefixes (3.5.1), which require `Secure` cookies. Whether development browsers accept them over `http://127.0.0.1` must be verified. If they do not, Section 8 decides between local TLS and another development arrangement (OQ7-9). Production cookie rules are not relaxed.

### 7.16.3 Nginx integration (requirements for Section 8)

| Concern | Requirement |
|---|---|
| Client routes | `try_files $uri /index.html` for SPA paths only |
| API routes | `/api/` is proxied to the API and never falls back to `index.html` |
| Health probes | `/healthz` and `/readyz` are routed by Section 8, never to the SPA |
| Missing assets | `/assets/*` returns 404 for missing files, never `index.html`, so a stale chunk fails visibly (7.16.4) |
| Caching | `/assets/*`: `Cache-Control: public, max-age=31536000, immutable`. `index.html`: `no-cache`. |
| Compression | Static gzip, or Brotli if available |
| Headers | The CSP and the other headers of 7.12.1, with the per-response style nonce substituted into `index.html` |
| Releases | The previous release's `/assets` are kept for at least one release, so open tabs can still load their lazy chunks |
| Container | The Nginx image contains the built SPA; there is no separate frontend container (HLD 12.2). The build stage runs `npm ci` and `npm run build`. |

### 7.16.4 Release behaviour in open tabs

- An open tab keeps running the old version until reload.
- A lazy chunk that fails to load (T-UI-33) shows "A new version is available" with Reload.
- The API stays backward compatible within `/api/v1` (3.2), so an old tab keeps working until then.

## 7.17 Traceability

| Requirement | What it requires | Section 7 | Tests |
|---|---|---|---|
| BRD §7 Usability | Desktop and tablet, WCAG 2.1 AA, latest two browser versions | 7.11 | T-UI-05, 24, 25, 34 |
| BRD §7 Security | HTTPS; JWT rotation and revocation; no secrets in source | 7.8, 7.12, 7.16.2 | T-UI-18 to 20, 26 to 28 |
| BRD §8.11, FRD AI-C10, HLD 9.7 layer 4 | Safe AI display | 7.12.5 | T-UI-21 |
| FRD AI-C7, AI-07 | AI-generated label; score panel note | 7.5.4, 7.12.5 | T-UI-21 |
| FRD UI-01 | Hide actions the user may not perform | 7.9.2 | T-UI-12, 14 |
| FRD UI-02 | Field-level validation messages | 7.10.2 | T-UI-11 |
| FRD UI-03, ERR-01, ERR-02 | Plain messages with the reference ID; no internals | 7.6.3, 7.13.3 | T-UI-02, 06 |
| FRD UI-04, LLD D3-6 | Global search | 7.9.3 | T-UI-22 |
| FRD UI-05 | Responsive desktop and tablet; mobile added | 7.11.2 | T-UI-34 |
| FRD UI-06, LLD 3.9.1 | Stale record refused with a reload | 7.5.4, 7.6.5, 7.10 | T-UI-08, 10 |
| FRD UI-07 | WCAG 2.1 AA | 7.11 | T-UI-05, 24, 25 |
| FRD VIS-01, VIS-08 to 11; LLD 3.1 A1 to A3 | Isolation and visibility as returned by the API | 7.9 | T-UI-13, 15, 16, 23 |
| FRD LEAD-05, LEAD-07, LEAD-15; LLD 3.6 | Lists, duplicates, bulk actions | 7.10 | T-UI-17 |
| FRD NOTIF-01, NOTIF-03 | Bell and links that respect visibility | 7.4.2, 7.5.4 | T-UI-16 |
| FRD ORG-09, ORG-12 | AI switch hides AI; static AI data text (3.8.3) | 7.9.2, 7.3.2 | T-UI-14 |
| FRD AI-26, AI-27; LLD 3.8.18 | Follow-up save and outcome | 7.10.1 | T-UI-32 |
| FRD AI-30, AI-31, AI-38; LLD 3.8.19 | Assistant panel and stream | 7.6.4, 7.7.3 | T-UI-31 |
| FRD IMP-01, IMP-02; LLD 3.8.15, 3.9.3 | Upload and polling | 7.6.4 | – (module) |
| FRD AUTH-01 to 13 | Account flows | 7.8 (pending Section 4) | T-UI-19, 26 to 28 |
| HLD 10.1, ADR-08; LLD 3.5.1, D3-11 | Tokens and CSRF | 7.8, 7.8.6, 7.12.2 | T-UI-18, 36 |
| HLD 10.2; LLD 3.10.2 | CSP and same origin | 7.12.1, 7.2 | T-UI-03, 20 |
| HLD 12.2 | SPA served by Nginx; no frontend container | 7.16.3 | – (Section 8) |
| HLD 4.5; LLD D3-32 | Streaming, with the answer as one validated block | 7.6.4, 7.11.1 | T-UI-31 |
| LLD 3.2, 3.3 | Versioning, envelope, data types | 7.6.2, 7.6.5 | T-UI-01, 07 to 09 |
| LLD 3.9.2, D3-34 | No automatic write retry | 7.7.1, 7.10.1, 7.13.4 | T-UI-29, 30 |
| LLD 3.10.4, 3.1 A9 | No personal data in URLs | 7.4.4, 7.12.3 | T-UI-22 |
| LLD OQ3-11 (approved answer) | Tab coordination in the SPA | 7.8.3, 7.8.7 | T-UI-27, 35 |
| LLD 2.5.4, 3.5.1, 3.8.1 (AUTH-API-04 to 06) | A new session per sign-in; no session reference in the responses | 7.8.7 (same principal, new session), G7-9 | T-UI-35, 37 |
| FRD §20.2 open question 5 (proposed answer, no recorded decision) | One organization per user | 7.9.1 (provisional), G7-8 | – |
| LLD Section 4 draft 4.12, 4.6.6 (proposed) | 401 handling and refresh | 7.8.4 | T-UI-26 |
| HLD 17.2 ("WCAG in the frontend LLD") | Accessibility design | 7.11 | T-UI-24 |

## 7.18 Decision Register (proposed; none approved)

| # | Decision | Alternative | Reason | Status |
|---|---|---|---|---|
| D7-1 | Client-rendered SPA with the React Router data router in library mode; no SSR | React Router framework mode or another SSR framework | HLD 12.2 serves static files from Nginx and has no Node process; the CRM is behind sign-in, so SSR gives no SEO benefit | Proposed |
| D7-2 | Feature folders mirror the backend modules; public `index.ts`; boundaries enforced with `no-restricted-imports` | Folders by technical type only | One owner per requirement; mirrors HLD 2.4 | Proposed |
| D7-3 | One transport; one endpoint function per catalogue row, named by endpoint ID; Zod response schemas copied from 3.8 | Generated client from OpenAPI | OpenAPI does not exist yet (backend not built). A generator can replace the hand-written functions later if its output matches 3.8. | Proposed |
| D7-4 | Response enumerations parsed leniently, with a fallback label; request enumerations strict | Strict response parsing | 3.2 allows additive enumeration values | Proposed |
| D7-5 | Timestamps kept as strings; `expected_updated_at` echoed verbatim | Parse into `Date` | `Date` loses microseconds and breaks 3.9.1 | Proposed |
| D7-6 | Money kept as decimal strings; formatted without conversion; no client arithmetic | Convert to `Number` | 3.3.3: never a JSON number, no binary rounding | Proposed |
| D7-7 | All server state in TanStack Query; never persisted; cleared on every session change | Global store or a persisted cache | FE4, FE7; shared computers | Proposed |
| D7-8 | No Zustand until the criterion of 7.7.3 is met; the session holder is a module store | Zustand from the start | No current need; one dependency fewer | Proposed |
| D7-9 | Mutations never retried and never queued offline (`networkMode: 'always'`) | Default online pausing | No idempotency keys (D3-34); a delayed write could apply unexpectedly | Proposed |
| D7-10 | Cross-tab refresh serialized by a Web Lock, with the token and sign-out shared through `BroadcastChannel` | Lock only; broadcast only; server grace period | Implements the approved OQ3-11 answer; serialization alone prevents reuse, and broadcast avoids extra refreshes | Proposed (detail of an approved answer) |
| D7-11 | Fragment tokens removed from the address bar with `history.replaceState` before rendering | Leave the fragment | Keeps tokens out of history, bookmarks and screenshots | Proposed |
| D7-12 | List state in the URL, except `q` | Everything in the URL; nothing in the URL | Shareable lists without personal data in history (3.10.4) | Proposed |
| D7-13 | Rendering from `MeView.permissions`, record `allowed_actions` and `ai_enabled`; hidden, not disabled; `MeView` refetched on focus and after 403 | Role checks in the SPA | Uses the API's own computation; no duplicated rules | Proposed |
| D7-14 | The CSP of 7.12.1, with a per-response nonce for runtime `<style>` elements | `style-src 'unsafe-inline'`; no CSP | HLD 10.2; Radix scroll lock needs a style element | Proposed; needs E2E verification and Section 8 |
| D7-15 | No JavaScript-managed browser storage in v1: no web storage, IndexedDB, Cache API, service worker or cookie written by the SPA. The API's cookies are managed by the browser, and the SPA reads only the CSRF cookie, to fill `X-CSRF-Token` (7.12.2). | Storage for preferences or a cache | FE4; shared computers | Proposed |
| D7-16 | No third-party runtime services (analytics, error tracking, replay) in v1 | Add error tracking | Privacy review (PD-3) and CSP | Proposed |
| D7-17 | In-house restricted renderer for AI text; links only from `record_links` | A general markdown library with plugins disabled | The smallest attack surface; HLD 3 requires HTML and images disabled. The grammar comes from Section 6 (G7-4). | Proposed |
| D7-18 | Performance budgets (7.15.1); route lazy loading; vendor chunks; a CI size check; the warning limit not raised on its own | Raise `chunkSizeWarningLimit` | Fixes the cause, not the message | Proposed |
| D7-19 | Vitest and Testing Library (existing); Playwright and axe-core for E2E; fake `fetch` instead of MSW; unexpected console output fails tests | MSW; Cypress | No new runtime dependency; real browsers including WebKit | Proposed |
| D7-20 | Build once, deploy the same `dist/` everywhere | Per-environment builds | Nothing in the SPA depends on the environment | Proposed |
| D7-21 | Mobile layouts supported in addition to desktop and tablet | Desktop and tablet only | Approved UI direction; adds to UI-05 | Proposed |
| D7-22 | Global search: 2 to 100 characters, 300 ms debounce, superseded calls aborted, results grouped by type | Merged ranking | D3-6 (approved); no ranking contract exists | Proposed |
| D7-23 | In-house semantic `DataTable`; no table library | TanStack Table | Server-driven tables need little client logic | Proposed |
| D7-24 | Unsaved-changes guard (`useBlocker`, `beforeunload`); stale-record dialog with the FRD text | No guard | UI-06; prevents silent data loss | Proposed |
| D7-25 | Lengths counted in Unicode code points | `String.length` | Matches the API's character counting (3.3.3) | Proposed |
| D7-26 | Submit disabled while a mutation is pending | Allow resubmission | Double submits create duplicates (D3-34) | Proposed |
| D7-27 | The organization comes only from the session; no organization selector or switching screen | An organization switcher | Matches the proposed answer to FRD open question 5 and the approved contracts (3.1 A1). Provisional until the Project Owner decides that question (G7-8). | Proposed (provisional) |
| D7-28 | Cross-tab principal changes follow 7.8.7: the principal key from the "me" endpoints; a check after every refresh before the token is released; unmount, cancel, clear, then fetch and navigate, in that order; only `signed-in`, `token` and `signed-out` messages | Read `sub` or `sid` from the access token; rely on broadcasts alone | 7.8.6 forbids decisions from token contents; a refresh can cross sessions without any message; the fixed order prevents a render of the previous principal's cache | Proposed (detail of an approved answer) |
| D7-29 | Interim handling of same-principal session changes (7.8.7): every known sign-in is a new session in every tab; possibly missed or unknown messages cause the same transition; a `csrf_failed` logout is a detected session change; no claim to detect every session change | Keep the cache when the principal key is unchanged (v0.2); read `sid`, or use the CSRF value as a marker | The approved contracts cannot tell two sessions of one principal apart (G7-9); clearing is the safe direction | Proposed (interim, until OQ7-13) |

## 7.19 Open Questions

| # | Question | Proposed answer | Affects |
|---|---|---|---|
| OQ7-1 | Which CAPTCHA provider, and how is it reconciled with `script-src 'self'`? | Prefer a provider or mode that can be self-hosted or served through the application's origin. Otherwise the Project Owner decides a narrow CSP exception for that provider, limited to the account pages. | AUTH-01b, 7.12.1, G7-1 |
| OQ7-2 | Kanban drag and drop: a library (for example dnd-kit) or in-house? | Decide when the sales module is built. The keyboard "Move to stage" alternative is required either way. | 7.10.3 |
| OQ7-3 | `zod` or `zod/mini` for response validation? | Measure at the first feature. Keep `zod` unless the saving is needed to meet 7.15.1. | 7.15.2 |
| OQ7-4 | Formatting locale for numbers and dates: browser locale or fixed English? | The browser locale for formatting, English UI text, and always `MeView.timezone` for times | 7.5.4 |
| OQ7-5 | Refresh the access token before it expires, or only after a 401? | Both: a proactive refresh at 80 % of `expires_in` while the tab is visible, with the reactive path as the fallback. Needs Section 4. | 7.8.3 |
| OQ7-6 | Should CSP violation reports and client errors be collected, and where? | Not in v1. It needs a Section 3 endpoint or a privacy-reviewed service. Private source maps are kept by CI for decoding if it is added. | 7.12, G7-5 |
| OQ7-7 | Enforce Trusted Types where supported? | Evaluate after the first modules. Enable only if all supported browsers pass the E2E suite. | 7.12.1 |
| OQ7-8 | Bulk lead selection across pages? | The current page only (at most 100, the LEAD-15 limit) | 7.10.3 |
| OQ7-9 | How does local development handle `__Host-` and `__Secure-` cookies over HTTP? | Verify the browsers' behaviour on `127.0.0.1`. If they refuse the cookies, Section 8 provides local TLS. | 7.16.2 |
| OQ7-10 | Warn Super Admins before the 8-hour session ends? | Yes, 5 minutes before, with the return path kept. Depends on Section 4. | 7.11.1 |
| OQ7-11 | Frontend coverage gate and tool; accessibility lint plugin | 80 % lines on `src/lib` and `features/*/api.ts` with Vitest's V8 provider (a development dependency); add `eslint-plugin-jsx-a11y` when it supports ESLint 10 | 7.14.2, 7.11.4 |
| OQ7-12 | Ship all Inter subsets, or Latin only; preload it? | Keep all subsets (they are downloaded only when used); decide on preloading by LCP measurement | 7.15.3 |
| OQ7-13 | How should the SPA tell two sessions of the same principal apart? Every sign-in creates a new session, but no approved response identifies it (G7-9). | Options: (a) a Section 3 change that adds an opaque session reference to the sign-in and refresh responses; (b) allow the SPA to compare the whole CSRF cookie value as a session marker, which relaxes 7.8.6; (c) accept RK7-12. Proposed: (a), because it keeps 7.8.6 unchanged. D7-29 applies until the Project Owner decides. | 7.8.7, D7-29 |

## 7.20 Gaps and Proposed Refinements to Approved Documents (not applied)

| # | Where | Gap or inconsistency | Effect if not resolved | Proposed resolution | Decides |
|---|---|---|---|---|---|
| G7-1 | HLD 10.2 (scripts from own origin only) versus HLD 2.1, FRD AUTH-01b (CAPTCHA service) | A typical CAPTCHA widget needs the provider's script and frame origins | Signup, resend verification and forgot password cannot be built without weakening the CSP | Choose a provider compatible with `script-src 'self'`, or approve a narrow exception for account pages (OQ7-1) | Project Owner |
| G7-2 | LLD 3.8.1 (tokens in the fragment) and the Section 4 and 5 email jobs | No document defines the SPA paths or the public base URL that emailed links use | Email links cannot be built consistently | Adopt the paths of 7.4.3 in the Section 5 email specification; the base URL is Section 8 configuration | Project Owner |
| G7-3 | HLD 6.6; LLD IMP-API-04, EXP-API-03 | The signed link's origin and path are not specified | The SPA cannot safely follow `url` if it is cross-origin | Specify a same-origin path in Section 8; the SPA refuses other origins (7.6.4) | Project Owner |
| G7-4 | FRD AI-C10, HLD 3 ("markdown renderer"), LLD 3.8.19 (`content`) | The markup grammar of assistant answers and follow-up text is not specified | The renderer cannot be finalised; mismatch risk | Section 6 defines the grammar (paragraphs, lists, bold) and its server-side validation | Project Owner |
| G7-5 | LLD Section 3 | No endpoint for CSP violation reports or client error reports | No visibility of client-side failures in production | Accept for v1, or add an endpoint in a Section 3 revision (OQ7-6) | Project Owner |
| G7-6 | LLD 3.10.2 ("CSP is set on the SPA (Section 7)") and HLD 12.2 (Nginx serves the SPA) | Not a conflict: the policy is defined here, and Nginx delivers it | – | Section 8 configures Nginx with 7.12.1 and 7.16.3 | – |
| G7-7 | LLD 3.8.18 and FC-3 (open) | The SPA follows 3.8.18 (outcome only on an explicit choice). If FC-3 is rejected, the FRD §13.3 wording would need an unload-time report, which browsers cannot deliver reliably. | KPI 3 accuracy | Decide FC-3; T-UI-32 follows the decision | Project Owner |
| G7-8 | FRD §20.2 open question 5 and FRD §3.2 | Question 5 ("Can a user belong to more than one organization?") is listed as open, with the proposed answer "No in v1". §3.2 states "A user belongs to one organization" as a field rule. No Project Owner decision on question 5 is recorded in the FRD or the LLD. | The single-organization behaviour of 7.9.1 has no confirmed basis | The Project Owner decides question 5. Until then 7.9.1 is provisional (D7-27). Not resolved here. | Project Owner |
| G7-9 | LLD 3.8.1 (AUTH-API-04 to 06), 3.8.2 (ME-API-01), PLAT-API-12 and 3.5.1; Section 4 draft 4.8 | Every sign-in creates a new session (Section 2.5.4), but no approved response identifies the session to the SPA, and the SPA may not use `sid` or the CSRF value for detection (7.8.6). Nothing approved says whether a new sign-in ends the browser's earlier session; the Section 4 draft says it does not (4.8). | A tab cannot detect a new session of the same principal when it misses the `signed-in` message (7.8.7) | Decide OQ7-13. Section 4 to state whether a sign-in revokes the browser's earlier session. Not resolved here. | Project Owner |

**Other open decisions of Sections 2 and 3 are not changed.** These include D3-20, D3-24, the partial-success part of D3-38, OQ3-3, OQ3-4, PD-1 to PD-7 and FC-1 to FC-3. Where the SPA depends on one, it shows what the API returns and does not choose an outcome.

## 7.21 Risks and Dependencies

### 7.21.1 Risks

| # | Risk | Likelihood / impact | Mitigation |
|---|---|---|---|
| RK7-1 | Section 4 changes after frontend work starts | Medium / medium | All authentication code is isolated behind `SessionHolder` (7.8.2), and none is written before approval |
| RK7-2 | The CSP breaks a component at run time (style injection, a future library) | Medium / medium | E2E with the policy enforced (T-UI-20); dependency review for runtime style injection |
| RK7-3 | Bundle growth slows the first load | Medium / low | Budgets checked in CI; lazy routes; vendor chunks (7.15) |
| RK7-4 | Open tabs fail to load chunks after a release | Medium / low | Keep previous assets; reload prompt (7.16.4) |
| RK7-5 | XSS through CRM or AI text | Low / high | React escaping; banned `dangerouslySetInnerHTML`; restricted AI renderer; strict CSP; T-UI-21 |
| RK7-6 | Multi-tab refresh races sign users out | Medium / low | Web Lock serialization (D7-10); T-UI-27 |
| RK7-7 | Accessibility regressions without the lint plugin | Medium / medium | Role-based tests; axe-core in E2E; manual checks (7.11.3) |
| RK7-8 | The UI shows actions that the API refuses | Medium / low | `allowed_actions` from the API; refetch after 403; the API remains the authority (FE1) |
| RK7-9 | CRM data left in the browser of a shared computer | Low / medium | No storage; cache cleared on sign-out; `no-store` responses |
| RK7-10 | Vulnerable npm dependencies | Medium / medium | Lockfile and `npm ci`; `npm audit` in CI; few runtime dependencies; reviewed additions |
| RK7-11 | A tab misses session messages and does not detect a change of principal at once. If it stays active, it detects the change no later than its first request after its access token expires: at most 15 minutes after the change, plus leeway. Until then it can still fetch its previous principal's data with that principal's valid token. | Low / low | It never uses the new principal's token before check 2; check 2 after every refresh; back-forward cache and resume handling (7.8.7); T-UI-35 |
| RK7-12 | A new session of the same principal goes undetected in a tab that missed the `signed-in` message. That tab can keep showing the principal's data across a sign-out and sign-in made elsewhere in the browser. | Low / low | Only the same principal's data; transition on `signed-in`, a reported resume and unknown messages; the `csrf_failed` logout rule (D7-29); closed by OQ7-13 |

### 7.21.2 Dependencies

| Item | Status | How Section 7 depends on it |
|---|---|---|
| Section 4 (authentication) | Draft, not approved | Every screen; the session holder; account flows; the platform shell |
| FRD open question 5 (one organization per user) | Proposed answer "No in v1"; no recorded Project Owner decision | The single-organization behaviour of 7.9.1 (D7-27, G7-8) |
| OQ7-13 (same-principal session detection) | Open; for Project Owner decision | Whether 7.8.7 can detect every session change (G7-9, D7-29) |
| Section 5 (jobs) | Not started | Email link paths (G7-2); import and export status values are already in Section 3 |
| Section 6 (AI) | Not started | AI text grammar (G7-4); AI settings disclosure text (ORG-12) |
| Section 8 (deployment) | Not started | Nginx headers and CSP nonce, SPA fallback, cache headers, signed link path (G7-3), base URL, CI Node version, local TLS (OQ7-9) |
| CAPTCHA provider (HLD 18 item 6, OQ4-8) | Open | Account pages and the CSP (G7-1) |
| FC-3, D3-38 (partial success), D3-20 | Open | Follow-up outcome, bulk results, archived-record actions: the SPA follows the API |
| Backend implementation | Not started beyond health endpoints and organization models | Integration and E2E tests of CRM flows |
| `eslint-plugin-jsx-a11y` support for ESLint 10 | External | 7.11.4 |

## 7.22 Implementation Baseline (UI Step 1)

The foundation in `frontend/`, as built and verified before this draft:

- lint passed;
- typecheck passed;
- 37 tests passed;
- the build passed with the bundle-size warning of 7.15.2;
- `npm audit` found 0 vulnerabilities.

| Area | State | Conforms to this section |
|---|---|---|
| Tooling | TypeScript strict and extra flags; ESLint strict type-aware, zero warnings; Prettier; Vitest | Yes |
| Shell | Skip link, navy sidebar from `lg`, mobile sheet, `aria-current`, "not connected" notice, no invented data | Yes (top-bar items wait for a session) |
| Routes | `/` → `/dashboard`; one status page per screen; not found; root error element | Yes; lazy routes and `HydrateFallback` are added with the first module (7.4.1) |
| API transport | Envelope and ERR-01 parsing, `ApiError`, path rules, no auth | Yes; lenient enumeration parsing (D7-4) is added with the first schemas |
| Query defaults | No retry on 4xx; retries ≤ 2; mutations never retried; `staleTime` 30 s | Yes; `networkMode: 'always'` for mutations (D7-9) is to be added |
| Design tokens | Computed contrast; opaque focus ring | Yes |
| Security | No inline script; fonts local; no storage; no source maps; no `VITE_` variables | Yes; the CSP nonce (D7-14) needs `html.cspNonce` and Section 8 |
| Tests | 37 tests; one HydrateFallback warning in one test (7.14.5) | Fix proposed, not applied |
| Build | 516 kB single chunk warning (7.15.2) | Fix proposed, not applied |

No change to the UI Step 1 code is made by this draft.

## 7.23 Technical Self-Review

| Check | Result |
|---|---|
| No API endpoint, payload or schema invented | Met: every endpoint and field cited is in LLD 3.8 or 3.3. Signed-link URLs, the AI text grammar, and report and telemetry endpoints are recorded as gaps (G7-3 to G7-5). |
| Section 4 not treated as approved | Met: 7.8.1 separates approved items from draft items; nothing is implemented |
| Approved decisions preserved | Met: D3-6, D3-11, D3-32, D3-34, D3-37, D3-40, OQ3-11, A1 to A10 and HLD 10.1, 10.2 and 12.2 are applied as written |
| Open decisions left open | Met: FC-3, D3-20, D3-38 (partial success), OQ3-3, OQ3-4, PD-1 to PD-7, OQ-6 untouched |
| CSP not weakened | Met: `script-src 'self'` with no exception; any style or CAPTCHA relaxation is a decision request |
| No mock data | Met: FE12; fixtures only in tests |
| UI Step 1 preserved | Met: no code change; deviations to address later are listed in 7.22 |
| Unresolved FRD question not stated as fact (v0.2) | Met: one organization per user is marked provisional (7.9.1, D7-27, G7-8) |
| CSRF handling consistent (v0.2) | Met: FE4, 7.8.6, 7.12.2 and D7-15 distinguish the browser-managed cookie from JavaScript storage |
| Cross-tab principal change (v0.2) | Met: detection, gating, transition order and the minimum message set in 7.8.7; OQ3-11 kept; no endpoint or grace period added |
| Same-principal session change (v0.3) | Met: the cases detected and not detected are listed in 7.8.7; interim behaviour D7-29; gap G7-9; decision needed OQ7-13; no claim that every session change is detected |
| No approval claimed | Met: status "Proposed" throughout |

## 7.24 Approval

**Section:** 7 – Frontend Architecture (v0.4, draft)  
**Status:** **Proposed – pending review by the Project Owner** (sole approving authority). Not approved. No principle in 7.1, decision in 7.18, answer in 7.19 or resolution in 7.20 is in force until the Project Owner decides it.

| Role | Name | Decision | Date |
|---|---|---|---|
| Project Owner (sole approving authority) | – | Pending | – |
