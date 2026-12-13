"""Application settings, read from environment variables (prefix ``G1CRM_``) or a ``.env`` file.

No secret has a default value. Values are validated at start-up, so a bad configuration
fails fast instead of at first use. Error messages name settings, never their values.
"""

from enum import StrEnum
from functools import lru_cache
from typing import Literal, Self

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


def is_administrative_db_user(user: str) -> bool:
    """True for a well-known administrative account name (case-insensitive)."""
    return user.lower() in _FORBIDDEN_DB_USERS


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
    # All four connection settings are given together, or none (then the API runs
    # without a database and /health/db reports "not_configured").
    db_host: str | None = Field(default=None, min_length=1)
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str | None = Field(default=None, min_length=1)
    db_user: str | None = Field(default=None, min_length=1)
    db_password: SecretStr | None = None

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
    anthropic_api_key: SecretStr | None = None
    # LLD 6.4.3: validated at start-up against the allow-list of evaluated models.
    ai_model: str = "claude-opus-5-5"
    # Monthly token limit per organization for the in-process usage meter (LLD 6.12, AI-50).
    ai_monthly_token_limit: int = Field(default=2_000_000, ge=1, le=1_000_000_000)

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.ai_model not in ALLOWED_AI_MODELS:
            raise ValueError("G1CRM_AI_MODEL is not an evaluated model (LLD 6.4.3)")
        if self.anthropic_api_key is not None and not self.anthropic_api_key.get_secret_value():
            raise ValueError("G1CRM_ANTHROPIC_API_KEY must not be empty when set")
        if self.environment is Environment.PRODUCTION and self.debug:
            raise ValueError("G1CRM_DEBUG must be false when G1CRM_ENVIRONMENT=production")
        if self.environment is Environment.PRODUCTION and self.demo_mode:
            raise ValueError("G1CRM_DEMO_MODE must be false when G1CRM_ENVIRONMENT=production")

        given = {
            "G1CRM_DB_HOST": self.db_host,
            "G1CRM_DB_NAME": self.db_name,
            "G1CRM_DB_USER": self.db_user,
            "G1CRM_DB_PASSWORD": self.db_password,
        }
        missing = [name for name, value in given.items() if value is None]
        if missing and len(missing) < len(given):
            raise ValueError(
                "Incomplete database configuration; missing: " + ", ".join(sorted(missing))
            )
        if self.db_password is not None and not self.db_password.get_secret_value():
            raise ValueError("G1CRM_DB_PASSWORD must not be empty")
        if self.db_user is not None and is_administrative_db_user(self.db_user):
            raise ValueError(
                "G1CRM_DB_USER must be a dedicated application account, "
                "not an administrative account"
            )
        return self

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def database_configured(self) -> bool:
        return self.db_host is not None

    @property
    def ai_configured(self) -> bool:
        """AI is switched on and has an API key (the key's value is not inspected)."""
        return self.ai_enabled and self.anthropic_api_key is not None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings, loaded once. Tests build ``Settings`` directly instead."""
    return Settings()
