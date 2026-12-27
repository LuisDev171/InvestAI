"""Authentication configuration safety checks."""
import pytest
from pydantic import ValidationError
from app.core.config import Settings

SECURE_DATABASE_URL = "postgresql+psycopg://investai:unique-test-db-password@db.example.com:5432/investai"


def test_production_rejects_example_signing_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production",
                 auth_secret_key="replace-with-a-random-secret-of-at-least-32-bytes",
                 database_url=SECURE_DATABASE_URL,
                 cors_origins="https://app.example.com", refresh_cookie_secure=True)


def test_production_accepts_non_placeholder_secret_of_required_length():
    settings = Settings(_env_file=None, app_env="production",
                        auth_secret_key="a" * 48, database_url=SECURE_DATABASE_URL,
                        cors_origins="https://app.example.com", refresh_cookie_secure=True)
    assert settings.auth_secret_key == "a" * 48


def test_all_environments_reject_short_signing_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="development", auth_secret_key="too-short")


def test_production_rejects_insecure_refresh_cookie():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production",
                 auth_secret_key="a" * 48, database_url=SECURE_DATABASE_URL,
                 cors_origins="https://app.example.com", refresh_cookie_secure=False)
