"""Application settings loaded from environment variables and backend/.env.

Secrets are read only from the environment. Nothing here logs or prints values.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "test", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Environment = "local"
    app_name: str = "Academian Spine Platform API"

    # Runtime connection: must be a NON-superuser role so PostgreSQL RLS applies.
    database_url: SecretStr = Field(
        default=SecretStr("postgresql+psycopg://spine_app@localhost:5432/academian_spine_dev")
    )
    # Migration connection: schema owner role. Used only by Alembic.
    migration_database_url: SecretStr | None = None

    # JWT signing. Must be at least 32 characters outside local/test.
    auth_secret: SecretStr = Field(default=SecretStr("local-dev-only-secret-change-me-0123456789"))
    auth_token_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    # bcrypt cost factor. Existing reference hashes are bcrypt, so this stays compatible.
    bcrypt_rounds: int = Field(default=12, ge=10, le=15)

    # Comma-separated list of origins allowed by CORS. No wildcard.
    cors_origins: str = "http://localhost:3000"

    # MCP client credentials: short-lived by design. Revocation is immediate.
    mcp_token_ttl_minutes: int = Field(default=480, ge=5, le=1440)

    # Standards crosswalk (P8) ships disabled until candidate data and criteria are approved.
    crosswalk_enabled: bool = False

    login_rate_limit_attempts: int = Field(default=5, ge=1)
    login_rate_limit_window_seconds: int = Field(default=900, ge=10)

    # Amazon Bedrock (default model provider, ADR-005). All optional; never logged.
    aws_region: str | None = None
    aws_bearer_token_bedrock: SecretStr | None = None
    # Default model ID, and optional per-agent overrides. Values come from configuration only.
    bedrock_model_id: str | None = None
    bedrock_generator_model_id: str | None = None

    # Optional Ollama provider for the admin input generator only (ADR-009).
    ollama_base_url: str | None = None
    ollama_model: str | None = None

    # Generation limits: bounded so a single job cannot run unbounded (ADR-005 caps).
    generation_max_source_chars: int = Field(default=262_144, ge=1_000)
    generation_max_rows: int = Field(default=200, ge=1, le=2_000)

    @field_validator("cors_origins")
    @classmethod
    def _no_wildcard_cors(cls, value: str) -> str:
        if "*" in value:
            raise ValueError("CORS_ORIGINS must list explicit origins, not '*'")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_for_environment(self) -> None:
        """Fail closed when production-like settings are unsafe."""
        if self.app_env in ("staging", "production"):
            if len(self.auth_secret.get_secret_value()) < 32:
                raise ValueError("AUTH_SECRET must be at least 32 characters outside local/test")
            if self.auth_secret.get_secret_value().startswith("local-dev-only"):
                raise ValueError("AUTH_SECRET is still the local development default")


@lru_cache
def get_settings() -> Settings:
    return Settings()
