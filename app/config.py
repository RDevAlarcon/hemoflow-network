from datetime import date
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_version: str = "0.1.0"
    database_url: str = (
        "postgresql+psycopg://hemoflow_app:REDACTED_LEGACY_SECRET_SET_ENV@127.0.0.1:55430/hemoflow"
    )
    reference_date: date = date(2026, 12, 16)
    timezone: str = "America/Santiago"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
