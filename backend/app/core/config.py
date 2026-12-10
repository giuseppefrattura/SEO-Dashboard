from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SEO Dashboard API"
    app_version: str = "0.1.0"

    admin_username: str = "admin"
    admin_password: str = "change-me-strong-password"

    jwt_secret_key: str = "change-me-to-a-long-random-secret-key"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    encryption_key: str = ""

    database_url: str = "postgresql+asyncpg://seodashboard:seodashboard@db:5432/seodashboard"
    redis_url: str = "redis://redis:6379/0"
    cors_origins: str = "http://localhost:3000"
    mcp_enabled: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
