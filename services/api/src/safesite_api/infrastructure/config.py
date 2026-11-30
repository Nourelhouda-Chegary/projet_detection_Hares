"""Application settings loaded from environment variables with strict secret checks."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_FORBIDDEN_SECRETS = frozenset(
    {
        "",
        "change-me",
        "change-me-in-production-use-a-long-random-string",
        "replace-with-internal-token",
        "secret",
    }
)


class Settings(BaseSettings):
    """Configuration for SafeSite API."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(
        default="postgresql+psycopg://safesite:safesite_dev_password@postgres:5432/safesite",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://redis:6379/0", alias="REDIS_URL")
    redis_incident_queue: str = Field(default="safesite:incidents", alias="REDIS_INCIDENT_QUEUE")
    enable_redis_worker: bool = Field(default=True, alias="ENABLE_REDIS_WORKER")

    jwt_secret_key: str = Field(alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_expire_minutes: int = Field(default=60, ge=5, le=1440, alias="JWT_EXPIRE_MINUTES")
    signed_url_ttl_seconds: int = Field(default=180, ge=60, le=300, alias="SIGNED_URL_TTL_SECONDS")
    ws_ticket_ttl_seconds: int = Field(default=60, ge=15, le=300, alias="WS_TICKET_TTL_SECONDS")
    internal_api_token: str = Field(alias="INTERNAL_API_TOKEN")

    cors_origins: str = Field(default="http://localhost:5173", alias="CORS_ORIGINS")
    incidents_storage_dir: Path = Field(
        default=Path("/app/storage/incidents"), alias="INCIDENTS_STORAGE_DIR"
    )
    retention_days: int = Field(default=30, ge=1, alias="RETENTION_DAYS")
    admin_email: str | None = Field(default=None, alias="ADMIN_EMAIL")
    admin_password: str | None = Field(default=None, alias="ADMIN_PASSWORD")
    admin_name: str = Field(default="Admin SafeSite", alias="ADMIN_NAME")
    login_rate_limit_attempts: int = Field(default=5, ge=1, alias="LOGIN_RATE_LIMIT_ATTEMPTS")
    login_rate_limit_window_seconds: int = Field(
        default=60, ge=10, alias="LOGIN_RATE_LIMIT_WINDOW_SECONDS"
    )

    @field_validator("jwt_secret_key", "internal_api_token")
    @classmethod
    def validate_secret(cls, value: str) -> str:
        stripped = value.strip()
        if stripped in _FORBIDDEN_SECRETS or len(stripped) < 16:
            raise ValueError(
                "Secrets (JWT_SECRET_KEY, INTERNAL_API_TOKEN) must be non-default "
                "and at least 16 characters long"
            )
        return stripped

    @model_validator(mode="after")
    def validate_distinct_secrets(self) -> Settings:
        if self.internal_api_token == self.jwt_secret_key:
            raise ValueError("INTERNAL_API_TOKEN must be distinct from JWT_SECRET_KEY")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]
