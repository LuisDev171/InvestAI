"""Typed application settings loaded from environment variables."""
from functools import lru_cache
from urllib.parse import urlsplit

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
        parsed = urlsplit(value)
        if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
            raise ValueError("REDIS_URL deve usar redis:// ou rediss:// e informar um host.")
        if parsed.query or parsed.fragment:
            raise ValueError("REDIS_URL não pode conter query string ou fragmento.")
        return value

    @model_validator(mode="after")
    def validate_environment_security(self):
        environment = self.app_env.strip().lower()
        if len(self.auth_secret_key.encode("utf-8")) < 32:
            raise ValueError("AUTH_SECRET_KEY deve possuir ao menos 32 bytes.")

        if environment in {"staging", "production", "prod"}:
            placeholder_prefixes = (
                "development-only", "replace-with-", "change-this",
                "your-secret", "local-only",
            )
            if self.auth_secret_key.strip().lower().startswith(placeholder_prefixes):
                raise ValueError("AUTH_SECRET_KEY de exemplo/local não pode ser usada em staging ou produção.")
            if self.app_debug:
                raise ValueError("APP_DEBUG deve ser false em staging e produção.")
            if not self.refresh_cookie_secure:
                raise ValueError("REFRESH_COOKIE_SECURE deve ser true em staging e produção.")

            origins = self.cors_origin_list()
            if not origins:
                raise ValueError("CORS_ORIGINS deve conter ao menos uma origem HTTPS explícita.")
            for origin in origins:
                parsed = urlsplit(origin)
                if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                        or parsed.password or parsed.path or parsed.query or parsed.fragment):
                    raise ValueError("CORS_ORIGINS em staging e produção deve conter somente origens HTTPS válidas.")

            database = urlsplit(self.database_url)
            if database.scheme not in {"postgresql", "postgresql+psycopg"} or not database.hostname:
                raise ValueError("DATABASE_URL deve apontar para PostgreSQL em staging e produção.")
            if not database.username or not database.password:
                raise ValueError("DATABASE_URL deve conter credenciais fornecidas pelo ambiente.")
            if database.password.lower() in {
                "change-this-local-password", "password", "postgres", "investai_ci_password",
            }:
                raise ValueError("DATABASE_URL contém uma senha padrão ou de exemplo.")

        return self

    def provider_host_allowlist(self) -> frozenset[str]:
        return frozenset(host.strip() for host in self.allowed_provider_hosts.split(",") if host.strip())

    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
