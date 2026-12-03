from functools import lru_cache
from typing import Dict, List, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the ULMS backend service."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["development", "testing", "staging", "production"] = "development"
    app_name: str = "Universal License Management System"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    allowed_origins: List[str] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    postgres_server: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "ulms_user"
    postgres_password: str = "change_me_strong_password_in_prod"
    postgres_db: str = "ulms_db"
    database_url: str = (
        "postgresql+asyncpg://ulms_user:change_me_strong_password_in_prod@localhost:5432/ulms_db"
    )
    sync_database_url: str = (
        "postgresql+psycopg://ulms_user:change_me_strong_password_in_prod@localhost:5432/ulms_db"
    )

    jwt_secret_key: str = "dev-only-insecure-jwt-secret-change-in-production-32b"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    ed25519_private_key_pem: str = ""
    ed25519_public_key_pem: str = ""
    license_issuer: str = "ulms-authority"
    default_offline_grace_days: int = 7
    default_trial_days: int = 7

    api_key_pepper: str = "dev-only-api-key-pepper-change-in-production"
    device_fingerprint_salt: str = "dev-only-device-salt-change-in-production"

    redis_url: str = "redis://localhost:6379/0"
    rate_limit_per_minute: int = 120

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@example.com"
    webhook_timeout_seconds: float = 10.0
    webhook_max_retries: int = 5

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: object) -> List[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""

    return Settings()


settings = get_settings()


def get_feature_default_map() -> Dict[str, bool]:
    """Return default feature flag map."""

    return {}