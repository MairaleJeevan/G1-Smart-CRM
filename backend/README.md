# G1 Smart CRM – Backend

FastAPI backend for G1 Smart CRM. Package `g1crm`, `src` layout, as defined in LLD Section 1.

**Current scope (Steps 2, 3A and 3B):**
- the application skeleton and configuration;
- the error types;
- a PostgreSQL connection pool, created and closed with the application;
- a per-request database session;
- the `GET /health` and `GET /health/db` endpoints;
- the shared SQLAlchemy declarative `Base` with the LLD Section 2.1.2 naming conventions, and tests that enforce the explicit-name rules (LLD v0.9, N-1 to N-3);
- Alembic, prepared for async use, with no models and no migrations.

There are no tables, row-level security, tenant context or authentication yet. LLD Sections 2 and 3 were approved by the Project Owner on 2026-12-11. The database roles are created by `ops/db/bootstrap_roles.sql` (section 2a); the tables and row-level security come with the F3 migrations, which are not written yet.

## Layout

```text
backend/
├── pyproject.toml            # dependencies and tool configuration
├── .env.example              # configuration template (copy to .env)
├── alembic.ini               # Alembic configuration (no database URL in it)
├── migrations/               # Alembic environment (async); versions/ is empty
├── src/g1crm/
│   ├── shared/
│   │   ├── settings.py       # Settings (pydantic-settings, prefix G1CRM_)
│   │   ├── errors.py         # G1Error hierarchy (LLD 1.12)
│   │   └── db/
│   │       ├── base.py       # declarative Base, MetaData naming conventions
│   │       ├── engine.py     # async engine, pool, session factory, ping
│   │       └── session.py    # FastAPI session dependency (DbSession)
│   └── api/
│       ├── app.py            # create_app() factory and lifespan
│       └── routes/health.py  # /health and /health/db
└── tests/
    ├── test_health.py        # no database needed
    ├── test_database.py      # no database needed (mocks; real driver against a closed port)
    ├── test_db_base.py       # no database needed (Base, naming conventions)
    ├── test_migrations_env.py  # no database needed (Alembic config and env.py)
    ├── test_bootstrap_sql.py # no database needed (static checks of ops/db/bootstrap_roles.sql)
    └── integration/          # REAL PostgreSQL; skipped unless G1CRM_RUN_DB_TESTS=1
```

The database role bootstrap script is outside `backend/`, at the repository root: [`ops/db/bootstrap_roles.sql`](../ops/db/bootstrap_roles.sql), documented in [`ops/db/README.md`](../ops/db/README.md). See section 2a.

## Requirements

- Python 3.12 or later
- For the database features: PostgreSQL 16 or later (LLD Section 2), for example in Docker

## 1. Python setup (once)

Run from the `backend` folder.

Command Prompt:

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -e ".[dev]"
copy .env.example .env
```

PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Activate the environment again (`activate.bat` or `Activate.ps1`) in every new terminal.

## 2. Local PostgreSQL: development database and account (development only)

> **Not production security configuration.** This creates one ordinary local account that owns a local development database. The production design is different (LLD Section 2, approved in LLD v1.0): separate runtime and migration identities, no table ownership by the runtime identity, and row-level security. Never use these commands or passwords outside your own machine.

The names below (`g1crm_dev`) are examples. An existing local setup may use other names, for example the development database `g1_smart_crm_dev`. Whatever its name, this development database is **outside** the LLD role model (LLD 2.8.4). It is never the target of the bootstrap script (section 2a), and it is never used for the database security tests.

With Docker (PostgreSQL 16, reachable only from this computer). Choose two passwords and use them in place of `<ADMIN_PASSWORD>` and `<DEV_PASSWORD>`. Do not use quotes or spaces in them.

```bat
docker run -d --name g1crm-postgres -e POSTGRES_PASSWORD=<ADMIN_PASSWORD> -p 127.0.0.1:5432:5432 -v g1crm-pgdata:/var/lib/postgresql/data postgres:16

docker exec -it g1crm-postgres psql -U postgres -c "CREATE ROLE g1crm_dev LOGIN PASSWORD '<DEV_PASSWORD>' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;"
docker exec -it g1crm-postgres psql -U postgres -c "CREATE DATABASE g1crm_dev OWNER g1crm_dev;"
docker exec -it g1crm-postgres psql -U postgres -c "REVOKE ALL ON DATABASE g1crm_dev FROM PUBLIC;"
```

- The `postgres` administrative account is used only for these setup commands. The application refuses to run as `postgres`.
- `g1crm_dev` is an ordinary account: not a superuser, and it cannot create roles or databases or bypass row-level security.

Then add these lines to `.env`:

```ini
G1CRM_DB_HOST=127.0.0.1
G1CRM_DB_PORT=5432
G1CRM_DB_NAME=g1crm_dev
G1CRM_DB_USER=g1crm_dev
G1CRM_DB_PASSWORD=<DEV_PASSWORD>
```

To start and stop the container later:

```bat
docker start g1crm-postgres
docker stop g1crm-postgres
```

## 2a. Separate database for database integration tests (bootstrap script)

The LLD database tests (T-DB, LLD Section 2.9) and the migrations need the database identities of LLD Section 2.5.1:
- the login roles `crm_migrate`, `crm_app`, `crm_worker`, `crm_scheduler`, `crm_auth` and `crm_platform`;
- the NOLOGIN roles `crm_owner`, `crm_tenant` and `crm_fn_*`;
- a database owned by `crm_owner`.

These are created by the bootstrap script at the **repository root**, `ops/db/bootstrap_roles.sql`, not by the commands in section 2.

| | Development database (section 2) | Bootstrapped database (this section) |
|---|---|---|
| Created by | The commands in section 2 | `ops/db/bootstrap_roles.sql`, run by an operator with the server's administrative role |
| Owner | The development account (for example `g1crm_dev`) | `crm_owner` (NOLOGIN) |
| Used for | Running the API locally | Migrations as `crm_migrate`, the `tests/integration/` tests, row-level security and the T-DB tests (later steps) |
| Example name | `g1crm_dev` / `g1_smart_crm_dev` | A new, separate name, for example `g1crm_bootstrap_test` |

- The script refuses the development database names. It accepts an existing database only when it is owned by `crm_owner` **and** carries the provenance marker the script writes when it creates it. It never changes the development database. Running it requires the superuser attribute. See `ops/db/README.md` for the operator requirements and for recovery when a run stops between creating the database and marking it.
- Passwords come from environment variables injected at run time. They are never written in a command, a file or `.env`. See `ops/db/README.md`.
- **Status:** the script is written and checked statically (`tests/test_bootstrap_sql.py`). It **has not been run**, and running it is a separate, approved step. It is not approved for any environment other than local development while OQ-6 (the managed PostgreSQL service) is open.

## 3. Run the application

```bat
uvicorn --factory g1crm.api.app:create_app --host 127.0.0.1 --port 8000 --reload
```

| URL | Meaning |
|---|---|
| http://127.0.0.1:8000/health | `{"status":"ok"}`. Liveness only; does not use the database. |
| http://127.0.0.1:8000/health/db | `200 {"status":"ok","database":"ok"}`, or `503` with `"database": "unavailable"` or `"not_configured"`. Never shows credentials or error details. |
| http://127.0.0.1:8000/docs | API documentation (not in production) |

The application starts even when PostgreSQL is down: the pool connects on first use.

### Run it locally with real sign-in

Use this instead of setting `$env:G1CRM_...` by hand. It works in Windows PowerShell 5.1. Each command is one line, so there is no multi-line block to paste.

1. Stop any API or frontend that is already running (`Ctrl+C` in its window).
2. **Window 1, from `backend`:** start the API. It asks for the `crm_app` and `crm_auth` passwords at hidden prompts. Type them or paste with a right-click; `Ctrl+V` may not work there.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-api.ps1
   ```

3. **Window 2, from `backend`:** check health, the five demo accounts, refresh, roles and sign-out. It asks once for the shared demo password and stops at the first failed sign-in.

   ```powershell
   .\.venv\Scripts\python.exe scripts\verify_local_api.py
   ```

4. **Window 2, from `frontend`:** start the frontend, then open http://127.0.0.1:5173.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-frontend.ps1
   ```

What the API script guarantees:
- The database is fixed to the approved throwaway database on this computer. There is no parameter for it and no fallback. `check_local_api.py` refuses any other name before connecting, then confirms each login and the bootstrap marker with read-only queries.
- The API process gets only its own settings. Inherited `G1CRM_*` and `PG*` variables, including a migration login, and every `ANTHROPIC_*` variable are removed, and `.env` is neither read nor changed. Demo mode is off. AI is off unless you add `-OllamaAI` (local model, free) or `-ClaudeAI` (paid); not both.
- Passwords, the signing key and the Anthropic key are never printed, saved or passed as arguments. The key is new on every start, so access tokens from an earlier run stop working.

Add `-CheckOnly` to run the checks without starting the API.

Add `-ClaudeAI` to turn AI on with Claude. After the two database passwords it asks for your Anthropic API key at a hidden prompt; the key goes only into the check and the API process, never into `backend\.env`. Every AI request is then a paid Anthropic call. The AI Copilot also needs the organization's own switch: an Org Admin turns it on with `PATCH /api/v1/organization/ai-settings` (or in the frontend's AI settings), and `GET /api/v1/ai/status` then shows `organization_enabled` = `true`.

| Message | What to do |
|---|---|
| `No password was entered` or `contains a control character` | Run it again; paste with a right-click, or type the password |
| `No API key was entered for Claude` | Run it again and paste the key with a right-click |
| `Choose -ClaudeAI or -OllamaAI, not both` | Pick one AI provider |
| `Port 8000 is already in use` | Stop the other API window with `Ctrl+C` |
| `PostgreSQL refused the password` | The password does not match that role in PostgreSQL |
| `/api/v1` answers 404 | The API was started some other way, without the sign-in settings; use the script |

## 4. Tests and checks

```bat
python -m pytest
ruff check .
ruff format --check .
mypy
lint-imports
```

`python -m pytest` runs every test that needs no PostgreSQL server. The real-PostgreSQL tests are reported as **skipped**.

They run only against a database created by `ops/db/bootstrap_roles.sql` (section 2a), **never the development database**. Before any of them runs, a guard (`tests/support/db_target.py`) refuses the development and system database names (`g1_smart_crm_dev`, `g1crm_dev`, `postgres`, `template0`, `template1`) without connecting, then refuses any database whose comment is not the exact bootstrap marker. Set every `G1CRM_DB_*` value they need in the process environment for that run, so that nothing is taken from `.env`. To run them:

Command Prompt:

```bat
set G1CRM_RUN_DB_TESTS=1
python -m pytest -m integration -v
set G1CRM_RUN_DB_TESTS=
```

PowerShell:

```powershell
$env:G1CRM_RUN_DB_TESTS = "1"
python -m pytest -m integration -v
Remove-Item Env:G1CRM_RUN_DB_TESTS
```

The integration tests create no tables or roles and change no data. They check:
- `SELECT 1` and `/health/db`;
- that the account is not privileged;
- a wrong password;
- that connections return to the pool and are closed at shutdown.

## 5. Alembic

Alembic reads the same `G1CRM_DB_*` settings; `alembic.ini` contains no URL. Run it from the `backend` folder. There are **no migration revisions yet**: they are written in roadmap phase F3a (LLD Section 2 was approved on 2026-12-11).

```bat
alembic current
alembic history
```

How `migrations/env.py` behaves:

- **URL.** Built from `G1CRM_DB_*` only. If `sqlalchemy.url` is set in `alembic.ini` (or passed in another way), Alembic stops with an error instead of choosing one of the two. Online runs log the target (`host:port/database as user`), never the password. Without database settings, online runs stop with an error.
- **Login.** When `G1CRM_DB_MIGRATE_USER` and `G1CRM_DB_MIGRATE_PASSWORD` are set, migrations connect as that login (`crm_migrate`, RB-02). Otherwise they use the local development account `G1CRM_DB_USER`/`G1CRM_DB_PASSWORD`.
- **Before connecting** (F3a hardening, approved 2026-12-14):
  - in production the migration login is required; there is no fallback to the development account (M3);
  - with the migration login, `G1CRM_DB_MIGRATE_USER` must be exactly `crm_migrate` (M2), and `G1CRM_DB_NAME` must not be `g1_smart_crm_dev`, `g1crm_dev`, `postgres`, `template0` or `template1` (H1).
- **Identity and provenance** (M2, H1), only with the migration login, inside the migration transaction: the session must be `crm_migrate`, not a superuser and able to `SET ROLE crm_owner`; the server-reported database must not be protected and its comment must be exactly `g1crm-bootstrap v1: created by ops/db/bootstrap_roles.sql`. Otherwise the run stops and nothing is applied.
- **`SET ROLE crm_owner`** (LLD 2.8.4 step 2), only with the migration login: run before Alembic reads or creates its version table, then checked (`current_user = 'crm_owner'` and `session_user` still `crm_migrate`). If the role did not change, the run stops. The development account has no `crm_owner` role and its database has no bootstrap marker, so this step and the identity and provenance checks are skipped for it.
- **Hidden version rows** (LLD 2.8.4 step 4), always: if `public.alembic_version` exists but shows no row while the `util` schema exists, the run stops, because a missing row-level-security policy may be hiding applied revisions. A new database, with neither, is accepted. Both checks run in the migration transaction, so a stop applies nothing.
- **Offline mode** (`--sql`) only renders PostgreSQL SQL. It needs no credentials and never connects.
- **Metadata.** `target_metadata` is `Base.metadata` from `g1crm/shared/db/base.py`.
- **Schemas.** Autogenerate compares `public` and every schema that a registered model names (`__table_args__ = {"schema": "auth"}`). Other schemas are ignored.
- **Empty autogenerate.** If `--autogenerate` finds no change, no revision file is written.
- **Version table.** Alembic's own table is `public.alembic_version`; the schema is set explicitly. Autogenerate never compares it. Its RLS, owner policy and the `SET ROLE crm_owner` step for deployed environments are designed in LLD Sections 2.3.12 and 2.8.4 (D2-27: approved by the Project Owner, the sole approving authority, with LLD Section 2 on 2026-12-11). Steps 2 and 4 of LLD 2.8.4 are implemented and tested offline; they have not yet run against a database.

### Registering models (from LLD Section 2 approval on)

Autogenerate sees a table only if its module has been imported. For each module that defines ORM models:

1. Define the models in the module's private `repository/models.py`, inheriting from `g1crm.shared.db.base.Base`.
2. Add that module path to `MODEL_MODULES` in `migrations/env.py`, in dependency order, for example `"g1crm.modules.organization.repository.models"`.
3. Name constraints as LLD Section 2.1.2 (v0.6, N-1 to N-3) requires:
   - Leave primary keys and single-column foreign keys unnamed; the convention gives `pk_leads` and `fk_leads__organization_id`.
   - Name a check constraint by its rule only: `CheckConstraint(..., name="email_or_phone")` becomes `ck_leads__email_or_phone`.
   - Pass every composite foreign key, unique constraint, unique index and index its exact name from LLD Section 2.3 or 2.6.2, for example `name="fk_leads__owner_id"`, `name="uq_teams__org_name"`, `Index("ix_leads__org_owner_created_active", ...)`. Do not use `Column(index=True)` or `Column(unique=True)`. A composite foreign key that Section 2.3 does not name is named `fk_<table>__<columns other than organization_id>`.
   - `python -m pytest` fails on any generated name where an explicit one is required (`tests/test_db_base.py`).
4. Keep every name within 63 bytes; `python -m pytest` fails otherwise. SQLAlchemy would otherwise shorten it silently with a hash suffix.

### Creating a revision later (not yet: requires LLD Section 2 approval)

Revisions follow LLD Section 2.8.2 (`0001_foundation` … `0012_security_functions`). Each one is reviewed by hand before it is applied; RLS, policies and grants are written into the same revision as their tables.

```bat
alembic revision --autogenerate --rev-id 0002 -m "organization"
alembic revision --rev-id 0001 -m "foundation"
alembic upgrade head --sql
alembic upgrade head
```

- `--autogenerate` compares the registered models with the database. Use it for tables; it does not produce extensions, schemas, functions, RLS, policies or grants.
- Without `--autogenerate` (for example for `0001_foundation`), the file is empty and written by hand.
- `alembic upgrade head --sql` shows the SQL without connecting; `alembic upgrade head` applies it.
