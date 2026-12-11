-- =============================================================================
-- G1 Smart CRM: database role bootstrap (LLD v1.0, Section 2.8.1 and 2.5.1)
-- =============================================================================
--
-- Run once per environment by an authorized operator with the provider's
-- administrative role, using psql 15 or later against PostgreSQL 16 or later.
-- See ops/db/README.md before running it. NOT production-approved: OQ-6 is open.
--
-- What it does:
--   Part 1 (one transaction): creates the 6 login roles and the 10 NOLOGIN roles,
--     sets their attributes, passwords, memberships and role-level settings, then
--     verifies the result against the expected catalogue state.
--   Part 2 (no transaction): creates the target database, owned by crm_owner,
--     if it does not exist yet, and immediately records the provenance marker
--     (COMMENT ON DATABASE). CREATE DATABASE cannot run in a transaction block.
--     An existing target is accepted only with crm_owner ownership and the exact
--     marker; anything else is refused before Part 1 changes any role.
--   Part 3 (one transaction): REVOKE ALL ON DATABASE ... FROM PUBLIC, GRANT CONNECT
--     to the 6 login roles, then verifies the database privileges.
--
-- What it never does: create schemas, tables, functions, policies or any other
-- object; connect to another database; change any database it did not create for
-- crm_owner; widen an existing role. It does not run Alembic.
--
-- Rerunning: missing roles, memberships, settings and database privileges are
-- created; passwords are set again. Anything that would give a role more than
-- the LLD allows (an elevated attribute, an unexpected membership, ADMIN option,
-- an unexpected role setting or database privilege) is NOT changed: the script
-- stops with an error and the transaction of that part is rolled back.
--
-- Required psql variables:
--   target_db                      -v target_db=<name> (not a secret)
--   crm_<role>_password (6 roles)  read from the environment variables
--                                  G1CRM_BOOTSTRAP_CRM_<ROLE>_PASSWORD (\getenv),
--                                  injected by the secret store. Never pass a
--                                  password with -v: it would appear in the
--                                  process list and in shell history.
-- =============================================================================

\set ON_ERROR_STOP on
\set ECHO none
\set ECHO_HIDDEN off
\set AUTOCOMMIT on
\set VERBOSITY terse
\set SHOW_CONTEXT never

-- ----------------------------------------------------------------------------
-- Client and server versions
-- ----------------------------------------------------------------------------
-- psql 15 or later: \getenv. PostgreSQL 16 or later: GRANT ... WITH INHERIT/SET
-- and pg_auth_members.inherit_option/set_option.

SELECT :VERSION_NUM >= 150000 AS g1crm_psql_ok,
       current_setting('server_version_num')::integer >= 160000 AS g1crm_server_ok
\gset
\if :g1crm_psql_ok
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: psql 15 or later is required'; END$$;
\endif
\if :g1crm_server_ok
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: PostgreSQL 16 or later is required'; END$$;
\endif
\unset g1crm_psql_ok
\unset g1crm_server_ok

-- ----------------------------------------------------------------------------
-- Required variables
-- ----------------------------------------------------------------------------

\if :{?target_db}
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: the psql variable target_db is required'; END$$;
\endif

\getenv crm_migrate_password G1CRM_BOOTSTRAP_CRM_MIGRATE_PASSWORD
\getenv crm_app_password G1CRM_BOOTSTRAP_CRM_APP_PASSWORD
\getenv crm_worker_password G1CRM_BOOTSTRAP_CRM_WORKER_PASSWORD
\getenv crm_scheduler_password G1CRM_BOOTSTRAP_CRM_SCHEDULER_PASSWORD
\getenv crm_auth_password G1CRM_BOOTSTRAP_CRM_AUTH_PASSWORD
\getenv crm_platform_password G1CRM_BOOTSTRAP_CRM_PLATFORM_PASSWORD

\if :{?crm_migrate_password}
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: G1CRM_BOOTSTRAP_CRM_MIGRATE_PASSWORD is required'; END$$;
\endif
\if :{?crm_app_password}
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: G1CRM_BOOTSTRAP_CRM_APP_PASSWORD is required'; END$$;
\endif
\if :{?crm_worker_password}
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: G1CRM_BOOTSTRAP_CRM_WORKER_PASSWORD is required'; END$$;
\endif
\if :{?crm_scheduler_password}
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: G1CRM_BOOTSTRAP_CRM_SCHEDULER_PASSWORD is required'; END$$;
\endif
\if :{?crm_auth_password}
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: G1CRM_BOOTSTRAP_CRM_AUTH_PASSWORD is required'; END$$;
\endif
\if :{?crm_platform_password}
\else
DO $$BEGIN RAISE EXCEPTION 'bootstrap: G1CRM_BOOTSTRAP_CRM_PLATFORM_PASSWORD is required'; END$$;
\endif

-- The target database name is passed to the DO blocks through a session setting
-- (psql variables are not substituted inside dollar-quoted bodies). Not a secret.
-- The provenance marker is the exact comment Part 2 writes on a database it has just
-- created; the preflight and Part 3 compare a database's comment with it exactly.
-- Defined here once; no other statement may change a database comment.
SELECT set_config('g1crm_bootstrap.target_db', :'target_db', false) IS NOT NULL
   AND set_config('g1crm_bootstrap.marker', 'g1crm-bootstrap v1: created by ops/db/bootstrap_roles.sql', false) IS NOT NULL
       AS g1crm_ignored
\gset
\unset g1crm_ignored

-- =============================================================================
-- Part 1: roles, passwords, memberships and settings (one transaction)
-- =============================================================================

BEGIN;

-- Passwords are always stored as SCRAM-SHA-256 verifiers (transaction only).
SET LOCAL password_encryption = 'scram-sha-256';

-- ----------------------------------------------------------------------------
-- 1.1 Preflight: target database, statement logging, existing roles
-- ----------------------------------------------------------------------------
-- Runs before any statement that carries a password. Changes nothing.

DO $preflight$
DECLARE
    target_db constant text := current_setting('g1crm_bootstrap.target_db');
    -- Never targeted: the local development database (and the README's example
    -- name for it) and the system databases.
    denied_databases constant text[] := ARRAY['g1_smart_crm_dev', 'g1crm_dev', 'postgres', 'template0', 'template1'];
    crm_roles constant text[] := ARRAY[
        'crm_migrate', 'crm_app', 'crm_worker', 'crm_scheduler', 'crm_auth', 'crm_platform',
        'crm_owner', 'crm_tenant', 'crm_fn_auth', 'crm_fn_org', 'crm_fn_score', 'crm_fn_erasure',
        'crm_fn_queue', 'crm_fn_purge', 'crm_fn_maint', 'crm_fn_platform'];
    nologin_roles constant text[] := ARRAY[
        'crm_owner', 'crm_tenant', 'crm_fn_auth', 'crm_fn_org', 'crm_fn_score', 'crm_fn_erasure',
        'crm_fn_queue', 'crm_fn_purge', 'crm_fn_maint', 'crm_fn_platform'];
    marker constant text := current_setting('g1crm_bootstrap.marker');
    existing_owner text;
    existing_comment text;
    operator_is_admin boolean;
    audit_classes text[];
    -- pgAudit session classes (pgaudit.log). The password-bearing statements are
    -- top-level SELECT set_config(...) calls (class read; a function call), and an
    -- ALTER ROLE ... PASSWORD nested in a DO block (classes function and role).
    audit_all_classes constant text[] := ARRAY['read', 'write', 'function', 'role', 'ddl', 'misc', 'misc_set'];
    audit_unsafe_classes constant text[] := ARRAY['read', 'function', 'role'];
    audit_effective text[] := ARRAY[]::text[];
    audit_item text;
    audit_enabled_unsafe text[];
    pgss_track text;
    auto_explain_min_duration integer;
    min_duration_statement integer;
    min_duration_sample integer;
    statement_sample_rate float8;
    problems text[] := ARRAY[]::text[];
    r record;
BEGIN
    -- Target database ------------------------------------------------------
    IF target_db !~ '^[a-z_][a-z0-9_]{0,62}$' THEN
        RAISE EXCEPTION 'bootstrap: target_db must match ^[a-z_][a-z0-9_]{0,62}$';
    END IF;
    IF target_db = ANY (denied_databases) THEN
        RAISE EXCEPTION 'bootstrap: % must never be the target database', target_db;
    END IF;
    -- An existing target is accepted only as a rerun: owned by crm_owner AND carrying
    -- the exact provenance marker. Checked before Part 1 changes any role or password.
    SELECT pg_get_userbyid(d.datdba), shobj_description(d.oid, 'pg_database')
    INTO existing_owner, existing_comment
    FROM pg_database d WHERE d.datname = target_db;
    IF FOUND THEN
        IF existing_owner <> 'crm_owner' THEN
            RAISE EXCEPTION 'bootstrap: database % already exists and is owned by %, not crm_owner; it is not modified',
                target_db, existing_owner;
        END IF;
        IF existing_comment IS NULL THEN
            RAISE EXCEPTION 'bootstrap: database % already exists without the bootstrap provenance marker; it was not created by this script, or an earlier run stopped after creating it but before recording the marker; it is not modified (see Recovery in ops/db/README.md)',
                target_db;
        END IF;
        IF existing_comment <> marker THEN
            RAISE EXCEPTION 'bootstrap: database % already exists and its comment is not the bootstrap provenance marker; it is not modified',
                target_db;
        END IF;
    ELSE
        -- Part 2 runs CREATE DATABASE ... OWNER crm_owner and COMMENT ON DATABASE. Without
        -- the top administrative attribute, PostgreSQL 16 requires SET and INHERIT
        -- membership in crm_owner for them, which the verification in 1.8 forbids.
        -- Stop now rather than leave a database without its marker (OQ-6).
        SELECT a.rolsuper INTO operator_is_admin FROM pg_roles a WHERE a.rolname = current_user;
        IF NOT operator_is_admin THEN
            RAISE EXCEPTION 'bootstrap: role % lacks the privileges to set up the target database % with its provenance marker unless it is a member of crm_owner, which this design forbids; the managed-service model is open (OQ-6)',
                current_user, target_db;
        END IF;
    END IF;

    -- Statement logging that would record a password -----------------------
    -- Plaintext passwords travel in six top-level SELECT set_config(...) statements
    -- of this session (Part 1.2) and in an ALTER ROLE nested in a DO block (Part 1.5).
    -- Every channel that can record either is refused unless it is fully off.
    IF current_setting('log_statement') = 'all' THEN
        problems := array_append(problems, 'log_statement = all');
    END IF;
    -- Any threshold >= 0 logs the statement text once a statement takes that long;
    -- only -1 disables it. pg_settings.setting is the raw value in milliseconds, so
    -- '250ms', '1s' and '0' are all compared as numbers.
    min_duration_statement := (SELECT s.setting::integer FROM pg_settings s
                               WHERE s.name = 'log_min_duration_statement');
    min_duration_sample := (SELECT s.setting::integer FROM pg_settings s
                            WHERE s.name = 'log_min_duration_sample');
    statement_sample_rate := (SELECT s.setting::float8 FROM pg_settings s
                              WHERE s.name = 'log_statement_sample_rate');
    IF min_duration_statement >= 0 THEN
        problems := array_append(problems, format(
            'log_min_duration_statement = %s ms (only -1 disables it)', min_duration_statement));
    END IF;
    IF min_duration_sample >= 0 AND statement_sample_rate > 0 THEN
        problems := array_append(problems, format(
            'log_min_duration_sample = %s ms with log_statement_sample_rate = %s (only -1 or a rate of 0 disables it)',
            min_duration_sample, statement_sample_rate));
    END IF;
    IF current_setting('log_transaction_sample_rate')::float8 > 0 THEN
        problems := array_append(problems, 'log_transaction_sample_rate > 0');
    END IF;
    -- pg_stat_statements: track = top records the top-level SELECT set_config(...)
    -- statements, track = all also the nested ALTER ROLE. Constant normalisation is
    -- not relied on, and query texts are kept on disk. Only none (or the library
    -- not loaded: NULL) is accepted.
    pgss_track := lower(coalesce(current_setting('pg_stat_statements.track', true), 'none'));
    IF pgss_track <> 'none' THEN
        problems := array_append(problems, format(
            'pg_stat_statements.track = %s (only none is safe)', pgss_track));
    END IF;
    -- pgAudit session logging: classes are applied in order, case-insensitively;
    -- "all" enables every class and "-<class>" removes one (as pgAudit does).
    -- Statement text is not assumed to be redacted.
    audit_classes := string_to_array(
        lower(regexp_replace(coalesce(current_setting('pgaudit.log', true), ''), '[[:space:]]', '', 'g')), ',');
    FOREACH audit_item IN ARRAY coalesce(audit_classes, ARRAY[]::text[]) LOOP
        IF audit_item = 'all' THEN
            audit_effective := audit_all_classes;
        ELSIF audit_item = '-all' THEN
            audit_effective := ARRAY[]::text[];
        ELSIF left(audit_item, 1) = '-' THEN
            audit_effective := array_remove(audit_effective, substr(audit_item, 2));
        ELSIF audit_item NOT IN ('', 'none') THEN
            audit_effective := array_append(audit_effective, audit_item);
        END IF;
    END LOOP;
    SELECT array_agg(DISTINCT c ORDER BY c) INTO audit_enabled_unsafe
    FROM unnest(audit_effective) AS c
    WHERE c = ANY (audit_unsafe_classes);
    IF audit_enabled_unsafe IS NOT NULL THEN
        problems := array_append(problems, format(
            'pgaudit.log enables %s (read, function and role must be off)',
            array_to_string(audit_enabled_unsafe, ', ')));
    END IF;
    -- auto_explain logs the text of any plannable statement (SELECT set_config(...))
    -- that runs longer than its threshold; only -1 (or not loaded: NULL) is safe.
    auto_explain_min_duration := (SELECT s.setting::integer FROM pg_settings s
                                  WHERE s.name = 'auto_explain.log_min_duration');
    IF auto_explain_min_duration >= 0 THEN
        problems := array_append(problems, format(
            'auto_explain.log_min_duration = %s ms (only -1 disables it)', auto_explain_min_duration));
    END IF;
    IF cardinality(problems) > 0 THEN
        RAISE EXCEPTION 'bootstrap: statement logging would record passwords (%); disable it for this session first',
            array_to_string(problems, ', ');
    END IF;

    -- Existing roles: never widened or silently accepted --------------------
    FOR r IN
        SELECT a.rolname::text AS role_name, a.rolcanlogin, a.rolsuper, a.rolcreatedb,
               a.rolcreaterole, a.rolbypassrls, a.rolreplication
        FROM pg_roles a
        WHERE a.rolname::text = ANY (crm_roles)
    LOOP
        IF r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolbypassrls OR r.rolreplication THEN
            problems := array_append(problems, format('role %s already exists with an elevated attribute', r.role_name));
        END IF;
        IF r.rolcanlogin AND r.role_name = ANY (nologin_roles) THEN
            problems := array_append(problems, format('role %s already exists and can log in; it must be NOLOGIN', r.role_name));
        END IF;
    END LOOP;
    IF cardinality(problems) > 0 THEN
        RAISE EXCEPTION 'bootstrap: refusing to continue: %', array_to_string(problems, '; ');
    END IF;
END
$preflight$;

-- ----------------------------------------------------------------------------
-- 1.2 Hand the passwords to the server session
-- ----------------------------------------------------------------------------
-- Each password is stored in a transaction-local setting (set_config(..., true)),
-- read by the DO block in 1.5 and cleared there; it is reverted at COMMIT or
-- ROLLBACK in any case. \gset keeps the value off the screen; \unset removes the
-- psql variable as soon as it has been sent.

SELECT set_config('g1crm_bootstrap.crm_migrate_password', :'crm_migrate_password', true) IS NOT NULL AS g1crm_ignored
\gset
\unset crm_migrate_password
SELECT set_config('g1crm_bootstrap.crm_app_password', :'crm_app_password', true) IS NOT NULL AS g1crm_ignored
\gset
\unset crm_app_password
SELECT set_config('g1crm_bootstrap.crm_worker_password', :'crm_worker_password', true) IS NOT NULL AS g1crm_ignored
\gset
\unset crm_worker_password
SELECT set_config('g1crm_bootstrap.crm_scheduler_password', :'crm_scheduler_password', true) IS NOT NULL AS g1crm_ignored
\gset
\unset crm_scheduler_password
SELECT set_config('g1crm_bootstrap.crm_auth_password', :'crm_auth_password', true) IS NOT NULL AS g1crm_ignored
\gset
\unset crm_auth_password
SELECT set_config('g1crm_bootstrap.crm_platform_password', :'crm_platform_password', true) IS NOT NULL AS g1crm_ignored
\gset
\unset crm_platform_password
\unset g1crm_ignored

-- ----------------------------------------------------------------------------
-- 1.3 Create missing roles (LLD 2.5.1, 2.8.1 steps 1 and 2)
-- ----------------------------------------------------------------------------
-- A login role created here has no password only until 1.5, inside this
-- uncommitted transaction; it is never committed without one.

DO $create_roles$
BEGIN
    -- Login roles
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_migrate') THEN
        CREATE ROLE crm_migrate LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_app') THEN
        CREATE ROLE crm_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_worker') THEN
        CREATE ROLE crm_worker LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_scheduler') THEN
        CREATE ROLE crm_scheduler LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_auth') THEN
        CREATE ROLE crm_auth LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_platform') THEN
        CREATE ROLE crm_platform LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;

    -- NOLOGIN roles
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_owner') THEN
        CREATE ROLE crm_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_tenant') THEN
        CREATE ROLE crm_tenant NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_fn_auth') THEN
        CREATE ROLE crm_fn_auth NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_fn_org') THEN
        CREATE ROLE crm_fn_org NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_fn_score') THEN
        CREATE ROLE crm_fn_score NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_fn_erasure') THEN
        CREATE ROLE crm_fn_erasure NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_fn_queue') THEN
        CREATE ROLE crm_fn_queue NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_fn_purge') THEN
        CREATE ROLE crm_fn_purge NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_fn_maint') THEN
        CREATE ROLE crm_fn_maint NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'crm_fn_platform') THEN
        CREATE ROLE crm_fn_platform NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
END
$create_roles$;

-- ----------------------------------------------------------------------------
-- 1.4 Login state of existing roles
-- ----------------------------------------------------------------------------
-- The preflight has already refused any existing role with an elevated attribute
-- or a NOLOGIN role that can log in. NOLOGIN roles hold no password (LLD 2.5.1:
-- credentials present in "nobody").

ALTER ROLE crm_migrate LOGIN;
ALTER ROLE crm_app LOGIN;
ALTER ROLE crm_worker LOGIN;
ALTER ROLE crm_scheduler LOGIN;
ALTER ROLE crm_auth LOGIN;
ALTER ROLE crm_platform LOGIN;

ALTER ROLE crm_owner NOLOGIN PASSWORD NULL;
ALTER ROLE crm_tenant NOLOGIN PASSWORD NULL;
ALTER ROLE crm_fn_auth NOLOGIN PASSWORD NULL;
ALTER ROLE crm_fn_org NOLOGIN PASSWORD NULL;
ALTER ROLE crm_fn_score NOLOGIN PASSWORD NULL;
ALTER ROLE crm_fn_erasure NOLOGIN PASSWORD NULL;
ALTER ROLE crm_fn_queue NOLOGIN PASSWORD NULL;
ALTER ROLE crm_fn_purge NOLOGIN PASSWORD NULL;
ALTER ROLE crm_fn_maint NOLOGIN PASSWORD NULL;
ALTER ROLE crm_fn_platform NOLOGIN PASSWORD NULL;

-- ----------------------------------------------------------------------------
-- 1.5 Login passwords (LLD 2.8.1 step 1)
-- ----------------------------------------------------------------------------
-- All six are validated before any is set. The ALTER ROLE runs nested in this
-- DO block, so log_statement and pg_stat_statements (track = top) do not record
-- it. Its error is replaced by one without the statement text, so the password
-- cannot appear in an error message, its CONTEXT or the server log.

DO $passwords$
DECLARE
    login_roles constant text[] := ARRAY['crm_migrate', 'crm_app', 'crm_worker', 'crm_scheduler', 'crm_auth', 'crm_platform'];
    role_name text;
    secret text;
BEGIN
    FOREACH role_name IN ARRAY login_roles LOOP
        secret := current_setting('g1crm_bootstrap.' || role_name || '_password', true);
        IF secret IS NULL OR secret = '' THEN
            RAISE EXCEPTION 'bootstrap: the password of role % is empty', role_name;
        END IF;
        -- Case-insensitive: 'md5...' and 'MD5...', with upper- or lower-case hex digits.
        IF secret ~* '^md5[0-9a-f]{32}$' THEN
            RAISE EXCEPTION 'bootstrap: the password of role % is an MD5 hash; supply a password or a SCRAM-SHA-256 verifier',
                role_name;
        END IF;
    END LOOP;

    FOREACH role_name IN ARRAY login_roles LOOP
        secret := current_setting('g1crm_bootstrap.' || role_name || '_password');
        BEGIN
            EXECUTE format('ALTER ROLE %I PASSWORD %L', role_name, secret);
        EXCEPTION WHEN OTHERS THEN
            RAISE EXCEPTION 'bootstrap: setting the password of role % failed (SQLSTATE %)', role_name, SQLSTATE;
        END;
        PERFORM set_config('g1crm_bootstrap.' || role_name || '_password', '', true);
    END LOOP;
    secret := NULL;
END
$passwords$;

-- ----------------------------------------------------------------------------
-- 1.6 Memberships (LLD 2.8.1 steps 3 and 4)
-- ----------------------------------------------------------------------------
-- Runtime logins only inherit crm_tenant and cannot SET ROLE to it. The migrator
-- must SET ROLE explicitly and does not hold the owner rights by default.
-- No other membership exists; crm_scheduler, crm_auth and crm_platform get none.

GRANT crm_tenant TO crm_app WITH ADMIN FALSE, INHERIT TRUE, SET FALSE;
GRANT crm_tenant TO crm_worker WITH ADMIN FALSE, INHERIT TRUE, SET FALSE;

GRANT crm_owner TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT crm_fn_auth TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT crm_fn_org TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT crm_fn_score TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT crm_fn_erasure TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT crm_fn_queue TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT crm_fn_purge TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT crm_fn_maint TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT crm_fn_platform TO crm_migrate WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;

-- ----------------------------------------------------------------------------
-- 1.7 Role-level settings (LLD 2.5.1, 2.8.1 step 6)
-- ----------------------------------------------------------------------------

ALTER ROLE crm_app SET statement_timeout = '15s';
ALTER ROLE crm_worker SET statement_timeout = '5min';
ALTER ROLE crm_migrate SET lock_timeout = '5s';

ALTER ROLE crm_migrate SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE crm_app SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE crm_worker SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE crm_scheduler SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE crm_auth SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE crm_platform SET idle_in_transaction_session_timeout = '30s';

ALTER ROLE crm_migrate SET TimeZone = 'UTC';
ALTER ROLE crm_app SET TimeZone = 'UTC';
ALTER ROLE crm_worker SET TimeZone = 'UTC';
ALTER ROLE crm_scheduler SET TimeZone = 'UTC';
ALTER ROLE crm_auth SET TimeZone = 'UTC';
ALTER ROLE crm_platform SET TimeZone = 'UTC';

-- ----------------------------------------------------------------------------
-- 1.8 Verify the complete role state; any difference rolls back Part 1
-- ----------------------------------------------------------------------------
-- Exact match, in both directions: every expected role, membership and setting
-- exists, and nothing else is attached to a CRM role (in either direction of a
-- membership, including predefined pg_* roles and the operator's own role).

DO $verify_roles$
DECLARE
    crm_roles text[];
    login_roles text[];
    nologin_roles text[];
    problem text;
    is_admin_role boolean;
BEGIN
    WITH expected_role(role_name, can_login) AS (
        VALUES
            ('crm_migrate', true),
            ('crm_app', true),
            ('crm_worker', true),
            ('crm_scheduler', true),
            ('crm_auth', true),
            ('crm_platform', true),
            ('crm_owner', false),
            ('crm_tenant', false),
            ('crm_fn_auth', false),
            ('crm_fn_org', false),
            ('crm_fn_score', false),
            ('crm_fn_erasure', false),
            ('crm_fn_queue', false),
            ('crm_fn_purge', false),
            ('crm_fn_maint', false),
            ('crm_fn_platform', false)
    )
    SELECT array_agg(e.role_name),
           array_agg(e.role_name) FILTER (WHERE e.can_login),
           array_agg(e.role_name) FILTER (WHERE NOT e.can_login),
           string_agg(
               CASE
                   WHEN a.oid IS NULL THEN format('role %s is missing', e.role_name)
                   ELSE format('role %s has wrong attributes', e.role_name)
               END, '; ')
               FILTER (WHERE a.oid IS NULL
                          OR a.rolcanlogin <> e.can_login
                          OR a.rolsuper OR a.rolcreatedb OR a.rolcreaterole
                          OR a.rolbypassrls OR a.rolreplication)
    INTO crm_roles, login_roles, nologin_roles, problem
    FROM expected_role e
    LEFT JOIN pg_roles a ON a.rolname::text = e.role_name;
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION 'bootstrap: role verification failed: %', problem;
    END IF;

    -- Memberships --------------------------------------------------------------
    WITH expected_membership(granted_role, member_role, inherit_option, set_option) AS (
        VALUES
            ('crm_tenant', 'crm_app', true, false),
            ('crm_tenant', 'crm_worker', true, false),
            ('crm_owner', 'crm_migrate', false, true),
            ('crm_fn_auth', 'crm_migrate', false, true),
            ('crm_fn_org', 'crm_migrate', false, true),
            ('crm_fn_score', 'crm_migrate', false, true),
            ('crm_fn_erasure', 'crm_migrate', false, true),
            ('crm_fn_queue', 'crm_migrate', false, true),
            ('crm_fn_purge', 'crm_migrate', false, true),
            ('crm_fn_maint', 'crm_migrate', false, true),
            ('crm_fn_platform', 'crm_migrate', false, true)
    ),
    actual AS (
        SELECT g.rolname::text AS granted_role, m.rolname::text AS member_role,
               am.admin_option, am.inherit_option, am.set_option
        FROM pg_auth_members am
        JOIN pg_roles g ON g.oid = am.roleid
        JOIN pg_roles m ON m.oid = am.member
        WHERE g.rolname::text = ANY (crm_roles) OR m.rolname::text = ANY (crm_roles)
    )
    SELECT string_agg(p.msg, '; ') INTO problem
    FROM (
        SELECT format('unexpected membership of %s in %s (admin %s, inherit %s, set %s)',
                      a.member_role, a.granted_role, a.admin_option, a.inherit_option, a.set_option) AS msg
        FROM actual a
        LEFT JOIN expected_membership e
               ON e.granted_role = a.granted_role AND e.member_role = a.member_role
        WHERE e.granted_role IS NULL
           OR a.admin_option
           OR a.inherit_option <> e.inherit_option
           OR a.set_option <> e.set_option
        UNION ALL
        SELECT format('missing membership of %s in %s', e.member_role, e.granted_role)
        FROM expected_membership e
        WHERE NOT EXISTS (SELECT FROM actual a
                          WHERE a.granted_role = e.granted_role AND a.member_role = e.member_role)
    ) p;
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION 'bootstrap: membership verification failed: %', problem;
    END IF;

    -- Role-level settings -----------------------------------------------------
    WITH expected_setting(role_name, setting_name, setting_value) AS (
        VALUES
            ('crm_app', 'statement_timeout', '15s'),
            ('crm_worker', 'statement_timeout', '5min'),
            ('crm_migrate', 'lock_timeout', '5s'),
            ('crm_migrate', 'idle_in_transaction_session_timeout', '30s'),
            ('crm_app', 'idle_in_transaction_session_timeout', '30s'),
            ('crm_worker', 'idle_in_transaction_session_timeout', '30s'),
            ('crm_scheduler', 'idle_in_transaction_session_timeout', '30s'),
            ('crm_auth', 'idle_in_transaction_session_timeout', '30s'),
            ('crm_platform', 'idle_in_transaction_session_timeout', '30s'),
            ('crm_migrate', 'TimeZone', 'UTC'),
            ('crm_app', 'TimeZone', 'UTC'),
            ('crm_worker', 'TimeZone', 'UTC'),
            ('crm_scheduler', 'TimeZone', 'UTC'),
            ('crm_auth', 'TimeZone', 'UTC'),
            ('crm_platform', 'TimeZone', 'UTC')
    ),
    actual AS (
        SELECT a.rolname::text AS role_name, s.setdatabase,
               lower(split_part(c.item, '=', 1)) AS setting_name,
               substr(c.item, strpos(c.item, '=') + 1) AS setting_value
        FROM pg_db_role_setting s
        JOIN pg_roles a ON a.oid = s.setrole
        CROSS JOIN LATERAL unnest(s.setconfig) AS c(item)
        WHERE a.rolname::text = ANY (crm_roles)
    )
    SELECT string_agg(p.msg, '; ') INTO problem
    FROM (
        SELECT format('unexpected setting %s=%s on role %s%s', a.setting_name, a.setting_value, a.role_name,
                      CASE WHEN a.setdatabase <> 0 THEN ' (database-specific)' ELSE '' END) AS msg
        FROM actual a
        LEFT JOIN expected_setting e
               ON e.role_name = a.role_name AND lower(e.setting_name) = a.setting_name
        WHERE a.setdatabase <> 0
           OR e.role_name IS NULL
           OR a.setting_value <> e.setting_value
        UNION ALL
        SELECT format('missing setting %s on role %s', e.setting_name, e.role_name)
        FROM expected_setting e
        WHERE NOT EXISTS (SELECT FROM actual a
                          WHERE a.setdatabase = 0 AND a.role_name = e.role_name
                            AND a.setting_name = lower(e.setting_name))
    ) p;
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION 'bootstrap: setting verification failed: %', problem;
    END IF;

    -- Stored passwords (pg_authid is readable only by the top administrative role)
    SELECT a.rolsuper INTO is_admin_role FROM pg_roles a WHERE a.rolname = current_user;
    IF is_admin_role THEN
        EXECUTE $q$
            SELECT string_agg(rolname::text, ', ')
            FROM pg_authid
            WHERE (rolname::text = ANY ($1) AND (rolpassword IS NULL OR rolpassword NOT LIKE 'SCRAM-SHA-256$%'))
               OR (rolname::text = ANY ($2) AND rolpassword IS NOT NULL)
        $q$ INTO problem USING login_roles, nologin_roles;
        IF problem IS NOT NULL THEN
            RAISE EXCEPTION 'bootstrap: password verification failed for: %', problem;
        END IF;
    ELSE
        RAISE NOTICE 'bootstrap: stored passwords not verified: pg_authid is not readable by role %', current_user;
    END IF;
END
$verify_roles$;

COMMIT;

-- =============================================================================
-- Part 2: create the target database (LLD 2.8.1 step 5), no transaction
-- =============================================================================
-- CREATE DATABASE cannot run inside a transaction block or a DO block. \gexec
-- sends each generated statement on its own, in order, in autocommit mode (set
-- above), and stops at the first error (ON_ERROR_STOP):
--   1. CREATE DATABASE ... OWNER crm_owner
--   2. COMMENT ON DATABASE ... IS <provenance marker>, immediately afterwards.
-- Both rows come from one SELECT, so the marker is written exactly when this run
-- created the database. Nothing is generated when the database exists; the
-- preflight has accepted it only with crm_owner ownership and the exact marker.
-- If statement 2 fails, the script stops: the new database exists without the
-- marker, and every later run refuses it before Part 1 (manual recovery, see
-- ops/db/README.md). Nothing here drops or recreates a database.
-- If the script stops after statement 2, the database keeps the default PUBLIC
-- privileges until Part 3 completes: rerun the script.

SELECT generated.statement
FROM (VALUES
        (1, format('CREATE DATABASE %I OWNER crm_owner', :'target_db')),
        (2, format('COMMENT ON DATABASE %I IS %L', :'target_db', current_setting('g1crm_bootstrap.marker')))
     ) AS generated(step, statement)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'target_db')
ORDER BY generated.step
\gexec

-- =============================================================================
-- Part 3: database privileges (LLD 2.8.1 step 5), one transaction
-- =============================================================================

BEGIN;

DO $database$
DECLARE
    target_db constant text := current_setting('g1crm_bootstrap.target_db');
    login_roles constant text[] := ARRAY['crm_migrate', 'crm_app', 'crm_worker', 'crm_scheduler', 'crm_auth', 'crm_platform'];
    marker constant text := current_setting('g1crm_bootstrap.marker');
    owner_name text;
    comment_text text;
    problem text;
BEGIN
    -- Checked again: the database may have been created or changed by someone else
    -- between the preflight and Part 2.
    SELECT pg_get_userbyid(d.datdba), shobj_description(d.oid, 'pg_database')
    INTO owner_name, comment_text
    FROM pg_database d WHERE d.datname = target_db;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'bootstrap: database % does not exist', target_db;
    END IF;
    IF owner_name <> 'crm_owner' THEN
        RAISE EXCEPTION 'bootstrap: database % is owned by %, not crm_owner; it is not modified', target_db, owner_name;
    END IF;
    IF comment_text IS NULL OR comment_text <> marker THEN
        RAISE EXCEPTION 'bootstrap: database % does not carry the bootstrap provenance marker; it is not modified (see Recovery in ops/db/README.md)',
            target_db;
    END IF;

    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', target_db);
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO crm_migrate, crm_app, crm_worker, crm_scheduler, crm_auth, crm_platform', target_db);

    -- Apart from the owner, exactly CONNECT for each login role, without grant option.
    SELECT string_agg(p.msg, '; ') INTO problem
    FROM (
        SELECT format('unexpected privilege %s for %s',
                      x.privilege_type,
                      CASE WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee)::text END) AS msg
        FROM pg_database d
        CROSS JOIN LATERAL aclexplode(d.datacl) AS x
        WHERE d.datname = target_db
          AND x.grantee <> d.datdba
          AND NOT (x.privilege_type = 'CONNECT'
                   AND NOT x.is_grantable
                   AND x.grantee <> 0
                   AND pg_get_userbyid(x.grantee)::text = ANY (login_roles))
        UNION ALL
        SELECT format('missing CONNECT for %s', l.role_name)
        FROM unnest(login_roles) AS l(role_name)
        WHERE NOT EXISTS (
            SELECT FROM pg_database d
            CROSS JOIN LATERAL aclexplode(d.datacl) AS x
            WHERE d.datname = target_db
              AND x.privilege_type = 'CONNECT'
              AND x.grantee <> 0
              AND pg_get_userbyid(x.grantee)::text = l.role_name)
    ) p;
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION 'bootstrap: database privilege verification failed: %', problem;
    END IF;
END
$database$;

COMMIT;

\echo 'bootstrap: roles, memberships, settings and database privileges verified'
