from pydantic import ValidationError
import pytest
from app.core.config import Settings


def test_cors_origins_are_parsed_and_normalized():
    settings = Settings(cors_origins=" http://localhost:5173/ , https://app.example.com ")
    assert settings.cors_origin_list() == ["http://localhost:5173", "https://app.example.com"]


@pytest.mark.parametrize("origins", ["*", "http://app.example.com", ""])
def test_production_rejects_wildcard_non_https_or_empty_cors(origins):
    with pytest.raises(ValidationError):
        Settings(app_env="production", auth_secret_key="a-strong-production-secret-with-32-bytes",
                 cors_origins=origins)


def test_production_accepts_explicit_https_cors_origin():
    settings = Settings(app_env="production", auth_secret_key="a-strong-production-secret-with-32-bytes",
                        cors_origins="https://app.example.com", refresh_cookie_secure=True)
    assert settings.cors_origin_list() == ["https://app.example.com"]
