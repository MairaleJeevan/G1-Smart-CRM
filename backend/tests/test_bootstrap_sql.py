"""Static checks of ``ops/db/bootstrap_roles.sql`` (LLD v1.0, Sections 2.5.1 and 2.8.1).

The script is read as text only: it is never executed and no database is contacted.

The checks are exhaustive rather than keyword searches. Every ``CREATE``, ``ALTER ROLE``,
``GRANT`` and ``REVOKE`` in the file must match one of the statement shapes the script is
allowed to contain, and the parsed statements must equal the LLD role, membership and
setting matrix exactly. The script's own verification block (its expected catalogue
state) is compared with the same matrix, so the statements and the verification cannot
drift apart.
"""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Final

import pytest

SCRIPT_PATH: Final = Path(__file__).resolve().parents[2] / "ops" / "db" / "bootstrap_roles.sql"

# --------------------------------------------------------------------------- LLD matrix
# LLD 2.5.1 (role table) and 2.8.1 step 1.
LOGIN_ROLES: Final = (
    "crm_migrate",
    "crm_app",
    "crm_worker",
    "crm_scheduler",
    "crm_auth",
    "crm_platform",
)
FUNCTION_OWNER_ROLES: Final = (
    "crm_fn_auth",
    "crm_fn_org",
    "crm_fn_score",
    "crm_fn_erasure",
    "crm_fn_queue",
    "crm_fn_purge",
    "crm_fn_maint",
    "crm_fn_platform",
)
NOLOGIN_ROLES: Final = ("crm_owner", "crm_tenant", *FUNCTION_OWNER_ROLES)
ALL_ROLES: Final = (*LOGIN_ROLES, *NOLOGIN_ROLES)

# LLD 2.5.1 and 2.8.1 step 2.
RESTRICTED_ATTRIBUTES: Final = frozenset(
    {"NOSUPERUSER", "NOCREATEDB", "NOCREATEROLE", "NOBYPASSRLS", "NOREPLICATION"}
)
ELEVATED_ATTRIBUTES: Final = ("SUPERUSER", "CREATEDB", "CREATEROLE", "BYPASSRLS", "REPLICATION")

# LLD 2.8.1 steps 3 and 4: (granted role, member) -> (inherit, set). ADMIN is always false.
EXPECTED_MEMBERSHIPS: Final[dict[tuple[str, str], tuple[bool, bool]]] = {
    ("crm_tenant", "crm_app"): (True, False),
    ("crm_tenant", "crm_worker"): (True, False),
    ("crm_owner", "crm_migrate"): (False, True),
    **{(role, "crm_migrate"): (False, True) for role in FUNCTION_OWNER_ROLES},
}

# LLD 2.5.1 "Login role settings": (role, setting name in lower case) -> value.
EXPECTED_SETTINGS: Final[dict[tuple[str, str], str]] = {
    ("crm_app", "statement_timeout"): "15s",
    ("crm_worker", "statement_timeout"): "5min",
    ("crm_migrate", "lock_timeout"): "5s",
    **{(role, "idle_in_transaction_session_timeout"): "30s" for role in LOGIN_ROLES},
    **{(role, "timezone"): "UTC" for role in LOGIN_ROLES},
}

# The existing local development database (backend/.env), which must never be targeted.
DEV_DATABASE: Final = "g1_smart_crm_dev"

PSQL_BEHAVIOUR: Final = {
    "ON_ERROR_STOP": "on",
    "ECHO": "none",
    "ECHO_HIDDEN": "off",
    "AUTOCOMMIT": "on",
    "VERBOSITY": "terse",
    "SHOW_CONTEXT": "never",
}

# --------------------------------------------------------------------------- parsing
_COMMENT_OR_STRING = re.compile(r"'(?:[^']|'')*'|--[^\n]*")
_IDENT = r"[a-z_][a-z0-9_]*"


def _strip_comments(sql: str) -> str:
    """Remove ``--`` comments, leaving string literals (which may not contain ``--``) intact."""

    def replace(match: re.Match[str]) -> str:
        token = match.group(0)
        return "" if token.startswith("--") else token

    return _COMMENT_OR_STRING.sub(replace, sql)


@cache
def script() -> str:
    """The script without comments; every check below reads this text."""
    return _strip_comments(SCRIPT_PATH.read_text(encoding="utf-8"))


def _occurrences(pattern: str) -> int:
    return len(re.findall(pattern, script(), flags=re.IGNORECASE | re.MULTILINE))


def _bool(word: str) -> bool:
    return {"true": True, "false": False}[word.lower()]


def _array_declarations(name: str) -> list[tuple[str, ...]]:
    """Every ``<name> constant text[] := ARRAY[...]`` declaration, as tuples of values."""
    pattern = rf"\b{name}\s+constant\s+text\[\]\s*:=\s*ARRAY\[(.*?)\];"
    return [
        tuple(re.findall(r"'([^']*)'", body))
        for body in re.findall(pattern, script(), flags=re.DOTALL)
    ]


def _values_rows(cte: str) -> list[str]:
    """Rows of ``<cte>(...) AS (VALUES ...)`` in the script's verification block."""
    match = re.search(rf"\b{cte}\([^)]*\)\s+AS\s+\(\s*VALUES(.*?)\n\s*\)", script(), re.DOTALL)
    assert match is not None, f"{cte} not found"
    return re.findall(r"\(([^()]*)\)", match.group(1))


# --------------------------------------------------------------------------- tests
def test_script_exists_at_the_repository_root() -> None:
    assert SCRIPT_PATH.is_file()
    assert SCRIPT_PATH.parent.parent.parent / "backend" == Path(__file__).resolve().parents[1]


def test_psql_behaviour_is_set_first_and_nothing_else_is_set() -> None:
    sets = re.findall(r"^\\set\s+(\S+)\s+(\S+)\s*$", script(), flags=re.MULTILINE)
    assert dict(sets) == PSQL_BEHAVIOUR
    assert len(sets) == len(PSQL_BEHAVIOUR)
    first_command = next(line for line in script().splitlines() if line.strip())
    assert first_command == "\\set ON_ERROR_STOP on"
    # No psql variable is assigned in any other way (passwords come only from \getenv).
    assert _occurrences(r"\\setenv\b") == 0
    assert _occurrences(r"\\prompt\b") == 0


# 1, 2 and 3: role names, login state and restricted attributes ----------------------
_CREATE_ROLE = re.compile(rf"\bCREATE\s+ROLE\s+({_IDENT})\s+([^;]*);", re.IGNORECASE)


def _create_role_statements() -> dict[str, frozenset[str]]:
    statements = _CREATE_ROLE.findall(script())
    assert len(statements) == _occurrences(r"\bCREATE\s+ROLE\b"), "unparsed CREATE ROLE"
    names = [name for name, _ in statements]
    assert len(names) == len(set(names)), "a role is created twice"
    return {name: frozenset(attributes.upper().split()) for name, attributes in statements}


def test_exactly_the_six_login_roles_are_created_with_login() -> None:
    roles = _create_role_statements()
    assert {name for name, attrs in roles.items() if "LOGIN" in attrs} == set(LOGIN_ROLES)


def test_exactly_the_ten_nologin_roles_are_created_with_nologin() -> None:
    roles = _create_role_statements()
    assert {name for name, attrs in roles.items() if "NOLOGIN" in attrs} == set(NOLOGIN_ROLES)
    assert set(roles) == set(ALL_ROLES)


@pytest.mark.parametrize("role", ALL_ROLES)
def test_every_role_has_exactly_the_restricted_attributes(role: str) -> None:
    login = "LOGIN" if role in LOGIN_ROLES else "NOLOGIN"
    assert _create_role_statements()[role] == RESTRICTED_ATTRIBUTES | {login}


def test_every_create_role_is_guarded_by_its_own_existence_check() -> None:
    guarded = re.findall(
        rf"IF NOT EXISTS \(SELECT FROM pg_roles WHERE rolname = '({_IDENT})'\) THEN\s+"
        rf"CREATE ROLE ({_IDENT})\b",
        script(),
    )
    assert len(guarded) == len(ALL_ROLES)
    assert all(checked == created for checked, created in guarded)


_ALTER_LOGIN = re.compile(rf"\bALTER ROLE ({_IDENT}) LOGIN;")
_ALTER_NOLOGIN = re.compile(rf"\bALTER ROLE ({_IDENT}) NOLOGIN PASSWORD NULL;")
_ALTER_SET = re.compile(rf"\bALTER ROLE ({_IDENT}) SET ({_IDENT}) = '([^']*)';", re.IGNORECASE)
_ALTER_PASSWORD_TEMPLATE = "ALTER ROLE %I PASSWORD %L'"


def test_every_alter_role_statement_has_an_allowed_shape() -> None:
    parsed = (
        len(_ALTER_LOGIN.findall(script()))
        + len(_ALTER_NOLOGIN.findall(script()))
        + len(_ALTER_SET.findall(script()))
        + script().count(_ALTER_PASSWORD_TEMPLATE)
    )
    assert parsed == _occurrences(r"\bALTER\s+ROLE\b"), "unparsed or unexpected ALTER ROLE"
    assert script().count(_ALTER_PASSWORD_TEMPLATE) == 1


def test_alter_role_keeps_each_role_in_its_login_state() -> None:
    assert Counter(_ALTER_LOGIN.findall(script())) == Counter(LOGIN_ROLES)
    assert Counter(_ALTER_NOLOGIN.findall(script())) == Counter(NOLOGIN_ROLES)


# 4: no elevated attribute, no ADMIN option ------------------------------------------
@pytest.mark.parametrize("attribute", ELEVATED_ATTRIBUTES)
def test_no_elevated_attribute_appears_anywhere(attribute: str) -> None:
    # Word match: NOSUPERUSER and rolsuper are different words and are not matched.
    assert _occurrences(rf"\b{attribute}\b") == 0


def test_no_admin_or_grant_option_is_granted() -> None:
    assert _occurrences(r"\bADMIN\s+(?:OPTION|TRUE)\b") == 0
    assert _occurrences(r"\bWITH\s+GRANT\s+OPTION\b") == 0
    assert _occurrences(r"\bSET\s+ROLE\b") == 0
    assert _occurrences(r"\bSESSION\s+AUTHORIZATION\b") == 0


# 5 and 6: memberships ---------------------------------------------------------------
_ROLE_GRANT = re.compile(
    rf"\bGRANT ({_IDENT}) TO ({_IDENT}) WITH ADMIN (\w+), INHERIT (\w+), SET (\w+);"
)
_CONNECT_GRANT = re.compile(r"\bGRANT CONNECT ON DATABASE %I TO ([a-z_, ]+)'")


def _membership_grants() -> dict[tuple[str, str], tuple[bool, bool]]:
    grants = _ROLE_GRANT.findall(script())
    connect = _CONNECT_GRANT.findall(script())
    assert len(grants) + len(connect) == _occurrences(r"\bGRANT\b"), "unparsed GRANT"
    pairs = [(role, member) for role, member, *_ in grants]
    assert len(pairs) == len(set(pairs)), "a membership is granted twice"
    result: dict[tuple[str, str], tuple[bool, bool]] = {}
    for role, member, admin, inherit, set_option in grants:
        assert _bool(admin) is False, f"ADMIN option on {role} for {member}"
        result[(role, member)] = (_bool(inherit), _bool(set_option))
    return result


def test_memberships_match_the_lld_exactly() -> None:
    assert _membership_grants() == EXPECTED_MEMBERSHIPS


def test_no_role_is_granted_to_scheduler_auth_or_platform() -> None:
    members = {member for _, member in _membership_grants()}
    assert members == {"crm_app", "crm_worker", "crm_migrate"}
    assert not members & {"crm_scheduler", "crm_auth", "crm_platform"}


def test_runtime_logins_only_inherit_crm_tenant_and_cannot_set_it() -> None:
    grants = _membership_grants()
    for member in ("crm_app", "crm_worker"):
        held = {role: options for (role, m), options in grants.items() if m == member}
        assert held == {"crm_tenant": (True, False)}


def test_the_migrator_must_set_role_and_inherits_nothing() -> None:
    held = {
        role: options for (role, m), options in _membership_grants().items() if m == "crm_migrate"
    }
    assert held == dict.fromkeys(("crm_owner", *FUNCTION_OWNER_ROLES), (False, True))


def test_the_only_revoke_is_public_on_the_target_database() -> None:
    assert _occurrences(r"\bREVOKE\b") == 1
    assert script().count("REVOKE ALL ON DATABASE %I FROM PUBLIC'") == 1


# 7: no password literal ---------------------------------------------------------------
def test_no_password_literal_or_assignment() -> None:
    assert _occurrences(r"\bPASSWORD\s+(?:E?'|\$)") == 0
    assert _occurrences(r"\bENCRYPTED\s+PASSWORD\b") == 0
    assert _occurrences(r"\bUNENCRYPTED\s+PASSWORD\b") == 0
    # Every PASSWORD clause is NULL (NOLOGIN roles) or the one %L placeholder.
    clauses = re.findall(r"\bPASSWORD\s+([^\s;,']+)", script())
    assert sorted(set(clauses)) == ["%L", "NULL"]


@pytest.mark.parametrize("role", LOGIN_ROLES)
def test_each_password_is_read_from_the_environment_and_handled_once(role: str) -> None:
    variable = f"{role}_password"
    environment = f"G1CRM_BOOTSTRAP_{role.upper()}_PASSWORD"
    assert (
        re.findall(r"^\\getenv (\S+) (\S+)$", script(), re.MULTILINE).count((variable, environment))
        == 1
    )
    # The psql variable is interpolated exactly once: into a transaction-local setting,
    # with the result stored by \gset (never printed), then unset at once.
    assert script().count(f":'{variable}'") == 1
    assert script().count(f":{variable}") == 0
    assert (
        f"SELECT set_config('g1crm_bootstrap.{variable}', :'{variable}', true) "
        f"IS NOT NULL AS g1crm_ignored\n\\gset\n\\unset {variable}\n"
    ) in script()


def test_no_psql_output_command_can_print_a_variable() -> None:
    for command in re.findall(r"^\\(?:echo|qecho|warn|o|out)\b.*$", script(), re.MULTILINE):
        assert re.search(r":(?:'|\"|\{\?)?[A-Za-z_]", command) is None, command


def test_echo_is_off_before_any_password_is_used() -> None:
    echo_off = script().index("\\set ECHO none")
    first_password = min(script().index(f":'{role}_password'") for role in LOGIN_ROLES)
    assert echo_off < first_password


def test_passwords_are_validated_before_any_is_set() -> None:
    body = script()[script().index("DO $passwords$") : script().index("$passwords$;")]
    assert body.index("is empty") < body.index("EXECUTE format('ALTER ROLE %I PASSWORD %L'")
    assert "EXCEPTION WHEN OTHERS THEN" in body
    assert "SET LOCAL password_encryption = 'scram-sha-256';" in script()


def test_password_statements_come_after_the_logging_preflight() -> None:
    preflight_end = script().index("$preflight$;")
    assert preflight_end < min(script().index(f":'{role}_password'") for role in LOGIN_ROLES)


# 8: required runtime variables ----------------------------------------------------------
@pytest.mark.parametrize("variable", ["target_db", *(f"{role}_password" for role in LOGIN_ROLES)])
def test_each_required_variable_stops_the_script_when_missing(variable: str) -> None:
    pattern = (
        rf"^\\if :\{{\?{variable}\}}\n\\else\n"
        r"DO \$\$BEGIN RAISE EXCEPTION '[^']+'; END\$\$;\n\\endif$"
    )
    assert len(re.findall(pattern, script(), re.MULTILINE)) == 1


# 9: database creation and privileges ---------------------------------------------------
def _transaction_spans() -> list[tuple[int, int]]:
    marks = [(m.start(), m.group(1)) for m in re.finditer(r"^(BEGIN|COMMIT);$", script(), re.M)]
    assert [kind for _, kind in marks] == ["BEGIN", "COMMIT", "BEGIN", "COMMIT"]
    # Top-level transaction control only (an indented END; closes a PL/pgSQL block).
    assert _occurrences(r"^(?:ROLLBACK|ABORT|START\s+TRANSACTION|END)[ \t]*;") == 0
    return [(marks[0][0], marks[1][0]), (marks[2][0], marks[3][0])]


_PART_2_STATEMENT: Final = (
    "SELECT generated.statement\n"
    "FROM (VALUES\n"
    "        (1, format('CREATE DATABASE %I OWNER crm_owner', :'target_db')),\n"
    "        (2, format('COMMENT ON DATABASE %I IS %L', :'target_db', "
    "current_setting('g1crm_bootstrap.marker')))\n"
    "     ) AS generated(step, statement)\n"
    "WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'target_db')\n"
    "ORDER BY generated.step\n"
    "\\gexec\n"
)


def test_create_database_is_generated_once_outside_any_transaction() -> None:
    statement = _PART_2_STATEMENT
    assert script().count(statement) == 1
    assert _occurrences(r"\bCREATE\s+DATABASE\b") == 1
    position = script().index(statement)
    (_, roles_end), (database_begin, _) = _transaction_spans()
    assert roles_end < position < database_begin


def test_role_statements_are_in_the_first_transaction_and_privileges_in_the_second() -> None:
    (roles_begin, roles_end), (db_begin, db_end) = _transaction_spans()
    for pattern in (r"\bCREATE\s+ROLE\b", r"\bALTER\s+ROLE\b", r"\bGRANT\s+crm_\w+\s+TO\b"):
        positions = [m.start() for m in re.finditer(pattern, script())]
        assert positions
        assert all(roles_begin < p < roles_end for p in positions), pattern
    for statement in ("REVOKE ALL ON DATABASE", "GRANT CONNECT ON DATABASE"):
        assert db_begin < script().index(statement) < db_end


def test_connect_is_granted_to_exactly_the_six_login_roles() -> None:
    (grantees,) = _CONNECT_GRANT.findall(script())
    assert [name.strip() for name in grantees.split(",")] == list(LOGIN_ROLES)


def test_an_existing_database_not_owned_by_crm_owner_is_refused() -> None:
    assert script().count("existing_owner <> 'crm_owner'") == 1
    assert script().count("owner_name <> 'crm_owner'") == 1


# 10: role settings -------------------------------------------------------------------
def test_role_settings_match_section_2_5_1_exactly() -> None:
    statements = _ALTER_SET.findall(script())
    settings = {(role, name.lower()): value for role, name, value in statements}
    assert len(settings) == len(statements), "a setting is set twice"
    assert settings == EXPECTED_SETTINGS


def test_nologin_roles_get_no_settings() -> None:
    assert not {role for role, _, _ in _ALTER_SET.findall(script())} & set(NOLOGIN_ROLES)


# 11: the development database is never a target ----------------------------------------
def test_the_development_database_appears_only_in_the_deny_list() -> None:
    (denied,) = _array_declarations("denied_databases")
    assert DEV_DATABASE in denied
    declaration = re.search(r"denied_databases\s+constant\s+text\[\][^;]*;", script())
    assert declaration is not None
    rest = script().replace(declaration.group(0), "")
    assert DEV_DATABASE not in rest.lower()


def test_the_script_never_switches_database() -> None:
    assert _occurrences(r"^\s*\\c(?:onnect)?\b") == 0
    assert _occurrences(r"\bdblink\b") == 0


# 12: no schema objects ----------------------------------------------------------------
def test_the_only_objects_created_are_roles_and_one_database() -> None:
    created = {
        kind.upper()
        for kind in re.findall(
            r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:TEMP\w*\s+|UNLOGGED\s+)?(\w+)",
            script(),
            flags=re.IGNORECASE,
        )
    }
    assert created == {"ROLE", "DATABASE"}


@pytest.mark.parametrize(
    "statement",
    [
        r"\bDROP\b",
        r"\bTRUNCATE\b",
        r"\bINSERT\b",
        r"\bUPDATE\b",
        r"\bDELETE\b",
        r"\bCOPY\b",
        r"\bPOLICY\b",
        r"\bROW\s+LEVEL\s+SECURITY\b",
        r"\bALTER\s+(?!ROLE\b)\w+",
        r"\bSECURITY\s+DEFINER\b",
        r"\bEXTENSION\b",
    ],
)
def test_no_other_ddl_or_data_change(statement: str) -> None:
    assert _occurrences(statement) == 0


# The script's own verification block equals the same matrix ---------------------------
def test_verification_block_expects_exactly_the_lld_roles() -> None:
    rows = [
        re.fullmatch(r"'(\w+)', (true|false)", row.strip()) for row in _values_rows("expected_role")
    ]
    assert all(rows)
    parsed = {m.group(1): _bool(m.group(2)) for m in rows if m}
    assert parsed == {role: role in LOGIN_ROLES for role in ALL_ROLES}
    assert len(rows) == len(ALL_ROLES)


def test_verification_block_expects_exactly_the_lld_memberships() -> None:
    rows = [
        re.fullmatch(r"'(\w+)', '(\w+)', (true|false), (true|false)", row.strip())
        for row in _values_rows("expected_membership")
    ]
    assert all(rows)
    parsed = {(m.group(1), m.group(2)): (_bool(m.group(3)), _bool(m.group(4))) for m in rows if m}
    assert parsed == EXPECTED_MEMBERSHIPS
    assert len(rows) == len(EXPECTED_MEMBERSHIPS)


def test_verification_block_expects_exactly_the_lld_settings() -> None:
    rows = [
        re.fullmatch(r"'(\w+)', '(\w+)', '([^']*)'", row.strip())
        for row in _values_rows("expected_setting")
    ]
    assert all(rows)
    parsed = {(m.group(1), m.group(2).lower()): m.group(3) for m in rows if m}
    assert parsed == EXPECTED_SETTINGS
    assert len(rows) == len(EXPECTED_SETTINGS)


def test_verification_checks_memberships_in_both_directions_and_admin() -> None:
    assert (
        "WHERE g.rolname::text = ANY (crm_roles) OR m.rolname::text = ANY (crm_roles)" in script()
    )
    assert "OR a.admin_option" in script()
    assert "setdatabase <> 0" in script()


def test_every_role_list_declaration_agrees_with_the_lld() -> None:
    expected = {"login_roles": LOGIN_ROLES, "nologin_roles": NOLOGIN_ROLES, "crm_roles": ALL_ROLES}
    for name, roles in expected.items():
        for declaration in _array_declarations(name):
            assert declaration == roles, name
    assert len(_array_declarations("login_roles")) == 2
    assert len(_array_declarations("crm_roles")) == 1
    assert len(_array_declarations("nologin_roles")) == 1


# Logging preflight (Step 4A review fix 1) ---------------------------------------------
_COMPARISONS: Final = {
    ">=": lambda a, b: a >= b,
    ">": lambda a, b: a > b,
    "=": lambda a, b: a == b,
    "<>": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
}


def _preflight() -> str:
    return script()[script().index("DO $preflight$") : script().index("$preflight$;")]


def _condition(variable: str) -> tuple[str, float]:
    """The single ``IF <variable> <op> <number>`` test of a preflight variable."""
    conditions = re.findall(rf"\b{variable}\s*(>=|<=|<>|=|>|<)\s*(-?\d+(?:\.\d+)?)", _preflight())
    assert len(conditions) == 1, f"{variable}: expected exactly one comparison"
    operator, number = conditions[0]
    return operator, float(number)


def _rejects(variable: str, value: float) -> bool:
    operator, number = _condition(variable)
    return bool(_COMPARISONS[operator](value, number))


def test_duration_thresholds_are_read_as_numbers_from_pg_settings() -> None:
    body = _preflight()
    for name in (
        "log_min_duration_statement",
        "log_min_duration_sample",
        "log_statement_sample_rate",
    ):
        assert body.count(f"WHERE s.name = '{name}'") == 1, name
    # A text comparison would let '250ms' or '1s' through.
    assert re.search(r"current_setting\('log_(?:min_duration|statement_sample)", body) is None


@pytest.mark.parametrize("milliseconds", [0, 1, 250, 1000, 60_000, 2_147_483_647])
def test_any_non_negative_statement_duration_threshold_is_rejected(milliseconds: int) -> None:
    assert _rejects("min_duration_statement", milliseconds)


def test_only_minus_one_disables_statement_duration_logging() -> None:
    assert not _rejects("min_duration_statement", -1)


@pytest.mark.parametrize("milliseconds", [0, 1, 250, 60_000])
@pytest.mark.parametrize("rate", [0.01, 0.5, 1.0])
def test_sampled_duration_threshold_is_rejected_when_the_rate_is_positive(
    milliseconds: int, rate: float
) -> None:
    assert _rejects("min_duration_sample", milliseconds)
    assert _rejects("statement_sample_rate", rate)
    assert re.search(
        r"IF min_duration_sample >= 0 AND statement_sample_rate > 0 THEN", _preflight()
    )


def test_sampled_duration_logging_is_allowed_only_when_disabled() -> None:
    assert not _rejects("min_duration_sample", -1)
    assert not _rejects("statement_sample_rate", 0)


def test_the_other_logging_guards_are_kept() -> None:
    body = _preflight()
    assert "IF current_setting('log_statement') = 'all' THEN" in body
    assert "IF current_setting('log_transaction_sample_rate')::float8 > 0 THEN" in body
    assert "current_setting('pg_stat_statements.track', true)" in body
    assert "current_setting('pgaudit.log', true)" in body
    assert "WHERE s.name = 'auto_explain.log_min_duration'" in body


def test_logging_failure_names_the_settings_and_no_secret() -> None:
    body = _preflight()
    messages = re.findall(r"array_append\(problems,\s*(?:format\()?\s*'([^']*)'", body)
    for setting in (
        "log_statement",
        "log_min_duration_statement",
        "log_min_duration_sample",
        "log_transaction_sample_rate",
        "pg_stat_statements.track",
        "pgaudit.log",
        "auto_explain.log_min_duration",
    ):
        assert any(message.startswith(setting) for message in messages), setting
    assert "statement logging would record passwords (%)" in body
    # The preflight runs before any password reaches the server and reads none.
    assert "_password" not in body


# MD5 verifier rejection (Step 4A review fix 2) ----------------------------------------
# Placeholder values only: none of these is, or derives from, a real credential.
_MD5_HEX_LOWER: Final = "0123456789abcdef" * 2
_SCRAM_PLACEHOLDER: Final = "SCRAM-SHA-256$4096:c2FsdA==$c3RvcmVkS2V5:c2VydmVyS2V5"


def _md5_check() -> re.Pattern[str]:
    """The script's MD5 test, translated to Python with the same semantics."""
    checks = re.findall(r"IF secret (~\*?) '([^']*)' THEN", script())
    assert len(checks) == 1
    operator, pattern = checks[0]
    assert operator == "~*", "the MD5 check must be case-insensitive"
    assert pattern.startswith("^") and pattern.endswith("$")
    # PostgreSQL's $ matches only at the end of the string; Python's \Z is the same.
    return re.compile(pattern[:-1] + r"\Z", re.IGNORECASE)


@pytest.mark.parametrize(
    "value",
    [
        "md5" + _MD5_HEX_LOWER,
        "MD5" + _MD5_HEX_LOWER.upper(),
        "Md5" + "0123456789ABCDEF0123456789abcdef",
    ],
    ids=["lowercase", "uppercase", "mixed"],
)
def test_md5_verifiers_are_rejected_in_any_case(value: str) -> None:
    assert _md5_check().search(value)


@pytest.mark.parametrize(
    "value",
    [
        "placeholder-not-a-real-password",
        "md5-prefixed-but-not-a-hash",
        "md5" + _MD5_HEX_LOWER[:-1],
        "md5" + _MD5_HEX_LOWER + "0",
        "md5" + _MD5_HEX_LOWER + "\n",
        _SCRAM_PLACEHOLDER,
    ],
    ids=["ordinary", "md5-prefix", "too-short", "too-long", "trailing-newline", "scram"],
)
def test_ordinary_passwords_and_scram_verifiers_are_accepted(value: str) -> None:
    assert _md5_check().search(value) is None


# Provenance marker (Option A) -----------------------------------------------------------
MARKER: Final = "g1crm-bootstrap v1: created by ops/db/bootstrap_roles.sql"


@dataclass(frozen=True)
class Database:
    """An existing target database as the preflight sees it (``None`` comment: none)."""

    owner: str
    comment: str | None


# Each condition the script may test, as a Python predicate over (database, operator is
# the top administrative role). An unknown condition in the script fails the tests.
_PREFLIGHT_PREDICATES: Final[dict[str, Callable[[Database, bool], bool]]] = {
    "existing_owner <> 'crm_owner'": lambda db, _: db.owner != "crm_owner",
    "existing_comment IS NULL": lambda db, _: db.comment is None,
    # SQL: NULL <> x is not true; the IS NULL test precedes it in any case.
    "existing_comment <> marker": lambda db, _: db.comment is not None and db.comment != MARKER,
    "NOT operator_is_admin": lambda _, admin: not admin,
}
_PART_3_PREDICATES: Final[dict[str, Callable[[Database], bool]]] = {
    "owner_name <> 'crm_owner'": lambda db: db.owner != "crm_owner",
    "comment_text IS NULL OR comment_text <> marker": lambda db: db.comment != MARKER,
}


def _raising_conditions(block: str) -> list[tuple[str, str]]:
    """``IF <condition> THEN RAISE EXCEPTION '<message>'`` pairs of a block, in order."""
    return re.findall(r"IF (.+?) THEN\s+RAISE EXCEPTION '([^']*)'", block)


def _preflight_database_branches() -> tuple[str, str]:
    match = re.search(
        r"\n    IF FOUND THEN\n(.*?)\n    ELSE\n(.*?)\n    END IF;\n", _preflight(), re.DOTALL
    )
    assert match is not None
    return match.group(1), match.group(2)


def preflight_outcome(existing: Database | None, operator_is_admin: bool) -> str | None:
    """The preflight's refusal message for this target, or ``None`` when it proceeds."""
    exists_branch, create_branch = _preflight_database_branches()
    branch = exists_branch if existing is not None else create_branch
    database = existing or Database(owner="", comment=None)
    for condition, message in _raising_conditions(branch):
        assert condition in _PREFLIGHT_PREDICATES, f"unmodelled condition: {condition}"
        if _PREFLIGHT_PREDICATES[condition](database, operator_is_admin):
            return message
    return None


def part_2_statements(existing: Database | None) -> list[str]:
    """Statements Part 2 generates (one SELECT, so all or none), in execution order."""
    rows = re.findall(r"^\s+\((\d), (.*)\),?$", _PART_2_STATEMENT, re.MULTILINE)
    ordered = [statement for _, statement in sorted(rows)]
    return [] if existing is not None else ordered


def part_3_outcome(database: Database) -> str | None:
    # The gate before any privilege is changed (the later checks verify the ACL).
    body = script()[script().index("DO $database$") : script().index("EXECUTE format('REVOKE")]
    conditions = [c for c in _raising_conditions(body) if c[0] != "NOT FOUND"]
    for condition, message in conditions:
        assert condition in _PART_3_PREDICATES, f"unmodelled condition: {condition}"
        if _PART_3_PREDICATES[condition](database):
            return message
    return None


def test_the_marker_is_defined_once_with_the_exact_text() -> None:
    assert script().count(f"'{MARKER}'") == 1
    assert f"set_config('g1crm_bootstrap.marker', '{MARKER}', false)" in script()
    # Read through the session setting wherever it is used.
    assert script().count("current_setting('g1crm_bootstrap.marker')") == 3


def test_the_only_comment_statement_is_the_marker_on_the_new_database() -> None:
    assert _occurrences(r"\bCOMMENT\s+ON\b") == 1
    assert "format('COMMENT ON DATABASE %I IS %L'" in _PART_2_STATEMENT


def test_the_preflight_models_exactly_the_expected_database_checks() -> None:
    exists_branch, create_branch = _preflight_database_branches()
    assert [c for c, _ in _raising_conditions(exists_branch)] == [
        "existing_owner <> 'crm_owner'",
        "existing_comment IS NULL",
        "existing_comment <> marker",
    ]
    assert [c for c, _ in _raising_conditions(create_branch)] == ["NOT operator_is_admin"]
    assert "shobj_description(d.oid, 'pg_database')" in _preflight()


def test_first_creation_creates_then_marks_the_database() -> None:
    assert preflight_outcome(None, operator_is_admin=True) is None
    statements = part_2_statements(None)
    assert statements == [
        "format('CREATE DATABASE %I OWNER crm_owner', :'target_db')",
        "format('COMMENT ON DATABASE %I IS %L', :'target_db', "
        "current_setting('g1crm_bootstrap.marker'))",
    ]
    # After Part 2, Part 3 accepts the database it created.
    assert part_3_outcome(Database(owner="crm_owner", comment=MARKER)) is None


def test_first_creation_without_the_administrative_role_stops_before_part_1() -> None:
    message = preflight_outcome(None, operator_is_admin=False)
    assert message is not None
    assert "OQ-6" in message


def test_valid_rerun_proceeds_without_creating_or_marking() -> None:
    rerun = Database(owner="crm_owner", comment=MARKER)
    # Password rotation: the operator's attribute is irrelevant to an existing target.
    assert preflight_outcome(rerun, operator_is_admin=True) is None
    assert preflight_outcome(rerun, operator_is_admin=False) is None
    assert part_2_statements(rerun) == []
    assert part_3_outcome(rerun) is None


def test_existing_database_without_the_marker_is_refused() -> None:
    message = preflight_outcome(Database(owner="crm_owner", comment=None), operator_is_admin=True)
    assert message is not None
    assert "without the bootstrap provenance marker" in message
    assert "Recovery in ops/db/README.md" in message


@pytest.mark.parametrize(
    "comment",
    ["", MARKER.upper(), MARKER + " ", " " + MARKER, MARKER[:-1], "g1crm-bootstrap v2", "other"],
    ids=["empty", "upper", "trailing-space", "leading-space", "truncated", "v2", "other"],
)
def test_existing_database_with_an_incorrect_marker_is_refused(comment: str) -> None:
    database = Database(owner="crm_owner", comment=comment)
    message = preflight_outcome(database, operator_is_admin=True)
    assert message is not None
    assert "is not the bootstrap provenance marker" in message
    # The message never echoes the comment found on the database.
    assert "%" not in message.replace("database %", "")
    assert part_3_outcome(database) is not None


@pytest.mark.parametrize("comment", [MARKER, None, "other"])
def test_existing_database_with_the_wrong_owner_is_refused(comment: str | None) -> None:
    database = Database(owner="g1crm_dev", comment=comment)
    message = preflight_outcome(database, operator_is_admin=True)
    assert message is not None
    assert "not crm_owner" in message
    assert part_3_outcome(database) is not None


def test_the_preflight_refuses_before_part_1_changes_any_role_or_password() -> None:
    preflight_end = script().index("$preflight$;")
    assert preflight_end < script().index("$create_roles$")
    assert preflight_end < min(script().index(f":'{role}_password'") for role in LOGIN_ROLES)
    assert preflight_end < script().index("ALTER ROLE ")
    assert preflight_end < script().index("GRANT ")


def test_a_failed_marker_stops_the_script_and_is_never_repaired_automatically() -> None:
    # ON_ERROR_STOP is set first, so \gexec stops at the first failing statement:
    # the COMMENT runs only after a successful CREATE DATABASE, and nothing runs after it.
    assert script().index("\\set ON_ERROR_STOP on") < script().index(_PART_2_STATEMENT)
    # The interrupted state (database owned by crm_owner, no marker) is refused by every
    # later run and by Part 3; nothing drops, recreates or re-marks a database.
    interrupted = Database(owner="crm_owner", comment=None)
    assert preflight_outcome(interrupted, operator_is_admin=True) is not None
    assert part_3_outcome(interrupted) is not None
    assert part_2_statements(interrupted) == []
    assert _occurrences(r"\bDROP\b") == 0
    assert _occurrences(r"\bALTER\s+DATABASE\b") == 0


# pg_stat_statements, pgAudit and auto_explain (Step 4A review: logging channels) -------
def test_pg_stat_statements_track_is_read_with_missing_ok_and_lower_cased() -> None:
    assert (
        "pgss_track := lower(coalesce(current_setting('pg_stat_statements.track', true), "
        "'none'));" in _preflight()
    )
    # track_utility no longer narrows the guard: track = top already records the
    # top-level SELECT set_config(...) statements.
    assert "track_utility" not in _preflight()


def _pgss_rejects(track: str | None) -> bool:
    """Evaluate the script's pg_stat_statements condition for a ``track`` value."""
    (operator, literal), *rest = re.findall(r"IF pgss_track (<>|=) '(\w+)' THEN", _preflight())
    assert not rest, "exactly one pg_stat_statements condition"
    value = (track or "none").lower()  # coalesce(..., 'none') and lower(...)
    return bool(value != literal if operator == "<>" else value == literal)


@pytest.mark.parametrize("track", ["top", "all", "TOP", "All"])
def test_pg_stat_statements_tracking_top_or_all_is_rejected(track: str) -> None:
    assert _pgss_rejects(track)


@pytest.mark.parametrize("track", ["none", "NONE", None], ids=["none", "upper-none", "not-loaded"])
def test_pg_stat_statements_is_accepted_only_when_off_or_absent(track: str | None) -> None:
    assert not _pgss_rejects(track)


# pgAudit: an independent model of pgaudit.log (pgAudit documentation): comma-separated,
# case-insensitive classes applied in order; "all" sets every class, "-x" clears x,
# "none" adds nothing. The class lists themselves are read from the script.
def _audit_lists() -> tuple[tuple[str, ...], tuple[str, ...]]:
    (all_classes,) = _array_declarations("audit_all_classes")
    (unsafe,) = _array_declarations("audit_unsafe_classes")
    return all_classes, unsafe


def _pgaudit_enabled(setting: str | None) -> set[str]:
    all_classes, _ = _audit_lists()
    enabled: set[str] = set()
    for raw in re.sub(r"\s", "", (setting or "").lower()).split(","):
        if raw == "all":
            enabled = set(all_classes)
        elif raw == "-all":
            enabled = set()
        elif raw.startswith("-"):
            enabled.discard(raw[1:])
        elif raw not in ("", "none"):
            enabled.add(raw)
    return enabled


def _pgaudit_rejects(setting: str | None) -> bool:
    _, unsafe = _audit_lists()
    return bool(_pgaudit_enabled(setting) & set(unsafe))


def test_pgaudit_class_lists_cover_the_password_statements() -> None:
    all_classes, unsafe = _audit_lists()
    assert set(all_classes) == {"read", "write", "function", "role", "ddl", "misc", "misc_set"}
    # read: SELECT set_config(...); function: function calls and DO blocks (nested
    # statements); role: the nested ALTER ROLE ... PASSWORD.
    assert set(unsafe) == {"read", "function", "role"}


def test_pgaudit_evaluation_in_the_script_matches_the_model() -> None:
    body = _preflight()
    assert (
        "lower(regexp_replace(coalesce(current_setting('pgaudit.log', true), ''), "
        "'[[:space:]]', '', 'g')), ',');" in body
    )
    for branch in (
        "IF audit_item = 'all' THEN\n            audit_effective := audit_all_classes;",
        "ELSIF audit_item = '-all' THEN\n            audit_effective := ARRAY[]::text[];",
        "ELSIF left(audit_item, 1) = '-' THEN\n"
        "            audit_effective := array_remove(audit_effective, substr(audit_item, 2));",
        "ELSIF audit_item NOT IN ('', 'none') THEN\n"
        "            audit_effective := array_append(audit_effective, audit_item);",
        "WHERE c = ANY (audit_unsafe_classes);",
        "IF audit_enabled_unsafe IS NOT NULL THEN",
    ):
        assert branch in body, branch


@pytest.mark.parametrize(
    "setting",
    [
        "read",
        "all",
        "role",
        "function",
        "READ",
        "write, read",
        "ddl,role",
        "all,-misc",
        "all, -read, -function",
        "-read,read",
        "none,read",
    ],
)
def test_pgaudit_configurations_that_can_log_the_password_statements_are_rejected(
    setting: str,
) -> None:
    assert _pgaudit_rejects(setting)


@pytest.mark.parametrize(
    "setting",
    [
        None,
        "",
        "none",
        "write",
        "ddl",
        "misc",
        "misc_set",
        "write, ddl, misc, misc_set",
        "all,-read,-function,-role",
        "read,-read",
        "all,-all",
    ],
    ids=[
        "not-loaded",
        "empty",
        "none",
        "write",
        "ddl",
        "misc",
        "misc_set",
        "safe-classes",
        "all-minus-unsafe",
        "read-removed",
        "all-removed",
    ],
)
def test_pgaudit_disabled_or_safe_configurations_are_accepted(setting: str | None) -> None:
    assert not _pgaudit_rejects(setting)


@pytest.mark.parametrize("milliseconds", [0, 1, 250, 60_000])
def test_auto_explain_with_any_threshold_is_rejected(milliseconds: int) -> None:
    assert _rejects("auto_explain_min_duration", milliseconds)


def test_auto_explain_is_accepted_only_when_off_or_absent() -> None:
    assert not _rejects("auto_explain_min_duration", -1)
    # Not loaded: no pg_settings row, so the variable is NULL and the IF is not taken.
    assert "IF auto_explain_min_duration >= 0 THEN" in _preflight()
