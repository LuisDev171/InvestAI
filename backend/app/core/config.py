"""Typed application settings loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InvestAI API"
    app_env: str = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://investai:change-this-local-password@localhost:5432/investai"
    allowed_provider_hosts: str = ""

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    def provider_host_allowlist(self) -> frozenset[str]:
        """Return exact comma-separated hostnames approved for future providers."""
        return frozenset(host.strip() for host in self.allowed_provider_hosts.split(",") if host.strip())


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
