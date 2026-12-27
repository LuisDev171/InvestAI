"""Staging configuration must fail closed on unsafe or example values."""
import pytest
from pydantic import ValidationError

from app.core.config import Settings


VALID_STAGING = {
    "_env_file": None,
    "app_env": "staging",
    "app_debug": False,
    "database_url": "postgresql+psycopg://investai:staging-only-secret@postgres:5432/investai",
    "auth_secret_key": "staging-signing-key-generated-for-this-test-only-48-bytes",
    "cors_origins": "https://staging.example.com",
    "refresh_cookie_secure": True,
}


def test_staging_accepts_explicit_secure_configuration():
    settings = Settings(**VALID_STAGING)
    assert settings.app_env == "staging"
    assert settings.refresh_cookie_secure is True


@pytest.mark.parametrize("override", [
    {"auth_secret_key": "development-only-change-this-secret-key-32-bytes-minimum"},
    {"auth_secret_key": "replace-with-a-random-secret-of-at-least-32-bytes"},
    {"app_debug": True},
    {"refresh_cookie_secure": False},
    {"cors_origins": "http://staging.example.com"},
    {"cors_origins": "*"},
    {"cors_origins": "https://staging.example.com/unexpected-path"},
    {"database_url": "postgresql+psycopg://investai:change-this-local-password@postgres:5432/investai"},
    {"database_url": "sqlite:///./investai.db"},
    {"database_url": "postgresql+psycopg://postgres@postgres:5432/investai"},
])
def test_staging_rejects_unsafe_configuration(override):
    with pytest.raises(ValidationError):
        Settings(**{**VALID_STAGING, **override})
