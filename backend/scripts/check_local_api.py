"""Checks made by ``start-local-api.ps1`` before it starts the API. Read-only.

1. The settings, as the application itself reads them, name the approved throwaway database
   and only the ``crm_app`` and ``crm_auth`` logins, with demo mode off. The AI settings must
   be exactly those of the mode the launcher asked for (``--ai``, default ``off``): off and
   without a key; the local Ollama provider without a key (``-OllamaAI``); or Claude with a
   key (``-ClaudeAI``). A key is accepted in Claude mode only, and its value is never read.
2. Only then, each login connects once: the server must report that login and a database that
   carries the bootstrap provenance marker. Nothing is written.

Prints what is wrong, never a setting's secret value. Exit code 0 means every check passed.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from typing import Final, Literal, get_args

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from g1crm.api.v1 import api_configured
from g1crm.modules.identity.repository.auth_lookup import build_auth_engine
from g1crm.shared.db.engine import create_engine
from g1crm.shared.db.target_guard import (
    DATABASE_PROVENANCE_SQL,
    UnsafeDatabaseTargetError,
    check_database_provenance,
)
from g1crm.shared.settings import DB_IDENTITY_SETTING_PREFIXES, Settings

APPROVED_HOST: Final = "127.0.0.1"
APPROVED_PORT: Final = 5432
APPROVED_DATABASE: Final = "g1crm_f3a_throwaway_20261214"

# The launcher's AI options: none, -OllamaAI or -ClaudeAI.
type AIMode = Literal["off", "ollama", "claude"]
AI_MODES: Final = get_args(AIMode.__value__)

_SQLSTATE_MESSAGES: Final = {
    "28P01": "PostgreSQL refused the password.",
    "28000": "PostgreSQL refused this login.",
    "3D000": "the database does not exist.",
}


def ai_problem(settings: Settings, ai_mode: AIMode) -> str | None:
    """The AI settings must match the requested mode exactly. A key only in Claude mode."""
    key = settings.anthropic_api_key is not None
    if ai_mode == "off":
        if settings.ai_enabled or key:
            return "AI must be off, with no AI key configured."
    elif ai_mode == "ollama":
        if not settings.ai_enabled or settings.ai_provider != "ollama" or key:
            return "AI must be on with the ollama provider, and no AI key may be configured."
    elif not settings.ai_enabled or settings.ai_provider != "claude" or not key:
        return "AI must be on with the claude provider and G1CRM_ANTHROPIC_API_KEY set."
    return None


def settings_problems(settings: Settings, ai_mode: AIMode = "off") -> list[str]:
    auth = settings.db_login("crm_auth")
    others = [r for r in DB_IDENTITY_SETTING_PREFIXES if r != "crm_auth" and settings.db_login(r)]
    checks = (
        (
            (settings.db_host, settings.db_port) == (APPROVED_HOST, APPROVED_PORT),
            f"The database server must be {APPROVED_HOST}:{APPROVED_PORT}.",
        ),
        (settings.db_name == APPROVED_DATABASE, f"The database must be {APPROVED_DATABASE}."),
        (settings.db_user == "crm_app", "G1CRM_DB_USER must be crm_app."),
        (auth is not None and auth[0] == "crm_auth", "G1CRM_DB_AUTH_USER must be crm_auth."),
        (not others, f"Logins the API must not have are configured: {', '.join(others)}."),
        (settings.jwt_signing_key is not None, "G1CRM_JWT_SIGNING_KEY is missing."),
        (ai_problem(settings, ai_mode) is None, str(ai_problem(settings, ai_mode))),
        (not settings.demo_mode, "G1CRM_DEMO_MODE must be false."),
        (not settings.is_production, "G1CRM_ENVIRONMENT must not be production."),
        (api_configured(settings), "The /api/v1 routes would not be installed."),
    )
    return [problem for passed, problem in checks if not passed]


def describe(error: BaseException) -> str:
    """A fixed message. Driver messages are not repeated."""
    if isinstance(error, UnsafeDatabaseTargetError):
        return str(error)
    cause: BaseException | None = error
    while cause is not None:
        state = getattr(cause, "sqlstate", None)
        if isinstance(state, str):
            return _SQLSTATE_MESSAGES.get(state, f"PostgreSQL error {state}.")
        if isinstance(cause, OSError | TimeoutError):
            return f"PostgreSQL is not reachable on {APPROVED_HOST}:{APPROVED_PORT}."
        cause = getattr(cause, "orig", None) or cause.__cause__
    return f"unexpected {type(error).__name__}."


async def login_problem(engine: AsyncEngine, role: str) -> str | None:
    try:
        async with engine.connect() as connection:
            user = (await connection.execute(text("SELECT session_user::text"))).scalar_one()
            database, comment = (await connection.execute(text(DATABASE_PROVENANCE_SQL))).one()
        check_database_provenance(database, comment)
    except Exception as error:
        return f"{role}: {describe(error)}"
    finally:
        await engine.dispose()
    if (user, database) != (role, APPROVED_DATABASE):
        return f"{role}: connected with an unexpected login or database."
    return None


async def login_problems(settings: Settings) -> list[str]:
    auth_engine = build_auth_engine(settings)
    if auth_engine is None:
        return ["crm_auth: the login is not configured."]
    found = [
        await login_problem(create_engine(settings), "crm_app"),
        await login_problem(auth_engine, "crm_auth"),
    ]
    return [problem for problem in found if problem is not None]


def main(argv: Sequence[str] = ()) -> int:
    parser = argparse.ArgumentParser(prog="check_local_api.py")
    parser.add_argument("--ai", choices=AI_MODES, default="off")
    ai_mode: AIMode = parser.parse_args(argv).ai
    try:
        settings = Settings()
    except ValidationError as error:
        problems = [str(item["msg"]) for item in error.errors(include_input=False)]
    else:
        problems = settings_problems(settings, ai_mode) or asyncio.run(login_problems(settings))
    for problem in problems:
        print(f"CHECK FAILED: {problem}", flush=True)
    if not problems:
        print("Checks passed: crm_app and crm_auth can log in.", flush=True)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
