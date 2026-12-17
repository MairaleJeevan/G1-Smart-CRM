"""Application settings, read from environment variables (prefix ``G1CRM_``) or a ``.env`` file.

No secret has a default value. Values are validated at start-up, so a bad configuration
fails fast instead of at first use. Error messages name settings, never their values.
"""

import re
from enum import StrEnum
from functools import lru_cache
from typing import Final, Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

# Well-known administrative account names that must never be the runtime identity.
# This is only a guard against an obvious mistake; the real rule (no superuser, no
# BYPASSRLS) is checked against the database by the integration tests.
_FORBIDDEN_DB_USERS = frozenset({"postgres", "root", "admin", "rdsadmin", "azure_superuser"})

# LLD 6.4.2, 6.4.3: one evaluated model in v1. An unknown model ID stops start-up.
ALLOWED_AI_MODELS = frozenset({"claude-opus-5-5"})

type AIProvider = Literal["claude", "ollama"]

# The whole URL is matched, so no user info, path, host name or other address can hide in it.
_OLLAMA_URL: Final = re.compile(r"http://(?:127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?/?")
_OLLAMA_MODEL: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*(?::[A-Za-z0-9._-]+)?")
# A local Ollama server relays "cloud" models (":cloud", ":480b-cloud") to its vendor.
_OLLAMA_CLOUD_MODEL: Final = re.compile(r"[:-]cloud$", re.IGNORECASE)


def is_administrative_db_user(user: str) -> bool:
    """True for a well-known administrative account name (case-insensitive)."""
    return user.lower() in _FORBIDDEN_DB_USERS


# RB-02 (approved by the Project Owner on 2026-12-14): one user/password setting pair per
# database login role of LLD 2.5.1. Field-name prefix -> environment-variable prefix.
# The local development pair (G1CRM_DB_USER / G1CRM_DB_PASSWORD) is kept alongside.
DB_IDENTITY_SETTING_PREFIXES: Final = {
    "crm_migrate": "db_migrate",
    "crm_app": "db_app",
    "crm_auth": "db_auth",
    "crm_platform": "db_platform",
    "crm_worker": "db_worker",
    "crm_scheduler": "db_scheduler",
}
_DEVELOPMENT_PREFIX: Final = "db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="G1CRM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        # Validation errors must never echo input values (they include the DB password).
        hide_input_in_errors=True,
    )

    app_name: str = "G1 Smart CRM"
    environment: Environment = Environment.DEVELOPMENT
    debug: bool = False
    # Demo mode (Project Owner decision, demo build): registers /demo/api/v1 routes with an
    # in-memory repository and one fixed demo user. No authentication. Refused in production.
    demo_mode: bool = False
    log_level: LogLevel = "INFO"

    # ------------------------------------------------------------------ database
    # Server: G1CRM_DB_HOST, G1CRM_DB_PORT and G1CRM_DB_NAME, shared by every login.
    # Logins: each user/password pair is given together, or not at all. Host and name are
    # required as soon as any pair is given, and a host and name need at least one pair.
    # With none of them the API runs without a database ("not_configured").
    db_host: str | None = Field(default=None, min_length=1)
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str | None = Field(default=None, min_length=1)
    # Local development account (backend README). Outside the LLD role design (2.8.4).
    db_user: str | None = Field(default=None, min_length=1)
    db_password: SecretStr | None = None
    # Per-role logins (LLD 2.5.1; names approved as RB-02). A-15: each container is given
    # only its own pair. Values are never logged; passwords are SecretStr.
    db_migrate_user: str | None = Field(default=None, min_length=1)
    db_migrate_password: SecretStr | None = None
    db_app_user: str | None = Field(default=None, min_length=1)
    db_app_password: SecretStr | None = None
    db_auth_user: str | None = Field(default=None, min_length=1)
    db_auth_password: SecretStr | None = None
    db_platform_user: str | None = Field(default=None, min_length=1)
    db_platform_password: SecretStr | None = None
    db_worker_user: str | None = Field(default=None, min_length=1)
    db_worker_password: SecretStr | None = None
    db_scheduler_user: str | None = Field(default=None, min_length=1)
    db_scheduler_password: SecretStr | None = None

    # Connection pool (per API process).
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86_400)
    db_connect_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    db_health_timeout_seconds: float = Field(default=3.0, gt=0, le=30)

    # ------------------------------------------------------------------ AI (LLD Section 6)
    # Off by default. When on, the Claude gateway needs ``G1CRM_ANTHROPIC_API_KEY``; without it
    # the AI endpoints answer 503 ``ai_unavailable`` ("not configured") and nothing is sent.
    # The key is read only by the gateway (LLD 6.3.2) and never logged or returned.
    ai_enabled: bool = False
    # The one provider used when AI is on. There is no fallback between providers.
    ai_provider: AIProvider = "claude"
    anthropic_api_key: SecretStr | None = None
    # LLD 6.4.3: validated at start-up against the allow-list of evaluated models.
    ai_model: str = "claude-opus-5-5"
    # Local demonstrations only: this computer only, never in production, no key.
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b"
    # Monthly token limit per organization for the in-process usage meter (LLD 6.12, AI-50).
    ai_monthly_token_limit: int = Field(default=2_000_000, ge=1, le=1_000_000_000)

    # ------------------------------------------------------------------ identity (Section 4)
    # The master secret of the access-token, CSRF and IP-hash keys (LLD 3.5.1, 4.4). Local
    # development and demos only (RB-09 is open: production secret storage is undecided):
    # the operator puts it in their own .env. Without it no /api/v1 route is installed.
    jwt_signing_key: SecretStr | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.ai_model not in ALLOWED_AI_MODELS:
            raise ValueError("G1CRM_AI_MODEL is not an evaluated model (LLD 6.4.3)")
        if self.anthropic_api_key is not None and not self.anthropic_api_key.get_secret_value():
            raise ValueError("G1CRM_ANTHROPIC_API_KEY must not be empty when set")
        self._check_ollama_settings()
        if self.environment is Environment.PRODUCTION and self.debug:
            raise ValueError("G1CRM_DEBUG must be false when G1CRM_ENVIRONMENT=production")
        if self.environment is Environment.PRODUCTION and self.demo_mode:
            raise ValueError("G1CRM_DEMO_MODE must be false when G1CRM_ENVIRONMENT=production")
        if self.jwt_signing_key is not None and len(self.jwt_signing_key.get_secret_value()) < 32:
            raise ValueError("G1CRM_JWT_SIGNING_KEY must be at least 32 characters")

        self._check_database_settings()
        return self

    def _check_ollama_settings(self) -> None:
        """Checked whichever provider is chosen, so switching cannot reveal a bad value."""
        if self.environment is Environment.PRODUCTION and self.ai_provider == "ollama":
            raise ValueError(
                "G1CRM_AI_PROVIDER must not be ollama when G1CRM_ENVIRONMENT=production"
            )
        url = _OLLAMA_URL.fullmatch(self.ollama_base_url)
        if url is None or not 1 <= int(url.group(1) or 80) <= 65_535:
            raise ValueError(
                "G1CRM_OLLAMA_BASE_URL must be a loopback address such as http://127.0.0.1:11434"
            )
        if _OLLAMA_MODEL.fullmatch(self.ollama_model) is None:
            raise ValueError("G1CRM_OLLAMA_MODEL is not a valid model name")
        if _OLLAMA_CLOUD_MODEL.search(self.ollama_model):
            raise ValueError("G1CRM_OLLAMA_MODEL must be a local model, not an Ollama cloud model")

    def _check_database_settings(self) -> None:
        """Completeness and safety of the database settings. Messages name settings only."""
        prefixes = (_DEVELOPMENT_PREFIX, *DB_IDENTITY_SETTING_PREFIXES.values())
        pairs = {prefix: self._login_pair(prefix) for prefix in prefixes}
        server = {"G1CRM_DB_HOST": self.db_host, "G1CRM_DB_NAME": self.db_name}

        missing: list[str] = []
        given_pairs = [p for p, (user, pw) in pairs.items() if user is not None or pw is not None]
        for prefix in given_pairs:
            user, password = pairs[prefix]
            if user is None:
                missing.append(_env_name(prefix, "user"))
            if password is None:
                missing.append(_env_name(prefix, "password"))
        server_given = any(value is not None for value in server.values())
        if given_pairs or server_given:
            missing += [name for name, value in server.items() if value is None]
        if server_given and not given_pairs:
            # No login at all: report the development pair, as before RB-02.
            missing += [
                _env_name(_DEVELOPMENT_PREFIX, "user"),
                _env_name(_DEVELOPMENT_PREFIX, "password"),
            ]
        if missing:
            raise ValueError(
                "Incomplete database configuration; missing: " + ", ".join(sorted(missing))
            )

        for prefix, (user, password) in pairs.items():
            if password is not None and not password.get_secret_value():
                raise ValueError(f"{_env_name(prefix, 'password')} must not be empty")
            if user is not None and is_administrative_db_user(user):
                raise ValueError(
                    f"{_env_name(prefix, 'user')} must be a dedicated application account, "
                    "not an administrative account"
                )

    def _login_pair(self, prefix: str) -> tuple[str | None, SecretStr | None]:
        user: str | None = getattr(self, f"{prefix}_user")
        password: SecretStr | None = getattr(self, f"{prefix}_password")
        return user, password

    def db_login(self, role: str) -> tuple[str, SecretStr] | None:
        """The configured user and password of one LLD login role, or None when not set.

        ``role`` is a key of ``DB_IDENTITY_SETTING_PREFIXES`` (for example ``"crm_migrate"``).
        Validation guarantees that a configured pair is complete.
        """
        user, password = self._login_pair(DB_IDENTITY_SETTING_PREFIXES[role])
        if user is None or password is None:
            return None
        return user, password

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def database_configured(self) -> bool:
        """The API's current connection (the development pair) is configured.

        Unchanged for every configuration that was valid before RB-02. A configuration
        with only per-role pairs (for example the ``migrate`` container) is not this.
        """
        return self.db_host is not None and self.db_user is not None

    @property
    def migration_role_configured(self) -> bool:
        """``G1CRM_DB_MIGRATE_USER`` is set: migrations use crm_migrate (LLD 2.8.4 step 2)."""
        return self.db_migrate_user is not None

    @property
    def ai_configured(self) -> bool:
        """AI is switched on and its provider has what it needs: an API key for Claude (the
        key's value is not inspected), nothing more for Ollama."""
        return self.ai_enabled and (
            self.ai_provider == "ollama" or self.anthropic_api_key is not None
        )

    @property
    def active_ai_model(self) -> str:
        return self.ollama_model if self.ai_provider == "ollama" else self.ai_model


def _env_name(prefix: str, part: str) -> str:
    return f"G1CRM_{prefix}_{part}".upper()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings, loaded once. Tests build ``Settings`` directly instead."""
    return Settings()
