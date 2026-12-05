from __future__ import annotations

from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    APP_NAME: str = "Universal License Management"
    APP_ENV: str = "development"
    SECRET_KEY: str = "dev-secret-key-change-in-prod"
    DATABASE_URL: str = f"sqlite:///{BASE_DIR / 'data' / 'license_vault.db'}"
    BACKUP_DIR: str = str(BASE_DIR / "data" / "backups")
    EXPORT_DIR: str = str(BASE_DIR / "app" / "static" / "exports")

    DEFAULT_OWNER_EMAIL: str = "owner@example.com"
    DEFAULT_OWNER_PASSWORD: str = "ChangeMeOwner123!"
    DEFAULT_DEV_EMAIL: str = "dev@example.com"
    DEFAULT_DEV_PASSWORD: str = "ChangeMeDev123!"

    OWNER_TRIAL_DAYS: int = 14
    RATE_LIMIT_PER_MINUTE: int = 120
    CLOUD_BACKUP_WEBHOOK_URL: Optional[str] = None
    CLOUD_BACKUP_API_TOKEN: Optional[str] = None

    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), extra="ignore")


settings = Settings()

Path(settings.BACKUP_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.EXPORT_DIR).mkdir(parents=True, exist_ok=True)
(BASE_DIR / "data").mkdir(parents=True, exist_ok=True)