# Database role bootstrap (`ops/db`)

`bootstrap_roles.sql` creates the database identities and the target database described in LLD v1.0, Section 2.8.1, with the roles, memberships and settings of Section 2.5.1. It runs **outside Alembic**: the migrations (`0001_foundation` onwards) depend on these roles.

> **Status: written and statically tested, never executed, not production-approved.**
> - `backend/tests/test_bootstrap_sql.py` checks the text of the script against the LLD. It does not connect to PostgreSQL.
> - The script has not been run against any database, so its runtime behaviour is unverified.
> - **OQ-6 is open**: which managed PostgreSQL service is used, and what its administrative role can do. Until the Project Owner decides OQ-6, the script must not run outside local development (LLD 2.11.1).

## What it does

| Part | Transaction | Effect |
|---|---|---|
| Checks | – | psql 15 or later, PostgreSQL 16 or later. Required variables present. Target name valid and not refused. An existing target is accepted only with `crm_owner` ownership **and** the exact provenance marker; a target still to be created needs an operator with the superuser attribute. Statement logging that would record a password is off. Existing CRM roles have no elevated attribute. |
| 1 | One transaction | Creates the missing roles. Sets passwords, memberships and role settings. Then compares the result with the expected state and rolls back on any difference. |
| 2 | None (autocommit) | Only if the database does not exist: `CREATE DATABASE <target_db> OWNER crm_owner`, then immediately `COMMENT ON DATABASE <target_db> IS '<provenance marker>'` |
| 3 | One transaction | Checks ownership and the marker again. `REVOKE ALL ON DATABASE … FROM PUBLIC` and `GRANT CONNECT` to the 6 login roles. Then compares the database privileges with the expected state. |

**Roles** (all `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION`):

| Role | Login | Member of (options) | Role settings |
|---|---|---|---|
| `crm_migrate` | yes | `crm_owner` and each `crm_fn_*` (`SET TRUE, INHERIT FALSE`) | `lock_timeout 5s`, `idle_in_transaction_session_timeout 30s`, `TimeZone UTC` |
| `crm_app` | yes | `crm_tenant` (`INHERIT TRUE, SET FALSE`) | `statement_timeout 15s`, `idle_in_transaction_session_timeout 30s`, `TimeZone UTC` |
| `crm_worker` | yes | `crm_tenant` (`INHERIT TRUE, SET FALSE`) | `statement_timeout 5min`, `idle_in_transaction_session_timeout 30s`, `TimeZone UTC` |
| `crm_scheduler`, `crm_auth`, `crm_platform` | yes | none | `idle_in_transaction_session_timeout 30s`, `TimeZone UTC` |
| `crm_owner`, `crm_tenant`, `crm_fn_auth`, `crm_fn_org`, `crm_fn_score`, `crm_fn_erasure`, `crm_fn_queue`, `crm_fn_purge`, `crm_fn_maint`, `crm_fn_platform` | no (no password) | none | none |

No membership is granted with `ADMIN` option.

**Never created here:** schemas, tables, functions, policies, extensions or grants on objects. Those come from the reviewed Alembic revisions. Nothing in this script implements authentication.

## Who runs it

- An **authorized operator**, **once per environment**, with the provider's administrative role (LLD 2.5.1, A-16). Locally, this is the local server's administrative account.
- **Required attribute: superuser.** The connecting role must have the PostgreSQL superuser attribute (`rolsuper`). The script **checks** this on the first run, before Part 1, and stops if it is missing; it does not assume it. The reasons, under PostgreSQL 16 and the unchanged role matrix:
  - `CREATE DATABASE … OWNER crm_owner` by a role without superuser needs `CREATEDB` **and** the right to `SET ROLE crm_owner`.
  - `COMMENT ON DATABASE` (the provenance marker) needs the privileges of the database owner, `crm_owner`: superuser, or an `INHERIT` membership in `crm_owner`.
  - Any membership of the operator's role in a CRM role is rejected by the Part 1 verification (which commits before Part 2), and without such memberships a role lacking superuser cannot set the roles' passwords and memberships either. Granting the operator such a membership to make the script work is not allowed: it would change the role matrix of LLD 2.5.1.
  - So, in this design, only a superuser can complete a run. On a managed service this is the open question OQ-6.
- That role is trusted and is never used by the application. Its credentials stay with the operator.
- psql connects to a maintenance database (for example `postgres`), never to the target database. The script never switches database.
- Use psql 15 or later, because the script uses `\getenv`. The server must be PostgreSQL 16 or later.

## Required psql variables

| psql variable | Supplied by | Secret |
|---|---|---|
| `target_db` | `-v target_db=<name>` | No |
| `crm_migrate_password` | environment variable `G1CRM_BOOTSTRAP_CRM_MIGRATE_PASSWORD` | **Yes** |
| `crm_app_password` | `G1CRM_BOOTSTRAP_CRM_APP_PASSWORD` | **Yes** |
| `crm_worker_password` | `G1CRM_BOOTSTRAP_CRM_WORKER_PASSWORD` | **Yes** |
| `crm_scheduler_password` | `G1CRM_BOOTSTRAP_CRM_SCHEDULER_PASSWORD` | **Yes** |
| `crm_auth_password` | `G1CRM_BOOTSTRAP_CRM_AUTH_PASSWORD` | **Yes** |
| `crm_platform_password` | `G1CRM_BOOTSTRAP_CRM_PLATFORM_PASSWORD` | **Yes** |

If any of these is missing, the script stops before changing anything. If a password is empty or an MD5 hash (`md5` followed by 32 hex digits, in any letter case), the script stops before setting any password. Login roles are therefore never left without a password.

## Supplying the passwords without exposing them

Each password comes from the secret store, which holds one secret per login role (A-15: each container later receives only its own).

**Rules:**
- **Pass them as environment variables of the psql process only.** The secret store's command-line tool should inject them into that one process. Do not export them in a shell profile, write them to a file in the repository, or put them in a `.env` file.
- **Never pass a password with `-v`**, for example `-v crm_app_password=…`. It would appear in the process list and in shell history. The script reads passwords only through `\getenv`.
- Do not use these psql options when running the script:
  - `-L` / `--log-file`: it writes every query sent, including the password statements, to a file.
  - `-1` / `--single-transaction`: `CREATE DATABASE` would fail. The script stops safely and Part 1 is rolled back.

  The script switches echo off itself (`\set ECHO none`) before any password is used. Its error messages never contain a password.
- **Prefer SCRAM-SHA-256 verifiers over plaintext.** If the secret store can provide a pre-computed SCRAM-SHA-256 verifier (`SCRAM-SHA-256$4096:…`), supply that as the value. PostgreSQL stores a value in that format as it is, so the plaintext password never reaches the database server. The script refuses MD5 hashes, and stores plaintext values as SCRAM-SHA-256, because it sets `password_encryption = 'scram-sha-256'` for its own transaction.

**How the script handles each password:**
1. The value is sent once, in `SELECT set_config('g1crm_bootstrap.<role>_password', …, true)`. That is a transaction-local setting of the operator's own session. `\gset` keeps the result off the screen, and the psql variable is unset at once.
2. A `DO` block reads the setting, validates all six values, and runs `ALTER ROLE … PASSWORD …` as a statement nested inside the block. `log_statement` does not record nested statements. The six top-level `SELECT set_config(…)` statements do carry the plaintext, which is why the logging checks below must pass first. If that statement fails, its error is replaced by one that names only the role and the SQLSTATE.
3. Each setting is cleared after use and reverts at the end of the transaction in any case.

**Logging checks.** Two kinds of statement carry a plaintext password:
- six **top-level** `SELECT set_config('g1crm_bootstrap.<role>_password', '<password>', true)` statements;
- one `ALTER ROLE … PASSWORD …` **nested** in a `DO` block.

Before any of them is sent, the preflight reads the session's settings and **stops** if any channel could record either one. A channel is accepted only when it is fully off:

| Channel | Accepted only when | Why |
|---|---|---|
| `log_statement` | not `all` | `all` logs every top-level statement, including the `SELECT`s. `ddl` and `mod` log neither: the `SELECT`s are not DDL or modifications, and nested statements are never logged. |
| `log_min_duration_statement` | `-1` | Any value of 0 or more (`0`, `250ms`, `1s`) logs the text of every statement that takes at least that long. |
| `log_min_duration_sample` | `-1`, or `log_statement_sample_rate = 0` | The same, for a sample of statements. |
| `log_transaction_sample_rate` | `0` | Logs every statement of the sampled transactions. |
| `pg_stat_statements.track` (if the library is loaded) | `none` | `top` records the top-level `SELECT`s and `all` also the nested `ALTER ROLE`. The extension usually replaces constants with `$n`, but the script does not rely on that, and query texts are kept on disk. `track_utility` does not change this rule. |
| `pgaudit.log` (if pgAudit is loaded) | none of `read`, `function`, `role` enabled | `read` covers `SELECT`, `function` covers function calls and `DO` blocks with their nested statements, `role` covers `ALTER ROLE`, and `all` covers all three. The list is read the way pgAudit reads it: case-insensitive, in order, with `-<class>` removing a class. So `all,-read,-function,-role` is accepted, and `write`, `ddl`, `misc` and `misc_set` are harmless. pgAudit is not assumed to redact passwords. |
| `auto_explain.log_min_duration` (if loaded) | `-1` | Logs the text of any plannable statement, including the `SELECT`s, that takes at least that long. |

**Settings that do not apply:** parameter logging (`pgaudit.log_parameter`, `log_parameter_max_length`, `log_parameter_max_length_on_error`) covers only bound parameters of the extended query protocol. psql sends these statements as plain text with literals, so there are no bound parameters to log. pgAudit **object** logging (`pgaudit.role`) covers only reads and writes of tables granted to the audit role; these statements touch no table.

**Values are checked as the session sees them,** including server, database and role settings. The error message names each unsafe setting and its value. It never contains a password, because the check runs before any password is sent.

**Turning the channels off.** Switch them off for the operator's session or the server first. These settings can be changed only by a superuser, and the operator is one (see "Who runs it"), so session-level options are enough, for example:

```bash
PGOPTIONS='-c pg_stat_statements.track=none -c pgaudit.log=none -c auto_explain.log_min_duration=-1' psql ...
```

Pass only the options for extensions that are actually loaded. They have no effect for an extension that is not loaded, and the preflight still reads the effective values.

**Channels the script cannot check:**
- `log_min_error_statement` (by default `error`) would log the text of a password-bearing `SELECT` that itself failed. These statements are not expected to fail.
- The session's most recent query is visible in `pg_stat_activity` to privileged roles until the next statement replaces it.
- Provider-side audit or query logging outside PostgreSQL's own settings.

Supplying SCRAM verifiers removes the plaintext from all of these.

**Example (no secrets shown).** Bash, local development only:

```bash
# Enter each password at a hidden prompt (read -s): it is not echoed and not stored
# in shell history. Unset the variables when psql returns.
read -rs G1CRM_BOOTSTRAP_CRM_MIGRATE_PASSWORD && export G1CRM_BOOTSTRAP_CRM_MIGRATE_PASSWORD
# ... the same for CRM_APP, CRM_WORKER, CRM_SCHEDULER, CRM_AUTH and CRM_PLATFORM ...
psql -h 127.0.0.1 -U <admin-role> -d postgres -v target_db=g1crm_bootstrap_test -f ops/db/bootstrap_roles.sql
unset G1CRM_BOOTSTRAP_CRM_MIGRATE_PASSWORD # ... and the other five
```

Outside local development, use the secret store's own "run with secrets" command instead of prompts, once OQ-6 is decided.

## The target database

- **First run: a new name.** The first execution for an environment must use a database name that **does not exist yet**. The script then creates a new, empty, separate database owned by `crm_owner` (Part 2). Do not create the database beforehand, and do not point the first run at a database that already exists.
- **Separate.** The database is used only for the bootstrapped role model. Examples are a local database for the database integration tests (T-DB, LLD 2.9) or an environment's application database.
- **Never target the existing development database `g1_smart_crm_dev`.** It is owned by the local development account (backend README) and is outside this design (LLD 2.8.4). The script refuses it by name. It also refuses `g1crm_dev`, the name used in the backend README example, and the system databases `postgres`, `template0` and `template1`.
- **Reruns only against a database this bootstrap created.** A rerun, for example after a stopped run or to rotate passwords, may name an existing database only if that database was created by an earlier run of this script for the same environment. The operator must know this from the environment's records.
- **Ownership by `crm_owner` is not proof, so the script also requires a provenance marker.** Right after creating a database, Part 2 writes this exact comment on it:

  ```text
  g1crm-bootstrap v1: created by ops/db/bootstrap_roles.sql
  ```

  An existing target is accepted only when it is owned by `crm_owner` **and** its comment equals the marker exactly (case, spaces and all). Otherwise the script stops in the preflight, **before Part 1 changes any role or password**:
  - **Wrong owner:** owned by any role other than `crm_owner`.
  - **No marker:** no comment at all. Either it was not created by this script, or a run was interrupted (see "Recovery: database without its marker").
  - **Incorrect marker:** any other comment. The message does not repeat the comment it found.

  Part 3 checks ownership and the marker again, because the database could change between the preflight and Part 3.
- **The marker is a provenance label, not a security control.** Any superuser, and `crm_owner` itself (that is, `crm_migrate` after `SET ROLE crm_owner`), could write the same comment. It stops accidental targeting of the wrong database; it does not stop a deliberate one.
- **Never change or remove the database comment** (`COMMENT ON DATABASE`), including in a migration. A later rerun, such as a password rotation, would be refused.
- **Never run the script against an arbitrary existing database**, and never write the marker by hand to make the script accept a database.
- The name must match `^[a-z_][a-z0-9_]{0,62}$`.

## Rerunning (idempotency) and failures

**What a rerun creates or resets:**
- missing roles, memberships, role settings and database privileges are created;
- an existing database is kept, but only when it is owned by `crm_owner` and carries the exact provenance marker (see "The target database"). Nothing is created or marked again.

A rerun against a marked database is the supported way to **rotate passwords**. It needs the same superuser operator as the first run.

**What a rerun changes:**
- **Passwords are set again to the supplied values.** A rerun with new secrets is therefore a password rotation, and the containers' credentials must be updated with it.

**What a rerun refuses.** Anything that would give a CRM role more than the LLD allows is **not changed and not accepted**. The script stops, and the current part's transaction is rolled back. This covers:
- an existing role with `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `BYPASSRLS` or `REPLICATION`;
- a NOLOGIN role that can log in;
- any membership in either direction that is not in the table above, including predefined `pg_*` roles and the operator's own role;
- any `ADMIN` option or wrong `INHERIT`/`SET` option;
- any other role setting, including database-specific ones;
- any database privilege other than `CONNECT` for the six login roles.

The operator investigates and corrects such a state by hand.

**`CREATE DATABASE` and transactions.** `CREATE DATABASE` cannot run inside a transaction block or a `DO` block. Part 2 therefore runs on its own, between the two transactions. If the script stops after Part 2, the new database is empty but still has PostgreSQL's default `PUBLIC` privileges (`CONNECT`, `TEMPORARY`). **Rerun the script:** Part 3 then completes them.

## Recovery: database without its marker

Part 2 sends `CREATE DATABASE` and then `COMMENT ON DATABASE` as two separate statements, because neither can share a transaction with `CREATE DATABASE`. psql stops at the first error (`ON_ERROR_STOP`). If the comment fails after the database was created, the run ends there and leaves a database that is owned by `crm_owner`, carries **no marker**, and still has the default `PUBLIC` privileges.

**Every later run refuses that database** in the preflight, before Part 1. The script never drops, recreates or marks a database on its own, and it never accepts one silently.

Manual recovery, by the same authorized operator:

1. **Do not rerun the script against the same name in the hope that it repairs the database.** It will refuse it.
2. **Find out why the comment failed** from psql's error, for example a missing privilege or a lost connection, and fix that first.
3. **Confirm the database is the one the interrupted run created, and that it is unused and empty:**
   - its name is the run's `target_db`;
   - it is owned by `crm_owner` and has no comment;
   - `pg_stat_activity` shows no session connected to it;
   - it contains no objects outside the system schemas.

   For the last point, connect to it as the operator and run read-only catalogue queries, for example a count over `pg_class` joined with `pg_namespace`, excluding `pg_catalog`, `information_schema` and `pg_toast`.
4. **If and only if all of step 3 holds,** and with the Project Owner's approval (in this step: local or test databases only), the operator drops that database by hand (`DROP DATABASE <name>`). The operator then reruns the script with the same `target_db`. That run creates the database again and writes the marker.
5. **If anything in step 3 does not hold, or is uncertain,** do not drop, mark or reuse the database. Stop and escalate to the Project Owner. Bootstrap under a new database name only once that is approved.

Writing the marker by hand (`COMMENT ON DATABASE … IS 'g1crm-bootstrap v1: created by ops/db/bootstrap_roles.sql'`) is **not** a recovery step. It would claim a provenance the script cannot vouch for.

**No undo script.** Removing what the script created (roles and the database) is a manual operator action. In this step it is allowed only for local or test databases, and only with the Project Owner's approval.

## Known limits and open points

- **OQ-6 (open).** On a managed service, the administrative role is usually not a true PostgreSQL superuser, and these depend on it:
  - **Database ownership.** PostgreSQL 16 lets a role without superuser create a database owned by `crm_owner` only if that role can `SET ROLE crm_owner`.
  - **Provenance marker.** `COMMENT ON DATABASE` needs the privileges of `crm_owner` (superuser or an `INHERIT` membership). Without superuser, the script stops before Part 1 on a first run.
  - **Automatic `ADMIN` grants.** A role without superuser that creates roles is automatically granted `ADMIN` option on each of them (PostgreSQL 16, `createrole_self_grant`). The script's verification reports this as an unexpected membership and rolls back.
  - **Password check.** The stored-password check reads `pg_authid` and is skipped, with a notice, when the operator's role cannot read it.

  These are not worked around here. They are part of the OQ-6 decision.
- **Not checked by this script:**
  - objects owned by, or privileges granted to, CRM roles in other databases;
  - other roles whose names start with `crm_`.

  T-DB-06, T-DB-22 and T-DB-32 (LLD 2.9) check the full catalogue against a bootstrapped database.
- **Not run yet.** Running the script, locally and against a new database, is a separate step (4A-run) that needs Project Owner approval.
