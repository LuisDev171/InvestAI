"""Typed application settings loaded from environment variables."""
from functools import lru_cache
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InvestAI API"
    app_env: str = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://investai:change-this-local-password@localhost:5432/investai"
    redis_url: str = "redis://localhost:6379/0"
    allowed_provider_hosts: str = ""
    cors_origins: str = "http://localhost:5173"
    auth_secret_key: str = "development-only-change-this-secret-key-32-bytes-minimum"
    refresh_cookie_secure: bool = False
    model_config = SettingsConfigDict(env_file="../.env", env_file_encoding="utf-8",
                                      case_sensitive=False, extra="ignore")

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, value: str) -> str:
        from urllib.parse import urlsplit
        parsed = urlsplit(value)
        if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
            raise ValueError("REDIS_URL deve usar redis:// ou rediss:// e informar um host.")
        if parsed.query or parsed.fragment:
            raise ValueError("REDIS_URL não pode conter query string ou fragmento.")
        return value

    @model_validator(mode="after")
    def validate_auth_secret(self):
        if len(self.auth_secret_key.encode("utf-8")) < 32:
            raise ValueError("AUTH_SECRET_KEY deve possuir ao menos 32 bytes.")
        if self.app_env.lower() in {"production", "prod"}:
            placeholder = self.auth_secret_key.lower().startswith(
                ("development-only", "replace-with-", "change-this", "your-secret")
            )
            if placeholder:
                raise ValueError("AUTH_SECRET_KEY de exemplo não pode ser usada em produção.")
            origins = self.cors_origin_list()
            if not origins or "*" in origins or any(not origin.startswith("https://") for origin in origins):
                raise ValueError("CORS_ORIGINS em produção deve conter somente origens HTTPS explícitas.")
            if not self.refresh_cookie_secure:
                raise ValueError("REFRESH_COOKIE_SECURE deve ser true em produção.")
        return self

    def provider_host_allowlist(self) -> frozenset[str]:
        return frozenset(host.strip() for host in self.allowed_provider_hosts.split(",") if host.strip())

    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
