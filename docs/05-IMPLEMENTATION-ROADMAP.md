# G1 SMART CRM
# FOUNDATION IMPLEMENTATION ROADMAP (F1–F7)

**Document Version:** 0.4 (proposed)
**Date:** 2026-12-14
**Status:** Proposed for Project Owner review. **Not approved.** This document plans work. It changes no design decision, and it authorizes no implementation. v0.2 applies the Project Owner's review comments on v0.1. v0.3 records the Project Owner's approval of RB-01 and RB-02 in the decision register. v0.4 brings Section 1 in line with it (revision history in Section 12).
**Governing design:** `docs/04-LLD.md` v1.10. Where this roadmap and the LLD differ, the LLD wins.
**Reference documents:** 01-BRD.md (v1.2), 02-FRD.md (v1.2), 03-HLD.md (v1.1), 04-LLD.md (v1.10)
**Approving authority:** the Project Owner (LLD "Approval Authority (v1.0)")

---

## How to read this document

Every statement that rests on the design carries one of these labels:

| Label | Meaning |
|---|---|
| **[APPROVED]** | Approved by the Project Owner in LLD v1.10: Sections 1, 2, 3 and 6, or the refinements R-1 to R-15, R-24 and X-1 to X-6. It may be implemented. |
| **[DRAFT]** | Proposed in LLD Section 4 (v0.1), 5 (v0.1) or 7 (v0.4). **Not approved, and not to be implemented.** |
| **[OPEN]** | A decision request recorded in the LLD that the Project Owner has not decided. The interim behaviour the LLD states is given where it exists. |
| **[BLOCKER]** | A roadmap item that stops a task until the Project Owner decides it. Listed in Section 7 as RB-nn. |
| **[ASSUMPTION]** | A planning assumption made in this roadmap. It is not a design decision, and it is listed in Section 11 so it can be corrected. |
| **[UNWRITTEN]** | Section 8 (deployment, configuration and operations) has not been started. |

The labels RB-nn (roadmap blockers) are new to this document. They are kept apart from the LLD's own IDs (OQ, PD, FC, D, G, R) and from B-01 to B-25 of the AI implementation plan.

The roadmap never chooses an answer to an open decision. Where the LLD states an interim behaviour (for example, "current design (FRD-literal)" for PD-1 to PD-7), the roadmap names it and says that it is the LLD's interim. Building that interim is not a decision.

---

## 1. Executive Summary

1. **What exists today (verified 2026-12-12; Section 2).**
   - The backend has:
     - the application skeleton;
     - settings;
     - the error hierarchy;
     - one connection pool with a per-request session;
     - the declarative base and the organization models (no migration);
     - an Alembic environment with no revisions;
     - the first AI implementation step: the data-block encoder (AI-1).
   - The role bootstrap script exists but has never been executed.
   - None of the foundation F1–F7 exists. There are no contexts, permissions, visibility scopes, unit of work, scoped repositories, migrations, composition-root wiring, identity, CRM services, worker or scheduler.
   - Test baseline: 398 passed, 6 skipped. ruff, ruff format, mypy (strict) and import-linter (3 contracts kept) are clean.
   - The working tree is clean at `513da11`, which equals `origin/main`.

2. **What can start now, with no new approval.**
   - **F1 (shared kernel)** is fully covered by approved design. It needs no database and no new dependency.
   - **F2's unit-level part** (F2a) can follow F1 at once.
   - **F4's composition root** (F4a: error handling, middleware, container, event wiring, the public-route allowlist) can follow F2a.

3. **What needs a Project Owner decision before it starts.**
   - **F2b and F3:**
     - authorization to create and use a local, disposable, bootstrapped PostgreSQL database (RB-01): **approved by the Project Owner on 2026-12-14**, for a new, local, disposable database only, never the development database;
     - interim settings for the per-role database credentials, because Section 8 is unwritten (RB-02): **approved by the Project Owner on 2026-12-14** (the six pairs are listed in 4.2.10 and Section 7).
     - **Until the Project Owner explicitly authorizes both RB-01 and RB-02, no phase connects to PostgreSQL, executes SQL, runs the bootstrap script or runs Alembic against a database** (Section 8.0). Both are now authorized; each run of the bootstrap script or of migrations still waits for the Project Owner's explicit go-ahead.
   - **F3:**
     - a decision on how revision `0004_identity` relates to the Section 4 draft's function gaps G4-1 to G4-8 (RB-04);
     - decisions on the queue-function gaps G5-1, G5-4, G5-6 and G5-7 before the queue part of revision `0012` (RB-05).
   - **OQ-6** (managed PostgreSQL) blocks any bootstrap outside local development.

4. **What is blocked behind unapproved sections.**
   - **F5 (identity):** blocked until Section 4 is approved. The approved request path (R-1) and the approved `auth` functions (2.5.4) are not enough to build login, tokens, CSRF or MFA. Those are Section 4 drafts.
   - **F7 (worker, queue, scheduler):** its lifecycle is blocked until Section 5 is approved (G5-4, R-20 to R-22, D5-x). Its deployment and process supervision are blocked until Section 8 is written.
   - **F6:** its services can be built and integration-tested with the test-only `ContextFactory` that LLD 1.16 approves. Its authenticated HTTP routes wait for F5, and data import and export wait for F7.

5. **Mapping to the AI steps.**
   - Need no foundation: AI-2 to AI-5 and AI-13.
   - Need F1 to F3: AI-6.
   - Need F6: AI-7 and AI-9.
   - Need F4, F5 and F6: AI-8, AI-10 and AI-12.
   - Need F7 and Section 5: AI-11.
   - Needs Section 8: AI-14.

6. **Recommended immediate next step (Section 10).** Implement **F1** as one reviewable change. Its scope:
   - contexts, `ContextFactory`, permission map, visibility, `@read_only`, events, clock, UUIDv7, logging redaction, pagination;
   - the R-12 error subclasses;
   - the R-8 import contract and AST test, which are mandatory.

   F1 can start without RB-03. The one undecided Viewer/task visibility case is isolated (Section 4.1.10): F1 implements neither interpretation of it.

   F1 must preserve AI-1 and every existing test.

---

## 2. Verified Current Repository Baseline

### 2.1 How it was verified

Everything below was read or run on 2026-12-12. Nothing was taken from earlier status reports.

- **Version control:**
  - `git status --short`: no output (clean).
  - `git log --oneline -3`: `513da11`, `bf8a050`, `a3aa46e`.
  - HEAD = `main` = `origin/main` = `513da11`, according to the local remote-tracking reference. The remote was not contacted.
- **Files:**
  - every file under `backend/` (except `backend/.env`, which was not opened), `ops/db/` and `docs/` was listed;
  - the source, test and configuration files named below were read.
- **Commands** (from `backend/` with the project virtual environment; no database connection; tests that need a database skip themselves):
  - `pytest -q`: **398 passed, 6 skipped**. The 6 skips are the real-PostgreSQL tests in `tests/integration/test_postgres.py`, gated by `G1CRM_RUN_DB_TESTS=1`.
  - `ruff check .`: clean.
  - `ruff format --check .`: 41 files already formatted.
  - `mypy src` (strict): no issues in 23 source files.
  - `lint-imports` (`PYTHONPATH=src`): **Contracts: 3 kept, 0 broken.**
  - After the runs, `git status --short` was still empty.
- **Not done:** no PostgreSQL connection, no SQL, no Alembic command, no change to any file other than this document.

### 2.2 What exists

| Area | File | State | Approved design it implements |
|---|---|---|---|
| Packaging | `backend/pyproject.toml` | Runtime: `fastapi`, `pydantic`, `pydantic-settings`, `uvicorn[standard]`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic`. Dev: `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `mypy`, `import-linter>=2.1`. Contains the `[tool.importlinter]` section (CL1-1). | 1.2, CL1-1 |
| Boundary contracts | `pyproject.toml` `[tool.importlinter]` | 3 contracts: **C4 (partial)**: shared imports no module and no composition root. **C3 (partial)**: ai never imports `g1crm.modules.organization.repository`. **C7 (partial)**: `ai.context_builders` never imports `sqlalchemy`, `asyncpg` or `g1crm.shared.db`. `include_external_packages = true`. | 1.14 (partial) |
| Settings | `src/g1crm/shared/settings.py` | One set of `G1CRM_DB_*` connection settings; refuses administrative accounts; `database_configured`. **No per-role identities, no `AISettings`.** | 1.2 (partial) |
| Errors | `src/g1crm/shared/errors.py` | `G1Error` hierarchy of 1.12.1. **No R-12 subclasses yet.** | 1.12.1 |
| Contexts | `src/g1crm/shared/context.py` | **Only the enums** `Role`, `ViewerScope`, `OrganizationStatus`, `UserStatus`. No `ActorKind`, `Permission`, `Actor`, `OrgSettingsSnapshot`, `RequestContext` or `PlatformContext`. | 1.4 (enums only) |
| Database base | `src/g1crm/shared/db/base.py` | `Base`, `NAMING_CONVENTION`, `TenantMixin`, `TimestampMixin`, `ArchivableMixin`, `uuid_v7_default`, `value_set_check` | 1.2, 2.1.2–2.1.7 |
| Engine | `src/g1crm/shared/db/engine.py` | `Database`: **one** engine, `application_name` `g1crm-api`, `build_database_url`. Not per role (R-10 not yet implemented). | Development connection only |
| Session | `src/g1crm/shared/db/session.py` | `DbSession` per route, `session_scope`. **No unit of work and no `SET LOCAL`.** | Development connection only; replaced by F2 |
| Organization models | `src/g1crm/modules/organization/{domain/enums.py, repository/models.py, repository/names.py}` | ORM models for `organizations`, `users`, `teams`, `pipeline_stages`; explicit constraint names (N-1 to N-3). No repository or service. | 2.3.1, 2.6.2 |
| API | `src/g1crm/api/app.py`, `api/routes/health.py` | `create_app()` with a lifespan that opens and closes the pool; `GET /health` and `GET /health/db` | 1.2 (partial) |
| AI-1 | `src/g1crm/modules/ai/__init__.py`, `ai/context_builders/__init__.py`, `ai/context_builders/untrusted.py` | `DataBlockKind`, `encode_data_block`, `encode_user_element` | 6.10.2 (with B-01, B-25, CL6-1, CL6-2) |
| Migrations | `backend/migrations/env.py`, `script.py.mako`, `versions/.gitkeep` | Async environment; URL from settings only (refused in `alembic.ini`); `version_table_schema = "public"`; autogenerate filter for the version table (2.8.4 **step 3**); `MODEL_MODULES` = the organization models. **Steps 2 and 4 of 2.8.4 not implemented. No revision files.** | 2.8.4 step 3 |
| Bootstrap | `ops/db/bootstrap_roles.sql` (753 lines), `ops/db/README.md` | Creates the 6 login roles and the NOLOGIN roles of 2.5.1, and a database owned by `crm_owner`. Requires a superuser. Statically tested. **Never executed; not production-approved; OQ-6 open.** | 2.8.1 |
| Tests | `backend/tests/` (16 Python files) | `test_health`, `test_database`, `test_db_base`, `test_migrations_env`, `test_bootstrap_sql`, `test_organization_models`, `integration/test_postgres.py` (skipped), `ai/unit/test_untrusted.py`, `architecture/test_crm_data_wrapper.py` (T-AI-49), `architecture/test_import_contracts.py` | – |
| CI | none | **No CI configuration in the repository** (no `.github/`). Quality gates are run locally today. | – |
| Frontend | `frontend/` | Present (configuration files and a built `dist/`). Outside the scope of this roadmap. | Section 7 [DRAFT] |

### 2.3 What does not exist (needed by F1–F7)

- **`shared/`:**
  - `context_factory.py`, `permissions.py`, `visibility.py`, `readonly.py`, `events.py`, `clock.py`, `ids.py`, `logging.py`, `pagination.py`;
  - `db/uow.py`, `db/scoped.py`, `db/auth_engine.py`, `db/platform_engine.py`;
  - `jobs/` (`api.py`, `models.py`, `types.py`), `email/sender.py`, `storage/files.py`.
- **`api/`:** `deps.py`, `container.py`, `middleware.py`, `error_handlers.py`, `events_wiring.py`, `public_routes.py`.
- **Composition roots and tools:** `worker/` (`main.py`, `runner.py`, `registry.py`), `scheduler/` (`main.py`, `schedule.py`), `cli/platform_admin.py`.
- **Modules:**
  - organization: everything except the models;
  - every layer of identity, platform, customers, leads, sales, work, reporting, dataio, notifications and audit;
  - ai: everything except AI-1.
- **Database:** all Alembic revisions 0001–0012, and the T-DB test suite (`tests/db/`).
- **Test layout of 1.16:** the directories `tests/factories/`, `tests/unit/`, `tests/isolation/`, `tests/api/`, `tests/jobs/` and `tests/db/`.

### 2.4 AI-1 must be preserved

These must stay unchanged and passing through every foundation phase:

- `src/g1crm/modules/ai/context_builders/untrusted.py`;
- `tests/ai/unit/test_untrusted.py`;
- `tests/architecture/test_crm_data_wrapper.py`;
- `tests/architecture/test_import_contracts.py`;
- the three import-linter contracts.

**Consequence for F1, F2, F4, F5 and F7.** `test_import_contracts.py` asserts **exactly** "3 kept, 0 broken" and names each contract. Every phase that adds a contract (R-8, C8, R-10, C1, C2 and the others of 1.14) must:

- update that test's expected contract list and count, in the same change;
- never remove or weaken one of the three existing contracts or their assertions;
- keep the rule that `backend/.importlinter` must not exist (CL1-1).

---

## 3. What Can Proceed While Sections 4, 5 and 8 Are Not Approved

| Phase | Can proceed now | Waits for Section 4 [DRAFT] | Waits for Section 5 [DRAFT] | Waits for Section 8 [UNWRITTEN] | Waits for another decision |
|---|---|---|---|---|---|
| F1 | **All except one isolated case** | – (do **not** add `ActorKind.AUTHENTICATION`, R-16) | – (do not add job-payload versioning) | – | RB-03: the Viewer/task case is isolated and implemented in neither form (4.1.10) |
| F2 | F2a (unit level, no database) | – | Multi-UoW handlers (R-20) are **not** built | Final names of the per-role credential settings | **F2b: no database connection until RB-01 and RB-02 are explicitly authorized** |
| F3 | Writing revision code and static tests for 0001–0003, 0005–0010 and 0011, as approved in Section 2. **Running them waits for RB-01 and RB-02.** | `0004_identity`: G4-1 to G4-8 change approved functions (RB-04) | Queue part of 0012 (G5-4, G5-6, G5-7) and the `ck_jobs__platform_type` gap (G5-1) (RB-05) | Migration-role setting (2.8.4); non-local bootstrap (OQ-6) | **No database connection, SQL, bootstrap or Alembic run until RB-01 and RB-02 are explicitly authorized** |
| F4 | F4a: everything except authentication dependencies | `get_request_context` and `get_platform_context` token handling (F4b, delivered with F5) | – | Nginx limits and headers at the proxy (3.10.1, 3.10.2) | – |
| F5 | **Nothing to implement** | **All** of login, tokens, CSRF, MFA, sessions and the identity ports | `email.send` job lifecycle | Signing-key and secret storage | OQ4-8 providers; new dependencies (RB-08) |
| F6 | Services, repositories, domain rules and integration tests through the test-only `ContextFactory` (1.16) | Authenticated HTTP routes (they need F5) | `dataio.import`/`export` jobs; `maintenance.*` handlers | File storage (A-2 versus HLD volume, G5-10) | D3-20, D3-24, D3-38 partial success, OQ3-3 (RB-06) |
| F7 | Nothing beyond what F2 needs (the `JobQueue.enqueue` insert path) | – | Runner lifecycle, retries, heartbeat, multi-UoW handlers, scheduler table | Process supervision, worker and scheduler credentials, metrics shipping | AD-1 approved; HLD 6.2 text not yet amended |

---

## 4. Phase Breakdown

Each phase uses the same 12 headings: purpose, governing design, dependencies, files, ordered tasks, security and boundaries, tests, acceptance criteria, database impact, open questions and blockers, risks, complexity.

All file paths are relative to `backend/` unless they start with `ops/` or `docs/`.

---

### 4.1 F1 — Shared Kernel Foundation

#### 4.1.1 Purpose and responsibilities

- Provide the immutable identity and authorization types that every service and repository takes as input:
  - `RequestContext`, `PlatformContext`, `Actor`;
  - the permission map;
  - the visibility scopes.
- Provide `ContextFactory`, the only constructor of contexts.
- Provide the kernel utilities used everywhere: `@read_only`, domain events and the event-bus interface, the clock, UUIDv7 generation, structured logging with redaction, and pagination types.
- Pure Python with no I/O. No database access.

#### 4.1.2 Governing design

**Approved:**

| Item | Where |
|---|---|
| `Role`, `ViewerScope`, `ActorKind` (USER, SYSTEM), `Permission`, `Actor`, `OrgSettingsSnapshot`, `RequestContext`, `PlatformContext` | LLD 1.4 |
| Remove `locale` from `RequestContext` (and from `Principal`, since `users` has no locale column, 2.3.1) | X-4 (approved, 3.13.1) |
| `Principal`, `ContextFactory.for_user`, `for_system_job`, `for_platform`; refusal of deactivated users and of suspended, closing or closed organizations (AUTH-10) | LLD 1.4, 1.5 |
| Only `g1crm.api.deps` and `g1crm.worker.runner` (and test factories) may import or call `ContextFactory`. This is enforced by an import-linter contract **and** an AST test, both **mandatory architecture controls**. The private guard token only stops accidental construction; it is **not a security boundary**. | R-8 (2.15), T-ARCH-09 (1.17) |
| Least-privilege System job permissions declared per job type | R-7 (2.15). Only the permission names are needed in F1; the registry itself is F7. |
| Role → permission map | FRD §4.1, LLD 1.2 (`permissions.py`) |
| `VisibilityScope`, `OrgScope`, `OrgScopePurpose`, `ScopeRule`, `VisibilityPolicy`; three visibility paths for tasks and activities | LLD 1.6, R-3 (2.15), FRD §4.2 (VIS-02 to VIS-06) |
| `@read_only` marker | LLD 1.8.1 |
| `DomainEvent`, `EventBus.subscribe`/`dispatch` interface | LLD 1.9 |
| R-12 error subclasses marked "(new)" in 3.4 | R-12 (3.15), LLD 3.4 |
| UUIDv7 layout (RFC 9562 §5.7: version, variant, time order, randomness). The database default is `util.uuid_v7()`; IDs the application generates "must follow the same layout and pass the same test". | LLD 2.1.3, 2.5.2, T-DB-19 (application part in F1; database part in F3) |
| Logging fields and redaction: the log records method, route template, status, duration, correlation ID, organization ID and user ID; no bodies; no `Authorization`, `Cookie` or `X-CSRF-Token` headers; no query string | LLD 3.10.4, HLD 10.4 |
| `PageRequest`, `Page[T]`, `SortSpec` | LLD 1.2, 3.6 |

**Not to be implemented in F1:**

| Item | Status |
|---|---|
| `ActorKind.AUTHENTICATION`, `ContextFactory.for_authentication` | R-16, D4-x **[DRAFT]** |
| Permission additions proposed for scoring jobs (G6-4 / B-10) and threshold notifications (G5-5, G6-6 / B-11) | **[OPEN]** |

#### 4.1.3 Dependencies on earlier phases

- None.
- It builds on the existing `shared/context.py` enums and `shared/errors.py`.

#### 4.1.4 Files to create or modify

| File | Action | Content |
|---|---|---|
| `src/g1crm/shared/context.py` | Modify (extend) | Add `ActorKind`, `Permission` (full FRD §4.1 list plus the R-7 System permissions), `Actor`, `OrgSettingsSnapshot`, `RequestContext` (no `locale`), `PlatformContext`. Keep the four existing enums unchanged: the organization models and their tests import them. |
| `src/g1crm/shared/context_factory.py` | Create | `Principal` (no `locale`), `ContextFactory`, private guard token |
| `src/g1crm/shared/permissions.py` | Create | Role → `frozenset[Permission]` map; viewer-scope handling |
| `src/g1crm/shared/visibility.py` | Create | `VisibilityScope`, `OrgScope`, `OrgScopePurpose` (`DUPLICATE_CHECK`, `SYSTEM_JOB`, and the others 1.6 lists), `ScopeRule`, `VisibilityPolicy` (pure; produces scopes from a context). The RB-03 case is isolated as described in 4.1.10. |
| `src/g1crm/shared/readonly.py` | Create | `@read_only` decorator and introspection helper |
| `src/g1crm/shared/events.py` | Create | `DomainEvent`, `EventHandler`, `EventBus` (subscription registry and ordered dispatch). The transactional loop of R-5 is in F2. |
| `src/g1crm/shared/clock.py` | Create | `Clock` protocol, system clock |
| `src/g1crm/shared/ids.py` | Create | Application UUIDv7 generator (standard library only), following LLD 2.1.3 bit for bit. **Not** a replacement for the database default. |
| `src/g1crm/shared/logging.py` | Create | Structured logging configuration (standard library only, no new dependency): field allow-list, redaction filter, safe exception rendering (4.1.7.1) |
| `src/g1crm/shared/pagination.py` | Create | `PageRequest`, `Page[T]`, `SortSpec` with the bounds of 3.6 and 3.10.3 |
| `src/g1crm/shared/errors.py` | Modify | Add the R-12 subclasses under their parents; existing classes unchanged |
| `src/g1crm/shared/db/base.py` | **Not modified** | It holds no Python generator. `uuid_v7_default()` is the server-side text clause `util.uuid_v7()` (verified), and it stays exactly as it is. v0.1 wrongly said `base.py` could reuse `shared/ids.py`. |
| `pyproject.toml` `[tool.importlinter]` | Modify | **Mandatory R-8 contract:** within `g1crm`, `g1crm.shared.context_factory` may be imported only by `g1crm.api.deps` and `g1crm.worker.runner`. Neither exists yet, so in F1 no production module may import it. If import-linter 2.x cannot express the exact module-level allow-list, the contract enforces it at package level (no `g1crm.modules.*` or `g1crm.shared.*` other than the factory itself; no `g1crm.scheduler` or `g1crm.cli`), and the AST test enforces the exact allow-list. The three AI-1 contracts are unchanged. Extend C4 towards the full form of 1.14 where the packages exist. |
| `tests/architecture/test_import_contracts.py` | Modify | Expected contract list and count extended. The three existing assertions are kept unchanged, as is the check that `backend/.importlinter` does not exist. |
| `tests/unit/shared/` (new) | Create | `test_context.py`, `test_context_factory.py`, `test_permissions.py`, `test_visibility.py`, `test_readonly.py`, `test_events.py`, `test_ids.py`, `test_logging_redaction.py`, `test_logging_exceptions.py`, `test_pagination.py`, `test_errors_r12.py` |
| `tests/architecture/test_context_construction.py` | Create | **Mandatory** T-ARCH-09 AST test: in `src/g1crm`, (a) `RequestContext(` and `PlatformContext(` are called only inside `shared/context_factory.py`; (b) `ContextFactory` and the module `context_factory` are referenced only in `shared/context_factory.py`, `api/deps.py` and `worker/runner.py`. Covers imports, aliased imports, attribute access and `importlib` strings. The test-only route in `tests/factories/` is outside `src` and outside this scan. |
| `tests/architecture/test_logging_calls.py` | Create | AST test on `src/g1crm` (4.1.7.1, LOG-T-12) |
| `tests/architecture/test_uuid_defaults.py` | Create | Static UUIDv7 default test over all registered models (4.1.7.2, UUID-T-05) |
| `tests/factories/` (new) | Create | The test-only route to `ContextFactory` that LLD 1.16 allows; used by later phases |

#### 4.1.5 Ordered tasks

1. Extend `shared/context.py` with the 1.4 types. Leave out `locale` (X-4).
2. Write `shared/permissions.py` from FRD §4.1. Add a test that compares every role's set with a table copied from FRD §4.1.
3. Write `shared/context_factory.py` with the refusals of AUTH-10 and the private guard token (accident safeguard only).
4. Add the **mandatory** R-8 import contract and the **mandatory** T-ARCH-09 AST test in the same change as step 3. Update `test_import_contracts.py`. F1 is not complete without both.
5. Write `shared/visibility.py` with the three R-3 paths. Test each FRD VIS rule per role. Isolate the RB-03 case exactly as in 4.1.10, with its refusal test.
6. Write `shared/readonly.py`, `events.py`, `clock.py`, `pagination.py`.
7. Write `shared/ids.py` and the UUIDv7 tests of 4.1.7.2: the application generator, and the static checks on the existing database default.
8. Write `shared/logging.py`: field allow-list, redaction filter and safe exception rendering. Add the tests of 4.1.7.1, including the AST test on log calls.
9. Add the R-12 error subclasses.
10. Create `tests/factories/`, with test-only context construction.
11. Run the full quality gate (Section 8.1). Confirm that AI-1's files, tests and contracts are unchanged and pass. No database connection is made at any step of F1.

#### 4.1.6 Security requirements and architecture boundaries

- Contexts are frozen and use slots.
- **ContextFactory boundary (R-8).** The architecture controls are:
  1. the import-linter contract;
  2. the T-ARCH-09 AST test.

  Both are **mandatory**, run in every quality gate (8.1), and fail the build. Behind them, identity comes only from a verified token or a job row, with permissions reloaded from the database (VIS-11), and RLS isolates organizations in the database.

  The private guard token is an **additional misuse safeguard only**. A context built without it raises, which catches accidents, but any code in the process can import the token. **It is not a security boundary**, and no acceptance criterion relies on it alone.
- Contexts are built only from database-loaded data. F1 provides no constructor that takes request input.
- `RequestContext.user_id` raises for SYSTEM actors.
- `PlatformContext` cannot be passed where a `RequestContext` is expected. Static typing enforces this, plus a runtime type check in `require`/`has` consumers where 1.4 requires it.
- Permissions deny by default. A System context carries only the permissions declared for its job type (R-7).
- `OrgScope` purposes are explicit. Their use is restricted later by T-ARCH-08 (F6, F7).
- `shared` imports no module and no composition root (C4).

#### 4.1.7 Tests

| Kind | Tests |
|---|---|
| Unit | Permission matrix per role against FRD §4.1. `ContextFactory` refusals: deactivated user; suspended, closing or closed organization. Guard refusal (safeguard test, not a boundary test). `user_id` on SYSTEM raises. Visibility per role, with each R-3 path. Standalone task: visible to Org Admin, to organization-scope Viewer and to the assignee; not to the Manager while FC-1 is undecided (T-ISO-05, unit form). Activities never visible through assignment (T-ISO-06, unit form). Tasks on unassigned leads visible to Managers and Executives (T-ISO-07, unit form). RB-03 case refused (4.1.10). UUIDv7 (4.1.7.2). Event-bus ordering. Pagination bounds. R-12 subclass parents and codes against 3.4. |
| Integration | None: no database. |
| Security | Logging leak prevention (4.1.7.1). Deny-by-default tests for every permission. |
| Architecture | **Mandatory:** T-ARCH-09 AST test and the R-8 import contract. C4 (extended). LOG-T-12 (log-call AST test). UUID-T-05 (static default test). The AI-1 contracts and T-AI-49 still pass. |

##### 4.1.7.1 Logging leak-prevention tests

**Goal (LLD 3.10.4, HLD 10.4).** Nothing below may reach a formatted log line or a log record field:

- CRM data: names, emails, phones, notes, requirements, activity bodies, AI text;
- request and response bodies;
- credentials: passwords, password hashes, database passwords;
- tokens: access, refresh, one-time, CSRF, API keys;
- the sensitive headers `Authorization`, `Cookie`, `Set-Cookie`, `X-CSRF-Token`;
- query strings.

**Proposed approach (implementation of approved requirements, not a new design decision; A-R7):**

- Structured fields pass an allow-list: the 3.10.4 fields, plus logger name, level, timestamp and `reference_id`. Any other field is dropped.
- Application log calls use constant message templates and structured fields.
- Exceptions are rendered as:
  - the exception class name;
  - the traceback frames (file, line, function);
  - the class names of chained exceptions (`__cause__`, `__context__`).

  Exception **message text, arguments and frame locals are not rendered**. The only exception-specific text that is logged is the fixed public `code` of a `G1Error` subclass.
- The redaction filter is a second line of defence: it masks known sensitive keys and header names in anything that still arrives.

| ID | Test | Expected |
|---|---|---|
| LOG-T-01 | Log a record whose `extra` contains each 3.10.4 field plus fields named `email`, `phone`, `notes`, `body`, `password`, `token` | Only the allow-listed fields appear in the formatted output |
| LOG-T-02 | Log a mapping of request headers including `Authorization`, `Cookie`, `Set-Cookie`, `X-CSRF-Token`, in mixed case | None of their values appear; the header names appear at most with a redaction marker |
| LOG-T-03 | Log a request description containing a URL with a query string (`?q=jane@example.com`) | Neither the query string nor the email appears; the route template does |
| LOG-T-04 | Log a request or response body (JSON with personal data) through any field | No body content appears |
| LOG-T-05 | `logger.exception` on an exception whose **message** contains an email, a phone number, a token and a password | None of the four values appears; the exception class name and `reference_id` do |
| LOG-T-06 | Same as LOG-T-05 with the sensitive exception as `__cause__` and as `__context__` of another exception (chained, and `raise … from`) | No message text from any link of the chain appears |
| LOG-T-07 | Exception raised in a function whose **local variables** hold a secret and CRM data | No local value appears; frames show file, line and function only |
| LOG-T-08 | Exception whose `args` hold a dict of CRM fields (the shape of a database-driver error with parameters) | No value from `args` appears |
| LOG-T-09 | `G1Error` subclass with personal data in `details` | Only `code` and `reference_id` are logged; `details` is not |
| LOG-T-10 | Log a `Settings` object and a `SecretStr` database password | The password never appears (existing `SecretStr` behaviour, checked in the log path) |
| LOG-T-11 | Values that look like secrets under any key name (`api_key`, `secret`, `access_token`, `refresh_token`, `csrf`, `x-api-key`), at any nesting depth inside an allow-listed field | Masked |
| LOG-T-12 | AST test on `src/g1crm`: every `logging`/`logger` call uses a constant string message; no f-string, `%`-formatted or concatenated message; no `stack_info=True` | No violation |
| LOG-T-13 | `stack_info` and `exc_info` passed as tuples or as `True` | Same rendering rules as LOG-T-05 to LOG-T-07 |
| LOG-T-14 | Formatter given a record that fails to format (bad template arguments) | Fails safe: emits the template name and `reference_id`, never the arguments |

**Coverage that belongs to later phases.** These are planned now so nothing is forgotten:

- **F2:** engines are created with SQLAlchemy `hide_parameters=True` and `echo=False`, so driver and SQLAlchemy exceptions carry no bound values. Test: an `IntegrityError` raised through the engine and logged contains no parameter values. This uses an existing SQLAlchemy option, not a new dependency. The real-database part runs only after RB-01 and RB-02.
- **F4:** the server access log does not record the query string, and request and response logging follows LOG-T-01 to LOG-T-04 through the real ASGI application. Tests use the test client; no database is involved.

##### 4.1.7.2 UUIDv7 compatibility tests

LLD 2.1.3 requires application IDs to "follow the same layout and pass the same test" as the database default `util.uuid_v7()`. One validator, defined once in the test suite (for example `tests/support/uuid7.py`), checks:

- the RFC 9562 layout;
- the version and variant;
- the timestamp window;
- uniqueness, order and randomness.

The same validator is used for both sources.

| ID | Test | Source | Phase | Needs database? |
|---|---|---|---|---|
| UUID-T-01 | 10,000 application IDs with the clock recorded before and after. For each: `version == 7`; variant bits `10`; first 48 bits (big-endian) between the recorded times in milliseconds | `shared/ids.py` | F1 | No |
| UUID-T-02 | Across those IDs: all unique; IDs from a later millisecond sort after earlier ones (both as `UUID` and as 16-byte big-endian values, which is PostgreSQL's `uuid` order); at least 9,990 distinct `rand_b` values; `rand_a` not constant | `shared/ids.py` | F1 | No |
| UUID-T-03 | The validator itself rejects UUIDv4, the nil UUID, a wrong variant and a timestamp outside the window (so it cannot pass vacuously) | validator | F1 | No |
| UUID-T-04 | Application IDs round-trip unchanged through SQLAlchemy's `Uuid` type bind and result processors for the PostgreSQL dialect (compiled with literal binds; no connection) | `shared/ids.py` + `Uuid` | F1 | No |
| UUID-T-05 | **Existing database default, static:** every primary-key `id` column of every registered model has the server default `util.uuid_v7()` and type `Uuid`. The rendered DDL shows `DEFAULT util.uuid_v7()`. Extends the two existing checks in `test_organization_models.py` to all models. | `db/base.py` `uuid_v7_default()` | F1 (re-run as F3 adds models) | No |
| UUID-T-06 | **Existing database default, executed:** T-DB-19 on 10,000 `util.uuid_v7()` values, using the same validator as UUID-T-01 to UUID-T-03 | `util.uuid_v7()` (revision 0001) | F3 | **Yes. Only after RB-01 and RB-02 are explicitly authorized.** |
| UUID-T-07 | **Cross-compatibility, executed:** application IDs and `util.uuid_v7()` IDs generated in interleaved order are inserted into a test table. `ORDER BY id` in PostgreSQL matches millisecond order across both sources, and both pass the validator. | both | F3 | **Yes. Only after RB-01 and RB-02 are explicitly authorized.** |

If UUID-T-06 or UUID-T-07 fails, the LLD's stated fallback (UUIDv4 through `gen_random_uuid()`, 2.1.3) is a Project Owner decision. The roadmap does not apply it.

#### 4.1.8 Acceptance criteria (objectively verifiable)

1. `pytest -q` passes. The count is 398 plus the new tests; the skips are only the gated database tests.
2. `ruff check .` and `ruff format --check .` are clean. `mypy src` (strict) and `mypy` on the new test packages report no issues.
3. `lint-imports` reports every contract kept and 0 broken, **including the R-8 ContextFactory contract**. `test_import_contracts.py` lists the new contracts and still asserts the original three unchanged.
4. **The T-ARCH-09 AST test exists, passes, and fails on a planted violation.** The planted violations are:
   - a module outside the allow-list importing `ContextFactory`;
   - a direct `RequestContext(...)` call.

   They are demonstrated once in the F1 evidence on a copy of the tree, then removed. The R-8 contract is demonstrated the same way.
5. `RequestContext` and `Principal` have no `locale` field (an introspection test).
6. For each role, the permission set equals the FRD §4.1 table (a parametrized test with one row per role and permission).
7. LOG-T-01 to LOG-T-14 pass. In each, the sensitive input value is asserted absent from both the formatted output and every record field.
8. UUID-T-01 to UUID-T-05 pass. UUID-T-06 and UUID-T-07 are written in F3 and are **not** part of F1 acceptance.
9. The RB-03 case raises the dedicated refusal, and a test proves it (4.1.10). No test asserts either interpretation.
10. Every unit test named in 4.1.7 exists and passes.
11. `git diff --stat` shows no change to `untrusted.py`, `test_untrusted.py`, `test_crm_data_wrapper.py` or `shared/db/base.py`.
12. No new runtime or development dependency in `pyproject.toml`. No database connection was made.

#### 4.1.9 Database impact

None.

#### 4.1.10 Open questions and approval blockers

- **RB-03 [OPEN; isolated; does not block F1].**

  **The conflicting LLD statements, quoted exactly:**

  | Source | Text |
  |---|---|
  | LLD 2.15, R-3, bullet 3 (approved refinement) | "A Viewer with scope `NONE` sees tasks assigned to them only if PD-7 confirms it." |
  | LLD 2.11.3, PD-7, question | "A Viewer with team scope but no team "sees nothing" (VIS-05). Does that include a task assigned to them (VIS-06)?" |
  | LLD 2.11.3, PD-7, current design | "VIS-06 assignment path applies: they see tasks assigned to them." |
  | LLD 2.14.1, PD-1 to PD-7 status | "**Open** decision requests", interim "Current design (FRD-literal)" |

  Read literally:
  - R-3 makes visibility wait for PD-7's confirmation (not visible until then).
  - PD-7's "current design", which 2.14.1 names as the interim, makes the tasks visible.

  The roadmap does not choose between them, and it does not decide PD-7.

  **The isolated case.** All three conditions hold together:
  - the actor is a Viewer;
  - their visibility scope resolves to no visible records (team scope with no team, VIS-05; R-3's "scope `NONE`");
  - the record is a task whose `assignee_id` is the Viewer, reached through R-3 path 2.

  Every other combination is unaffected and is implemented normally. That includes other Viewers, other roles, the Viewer's own empty result for leads, customers, contacts and opportunities (VIS-05), and activities (never through assignment).

  **How F1 isolates it without choosing:**
  - `VisibilityPolicy` raises a dedicated internal error for this exact combination, for example `UndecidedVisibilityRule("RB-03/PD-7")`. It neither grants access nor returns a "not visible" answer; the caller gets no result at all.
  - The error is not a `G1Error` that maps to a user response.
  - Nothing can reach it in F1, because there are no services or routes.
  - A unit test asserts the refusal. A test also asserts that the condition matches no other combination.
  - The same refusal is carried into F2's scope application in `shared/db/scoped.py`. It is never hidden behind a default.
  - The code and the test name cite RB-03 and PD-7.

  This is a fail-closed marker for a pending decision, **not an interpretation**. The Project Owner may instead direct that F1 omit the task path for Viewers entirely until RB-03 is decided.

  **What is needed before the F6 `work` module goes into service:** the Project Owner's decision on RB-03 (and PD-7). The isolation is then replaced by the decided rule, and its tests by tests of that rule.
- **FC-1, PD-5 [OPEN].** The LLD interim is clear: no team-wide visibility of standalone tasks; no visibility for a creator who is neither the assignee nor someone who sees the related record. F1 implements that interim.
- **G6-4, G5-5, G6-6 [OPEN].** Extra permissions for the scoring job and for threshold notifications are not added.
- **[ASSUMPTION A-R1]** The R-7 permission strings (for example `leads.read_scoring_input`) become `Permission` members with exactly those string values, beside the FRD §4.1 values (for example `record.create`). The LLD gives no other naming rule.

#### 4.1.11 Risks and prevention

| Risk | Prevention |
|---|---|
| Permission map drifts from the FRD | A table-driven test copied from FRD §4.1. Any change shows as a test diff. |
| Visibility rule implemented differently from R-3 | One test per VIS rule and per R-3 path. The same fixture is reused by T-ISO-04 in F6. |
| A context constructed outside the factory | Mandatory R-8 import contract plus the mandatory T-ARCH-09 AST test, each shown to fail on a planted violation. The guard token is not relied on. Factories confined to `tests/factories/`. |
| Removing `locale` breaks a consumer | Nothing in `src` uses it today (verified). Introspection test. |
| Personal data or secrets leak into logs through exception text, chained exceptions, frame locals or driver errors | Allow-list formatter; exception messages, arguments and locals never rendered; LOG-T-01 to LOG-T-14; `hide_parameters=True` in F2 |
| Application and database UUIDv7 generators diverge | One shared validator for both sources (UUID-T-01 to UUID-T-07); the static default test (UUID-T-05) now, the executed tests in F3 after RB-01 and RB-02 |
| The RB-03 case silently takes one interpretation | Fail-closed refusal with its own test; no test asserts either interpretation; F6 `work` cannot go into service before RB-03 is decided |
| Breaking AI-1 contracts | The contracts test is extended, never relaxed. The full suite runs in every change. |

#### 4.1.12 Complexity

**Medium.** Many small types. The visibility rules need care, but there is no I/O.

---

### 4.2 F2 — UnitOfWork and Scoped Repositories

#### 4.2.1 Purpose and responsibilities

- One transaction per unit of work that:
  - sets `app.org_id` and `app.user_id` with `SET LOCAL` before any query;
  - collects domain events and dispatches them in the R-5 order;
  - commits or rolls back as a whole.
- `ScopedRepository` and `OrgRepository` base classes that force every query through a scope.
- One database identity per composition root (R-10): separate engines for `crm_app`, `crm_auth` and `crm_platform` in the API process.
- The `JobQueue.enqueue` insert path that `UnitOfWork` depends on (1.9, 1.10). It covers only the columns approved in 2.3.11.

#### 4.2.2 Governing design

**Approved:**

| Item | Where |
|---|---|
| `UnitOfWork(engine, event_bus, job_queue)`, `begin(organization_id)`, `publish`, `commit`, `rollback` | LLD 1.9 |
| `begin` also sets `app.user_id` (empty for System jobs) | R-4 |
| Commit order: flush → dispatch → flush, repeated up to 5 rounds → COMMIT; any handler error rolls back | R-5 |
| `ScopedRepository[ModelT]`, `OrgRepository[ModelT]`, `_select(scope)`, first parameter `scope` with no default; repositories never commit | LLD 1.7 |
| Engines per identity: `crm_app` (`engine.py`), `crm_auth` (`auth_engine.py`, identity module only), `crm_platform` (`platform_engine.py`, platform module only) | LLD 1.2, R-10, contract C8 (1.14) |
| Helper functions `util.current_org_id()`, `util.current_user_id()`; empty context returns zero rows | LLD 2.5.2, 2.5.3 |
| Role timeouts (statement, lock, idle in transaction) | LLD 2.5.1 (set on the roles by the bootstrap script, not by the application) |
| `JobQueue.enqueue(ctx, job_type, payload, *, run_after, dedupe_key)` inserts in the current transaction | LLD 1.10, 2.3.11 |
| Tenants may not insert `maintenance.*` or `platform.*` jobs | LLD 2.3.11, T-DB-26 |
| `text(` only in repositories, `shared/db` and migrations | T-ARCH-13 |

**Not to be implemented in F2:**

| Item | Status |
|---|---|
| Several short units of work per request (AI) | R-29 / G6-1, **[OPEN]** (B-08) |
| Multi-UoW job handlers | R-20 **[DRAFT]** |
| Job-payload versioning and dedupe policy beyond 2.3.11 | D5-x **[DRAFT]** |

#### 4.2.3 Dependencies on earlier phases

- **F1:** contexts, scopes, events, clock, ids.
- **F2b (integration) also needs** the following. **F2b does not connect to PostgreSQL, execute SQL or run the bootstrap script until the Project Owner has explicitly authorized both RB-01 and RB-02 (Section 8.0).**
  - a bootstrapped local database (RB-01);
  - the approved settings for the per-role credentials (RB-02);
  - F3 revision `0001_foundation` for the `util` helpers;
  - `0002_organization` for a tenant table to test against.

#### 4.2.4 Files to create or modify

| File | Action | Content |
|---|---|---|
| `src/g1crm/shared/db/uow.py` | Create | `UnitOfWork` per 1.9, R-4, R-5 |
| `src/g1crm/shared/db/scoped.py` | Create | `ScopedRepository`, `OrgRepository`, scope application from `ScopeRule` |
| `src/g1crm/shared/db/engine.py` | Modify | The API's `crm_app` engine; keep the administrative-account refusal; `application_name` per identity; `hide_parameters=True` and `echo=False` on every engine (4.1.7.1) |
| `src/g1crm/shared/db/auth_engine.py` | Create | `crm_auth` engine. Engine construction only: no `auth` function wrapper (F5). |
| `src/g1crm/shared/db/platform_engine.py` | Create | `crm_platform` engine |
| `src/g1crm/shared/db/session.py` | Replace or retire | Today's `DbSession`/`session_scope` must not remain a route-level path that skips `SET LOCAL`. `/health/db` keeps its behaviour through an explicit, non-tenant ping on the `crm_app` engine (F4 wires it). |
| `src/g1crm/shared/settings.py` | Modify | Credentials per identity, under names approved by RB-02 |
| `src/g1crm/shared/jobs/api.py`, `jobs/types.py`, `jobs/models.py` | Create | `JobQueue` protocol and implementation (insert only), `JobType` (types listed in 2.3.11 and R-7), `JobPayload` base, the `jobs` ORM model (2.3.11) |
| `pyproject.toml` `[tool.importlinter]` | Modify | C8: only `g1crm.modules.identity.repository` may import `auth_engine`; only `g1crm.modules.platform.repository` may import `platform_engine`. The X-6 composition-root exception is in `g1crm.api`. |
| `tests/architecture/test_import_contracts.py` | Modify | Expected list extended |
| `tests/unit/shared/db/` | Create | UoW event-loop ordering and 5-round limit; scope application producing the expected SQL predicates (compiled statement inspection, not a mock database) |
| `tests/architecture/test_repository_signatures.py` | Create | T-ARCH-07 |
| `tests/architecture/test_no_raw_sql.py` | Create | T-ARCH-13 |
| `tests/integration/shared/db/` | Create (F2b) | Real PostgreSQL: `SET LOCAL` scoping, pool reset, rollback, RLS through the UoW |

#### 4.2.5 Ordered tasks

**F2a: no database.**
1. `shared/db/scoped.py`, with scope application from `ScopeRule` (R-3 paths for tasks and activities). The RB-03 combination raises the same refusal as in F1 (4.1.10).
2. `shared/db/uow.py` per 1.9, R-4, R-5. Values are set with `set_config(..., true)`, which is transaction-local, and bound parameters. Never session-level `SET`.
3. `shared/jobs/` insert path (2.3.11 columns only).
4. Engines per identity. Settings per RB-02.
5. C8 contract. T-ARCH-07 and T-ARCH-13. Static test that every engine is built with `hide_parameters=True` and `echo=False`.

**F2b: starts only after the Project Owner explicitly authorizes RB-01 and RB-02, and after F3 revisions 0001–0002 exist. Before that authorization: no PostgreSQL connection, no SQL, no bootstrap script.**

6. Integration tests against the bootstrapped local database (4.2.7).
7. Retire `session.py`'s route-level path; F4 rewires `/health/db`.

#### 4.2.6 Security requirements and architecture boundaries

- No query runs before `begin`. Any access to `session` before `begin` raises.
- `app.org_id` and `app.user_id` are transaction-local only, so a pooled connection never carries tenant state into the next transaction (T-DB-05).
- Each engine connects only with its own login role. None is ever a superuser, the owner, or `crm_migrate`. The existing refusal of administrative accounts stays.
- `add` refuses an entity whose `organization_id` differs from the scope, and refuses read-only scopes.
- Repositories never commit.
- Raw SQL only where T-ARCH-13 allows it. Values are always bound.
- `auth_engine` and `platform_engine` are reachable only from their modules (C8).

#### 4.2.7 Tests

| Kind | Tests |
|---|---|
| Unit | R-5 ordering; a 6th round raises; a handler error leads to rollback; `publish` after `commit` refused. `ScopedRepository` compiled predicates per `ScopeRule`. `add` with the wrong organization refused. Read-only scope refused. `JobQueue` refuses `maintenance.*` and `platform.*` types from tenant code. |
| Integration (F2b) | T-DB-05 (new transaction starts with empty `app.org_id` and `app.user_id`). T-ISO-01 for the tables that exist. `SET LOCAL` does not survive `COMMIT` or `ROLLBACK`. Handler-enqueued job exists only if the transaction commits (R-5). Each engine's `current_user` equals its configured role. An entity whose `organization_id` is changed after `add()` is rejected by PostgreSQL RLS (`WITH CHECK`) at flush (Project Owner decision, F2a review). |
| Security | Connecting as an administrative account is refused (existing tests kept). No session-level `SET` appears in `shared/db` (AST test). |
| Architecture | T-ARCH-07, T-ARCH-13, C8, and every earlier contract. |

#### 4.2.8 Acceptance criteria

1. The F2a unit and architecture tests pass. The full suite passes, with AI-1 unchanged.
2. `lint-imports`: every contract kept, including C8. `test_import_contracts.py` is updated.
3. **F2b** (only after RB-01 and RB-02 are explicitly authorized): with `G1CRM_RUN_DB_TESTS=1` against the bootstrapped local database, the integration tests listed above pass, and `current_setting('app.org_id', true)` is empty at the start of every transaction (T-DB-05). A logged `IntegrityError` contains no bound values.
4. No route uses a session that bypassed `UnitOfWork.begin` (an AST or route-dependency test, completed in F4).

#### 4.2.9 Database impact

- No schema change.
- F2a: none (no connection).
- F2b: connections as `crm_app`, `crm_auth` and `crm_platform` in tests, on a local bootstrapped database only, and only after RB-01 and RB-02 are explicitly authorized.

#### 4.2.10 Open questions and approval blockers

- **RB-01 [BLOCKER for F2b].** Authorization to run `ops/db/bootstrap_roles.sql` against a local, disposable PostgreSQL 16 instance and to connect to it for tests. The standing instruction in this engagement is not to connect to PostgreSQL or execute SQL, and it stays in force until the Project Owner explicitly lifts it for RB-01. Writing code and static tests does not need RB-01; connecting does. OQ-6 still blocks any non-local use.
  - **Decision (v0.3): approved by the Project Owner on 2026-12-14**, limited to a **new, local, disposable** PostgreSQL database. The existing development database is never used. Each run of the bootstrap script or of migrations still waits for the Project Owner's explicit confirmation that it may start.
- **RB-02 [BLOCKER for F2b and F3].**
  - Section 8 defines the configuration, and Section 8 has not been started.
  - 2.8.4 says the migration-role setting "is defined in Section 8".
  - The Project Owner must approve interim setting names for the six login identities, or have Section 8 written first.
  - [ASSUMPTION A-R2] proposes the pattern `G1CRM_DB_<IDENTITY>_USER`/`_PASSWORD`. That is a proposal, not a decision.
  - **Decision (v0.3): approved by the Project Owner on 2026-12-14.** The six interim pairs are: `crm_migrate`: `G1CRM_DB_MIGRATE_USER` / `G1CRM_DB_MIGRATE_PASSWORD`; `crm_app`: `G1CRM_DB_APP_USER` / `G1CRM_DB_APP_PASSWORD`; `crm_auth`: `G1CRM_DB_AUTH_USER` / `G1CRM_DB_AUTH_PASSWORD`; `crm_platform`: `G1CRM_DB_PLATFORM_USER` / `G1CRM_DB_PLATFORM_PASSWORD`; `crm_worker`: `G1CRM_DB_WORKER_USER` / `G1CRM_DB_WORKER_PASSWORD`; `crm_scheduler`: `G1CRM_DB_SCHEDULER_USER` / `G1CRM_DB_SCHEDULER_PASSWORD`. `G1CRM_DB_HOST`, `G1CRM_DB_PORT` and `G1CRM_DB_NAME` stay shared. `G1CRM_DB_USER` and `G1CRM_DB_PASSWORD` stay available for local development. No other database credential setting is introduced. Section 8 may later replace these names.
- **RB-07 [OPEN, affects F2 and F7].** LLD 1.2 places no file for the `crm_worker` and `crm_scheduler` engines. R-10 requires them. Recommended placement: the worker's and scheduler's own composition-root packages, because only they may use these identities. The Project Owner should confirm this, or Section 5 should settle it.

#### 4.2.11 Risks and prevention

| Risk | Prevention |
|---|---|
| Tenant setting leaks across pooled connections | Transaction-local `set_config` only; T-DB-05; AST test for session-level `SET` |
| A route or service reads before `begin` | `session` access before `begin` raises; F4 test that every route obtains its session through the UoW dependency |
| Event cycles | The 5-round limit raises (R-5) |
| Unit tests give false confidence | Every unit-tested behaviour that touches PostgreSQL has a real-database integration test in F2b; no mocked database is used as evidence of RLS behaviour |

#### 4.2.12 Complexity

**High.** It is the central security mechanism, and it needs real-database verification.

---

### 4.3 F3 — Database Schema, Migrations, RLS, Roles and Grants

#### 4.3.1 Purpose and responsibilities

- Implement the release-1 schema exactly as approved in Section 2:
  - revisions 0001–0012;
  - RLS and `FORCE` on every table;
  - policies, column grants, `SECURITY DEFINER` functions with owner changes and `EXECUTE` grants;
  - indexes.
- Complete the migration environment (2.8.4 steps 2 and 4).
- Create the ORM models of every module, for metadata only.
- Build and run the T-DB verification suite (2.9) against a bootstrapped database.

#### 4.3.2 Governing design

**Approved:** LLD 2.1 to 2.9 and the related items below.

| Item | Where |
|---|---|
| Conventions, naming, UUIDv7, keys, value sets | 2.1.1–2.1.7, N-1 to N-3 (2.11.5) |
| Tables | 2.2, 2.3.1–2.3.12 (with R-13, R-14, G3-1, G3-3, G3-6 to G3-8 applied in v0.6) |
| Roles, helpers, RLS, `auth` functions and login sequence, privileges, `sec` functions | 2.5.1–2.5.6 (X-5 applied), AD-1 (a), AD-2 (a) |
| Indexes | 2.6.1–2.6.3 |
| Lifecycle (archive, erasure, closure and purge, retention, sessions, temporary files) | 2.7.1–2.7.6 |
| Bootstrap outside Alembic; revision sequence; safe-migration rules; version table and migration connection | 2.8.1–2.8.4, D2-27 |
| Verification tests T-DB-01 to T-DB-34; T-ISO-05 to T-ISO-07 | 2.9 |
| Assumptions A-1 to A-17 | 2.10 |
| Security checklist | 2.13 |
| Architecture tests on models | T-ARCH-02, T-ARCH-03, T-ARCH-12 (1.17) |

**Draft or open items that touch F3:** G4-1 to G4-8 (Section 4 **[DRAFT]**), G5-1, G5-4, G5-6, G5-7, G5-8, G5-12, G5-16 (Section 5 **[DRAFT]**), OQ-4, OQ-6, PD-1 to PD-7, FC-1, FC-2 **[OPEN]**, and FRD open question 4 (AI limits) **[OPEN]**.

#### 4.3.3 Dependencies on earlier phases

- **F1:** shared enums, `ids.py`.
- **F2a:** `jobs/models.py`. F2b is verified on F3's revisions 0001 and 0002, so F3a and F2b interleave (Section 6).
- Bootstrapped local database (RB-01) and migration settings (RB-02).
- **Gate.** Until the Project Owner explicitly authorizes both RB-01 and RB-02, F3 work is limited to writing revision files, models and static tests that make no connection:
  - **No PostgreSQL connection.**
  - **No SQL execution.**
  - **No bootstrap script run.**
  - **No `alembic upgrade`, `downgrade`, `current` or `--autogenerate` against a database.**

  Offline SQL rendering (`alembic upgrade --sql`, which never connects) is allowed for review.

#### 4.3.4 Files to create or modify

| File | Action |
|---|---|
| `migrations/env.py` | Modify. **Step 2:** connect as `crm_migrate`, `SET ROLE crm_owner`, verify `current_user = 'crm_owner'`, otherwise stop; skipped only when the migration role is not configured (local development account, 2.8.4). **Step 4:** stop if `public.alembic_version` exists with no row while the `util` schema exists. Extend `MODEL_MODULES` in dependency order. Keep step 3 and every existing behaviour (URL only from settings, `version_table_schema="public"`, autogenerate filter, empty-autogenerate skip). |
| `migrations/versions/0001_foundation.py` … `0012_security_functions.py` | Create: 12 hand-reviewed revisions with the content of 2.8.2 |
| `src/g1crm/modules/<module>/repository/models.py` and `names.py` for identity (`auth` schema), platform, customers, leads, sales, work, dataio, notifications, audit, ai | Create (metadata only; no repositories yet) |
| `src/g1crm/modules/<module>/domain/enums.py` | Create where a module owns value sets (2.1.7; T-DB-10) |
| `src/g1crm/shared/jobs/models.py` | Created in F2a; checked here against 2.3.11 |
| `tests/db/` | Create: `conftest.py` (bootstrapped database, migration path, one-revision-at-a-time runner) and one test module per T-DB group (T-DB-01 … T-DB-34) |
| `tests/test_migrations_env.py` | Extend: static tests for steps 2 and 4 |
| `tests/test_<module>_models.py` | Create: name and constraint tests like the existing `test_organization_models.py` |
| `tests/architecture/test_tables.py` | Create: T-ARCH-02, T-ARCH-03, T-ARCH-12 (static part) |
| `ops/db/README.md` | Modify only if running revealed a documented step that is wrong. Any change goes to Project Owner review. |

#### 4.3.5 Ordered tasks

**F3a: steps 1 and the writing of revision files need no database. Every step that connects starts only after the Project Owner explicitly authorizes RB-01 and RB-02.**
1. Implement `env.py` steps 2 and 4, with static tests (no connection).
2. *After RB-01 and RB-02 authorization:* bootstrap a local disposable database. Record the run as evidence. Never on the development database of the backend README.
3. `0001_foundation`. Run T-DB-01, T-DB-06, T-DB-19 with UUID-T-06 and UUID-T-07 (4.1.7.2), T-DB-22, T-DB-32 and the version-table part of T-DB-33.
4. `0002_organization`, aligning with the existing models (T-DB-11 must show no difference). Then run F2b.
5. `0003_platform`. The `platform_settings` seed row uses the values Section 2.3.3 gives (FRD open question 4 open; placeholder values are already recorded in the LLD).
6. `0005_customers`, `0006_leads_sales`, `0007_work`, `0008_dataio_notifications`, `0009_audit`, `0010_ai`, `0011_jobs`, in the order of 2.8.2. Run T-DB-01 after each revision.

**F3b: needs RB-04.**

7. `0004_identity`: `auth` tables (2.3.2), `crm_fn_auth` policies, `auth.*` functions (2.5.4).

**F3c: needs F3b and RB-05.**

8. `0012_security_functions`: every `sec.*` function in 2.5.6, owner policies, `EXECUTE` grants. The organization, score, erasure, purge, maintenance and platform functions are fully specified. The queue functions wait for RB-05.

**F3d: verification.**

9. The full T-DB-01 to T-DB-34 suite on a fresh database, applied one revision at a time and then all at once. T-DB-11 (autogenerate shows no change). T-ARCH-12 (integration part). Downgrades in development only (2.8.3).

#### 4.3.6 Security requirements and architecture boundaries

- Every table gets RLS, `FORCE`, the `crm_owner` maintenance policy and grants **in the same revision** (2.8.2).
- Every `SECURITY DEFINER` function:
  - sets `search_path = pg_catalog, pg_temp`;
  - is owned by one `crm_fn_*` role;
  - revokes `PUBLIC`;
  - grants `EXECUTE` exactly as listed in 2.5.4 and 2.5.6.
- `CREATE` granted temporarily to a function owner is revoked before the revision ends (T-DB-32).
- No view unless `security_invoker = true`; no materialized view (2.8.3).
- Revisions run as `crm_owner` through `SET ROLE` from `crm_migrate` (2.8.4). Runtime logins never use the migration path (T-DB-20, T-DB-33).
- No role attribute changes, and no role creation, inside revisions. Roles come only from the bootstrap script (2.8.1).
- The development database and account of backend README section 2 are never a target of the bootstrap script or of T-DB tests.

#### 4.3.7 Tests

| Kind | Tests |
|---|---|
| Unit or static | Model name and constraint tests per module (like `test_organization_models.py`). Static `env.py` tests for steps 2 and 4. T-DB-10 (each `StrEnum` equals its CHECK list), static part. |
| Integration (real PostgreSQL; only after RB-01 and RB-02 are explicitly authorized) | **T-DB-01 to T-DB-34** (2.9). UUID-T-06 and UUID-T-07: the database default and its compatibility with application IDs, with the F1 validator. T-ISO-01, T-ISO-02. T-DB-01 after each revision. T-DB-33 with the owner policy removed in a disposable database (step 4 stops the migration). UUID-T-05 re-run with every new model. |
| Security | T-DB-02, -03, -04, -06, -07, -08, -09, -20, -21, -22, -23, -24, -26, -27, -29, -30, -31, -32, -33 are security tests by nature. The checklist of 2.13 is walked item by item and recorded. |
| Architecture | T-ARCH-02, T-ARCH-03, T-ARCH-12; T-DB-11 (names and autogenerate). |

#### 4.3.8 Acceptance criteria

1. On a fresh bootstrapped database, `alembic upgrade head` through the migration path succeeds, and `alembic current` (as `crm_owner`) reports `0012`.
2. Applying the revisions one at a time with T-DB-01 after each: T-DB-01 passes after every revision.
3. All T-DB-01 to T-DB-34 pass. **No test is skipped or marked expected-to-fail.** If a test cannot pass because of a blocked item, the phase is not accepted, and the blocker is reported.
4. T-DB-11: autogenerate against the migrated database writes no revision (the existing empty-autogenerate skip produces no file).
5. The 2.13 checklist is completed and recorded, with evidence per item.
6. The existing static tests (`test_bootstrap_sql.py`, `test_migrations_env.py`, `test_db_base.py`, `test_organization_models.py`) still pass.

#### 4.3.9 Database impact

- **High.** Creates the whole release-1 schema: 5 schemas, every table, every policy, every grant and every function.
- Only on local disposable databases, only after RB-01 and RB-02 are explicitly authorized, and only there until OQ-6 is decided and Section 8 defines environments.
- Before the first production deployment, revisions 0001–0012 may be squashed. After it, they are never edited (2.8.2).

#### 4.3.10 Open questions and approval blockers

- **RB-01, RB-02.** As in F2. **No connection, SQL, bootstrap or Alembic run against a database until both are explicitly authorized.**
- **RB-04 [BLOCKER for 0004 and, through dependency, 0012].**
  - Section 4 (draft) proposes changes to approved `auth` functions: G4-1 to G4-8, for example the return values of `rotate_refresh_token` and `reset_password`, a new `upgrade_password_hash`, and a 60-second token throttle.
  - Option (a): implement 0004 now, exactly as approved in 2.5.4. Accept that approved G4 changes will later need an edit before the first production deployment, which 2.8.2 permits until then.
  - Option (b): wait for the Section 4 decision on G4-1 to G4-8.
  - `0012` depends on 0004–0011, so F3 cannot complete until this is decided.
  - The roadmap does not choose.
- **RB-05 [BLOCKER for the queue part of 0012].**
  - G5-4: the `complete_job`, `fail_job` and `extend_lease` contracts are not specified enough to implement (retry delay, permanent-failure flag, error format, behaviour for the wrong worker).
  - G5-1: `identity.purge_expired` cannot be created under `ck_jobs__platform_type`. This also touches 0011.
  - G5-6: no cancel, requeue or dead-job listing.
  - G5-7: no queue aggregates.
  - G5-8, G5-12, G5-16: failure timestamp, type filter, retention batching.
  - Section 5 approval, or a targeted Project Owner decision on these gaps, is needed before the affected functions are written.
- **OQ-6 [OPEN].** Blocks bootstrap outside local development.
- **OQ-4, PD-1 to PD-7, FC-1, FC-2 [OPEN].** F3 builds the current design (FRD-literal), the interim that 2.14.1 states. PD-3 is a go-live blocker; it may change the erasure function later (FC-2).
- **FRD open question 4 (AI limits) [OPEN].** The seed values remain the placeholders the LLD records.

#### 4.3.11 Risks and prevention

| Risk | Prevention |
|---|---|
| A table exists, even briefly, without isolation | RLS, policy and grants in the same revision; one-revision-at-a-time T-DB-01 |
| Silent zero rows under `FORCE` hide a missing policy | T-DB-31 runs each documented read path and expects rows; step 4 of 2.8.4 |
| Definer-function privilege escalation | T-DB-07, T-DB-21, T-DB-22; `search_path` pinned; owners are `crm_fn_*` |
| Drift between models and migrations | T-DB-11 (autogenerate shows nothing); explicit names (N-1 to N-3) |
| Rework from unapproved Section 4 or 5 changes | RB-04 and RB-05 decided before the affected revisions are written |
| Bootstrap run against the wrong database | The script refuses unknown targets (provenance marker, ops/db/README.md); RB-01 restricts runs to a local disposable instance |

#### 4.3.12 Complexity

**High.** It is the largest and most security-critical phase.

---

### 4.4 F4 — API Composition Root

#### 4.4.1 Purpose and responsibilities

The HTTP composition root:

- the `ServiceContainer`, which builds module services per unit of work;
- FastAPI dependencies;
- the correlation-ID and security-header middleware;
- the mapping of `G1Error` to the ERR-01 envelope;
- event-handler wiring;
- the allowlist of unauthenticated routes;
- route classification (public, CRM, platform).

#### 4.4.2 Governing design

**Approved:**

| Item | Where |
|---|---|
| `api/app.py`, `container.py`, `deps.py`, `middleware.py`, `error_handlers.py`, `events_wiring.py`, `public_routes.py` | LLD 1.2 |
| Per-request context path: `auth.get_session` (`crm_auth`) → principal ID, organization ID, session state → `UserDirectory` under RLS in the tenant transaction → `ContextFactory` | LLD 1.5, R-1 |
| Wiring, `ServiceContainer`, `impl` imported only by composition roots | LLD 1.8.2 |
| Errors raised and handled; ERR-01 `{"error": {code, message, details, reference_id}}` | LLD 1.12.2, 3.4; R-12 |
| Versioning and URL conventions; media types and size limits; response envelope | LLD 3.2, 3.3 |
| Public endpoints; authorization | LLD 3.5.3, 3.5.4 |
| Organization and tenant context handling | LLD 3.7 |
| Optimistic concurrency, idempotency, long operations | LLD 3.9 |
| Response headers (`Cache-Control: no-store`, `Vary: Authorization`, `nosniff`, `no-referrer`, frame protection); no CORS headers | LLD 3.10.2 |
| Logging and privacy | LLD 3.10.4 |
| `OrganizationPlatformPort` built by the composition root with a `crm_platform` unit of work | X-6 |
| Every route depends on `get_request_context` or `get_platform_context`, except `public_routes.py` | T-ARCH-11 |

**Not to be implemented in F4:**

| Item | Status |
|---|---|
| Access-token format and verification, refresh cookie, CSRF, MFA step | Section 4 **[DRAFT]**; delivered with F5 |
| Nginx rate limits and proxy configuration | LLD 3.10.1 (approved as proposals, D3-35 numbers subject to load test); proxy configuration is Section 8 **[UNWRITTEN]** |

#### 4.4.3 Dependencies on earlier phases

- F1 (contexts, errors, logging) and F2 (UoW, engines).
- `get_request_context` and `get_platform_context` need F5 (F4b).

#### 4.4.4 Files to create or modify

| File | Action | Content |
|---|---|---|
| `src/g1crm/api/app.py` | Modify | Register middleware, error handlers, routers, lifespan of the per-identity engines |
| `src/g1crm/api/container.py` | Create | `ServiceContainer` building services per UoW; X-6 port construction |
| `src/g1crm/api/deps.py` | Create | `get_uow`. `get_request_context` and `get_platform_context` are added in F4b (with F5); F4a registers no authenticated route. |
| `src/g1crm/api/middleware.py` | Create | Correlation ID (generated or validated and bounded); security headers of 3.10.2; request size limits of 3.3.1 |
| `src/g1crm/api/error_handlers.py` | Create | Every `G1Error` subclass → status and ERR-01; unexpected exceptions → 500 with `reference_id` only, no internal detail; validation errors → the 3.4 format |
| `src/g1crm/api/events_wiring.py` | Create | Subscription table of 1.9 (populated as modules arrive in F6) |
| `src/g1crm/api/public_routes.py` | Create | Allowlist: `/health`, `/health/db` and the public endpoints of 3.5.3 as they are implemented |
| `src/g1crm/api/routes/health.py` | Modify | `/health/db` uses the F2 engine ping, no tenant session |
| `tests/api/` | Create | ERR-01 per error class; headers on every response; correlation-ID behaviour; size limits; unknown route → ERR-01 404 |
| `tests/architecture/test_endpoint_auth.py` | Create | T-ARCH-11 |
| `tests/architecture/test_service_signatures.py` | Create | T-ARCH-10 (passes vacuously until F6 adds Protocols; becomes binding then) |

#### 4.4.5 Ordered tasks

**F4a:**
1. `error_handlers.py` with a test per `G1Error` subclass (1.12.1 plus R-12).
2. `middleware.py`: correlation ID, the 3.10.2 headers, the 3.3.1 limits.
3. `container.py` and `get_uow`.
4. `events_wiring.py`; `public_routes.py`; T-ARCH-11.
5. Rewire `/health/db`. Remove the old `DbSession` route path (finishing F2 task 7).

**F4b (with F5):**

6. `get_request_context` per R-1 and `get_platform_context`, using the approved Section 4 mechanisms.

#### 4.4.6 Security requirements and architecture boundaries

- No route without a context dependency except the allowlist (T-ARCH-11).
- No authentication shortcut, development bypass, header-based identity or test-only route in production code. Tests obtain contexts only through `tests/factories/`.
- Errors never return stack traces, SQL or internal messages. `reference_id` links to the log record.
- Logs follow 3.10.4: no bodies, no query string, no `Authorization`, `Cookie` or `X-CSRF-Token`.
- Responses carry the 3.10.2 headers. No CORS headers are sent.
- `impl` modules are imported only by composition roots (C1, C2 and C5 of 1.14, added as modules arrive).

#### 4.4.7 Tests

| Kind | Tests |
|---|---|
| Unit | Error mapping per class; correlation-ID validation |
| Integration | `/health/db` against the bootstrapped database (gated) |
| Security | Headers present on success and error responses; no CORS headers; 500 response contains no exception text; oversize body → 413 in ERR-01. Through the real ASGI application: no query string in the server access log or application request log; LOG-T-01 to LOG-T-05 repeated end to end for a request carrying personal data in the body, the query string and the sensitive headers, and for a handler that raises with personal data in the exception message. |
| Architecture | T-ARCH-09 (deps side), T-ARCH-10, T-ARCH-11; contracts for `g1crm.api` as listed in 1.14 |
| API | The cross-cutting rows of the 3.11 matrix that need no authentication |

#### 4.4.8 Acceptance criteria

1. Every `G1Error` subclass has a passing test asserting its HTTP status and the ERR-01 body.
2. Every response in the API test suite carries the 3.10.2 headers.
3. T-ARCH-11 passes, and the route table contains only allowlisted routes until F5.
4. Full suite, ruff, mypy and lint-imports clean; AI-1 unchanged.

#### 4.4.9 Database impact

None (no schema change).

#### 4.4.10 Open questions and approval blockers

- F4b waits for Section 4 (via F5).
- D3-35 rate-limit numbers: approved as proposals, to be tuned by the load test. They are enforced in Nginx (Section 8) and in database tables already designed, not in F4 code.

#### 4.4.11 Risks and prevention

| Risk | Prevention |
|---|---|
| An endpoint added without authentication | T-ARCH-11 fails the build |
| Internal details leak in errors | Test that the 500 body equals the ERR-01 shape with a generic message |
| Temporary bypass left in place | No authenticated route is registered before F5; review checklist item "no bypass" in every phase |

#### 4.4.12 Complexity

**Medium.**

---

### 4.5 F5 — Identity and Authentication

#### 4.5.1 Purpose and responsibilities

- Signup, email verification, login, lockout, MFA for Super Admins, access and refresh tokens, sessions and revocation, password reset and change, email change, invitations.
- The `crm_auth` lookup path, through `identity.repository.auth_lookup`.
- `get_request_context` and `get_platform_context` (F4b).
- The Super Admin creation CLI (PLAT-01).

#### 4.5.2 Governing design

**Approved (usable as constraints only):**

| Item | Where |
|---|---|
| Request path | LLD 1.5, R-1 |
| `auth` tables | LLD 2.3.2 |
| `auth` functions and login sequence | LLD 2.5.4 |
| Who creates sessions | AD-2 (a): `crm_app` (and `crm_platform` for Super Admins) |
| Sessions, tokens, login attempts lifecycle | LLD 2.7.5 |
| Tokens and cookies; per-request authentication; public endpoints; authorization | LLD 3.5.1–3.5.4 |
| Endpoint catalogue `/auth` | LLD 3.8.1 |
| Enumeration resistance | LLD 3.10.5 |
| C8: only `identity.repository` uses `auth_engine` | LLD 1.14, R-10 |
| T-SEC-03; T-DB-24, -29, -30, -34 | 1.17, 2.9 |

**Not approved:**

| Item | Status |
|---|---|
| Section 4 as a whole: D4-1 to D4-24 (for example Argon2id parameters, HS256 tokens, CSRF design, TOTP, `ActorKind.AUTHENTICATION`, `IdentityPort`, `PlatformLoginPort`), R-16 to R-19, G4-1 to G4-8, OQ4-1 to OQ4-10, T-AUTH tests | **[DRAFT]** |
| CAPTCHA and email providers | OQ4-8, HLD 18 item 6, **[OPEN]** |
| Signing-key storage, secret management | Section 8 **[UNWRITTEN]** |

#### 4.5.3 Dependencies on earlier phases

F1, F2, F3 (including `0004_identity`), F4a. The email jobs depend on F7.

#### 4.5.4 Files to create or modify (after approval)

- `src/g1crm/modules/identity/`:
  - `service/` (`interface.py`, `dtos.py`, `events.py`, `impl.py`), `domain/`;
  - `repository/` (`models.py` from F3, `auth_lookup.py`);
  - `api/` (`router.py`, `schemas.py`), `handlers.py`, `jobs.py`.
- `src/g1crm/modules/platform/`: the Super Admin login parts, and the port proposed in Section 4, if approved.
- `src/g1crm/api/deps.py`: F4b.
- `src/g1crm/shared/email/sender.py`: the protocol, plus an adapter once a provider is chosen.
- `src/g1crm/cli/platform_admin.py`.
- `pyproject.toml`: new dependencies, only once approved (RB-08).
- Tests:
  - `tests/unit/identity/`, `tests/integration/identity/`, `tests/api/auth/`;
  - `tests/architecture/` (T-AUTH-50 if approved, T-ARCH-11 binding);
  - `tests/isolation/` (T-SEC-03).

#### 4.5.5 Ordered tasks

1. **Project Owner review and decision on Section 4 (RB-06a).** Includes G4-1 to G4-8, which feed back into F3 (RB-04).
2. Decision on OQ4-8 providers, and on the cryptography and token libraries (RB-08).
3. Section 8 decisions for key and secret storage.
4. Only then: write an F5 implementation plan from the approved Section 4. Implement in the order the approved Section 4 gives.

#### 4.5.6 Security requirements and architecture boundaries

These come from approved sections and hold whatever Section 4 decides:

- Identity comes only from a verified token or a session row. Role, team and status are reloaded under RLS on every request (R-1, VIS-11).
- A deactivated user or a suspended organization fails the next request (T-SEC-03, T-DB-29).
- `crm_auth` stays lookup-only (AD-2 (a)).
- Uniform responses for signup, forgot password, resend and change email; one login failure code with a dummy check (3.10.5).
- One-time tokens never appear in URLs (3.10.4). Token columns hold 32-byte hashes (T-DB-30).
- No authentication bypass of any kind, in any environment.

#### 4.5.7 Tests

| Kind | Tests |
|---|---|
| Unit, integration, API | From the approved Section 4. Draft names today: T-AUTH-01 onward. |
| Security | T-SEC-03; T-DB-24, -29, -30, -34; the enumeration measures of 3.10.5 |
| Architecture | T-ARCH-11 (binding from F5 on); C8; the T-AUTH-50 equivalent if approved |

#### 4.5.8 Acceptance criteria

These are defined when Section 4 is approved. They include at least:

- T-SEC-03, T-DB-24, T-DB-29, T-DB-30 and T-DB-34 pass;
- every 3.8.1 endpoint passes its 3.11 rows;
- T-ARCH-11 passes with authenticated routes registered.

#### 4.5.9 Database impact

- None beyond F3's `0004_identity`.
- Changes to `auth` functions from G4-x would arrive as revision edits before first production deployment, or as new revisions afterwards.

#### 4.5.10 Open questions and approval blockers

- **RB-06a [BLOCKER]:** Section 4 approval.
- **RB-08 [BLOCKER]:** new dependencies. `pyproject.toml` has no password-hashing, token or TOTP library today; Section 4 names none. Any addition needs Project Owner approval.
- **OQ4-8 [OPEN]:** providers.
- **PD-3 [OPEN, go-live]:** privacy dependencies of providers.
- **Section 8 [UNWRITTEN]:** secrets.

#### 4.5.11 Risks and prevention

| Risk | Prevention |
|---|---|
| Pressure to stub login so other phases can show screens | F6 tests use `tests/factories/`. No route needs a stub. Rule: no authenticated route before F5 |
| Implementing draft decisions early | This roadmap lists F5 as blocked. Review rejects any F5 code before RB-06a |
| Later G4 changes force schema rework | RB-04 decided with RB-06a |

#### 4.5.12 Complexity

**High.**

---

### 4.6 F6 — CRM Domain Services

#### 4.6.1 Purpose and responsibilities

Module services, domain rules, repositories and routers for:

- **organization:** settings, users, teams, pipeline stages, AI switch, closure;
- **customers:** customers and contacts;
- **leads:** including conversion, duplicates and bulk actions;
- **sales:** opportunities and stages;
- **work:** tasks and activities;
- **reporting:** metrics only, R-6;
- **notifications;**
- **audit:** audit trail, archive rules, erasure;
- **dataio:** CSV import and export;
- **platform:** the Super Admin console, after F5.

#### 4.6.2 Governing design

**Approved:**

| Item | Where |
|---|---|
| Module responsibilities; layers and boundaries | LLD 1.3, 1.13, 1.14 (C1 to C10) |
| Visibility | 1.6, R-3 |
| Repositories | 1.7 |
| Service interfaces and wiring; new and changed methods | 1.8.1–1.8.3, R-11 (3.15.1) |
| Dependency-inversion ports | R-15 (D3-36) resolving X-1 to X-3; X-6 |
| Events table | 1.9, R-5 |
| Reporting boundary | R-6 |
| AI score ownership (`LeadService.record_ai_score(ctx, lead_id, score_record_id)` via `sec.apply_ai_score`) | R-9 |
| Endpoint catalogue | 3.8.2–3.8.16, 3.8.21 |
| Idempotency and concurrency; input handling | 3.9, 3.10.3 |
| API acceptance matrix | 3.11 |
| Archive and restore; erasure; closure | 2.7.1–2.7.3 |
| Architecture and isolation tests | T-ARCH-02, -03, -05 (for `@read_only` methods used by AI tools), -07, -08, -10; T-ISO-03, T-ISO-04; T-SEC-05 |

**Open with LLD interim behaviour:**

| Item | LLD interim |
|---|---|
| D3-20, D3-24 | "Rules as written in 3.8" |
| D3-38 partial success | "Per-lead results, as specified" |
| OQ3-3 | No contact filters for industry or size |
| FC-1 | Not adopted |
| FC-3, OQ3-4 | As 3.8.18 |
| PD-1 to PD-7 | Current design (FRD-literal); PD-3 go-live blocker |
| OQ-4 | Metadata kept |

**Draft:** dataio and maintenance job lifecycles (Section 5); import and export file storage (G5-10, A-2; Section 8).

#### 4.6.3 Dependencies on earlier phases

- **Services and integration tests:** F1, F2, F3.
- **Routers:** F4.
- **Authenticated endpoint tests:** F5.
- **dataio jobs and `maintenance.*` handlers:** F7.
- **platform module:** F5.

#### 4.6.4 Files to create or modify

For each module `m` in {organization, customers, leads, sales, work, reporting, notifications, audit, dataio, platform}, per the reference layout of 1.2:

- `src/g1crm/modules/m/service/` (`__init__.py`, `interface.py`, `dtos.py`, `events.py`, `impl.py`);
- `domain/`;
- `repository/repository.py` (models from F3);
- `api/router.py`, `api/schemas.py`;
- `handlers.py`, `jobs.py` (jobs registered in F7).

Plus:

- `src/g1crm/api/container.py`, `events_wiring.py`, `app.py`: register services, handlers and routers.
- `pyproject.toml`: contracts C1 to C10 completed as the packages appear.
- `tests/unit/<m>/`, `tests/integration/<m>/`, `tests/api/<m>/` (authenticated parts after F5).
- `tests/isolation/`: T-ISO-03, T-ISO-04 with the shared role fixture.
- `tests/architecture/`: T-ARCH-08, T-ARCH-10 binding; T-SEC-05.

#### 4.6.5 Ordered tasks

The order follows module dependency (1.13), lowest first, so that each service's dependencies exist:

1. **organization:** users, teams, pipeline stages, settings. Includes `UserDirectory` for R-1, needed by F4b.
2. **audit:** the audit writer, used by every later module (T-SEC-05).
3. **customers:** with the R-15 ports `OpenOpportunityPort` (X-1) and `LeadDuplicatePort` (X-2).
4. **leads:** status machine, conversion, duplicates, bulk actions (D3-38), `record_ai_score` (R-9).
5. **sales:** opportunities, stage changes; stage removal starts in sales (X-3); `CurrencyUsagePort`.
6. **work:** tasks and activities with the R-3 paths.
7. **notifications.**
8. **reporting:** `metrics(ctx, period)` per module (R-6). Test that `SalesMetrics` and `TaskMetrics` have no AI fields.
9. **audit erasure and closure flows:** via the `sec` functions of 0012.
10. **dataio:** after F7 and the storage decision.
11. **platform:** after F5.
12. **Routers:** for each module once F4 exists. Authenticated API tests run after F5.

#### 4.6.6 Security requirements and architecture boundaries

- Every service method takes `ctx` first (T-ARCH-10) and calls `ctx.require` for its permission.
- Every repository method takes `scope` first (T-ARCH-07).
- Invisible or malformed IDs return 404 (VIS-08, T-ISO-03).
- Duplicate hits outside visibility are only counted (3.10.5).
- `OrgScope(DUPLICATE_CHECK)` only in duplicate checks; `SYSTEM_JOB` only in `jobs.py` (T-ARCH-08).
- Only audit inserts into audit tables (T-SEC-05).
- No cross-module `relationship()` (T-ARCH-03). No cross-module table access (T-ARCH-02).
- Methods used by AI tools are marked `@read_only` and are on public Protocols (T-ARCH-05, needed by AI-9).
- Text search escapes `%` and `_`; values are always bound (3.10.3).

#### 4.6.7 Tests

| Kind | Tests |
|---|---|
| Unit | Domain rules per module: lead status machine, conversion (LEAD-10 to LEAD-14), normalization, opportunity rules, task and activity relations |
| Integration | Each service against the migrated database through `UnitOfWork`, with contexts from `tests/factories/`. Events and handlers in one transaction. T-DB-12 (erasure), T-DB-15, T-DB-18 at service level |
| Security | T-ISO-03; T-ISO-04 (every role × list, search, get, export, dashboard); T-SEC-05 |
| Architecture | C1 to C10 complete; T-ARCH-02, -03, -05, -07, -08, -10 |
| API | The 3.11 rows per endpoint (after F5 for authenticated ones) |

#### 4.6.8 Acceptance criteria

1. Every 3.8 endpoint in scope has its 3.11 acceptance rows passing.
2. T-ISO-03 and T-ISO-04 pass for every implemented module.
3. `lint-imports`: every contract C1 to C10 kept (T-ARCH-01).
4. Every service Protocol method has `ctx` first (T-ARCH-10). Every repository method has `scope` first (T-ARCH-07).
5. No open-decision behaviour is implemented other than the LLD's stated interim. Each interim site carries a reference to its decision ID in code comments and in a test name.

#### 4.6.9 Database impact

- No schema change (all tables from F3).
- Data-changing behaviour runs only through `UnitOfWork` and the approved `sec` functions.

#### 4.6.10 Open questions and approval blockers

- **RB-06b [recommended decisions before the affected module].**
  - D3-24 before the customers and sales create services.
  - D3-20 before archive and restore.
  - D3-38 partial success before bulk lead actions.
  - OQ3-3 before the contact filters.
  - The LLD interim allows implementation. Deciding first avoids rework.
- **PD-3 [go-live blocker].** May extend the erasure scope (FC-2).
- **dataio:** waits for Section 5 (job lifecycle), Section 8 (storage) and G5-10/G5-11.
- **platform:** waits for F5.

#### 4.6.11 Risks and prevention

| Risk | Prevention |
|---|---|
| Upward imports between modules (X-1 to X-3) | R-15 ports; C1 layers contract |
| Visibility gaps in a single endpoint | One shared T-ISO-04 fixture covering every role and every read path |
| AI tools later need methods that are not read-only | Mark `@read_only` at creation; T-ARCH-05 once AI-9 starts |
| Scope creep from open product decisions | Interim behaviour only, labelled with the decision ID |

#### 4.6.12 Complexity

**High.** It is the largest functional surface, made of many Medium modules.

---

### 4.7 F7 — Worker, Queue and Scheduler

#### 4.7.1 Purpose and responsibilities

- **Worker composition root:** claims jobs through the `sec` queue functions, builds the context per job, runs the registered handler, and records the outcome.
- **Scheduler composition root:** enqueues periodic and maintenance jobs through the `sec` scheduler functions, as a single instance.
- **Job registry:** per-job-type permission declarations (R-7).

#### 4.7.2 Governing design

**Approved:**

| Item | Where |
|---|---|
| `JobQueue`, `JobRunner`, `JobHandler`, registry, scheduler advisory lock, per-organization AI concurrency | LLD 1.10 |
| The runner uses only `sec.claim_jobs`, `complete_job`, `fail_job`, `extend_lease`. The scheduler has no ORM access and uses only `sec.orgs_needing`, `enqueue_maintenance_job`, `enqueue_platform_job`. This **overrides** the "SELECT … FOR UPDATE SKIP LOCKED" wording in the 1.10 docstring. | R-2 |
| Per-job-type permission declarations and scopes | R-7 |
| Identity split: `crm_worker`, `crm_scheduler` | AD-1 (a) |
| `jobs` table, job binding, `assert_running_job`, queue and enqueue functions | 2.3.11, 2.5.6 |
| Jobs use current permissions | T-SEC-04 |
| Job binding and queue tests | T-DB-17, T-DB-21, T-DB-23, T-DB-26 |
| Contract: `g1crm.api` must not import worker-only `sec` wrappers | R-10 |

**Not approved:**

| Item | Status |
|---|---|
| Section 5 as a whole: D5-1 to D5-24 (in-house runner, polling, payload versioning, heartbeat, backoff, ticket guard, scheduler lock details), R-20 to R-23 (multi-UoW handlers, context mode), G5-1 to G5-16, OQ5-1 to OQ5-9 | **[DRAFT]** |
| Process supervision, worker and scheduler credentials, metrics shipping | Section 8 **[UNWRITTEN]** |

LLD 5.26 itself states that the queue core needs G5-4 and R-20 to R-22.

#### 4.7.3 Dependencies on earlier phases

- F1, F2 (`JobQueue` insert path), F3 (`0011`, `0012` queue functions).
- F6 for handlers.
- F5 for `email.send`.

#### 4.7.4 Files to create or modify (after approval)

- `src/g1crm/worker/main.py`, `runner.py`, `registry.py`.
- `src/g1crm/scheduler/main.py`, `schedule.py`.
- `src/g1crm/modules/<m>/jobs.py` for each module with jobs.
- Worker and scheduler engine modules (placement per RB-07).
- `pyproject.toml`: the R-10 contract and the worker and scheduler contracts of 1.14.
- `tests/jobs/`: runner, registry, scheduler deduplication.
- `tests/isolation/`: T-SEC-04.
- `tests/architecture/`: T-ARCH-08 extended to the R-7 declarations.

#### 4.7.5 Ordered tasks

1. **Project Owner decision on Section 5 (RB-06c),** including G5-4 (needed by F3 0012) and R-20 to R-22.
2. Section 8 decisions for running the processes and their credentials.
3. Only then: an F7 implementation plan from the approved Section 5. The expected order:
   1. registry with R-7 declarations;
   2. runner over the `sec` functions;
   3. scheduler with advisory lock and periodic table;
   4. module handlers.

#### 4.7.6 Security requirements and architecture boundaries

These come from approved sections:

- The worker connects only as `crm_worker`; the scheduler only as `crm_scheduler`.
- The scheduler touches no table directly (R-2; T-DB-09).
- A job acting for a user reloads that user's current state. A deactivated user fails with `PermissionDenied` (T-SEC-04).
- A System job carries only its declared permissions (R-7). Least privilege is service-enforced; at database level `crm_worker` keeps tenant rights (R-7 note).
- Destructive and platform functions run only for a running job created by the scheduler (job binding, 2.5.6).
- `g1crm.api` cannot import worker-only wrappers (R-10).

#### 4.7.7 Tests

| Kind | Tests |
|---|---|
| Unit | Registry declarations complete for every `JobType`; context selection per declaration |
| Integration | T-DB-17 (no double claim, lease reclaim, wrong worker refused); T-DB-23; T-DB-26; runner end to end on the bootstrapped database |
| Security | T-SEC-04; T-DB-21 for `crm_worker` and `crm_scheduler` |
| Architecture | R-10 contract; T-ARCH-08 extended; the worker and scheduler contracts of 1.14 |

#### 4.7.8 Acceptance criteria

These are defined with the approved Section 5. They include at least:

- T-DB-17, T-DB-23, T-DB-26 and T-SEC-04 pass;
- every `JobType` has an R-7 declaration (test);
- the R-10 contract is kept.

#### 4.7.9 Database impact

- None beyond F3 (0011, 0012).
- Any approved G5 change becomes a revision edit before first production deployment, or a new revision after it.

#### 4.7.10 Open questions and approval blockers

- **RB-06c [BLOCKER]:** Section 5 approval.
- **RB-05:** the G5 queue-function gaps (shared with F3).
- **RB-07:** placement of the worker and scheduler engines.
- **Section 8 [UNWRITTEN].**
- **AD-1:** approved; the HLD 6.2 text is not yet amended (a document update, not a blocker).

#### 4.7.11 Risks and prevention

| Risk | Prevention |
|---|---|
| A queue library or direct table claims creeping in | R-2 is approved; review rejects any claim path other than `sec.claim_jobs` |
| Long AI calls inside one transaction (G5-2) | Wait for R-20 and R-30 decisions; never extend timeouts to fit |
| Duplicate scheduler instances | Advisory lock (1.10) plus dedupe keys (2.3.11) |

#### 4.7.12 Complexity

**High.**

---

## 5. Dependency Matrix

Read the rows: the phase in the row needs the phase or decision in the column.

| Needs → | F1 | F2a | F2b | F3a | F3b (0004) | F3c (0012) | F4a | F5 | F6 | F7 | RB-01 | RB-02 | RB-04 | RB-05 | Sec. 4 | Sec. 5 | Sec. 8 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **F1** | – | | | | | | | | | | | | | | | | |
| **F2a** | ● | – | | | | | | | | | | | | | | | |
| **F2b** | ● | ● | – | ● (0001, 0002) | | | | | | | ● | ● | | | | | |
| **F3a** | ● | ● | | – | | | | | | | ● | ● | | | | | ○ (non-local) |
| **F3b** | ● | ● | | ● | – | | | | | | ● | ● | ● | | ○ (G4) | | |
| **F3c** | ● | ● | | ● | ● | – | | | | | ● | ● | | ● | | ○ (G5) | |
| **F4a** | ● | ● | | | | | – | | | | | | | | | | |
| **F4b** | ● | ● | ● | ● | ● | | ● | ● | | | | | | | ● | | ● |
| **F5** | ● | ● | ● | ● | ● | ● | ● | – | | ○ (email jobs) | ● | ● | ● | | ● | ○ | ● |
| **F6 (services)** | ● | ● | ● | ● | | ● (erasure, closure, scores) | | | – | | ● | ● | | | | | |
| **F6 (routes)** | ● | ● | ● | ● | ● | ● | ● | ● | ● | | ● | ● | ● | | ● | | |
| **F6 (dataio)** | ● | ● | ● | ● | | ● | ● | ● | ● | ● | ● | ● | | ● | | ● | ● |
| **F7** | ● | ● | ● | ● | ● | ● | ● | | ○ (handlers) | – | ● | ● | | ● | | ● | ● |

● = hard dependency; ○ = partial dependency (only the named part).

---

## 6. Implementation Sequence

| Order | Step | Start condition | Output | Needs Project Owner approval to start? |
|---|---|---|---|---|
| 1 | **F1** shared kernel | Now. RB-03 is not needed: its case is isolated (4.1.10) | Section 4.1 deliverables | No (approved design); acceptance of this roadmap |
| 2 | **F2a** UoW and repositories, unit level | F1 accepted | Section 4.2 F2a deliverables | No |
| 3 | **F4a** composition root without authentication | F2a accepted | Section 4.4 F4a deliverables | No |
| 4 | **F3a** env.py steps 2 and 4; revisions 0001–0003, 0005–0011 | Writing code and static tests: after F2a. **Any connection, SQL, bootstrap or Alembic run: only after RB-01 and RB-02 are explicitly authorized** | Revisions plus T-DB tests for the tables present | **Yes** (RB-01, RB-02) |
| 5 | **F2b** UoW integration | RB-01 and RB-02 explicitly authorized; F3a 0001 and 0002 applied | T-DB-05, T-ISO-01 | **Yes** (RB-01, RB-02) |
| 6 | **F6 services, part 1:** organization, audit, customers, leads, sales, work, notifications, reporting (services, repositories, integration tests; no authenticated routes) | F2b and F3a | Section 4.6 tasks 1–8 | No for approved scope; RB-06b recommended per module; RB-03 decided before `work` goes into service |
| 7 | **Section 4 review → RB-04, RB-06a, RB-08** | Project Owner | Approved Section 4 | **Yes** |
| 8 | **F3b** 0004_identity | RB-04 decided | Revision 0004; T-DB-24, -29, -30, -34 | **Yes** (RB-04) |
| 9 | **Section 5 review → RB-05, RB-06c, RB-07** | Project Owner | Approved Section 5 | **Yes** |
| 10 | **F3c** 0012_security_functions; full T-DB suite | F3b and RB-05 | All T-DB-01 to T-DB-34 passing | **Yes** (RB-05) |
| 11 | **F5** identity, plus **F4b** request and platform context dependencies | Steps 7, 8, 10; Section 8 secrets | Section 4.5 deliverables | **Yes** (RB-06a, RB-08, Section 8) |
| 12 | **F6 routes** for all modules; F6 erasure, closure, platform | F5 | Section 4.6 tasks 9, 11, 12 | No beyond earlier approvals |
| 13 | **F7** worker, queue, scheduler | Steps 9, 10; Section 8 | Section 4.7 deliverables | **Yes** (RB-06c, Section 8) |
| 14 | **F6 dataio** | F7; storage decision | Section 4.6 task 10 | **Yes** (G5-10 / A-2 and Section 8) |

Steps 1–3 and 6 can run while Sections 4, 5 and 8 are reviewed. Steps 7 and 9 are Project Owner reviews. They can run in parallel with steps 1–6.

Every phase ends with a Project Owner acceptance review of its evidence (Section 8.3). Starting the next phase does not imply that acceptance.

---

## 7. Approval and Blocker Register

| ID | Item | Affects | Type | What the Project Owner is asked to decide | Source in LLD | Status |
|---|---|---|---|---|---|---|
| RB-01 | Local disposable bootstrapped database | F2b, F3, F5–F7 integration tests | Explicit authorization | Allow running `ops/db/bootstrap_roles.sql` (superuser required) and connecting to a **local, disposable** PostgreSQL 16 instance for T-DB, T-ISO and integration tests. Not the development database; not outside local development. **Until it is given explicitly, together with RB-02, nothing connects, executes SQL or runs the script.** | 2.8.1, 2.9, ops/db/README.md; standing instruction "do not connect to PostgreSQL or execute SQL" | **Approved** by the Project Owner on 2026-12-14 (v0.3). Scope: a new, local, disposable PostgreSQL database only; never the existing development database. Each bootstrap or migration run still waits for the Project Owner's explicit go-ahead. |
| RB-02 | Settings for per-role credentials and the migration role | F2b, F3, F7 | Explicit authorization (Section 8 unwritten) | Approve interim setting names for `crm_app`, `crm_auth`, `crm_platform`, `crm_worker`, `crm_scheduler` and `crm_migrate`, or write Section 8 first. Required with RB-01 before any database connection. | 2.8.4 ("the setting is defined in Section 8"), R-10 | **Approved** by the Project Owner on 2026-12-14 (v0.3): `crm_migrate`: `G1CRM_DB_MIGRATE_USER` / `G1CRM_DB_MIGRATE_PASSWORD`; `crm_app`: `G1CRM_DB_APP_USER` / `G1CRM_DB_APP_PASSWORD`; `crm_auth`: `G1CRM_DB_AUTH_USER` / `G1CRM_DB_AUTH_PASSWORD`; `crm_platform`: `G1CRM_DB_PLATFORM_USER` / `G1CRM_DB_PLATFORM_PASSWORD`; `crm_worker`: `G1CRM_DB_WORKER_USER` / `G1CRM_DB_WORKER_PASSWORD`; `crm_scheduler`: `G1CRM_DB_SCHEDULER_USER` / `G1CRM_DB_SCHEDULER_PASSWORD`. Host, port and name stay shared; the development pair `G1CRM_DB_USER`/`G1CRM_DB_PASSWORD` stays. No other credential setting. |
| RB-03 | Viewer whose scope shows nothing (VIS-05; R-3 "scope `NONE`") and tasks assigned to that Viewer | F6 `work` going into service; the isolated case in F1 and F2 | Clarification of conflicting LLD texts (4.1.10, quoted there) | Which rule applies until PD-7 is decided: R-3 bullet 3 ("only if PD-7 confirms it") or PD-7's current design ("they see tasks assigned to them"); or decide PD-7 itself | 2.15 R-3; 2.11.3 PD-7; 2.14.1 | [OPEN]. **Does not block F1** (case isolated, fail-closed, neither interpretation implemented). Blocks the F6 `work` module going into service. |
| RB-04 | `0004_identity` versus G4-1 to G4-8 | F3b, F3c, F5 | Sequencing | (a) build 0004 per approved 2.5.4 now, or (b) wait for the Section 4 G4 decisions | 2.5.4, 2.8.2; 4.x G4-1 to G4-8 [DRAFT] | **[BLOCKER]** |
| RB-05 | Queue-function gaps | F3c, F7 | Design gap | Decide G5-1, G5-4, G5-6, G5-7 (and G5-8, G5-12, G5-16), by approving Section 5 or by targeted decisions | 2.3.11, 2.5.6; 5.x [DRAFT] | **[BLOCKER]** |
| RB-06a | Section 4 approval | F5, F4b | Section approval | Approve or revise Section 4 (D4-1 to D4-24, R-16 to R-19, OQ4-1 to OQ4-10) | Section 4 [DRAFT] | **[BLOCKER]** |
| RB-06b | Section 3 open requests | F6 | Product decisions | D3-20, D3-24, D3-38 partial success, OQ3-3 (FC-3 and OQ3-4 for AI-8) | 3.13.1 | [OPEN]; LLD interim exists; decide before the affected module |
| RB-06c | Section 5 approval | F7, F3c, F6 dataio, AI-11 | Section approval | Approve or revise Section 5 (D5-1 to D5-24, R-20 to R-23, G5-x, OQ5-x) | Section 5 [DRAFT] | **[BLOCKER]** |
| RB-07 | Placement of worker and scheduler engines | F2, F7 | Structure | Confirm placement within the worker and scheduler packages, or settle it in Section 5 | 1.2, R-10 | [OPEN] |
| RB-08 | New dependencies for identity | F5 | Dependency | Approve the password-hashing, token and TOTP libraries, and their version pins | `pyproject.toml` (none present); Section 4 [DRAFT] | **[BLOCKER]** |
| RB-09 | Section 8 | F3 (non-local), F5 secrets, F7 processes, F6 dataio storage, AI-14 | Section not written | Commission and approve Section 8 | Planned Sections table | **[BLOCKER]** for those parts |
| — | OQ-6 managed PostgreSQL | Bootstrap outside local development | Operations | As recorded | 2.11.1, 2.14.1 | [OPEN] |
| — | PD-3 erasure scope | Go-live; erasure function (FC-2) | Privacy | As recorded | 2.11.3 | [OPEN]; go-live blocker |
| — | PD-1, PD-2, PD-4 to PD-7, OQ-4, FC-1, FC-2 | F3, F6 | Product and privacy | As recorded | 2.11.3, 2.11.4 | [OPEN]; interim = current design |
| — | FRD open question 4 (AI limits) | F3 seed values | Product | As recorded | 2.3.3, FRD | [OPEN]; placeholders |
| — | D3-35 rate-limit numbers | Section 8 (Nginx) | Load test | Tune in the load test | 3.13.1 | Approved as proposals |
| — | AD-1 HLD 6.2 text | Documentation | Document update | Amend HLD 6.2 | 2.14.1 | Approved; text pending |
| — | Section 1 consolidation (R-1 to R-15, X-1 to X-6, R-24, CL1-1) | Documentation | Document update | Fold the refinements into Section 1 | 1.19, 3.13.1 | Approved; text pending. Implementation follows the refinements meanwhile. |

**Phases that need Project Owner approval before they start:**

- F3 (RB-01, RB-02, and RB-04 and RB-05 for its later parts);
- F5 (RB-06a, RB-08, RB-09);
- F7 (RB-06c, RB-09);
- F6 dataio (RB-06c, RB-09).

F1, F2a and F4a need no approval to start beyond acceptance of this roadmap. F1 does not need RB-03. F6 services need none beyond RB-01 and RB-02 (shared with F3). The F6 `work` module also needs RB-03 before it goes into service.

**Every phase needs the Project Owner's acceptance of its evidence before it is considered complete.**

---

## 8. Testing and Quality Gates

### 8.0 Database authorization gate (all phases)

Until the Project Owner explicitly authorizes **both** RB-01 and RB-02, no phase may:

- connect to any PostgreSQL instance;
- execute SQL;
- run `ops/db/bootstrap_roles.sql`;
- run Alembic against a database (`upgrade`, `downgrade`, `current`, `stamp`, `--autogenerate`);
- set `G1CRM_RUN_DB_TESTS=1`.

This includes the local development database.

Allowed before authorization:

- writing revision files, models and tests;
- static tests;
- offline SQL rendering (`alembic upgrade --sql`, which never connects).

Test results that needed a database are never reported as passing before the authorization. They are reported as "not run (RB-01/RB-02)".

### 8.1 Gate for every change (all phases)

Run from `backend/` with the project environment:

1. `pytest -q`: all pass. The only skips are tests gated by `G1CRM_RUN_DB_TESTS`; any new skip needs a stated reason.
2. `ruff check .`: clean.
3. `ruff format --check .`: clean.
4. `mypy src` (strict): clean. New test packages are also clean under mypy strict, like the AI and architecture tests today.
5. `lint-imports` with `PYTHONPATH=src`: every contract kept, 0 broken. `test_import_contracts.py` lists exactly the configured contracts.
6. AI-1 preservation:
   - `untrusted.py`, `test_untrusted.py` and `test_crm_data_wrapper.py` unchanged, unless a separately approved AI change says otherwise;
   - the three AI-1 import-linter contracts (C4 partial, C3 partial, C7 partial) present and unchanged;
   - `test_import_contracts.py` only extended, never relaxed;
   - T-AI-49 passes.
7. No new dependency without Project Owner approval. No change to `.env`. No secrets in code, tests or logs.
8. No authentication bypass, mock-only security evidence or temporary security relaxation.

### 8.2 Gate for phases that touch the database (F2b, F3, F5, F6 integration, F7)

These run only after the 8.0 authorization, against a local, disposable database created by the bootstrap script (RB-01), with `G1CRM_RUN_DB_TESTS=1`:

1. Revisions apply through the migration path (`crm_migrate` → `SET ROLE crm_owner`), one at a time with T-DB-01 after each, then from scratch to head.
2. Every T-DB test relevant to the phase passes. At F3 completion, all T-DB-01 to T-DB-34 pass.
3. T-ISO-01, T-ISO-02 (F3); T-ISO-03, T-ISO-04 (F6); T-SEC-03 (F5); T-SEC-04 (F7); T-SEC-05 (F6).
4. T-DB-11: autogenerate produces no revision.
5. The development database of backend README section 2 is never used for these tests.

### 8.3 Phase acceptance evidence (what the Project Owner receives)

For each phase:

- the list of files changed;
- the output of every gate command;
- the list of tests added, mapped to the LLD test IDs;
- a statement of every open decision the phase touched, and how the LLD interim was followed;
- any deviation from the LLD. A deviation is never made silently: it is stopped and raised as a decision request.

### 8.4 CI

- No CI configuration exists in the repository.
- Until one exists, the gates are run locally and their output is attached to the phase evidence.
- Setting up CI (and the container PostgreSQL it needs for T-DB) is infrastructure. It needs Project Owner approval and probably Section 8.

---

## 9. AI Implementation Dependency Mapping

AI step names follow the approved AI implementation plan (B-01 to B-25 are that plan's decision IDs).

| AI step | Content | Foundation needed | Other blockers (from the AI plan) | Can start before F1–F7? |
|---|---|---|---|---|
| AI-1 | Encoder and contracts | None | – | **Done** (`bf8a050`, `513da11`) |
| AI-2 | Record handles, AI text grammar, answer validation | None | B-03 (R-25, C12), B-23 (test method for T-AI-29) | Yes |
| AI-3 | Model-facing schemas; scoring and follow-up validators | None | B-03 | Yes |
| AI-4 | `AISettings`, client policy, prompt registry, templates, estimates | None (settings only) | B-24 (`AISettings` fields and location); `versions.lock` releases need AI-13 (B-13) | Yes |
| AI-5 | Claude gateway | None | B-04, B-05, B-22 (`anthropic` dependency), B-24 | Yes, after those decisions |
| AI-6 | AI repository, log writer, usage meter | **F1, F2, F3** (`0010_ai`, `0012` score and usage functions) | B-11 for threshold notifications (also needs F6 notifications); releasing abandoned reservations needs Section 5 (B-18) | No |
| AI-7 | Context builders | **F6** (leads, customers, sales, work services and DTOs) | – | No |
| AI-8 | Follow-up service and route | **F4, F5, F6** | B-08 (R-29), B-12 (language) | No |
| AI-9 | Tools | **F6** (`@read_only` service methods, T-ARCH-05) | B-06 (R-28), B-07 (G6-3) | No |
| AI-10 | Assistant loop, history, SSE route | **F4, F5, F6**, AI-9 | B-08 | No |
| AI-11 | Scoring service, job and handlers | **F6, F7** | B-09 (R-30), B-10 (G6-4), B-11, Section 5 (B-18) | No |
| AI-12 | Logs, usage, feedback, admin views | **F4, F5, F6** | – | No |
| AI-13 | Evaluation suite, offline measurement | None (AI-5) | B-13 | Yes, after AI-5 and B-13 |
| AI-14 | Metrics and alerts | Section 8 | B-21 | No |

**Reverse view (foundation phase → AI steps it unblocks):**

| Phase | Unblocks |
|---|---|
| F1 | AI-6 (with F2, F3) |
| F2 | AI-6 (with F1, F3) |
| F3 | AI-6 |
| F4 | AI-8, AI-10, AI-12 |
| F5 | AI-8, AI-10, AI-12 |
| F6 | AI-7, AI-9; with F4 and F5: AI-8, AI-10, AI-12; with F7: AI-11 |
| F7 | AI-11 |

The AI steps that need no foundation (AI-2 to AI-5, AI-13) can run in parallel with F1–F3, subject to their own decisions. That is a sequencing choice for the Project Owner. This roadmap does not start AI-2.

---

## 10. Recommended Immediate Next Implementation Step

**Implement F1, Shared Kernel Foundation, as one reviewable change, scoped exactly as Section 4.1.**

Why F1 first:

- It is fully covered by approved design (Section 1.4–1.9, 1.12, 2.1.3, 3.10.4, R-3, R-7, R-8, R-12, X-4).
- It needs no database, no new dependency and no unapproved decision.
- RB-03 does not hold it up: the one undecided Viewer/task case is isolated and implemented in neither form (4.1.10).
- Every later phase and AI-6 onward depend on it.
- Its acceptance criteria (4.1.8) can be checked with local commands only.

**F1 scope that can safely proceed:**

1. `shared/context.py` extended with `ActorKind` (USER, SYSTEM only), `Permission`, `Actor`, `OrgSettingsSnapshot`, `RequestContext` and `PlatformContext`, with no `locale`.
2. `shared/context_factory.py` (`Principal` with no `locale`; `for_user`, `for_system_job`, `for_platform`; AUTH-10 refusals), plus the private guard token as a misuse safeguard only.
3. The **mandatory** R-8 import-linter contract and the **mandatory** T-ARCH-09 AST test.
4. `shared/permissions.py` (FRD §4.1 and the R-7 System permissions; nothing from G5-5, G6-4 or G6-6).
5. `shared/visibility.py` with every R-3 path, with the RB-03 case isolated by a fail-closed refusal.
6. `shared/readonly.py`, `events.py`, `clock.py`, `pagination.py`.
7. `shared/ids.py`, with UUID-T-01 to UUID-T-05.
8. `shared/logging.py`, with LOG-T-01 to LOG-T-14.
9. R-12 error subclasses in `shared/errors.py`.
10. `tests/factories/`.
11. `test_import_contracts.py` extended.

**Out of F1:**

- any database connection, SQL, bootstrap or Alembic run;
- `shared/db/base.py` changes;
- `ActorKind.AUTHENTICATION`;
- new dependencies;
- changes to AI-1 files;
- anything in F2–F7.

Before F1 starts, the Project Owner is asked to:

1. accept this roadmap, or correct it;
2. confirm the RB-03 isolation method of 4.1.10 (fail-closed refusal), or direct that F1 omit the Viewer task path entirely;
3. accept the logging approach A-R7;
4. note that F1 will extend `tests/architecture/test_import_contracts.py` to the new contract count, keeping the three AI-1 contracts unchanged.

In parallel with F1, and with no implementation, the Project Owner can decide RB-01 and RB-02. That way F3a and F2b can follow F2a and F4a without a pause, and the Section 4 and Section 5 reviews (RB-06a, RB-06c) can begin. Nothing connects to a database before that explicit authorization.

---

## 11. Planning Assumptions

| ID | Assumption | Where used | If wrong |
|---|---|---|---|
| A-R1 | R-7 permission strings become `Permission` members with exactly those values | F1 | The permission naming changes in `shared/context.py`; tests follow |
| A-R2 | The per-identity setting names follow `G1CRM_DB_<IDENTITY>_USER`/`_PASSWORD` | F2, F3 (confirmed by RB-02, approved 2026-12-14) | Settings are renamed; no design impact |
| A-R3 | T-DB tests live in `tests/db/` (2.9), and the isolation suite in `tests/isolation/` (1.16) | F3, F6 | Test paths move |
| A-R4 | Structured logging uses the standard library (no new dependency) | F1 | A dependency request would be raised instead |
| A-R5 | `/health/db` remains an unauthenticated, non-tenant check on the `crm_app` engine | F2, F4 | Route changes; security review of 3.5.3 |
| A-R6 | Before production, revisions 0001–0012 may be edited to fold in approved G4 and G5 changes (2.8.2 permits squashing before the first production deployment) | F3, RB-04, RB-05 | New revisions instead of edits |
| A-R7 | Logging is implemented with: a structured-field allow-list; constant message templates; exceptions rendered as class name and frames only (no message text, arguments or locals); a redaction filter as a second line of defence; `hide_parameters=True` on SQLAlchemy engines. This implements LLD 3.10.4 and HLD 10.4; it is not a new design decision. | F1, F2, F4 | Another mechanism is chosen; LOG-T-01 to LOG-T-14 stay as the acceptance tests |
| A-R8 | The RB-03 case is isolated by a dedicated fail-closed refusal that grants nothing and maps to no user response | F1, F2 | The Project Owner directs a different isolation (for example omitting the Viewer task path); the tests change accordingly |

---

## 12. Document Control

| Version | Date | Change | Approved |
|---|---|---|---|
| 0.1 | 2026-12-12 | First proposal | Not approved |
| 0.2 | 2026-12-12 | Project Owner review comments applied: <br>(1) RB-03 shows the conflicting LLD texts verbatim and isolates the Viewer/task case (fail-closed, neither interpretation); RB-03 no longer blocks F1. <br>(2) F1 logging plan strengthened: LOG-T-01 to LOG-T-14 for exception messages, chained exceptions, tracebacks and locals, structured fields, sensitive values and headers, plus follow-on tests in F2 and F4. <br>(3) ContextFactory boundary: the import-linter contract and the AST test are mandatory controls; the guard token is only a misuse safeguard. <br>(4) UUIDv7 compatibility tests UUID-T-01 to UUID-T-07 for application IDs and the existing `util.uuid_v7()` default; corrects the v0.1 statement that `db/base.py` would reuse `shared/ids.py`. <br>(5) New gate 8.0: no PostgreSQL connection, SQL, bootstrap or Alembic run until RB-01 and RB-02 are explicitly authorized. <br>(6) AI-1 preservation stated in 8.1. <br>No LLD decision changed, no open decision resolved, no dependency added, no code changed. | Not approved |
| 0.3 | 2026-12-14 | Decision register only: RB-01 (new, local, disposable PostgreSQL database; never the development database) and RB-02 (the six interim per-role setting pairs) recorded as approved by the Project Owner, in Sections 4.2.10 and 7 (register) and assumption A-R2. No LLD decision changed, no other open decision resolved. Running the bootstrap script or migrations still waits for the Project Owner's explicit go-ahead. | RB-01 and RB-02: Approved (2026-12-14). Rest of the roadmap: Not approved |
| 0.4 | 2026-12-14 | Section 1, item 3: RB-01 and RB-02 described as approved, consistent with the register (review finding L3). No decision changed. | RB-01 and RB-02: Approved (2026-12-14). Rest of the roadmap: Not approved |
