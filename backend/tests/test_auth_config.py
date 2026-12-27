"""Authentication configuration safety checks."""
import pytest
from pydantic import ValidationError
from app.core.config import Settings

def test_production_rejects_example_signing_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production",
                 auth_secret_key="replace-with-a-random-secret-of-at-least-32-bytes",
                 cors_origins="https://app.example.com")

def test_production_accepts_non_placeholder_secret_of_required_length():
    settings = Settings(_env_file=None, app_env="production",
                        auth_secret_key="a" * 48, cors_origins="https://app.example.com",
                        refresh_cookie_secure=True)
    assert settings.auth_secret_key == "a" * 48

def test_all_environments_reject_short_signing_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="development", auth_secret_key="too-short")


def test_production_rejects_insecure_refresh_cookie():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production",
                 auth_secret_key="a" * 48, cors_origins="https://app.example.com",
                 refresh_cookie_secure=False)
