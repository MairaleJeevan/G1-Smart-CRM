"""identity: the ``auth`` tables and functions (LLD 2.8.2, revision 0004).

Tables, keys, checks and indexes: LLD 2.3.2, frozen here as the SQL compiled from the
identity models when this revision was written (T-DB-11 compares the two).

Project Owner decisions of 2026-12-16 (RB-04 option (a), and Section 4 approved only for
login, refresh, logout and ``GET /users/me``):

- All six tables of 2.3.2, exactly as specified.
- The ``auth.*`` functions of 2.5.4 that those flows and session management use:
  ``find_login_credential``, ``record_login_attempt``, ``ip_attempt_count``,
  ``create_session``, ``rotate_refresh_token``, ``get_session``, ``revoke_session``,
  ``revoke_user_sessions``, ``create_user_credential``, ``set_password`` and
  ``email_is_registered``.
- Not created here, because their flows are not approved and Section 4 gaps G4-1 to G4-8
  propose changes to them: ``consume_one_time_token``, ``reset_password``,
  ``get_mfa_secret``, ``mark_totp_step``, ``create_platform_session``, ``set_login_email``,
  ``delete_invited_credential``, ``set_pending_email``, ``issue_one_time_token``,
  ``get_pending_email``, ``purge_expired``, ``count_active_principals``,
  ``create_platform_credential``, ``set_mfa_secret``. They arrive in a later revision with
  their flows. Until then no function writes ``one_time_tokens`` or ``mfa_secrets``, and no
  platform session can be created.
- ``ip_attempt_count`` counts failed attempts only (G4-1's reading of "a number", 4.10.1):
  counting successes would throttle an office behind one address.

Chain: the revisions form one linear chain with a single head (see 0003). 0005 to 0011
were applied before this revision was written, so 0004 revises ``0011_jobs``. It still
depends only on 0002 (``users``) and 0003 (``platform_users``), as 2.8.2 states.

Security (2.3.2, 2.5.3, 2.5.4, 2.8.2):

- RLS enabled and forced on every table, the ``crm_owner`` maintenance policy and one
  ``crm_fn_auth`` policy. No login role has any table privilege or policy here.
- Every function is ``SECURITY DEFINER``, ``SET search_path = pg_catalog, pg_temp``,
  schema-qualified, reads and writes only ``auth``, revokes ``PUBLIC`` and is granted only to
  the identity 2.5.4 names. The ``crm_fn_auth`` checks that need the organization read
  ``util.current_org_id()``.
- Ownership: PostgreSQL lets only a member of the new owner hand a function over, and
  ``crm_owner`` is not a member of ``crm_fn_auth``; ``crm_migrate`` may ``SET ROLE`` to it
  (bootstrap). The revision therefore grants ``CREATE`` on ``auth`` to ``crm_fn_auth``,
  creates the functions as ``crm_fn_auth`` (so it owns them), returns to ``crm_owner`` and
  revokes ``CREATE`` again: afterwards only ``crm_owner`` has ``CREATE`` (T-DB-32).

Not yet executed against a database.

Revision ID: 0004_identity
Revises: 0011_jobs
Create Date: 2026-12-16
"""

from collections.abc import Sequence
from typing import Final

from alembic import op

from g1crm.shared.db.migration_sql import drop_table, enable_rls, grant, policy

revision: str = "0004_identity"
down_revision: str | Sequence[str] | None = "0011_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_SQL = (
    r"""
CREATE TABLE auth.credentials (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    principal_kind TEXT NOT NULL,
    organization_id UUID,
    user_id UUID,
    platform_user_id UUID,
    email_normalized TEXT NOT NULL,
    password_hash TEXT,
    email_verified_at TIMESTAMP WITH TIME ZONE,
    password_changed_at TIMESTAMP WITH TIME ZONE,
    locked_until TIMESTAMP WITH TIME ZONE,
    pending_email_normalized TEXT,
    pending_email_requested_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_credentials PRIMARY KEY (id),
    CONSTRAINT fk_credentials__user_id FOREIGN KEY(organization_id, user_id) REFERENCES public.users (organization_id, id) ON DELETE CASCADE,
    CONSTRAINT uq_credentials__email UNIQUE (email_normalized),
    CONSTRAINT uq_credentials__org_user UNIQUE (organization_id, user_id),
    CONSTRAINT uq_credentials__platform_user UNIQUE (platform_user_id),
    CONSTRAINT ck_credentials__principal_kind CHECK (principal_kind IN ('user', 'platform_user')),
    CONSTRAINT ck_credentials__principal CHECK ((principal_kind = 'user' AND user_id IS NOT NULL AND organization_id IS NOT NULL AND platform_user_id IS NULL) OR (principal_kind = 'platform_user' AND platform_user_id IS NOT NULL AND user_id IS NULL AND organization_id IS NULL)),
    CONSTRAINT ck_credentials__argon2id CHECK (password_hash IS NULL OR starts_with(password_hash, '$argon2id$')),
    CONSTRAINT ck_credentials__pending_email_normalized_length CHECK (char_length(pending_email_normalized) <= 254),
    CONSTRAINT ck_credentials__pending_email_normalized_format CHECK (pending_email_normalized ~ '^[^@\s]+@[^@\s]+$'),
    CONSTRAINT ck_credentials__pending_email CHECK ((pending_email_normalized IS NULL) = (pending_email_requested_at IS NULL)),
    CONSTRAINT fk_credentials__platform_user_id FOREIGN KEY(platform_user_id) REFERENCES platform.platform_users (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE auth.sessions (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    credential_id UUID NOT NULL,
    organization_id UUID,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    last_used_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    principal_kind TEXT NOT NULL,
    mfa_verified_at TIMESTAMP WITH TIME ZONE,
    revoked_at TIMESTAMP WITH TIME ZONE,
    revoke_reason TEXT,
    CONSTRAINT pk_sessions PRIMARY KEY (id),
    CONSTRAINT ck_sessions__revoke_reason CHECK (revoke_reason IN ('logout', 'password_change', 'password_reset', 'admin_revoke', 'token_reuse', 'user_deactivated', 'org_closed')),
    CONSTRAINT ck_sessions__platform_mfa CHECK (principal_kind <> 'platform_user' OR mfa_verified_at IS NOT NULL),
    CONSTRAINT fk_sessions__credential_id FOREIGN KEY(credential_id) REFERENCES auth.credentials (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE auth.refresh_tokens (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    session_id UUID NOT NULL,
    token_hash BYTEA NOT NULL,
    issued_at TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    used_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_refresh_tokens PRIMARY KEY (id),
    CONSTRAINT uq_refresh_tokens__hash UNIQUE (token_hash),
    CONSTRAINT ck_refresh_tokens__token_hash_length CHECK (octet_length(token_hash) = 32),
    CONSTRAINT fk_refresh_tokens__session_id FOREIGN KEY(session_id) REFERENCES auth.sessions (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE auth.one_time_tokens (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    purpose TEXT NOT NULL,
    credential_id UUID NOT NULL,
    token_hash BYTEA NOT NULL,
    new_email_normalized TEXT,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    used_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_one_time_tokens PRIMARY KEY (id),
    CONSTRAINT uq_one_time_tokens__hash UNIQUE (token_hash),
    CONSTRAINT ck_one_time_tokens__purpose CHECK (purpose IN ('email_verification', 'password_reset', 'invitation', 'email_change')),
    CONSTRAINT ck_one_time_tokens__token_hash_length CHECK (octet_length(token_hash) = 32),
    CONSTRAINT ck_one_time_tokens__new_email CHECK ((purpose = 'email_change') = (new_email_normalized IS NOT NULL)),
    CONSTRAINT fk_one_time_tokens__credential_id FOREIGN KEY(credential_id) REFERENCES auth.credentials (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE auth.mfa_secrets (
    platform_user_id UUID NOT NULL,
    secret_ciphertext BYTEA NOT NULL,
    key_version SMALLINT NOT NULL,
    last_used_step BIGINT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_mfa_secrets PRIMARY KEY (platform_user_id),
    CONSTRAINT fk_mfa_secrets__platform_user_id FOREIGN KEY(platform_user_id) REFERENCES platform.platform_users (id) ON DELETE CASCADE
)
""",
    r"""
CREATE TABLE auth.login_attempts (
    id UUID DEFAULT util.uuid_v7() NOT NULL,
    credential_id UUID,
    ip_hash BYTEA NOT NULL,
    succeeded BOOLEAN NOT NULL,
    consumed_at TIMESTAMP WITH TIME ZONE,
    attempted_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_login_attempts PRIMARY KEY (id),
    CONSTRAINT fk_login_attempts__credential_id FOREIGN KEY(credential_id) REFERENCES auth.credentials (id) ON DELETE CASCADE
)
""",
    r"""
CREATE INDEX ix_sessions__credential_active ON auth.sessions (credential_id) WHERE revoked_at IS NULL
""",
    r"""
CREATE INDEX ix_sessions__expires ON auth.sessions (expires_at)
""",
    r"""
CREATE INDEX ix_login_attempts__credential_time ON auth.login_attempts (credential_id, attempted_at) WHERE NOT succeeded
""",
    r"""
CREATE INDEX ix_login_attempts__ip_time ON auth.login_attempts (ip_hash, attempted_at)
""",
)

# Creation order; dropped in reverse.
TABLES = (
    "auth.credentials",
    "auth.sessions",
    "auth.refresh_tokens",
    "auth.one_time_tokens",
    "auth.mfa_secrets",
    "auth.login_attempts",
)

FUNCTION_OWNER: Final = "crm_fn_auth"

# The columns crm_fn_auth's functions change (2.5.5 rule 1: every UPDATE grant is a list).
UPDATE_COLUMNS: Final = {
    "auth.credentials": (
        "email_normalized",
        "password_hash",
        "email_verified_at",
        "password_changed_at",
        "locked_until",
        "pending_email_normalized",
        "pending_email_requested_at",
        "updated_at",
    ),
    "auth.sessions": (
        "last_used_at",
        "expires_at",
        "mfa_verified_at",
        "revoked_at",
        "revoke_reason",
    ),
    "auth.refresh_tokens": ("used_at",),
    "auth.one_time_tokens": ("used_at",),
    "auth.mfa_secrets": ("secret_ciphertext", "key_version", "last_used_step", "updated_at"),
    "auth.login_attempts": ("consumed_at",),
}

_DEFINER = "SECURITY DEFINER\nSET search_path = pg_catalog, pg_temp"

# (signature, CREATE FUNCTION text, roles granted EXECUTE): LLD 2.5.4.
FUNCTIONS: Final[tuple[tuple[str, str, tuple[str, ...]], ...]] = (
    (
        "auth.find_login_credential(text)",
        """
CREATE FUNCTION auth.find_login_credential(p_email_normalized text)
RETURNS TABLE (credential_id uuid, principal_kind text, principal_id uuid,
               organization_id uuid, password_hash text, email_verified boolean,
               locked_until timestamptz)
LANGUAGE sql STABLE __DEFINER__
AS $$
  SELECT c.id, c.principal_kind, coalesce(c.user_id, c.platform_user_id),
         c.organization_id, c.password_hash, c.email_verified_at IS NOT NULL, c.locked_until
    FROM auth.credentials c
   WHERE c.email_normalized = p_email_normalized          -- exact match only; no LIKE, no listing
$$""",
        ("crm_auth",),
    ),
    (
        "auth.record_login_attempt(uuid, bytea, boolean)",
        """
CREATE FUNCTION auth.record_login_attempt(p_credential_id uuid, p_ip_hash bytea,
                                          p_succeeded boolean)
RETURNS TABLE (attempt_id uuid, locked_until timestamptz)
LANGUAGE plpgsql VOLATILE __DEFINER__
AS $$
DECLARE
  v_locked   timestamptz;
  v_attempt  uuid;
  v_failures integer;
BEGIN
  IF p_ip_hash IS NULL OR p_succeeded IS NULL THEN
    RAISE EXCEPTION 'ip hash and outcome required' USING ERRCODE = '22004';
  END IF;
  IF p_credential_id IS NOT NULL THEN
    -- Attempts on one credential are counted one at a time (AUTH-05).
    SELECT c.locked_until INTO v_locked
      FROM auth.credentials c WHERE c.id = p_credential_id FOR UPDATE;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'unknown credential' USING ERRCODE = 'P0002';
    END IF;
  END IF;

  INSERT INTO auth.login_attempts (credential_id, ip_hash, succeeded)
  VALUES (p_credential_id, p_ip_hash, p_succeeded)
  RETURNING id INTO v_attempt;

  -- 5 failures within 15 minutes lock the account for 15 minutes (AUTH-05). Attempts made
  -- while locked are recorded (they count for the per-IP throttle) but do not extend it.
  IF p_credential_id IS NOT NULL AND NOT p_succeeded
     AND (v_locked IS NULL OR v_locked <= now()) THEN
    SELECT count(*) INTO v_failures
      FROM auth.login_attempts a
     WHERE a.credential_id = p_credential_id
       AND NOT a.succeeded
       AND a.attempted_at > greatest(now() - interval '15 minutes',
                                     coalesce(v_locked, '-infinity'::timestamptz));
    IF v_failures >= 5 THEN
      v_locked := now() + interval '15 minutes';
      UPDATE auth.credentials c
         SET locked_until = v_locked, updated_at = now()
       WHERE c.id = p_credential_id;
    END IF;
  END IF;

  RETURN QUERY SELECT v_attempt, v_locked;
END
$$""",
        ("crm_auth",),
    ),
    (
        "auth.ip_attempt_count(bytea, timestamptz)",
        """
CREATE FUNCTION auth.ip_attempt_count(p_ip_hash bytea, p_since timestamptz)
RETURNS integer
LANGUAGE sql STABLE __DEFINER__
AS $$
  SELECT count(*)::integer
    FROM auth.login_attempts a
   WHERE a.ip_hash = p_ip_hash AND a.attempted_at >= p_since AND NOT a.succeeded
$$""",
        ("crm_auth",),
    ),
    (
        "auth.create_session(uuid, bytea, timestamptz)",
        """
CREATE FUNCTION auth.create_session(p_login_attempt_id uuid, p_refresh_hash bytea,
                                    p_expires_at timestamptz)
RETURNS uuid
LANGUAGE plpgsql VOLATILE __DEFINER__
AS $$
DECLARE
  v_org        uuid := util.current_org_id();
  v_user       uuid := util.current_user_id();
  v_credential uuid;
  v_session    uuid;
BEGIN
  IF v_org IS NULL OR v_user IS NULL THEN
    RAISE EXCEPTION 'organization and user context required' USING ERRCODE = '42501';
  END IF;
  IF p_expires_at IS NULL OR p_expires_at <= now()
     OR p_expires_at > now() + interval '7 days 1 minute' THEN
    RAISE EXCEPTION 'invalid session expiry' USING ERRCODE = '22023';
  END IF;
  -- The attempt is the only proof of a successful login this function accepts (C8): it
  -- succeeded, is less than 2 minutes old, is unused, and belongs to the context's user.
  SELECT a.credential_id INTO v_credential
    FROM auth.login_attempts a
    JOIN auth.credentials c ON c.id = a.credential_id
   WHERE a.id = p_login_attempt_id
     AND a.succeeded
     AND a.consumed_at IS NULL
     AND a.attempted_at > now() - interval '2 minutes'
     AND c.principal_kind = 'user'
     AND c.organization_id = v_org
     AND c.user_id = v_user
     FOR UPDATE OF a;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'login attempt not usable' USING ERRCODE = '42501';
  END IF;

  UPDATE auth.login_attempts SET consumed_at = now() WHERE id = p_login_attempt_id;
  INSERT INTO auth.sessions (credential_id, organization_id, expires_at, principal_kind)
  VALUES (v_credential, v_org, p_expires_at, 'user')
  RETURNING id INTO v_session;
  INSERT INTO auth.refresh_tokens (session_id, token_hash, issued_at, expires_at)
  VALUES (v_session, p_refresh_hash, now(), p_expires_at);
  RETURN v_session;
END
$$""",
        ("crm_app",),
    ),
    (
        "auth.rotate_refresh_token(bytea, bytea, timestamptz)",
        """
CREATE FUNCTION auth.rotate_refresh_token(p_old_hash bytea, p_new_hash bytea,
                                          p_new_expires_at timestamptz)
RETURNS TABLE (outcome text, session_id uuid, principal_kind text, principal_id uuid,
               organization_id uuid)
LANGUAGE plpgsql VOLATILE __DEFINER__
AS $$
DECLARE
  v_token     uuid;
  v_used      timestamptz;
  v_token_end timestamptz;
  v_session   uuid;
  v_revoked   timestamptz;
  v_end       timestamptz;
  v_kind      text;
  v_principal uuid;
  v_org       uuid;
BEGIN
  SELECT t.id, t.used_at, t.expires_at, s.id, s.revoked_at, s.expires_at, s.principal_kind,
         coalesce(c.user_id, c.platform_user_id), s.organization_id
    INTO v_token, v_used, v_token_end, v_session, v_revoked, v_end, v_kind, v_principal, v_org
    FROM auth.refresh_tokens t
    JOIN auth.sessions s ON s.id = t.session_id
    JOIN auth.credentials c ON c.id = s.credential_id
   WHERE t.token_hash = p_old_hash
     FOR UPDATE OF t, s;
  IF NOT FOUND OR v_revoked IS NOT NULL OR v_end <= now() OR v_token_end <= now() THEN
    RETURN QUERY SELECT 'invalid'::text, NULL::uuid, NULL::text, NULL::uuid, NULL::uuid;
    RETURN;
  END IF;
  IF v_used IS NOT NULL THEN
    -- An old token presented again: the family is compromised (AUTH-06).
    UPDATE auth.sessions SET revoked_at = now(), revoke_reason = 'token_reuse'
     WHERE id = v_session;
    RETURN QUERY SELECT 'reused'::text, v_session, NULL::text, NULL::uuid, NULL::uuid;
    RETURN;
  END IF;
  IF p_new_expires_at IS NULL OR p_new_expires_at <= now()
     OR p_new_expires_at > now() + interval '7 days 1 minute' THEN
    RAISE EXCEPTION 'invalid session expiry' USING ERRCODE = '22023';
  END IF;
  -- Users: 7 days from the last refresh. Super Admins keep the 8-hour end of login (AUTH-12).
  IF v_kind = 'user' THEN
    v_end := p_new_expires_at;
  END IF;
  UPDATE auth.refresh_tokens SET used_at = now() WHERE id = v_token;
  INSERT INTO auth.refresh_tokens (session_id, token_hash, issued_at, expires_at)
  VALUES (v_session, p_new_hash, now(), least(v_end, p_new_expires_at));
  UPDATE auth.sessions SET expires_at = v_end, last_used_at = now() WHERE id = v_session;
  RETURN QUERY SELECT 'ok'::text, v_session, v_kind, v_principal, v_org;
END
$$""",
        ("crm_auth",),
    ),
    (
        "auth.get_session(uuid)",
        """
CREATE FUNCTION auth.get_session(p_session_id uuid)
RETURNS TABLE (principal_kind text, principal_id uuid, organization_id uuid,
               revoked boolean, expires_at timestamptz)
LANGUAGE sql STABLE __DEFINER__
AS $$
  SELECT s.principal_kind, coalesce(c.user_id, c.platform_user_id), s.organization_id,
         s.revoked_at IS NOT NULL, s.expires_at
    FROM auth.sessions s
    JOIN auth.credentials c ON c.id = s.credential_id
   WHERE s.id = p_session_id
$$""",
        ("crm_auth",),
    ),
    (
        "auth.revoke_session(uuid, text)",
        """
CREATE FUNCTION auth.revoke_session(p_session_id uuid, p_reason text)
RETURNS void
LANGUAGE sql VOLATILE __DEFINER__
AS $$
  UPDATE auth.sessions
     SET revoked_at = now(), revoke_reason = p_reason
   WHERE id = p_session_id AND revoked_at IS NULL
$$""",
        ("crm_auth",),
    ),
    (
        "auth.revoke_user_sessions(uuid, text)",
        """
CREATE FUNCTION auth.revoke_user_sessions(p_user_id uuid, p_reason text)
RETURNS void
LANGUAGE plpgsql VOLATILE __DEFINER__
AS $$
DECLARE
  v_org uuid := util.current_org_id();
BEGIN
  IF v_org IS NULL THEN
    RAISE EXCEPTION 'organization context required' USING ERRCODE = '42501';
  END IF;
  UPDATE auth.sessions s
     SET revoked_at = now(), revoke_reason = p_reason
    FROM auth.credentials c
   WHERE s.credential_id = c.id
     AND c.organization_id = v_org AND c.user_id = p_user_id
     AND s.revoked_at IS NULL;
END
$$""",
        ("crm_app",),
    ),
    (
        "auth.create_user_credential(uuid, text)",
        """
CREATE FUNCTION auth.create_user_credential(p_user_id uuid, p_email_normalized text)
RETURNS uuid
LANGUAGE plpgsql VOLATILE __DEFINER__
AS $$
DECLARE
  v_org        uuid := util.current_org_id();
  v_credential uuid;
BEGIN
  IF v_org IS NULL THEN
    RAISE EXCEPTION 'organization context required' USING ERRCODE = '42501';
  END IF;
  -- The composite foreign key to public.users proves the user is in this organization;
  -- uq_credentials__email refuses a duplicate email anywhere on the platform.
  INSERT INTO auth.credentials (principal_kind, organization_id, user_id, email_normalized)
  VALUES ('user', v_org, p_user_id, p_email_normalized)
  RETURNING id INTO v_credential;
  RETURN v_credential;
END
$$""",
        ("crm_app",),
    ),
    (
        "auth.set_password(uuid, text, uuid)",
        """
CREATE FUNCTION auth.set_password(p_user_id uuid, p_new_password_hash text,
                                  p_keep_session_id uuid)
RETURNS void
LANGUAGE plpgsql VOLATILE __DEFINER__
AS $$
DECLARE
  v_org        uuid := util.current_org_id();
  v_credential uuid;
BEGIN
  IF v_org IS NULL THEN
    RAISE EXCEPTION 'organization context required' USING ERRCODE = '42501';
  END IF;
  UPDATE auth.credentials c
     SET password_hash = p_new_password_hash, password_changed_at = now(), updated_at = now()
   WHERE c.organization_id = v_org AND c.user_id = p_user_id
  RETURNING c.id INTO v_credential;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'not found' USING ERRCODE = 'P0002';
  END IF;
  UPDATE auth.sessions s
     SET revoked_at = now(), revoke_reason = 'password_change'
   WHERE s.credential_id = v_credential AND s.revoked_at IS NULL
     AND s.id IS DISTINCT FROM p_keep_session_id;
END
$$""",
        ("crm_app",),
    ),
    (
        "auth.email_is_registered(text)",
        """
CREATE FUNCTION auth.email_is_registered(p_email_normalized text)
RETURNS boolean
LANGUAGE sql STABLE __DEFINER__
AS $$
  SELECT EXISTS (SELECT 1 FROM auth.credentials c WHERE c.email_normalized = p_email_normalized)
$$""",
        ("crm_app",),
    ),
)


def security_statements() -> list[str]:
    """RLS, the crm_fn_auth policy and its grants, in order. No login role is granted."""
    statements: list[str] = []
    for table in TABLES:
        statements += [
            *enable_rls(table),
            policy(table, FUNCTION_OWNER, "functions", "ALL", using="true", with_check="true"),
            grant("SELECT", table, [FUNCTION_OWNER]),
            grant("INSERT", table, [FUNCTION_OWNER]),
            grant("UPDATE", table, [FUNCTION_OWNER], UPDATE_COLUMNS[table]),
            grant("DELETE", table, [FUNCTION_OWNER]),
        ]
    return statements


def function_statements() -> list[str]:
    """Create every function as crm_fn_auth (it owns them), then return to crm_owner."""
    statements = [
        f"GRANT CREATE ON SCHEMA auth TO {FUNCTION_OWNER}",
        "RESET ROLE",
        f"SET ROLE {FUNCTION_OWNER}",
    ]
    for signature, create_sql, roles in FUNCTIONS:
        statements += [
            create_sql.strip().replace("__DEFINER__", _DEFINER),
            f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC",
            f"GRANT EXECUTE ON FUNCTION {signature} TO {', '.join(roles)}",
        ]
    statements += [
        "RESET ROLE",
        "SET ROLE crm_owner",
        f"REVOKE CREATE ON SCHEMA auth FROM {FUNCTION_OWNER}",
    ]
    return statements


def upgrade_statements() -> list[str]:
    return [sql.strip() for sql in TABLES_SQL] + security_statements() + function_statements()


def downgrade_statements() -> list[str]:
    """Development databases only (LLD 2.8.3). The owner drops its functions first."""
    statements = ["RESET ROLE", f"SET ROLE {FUNCTION_OWNER}"]
    statements += [f"DROP FUNCTION {signature}" for signature, _, _ in reversed(FUNCTIONS)]
    statements += ["RESET ROLE", "SET ROLE crm_owner"]
    statements += [drop_table(t) for t in reversed(TABLES)]
    return statements


def upgrade() -> None:
    for statement in upgrade_statements():
        op.execute(statement)


def downgrade() -> None:
    for statement in downgrade_statements():
        op.execute(statement)
