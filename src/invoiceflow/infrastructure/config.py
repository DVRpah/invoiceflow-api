from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    app_name: str = "InvoiceFlow API"
    environment: str = "development"
    database_url: str = (
        "postgresql+psycopg://invoiceflow:invoiceflow@localhost:5432/invoiceflow"
    )
    jwt_secret: str = Field(
        default="development-secret-change-before-production-123456",
        min_length=32,
    )
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()

