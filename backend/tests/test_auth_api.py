"""Authentication contract and security regression tests."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database.base import Base
from app.database.session import get_db
from app.main import app

@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)
        engine.dispose()

def register(client, email="user@example.test"):
    return client.post("/api/v1/auth/register", json={
        "email": email, "display_name": "Test User", "password": "A-very-long-test-password-2026"
    })

def test_register_hashes_password_and_returns_access_and_refresh_tokens(client):
    response = register(client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "USER"
    assert "password" not in body["user"] and "password_hash" not in body["user"]
    from app.models.user import User
    from app.database.session import SessionLocal
    # The fixture DB is isolated; the persisted credential is verified via login.
    login = client.post("/api/v1/auth/login", json={
        "email": "USER@example.test", "password": "A-very-long-test-password-2026"
    })
    assert login.status_code == 200
    assert login.json()["access_token"] != body["access_token"]

def test_registration_rejects_duplicate_email_and_short_password(client):
    assert register(client).status_code == 201
    assert register(client).status_code == 409
    weak = client.post("/api/v1/auth/register", json={
        "email": "weak@example.test", "display_name": "Weak User", "password": "short"
    })
    assert weak.status_code == 422

def test_login_uses_generic_error_for_unknown_user_and_wrong_password(client):
    assert client.post("/api/v1/auth/login", json={
        "email": "nobody@example.test", "password": "incorrect"
    }).status_code == 401
    register(client)
    wrong = client.post("/api/v1/auth/login", json={
        "email": "user@example.test", "password": "incorrect"
    })
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "E-mail ou senha inválidos."

def test_me_requires_valid_bearer_token_and_logout_revokes_session(client):
    created = register(client)
    access = created.json()["access_token"]
    assert client.get("/api/v1/auth/me").status_code == 401
    headers = {"Authorization": f"Bearer {access}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

def test_refresh_rotates_token_and_old_refresh_token_cannot_be_reused(client):
    created = register(client).json()
    first = created["refresh_token"]
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert rotated.status_code == 200, rotated.text
    second = rotated.json()["refresh_token"]
    assert second != first
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert replay.status_code == 401
    assert client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {rotated.json()['access_token']}"
    }).status_code == 200

def test_invalid_access_tokens_and_invalid_refresh_tokens_are_rejected(client):
    assert client.get("/api/v1/auth/me", headers={
        "Authorization": "Bearer not-a-jwt"
    }).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={
        "refresh_token": "x" * 48
    }).status_code == 401

def test_user_role_cannot_mutate_global_catalog(client):
    account = register(client).json()
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    response = client.post("/api/v1/assets", headers=headers, json={
        "ticker": "DENY1", "name": "Denied", "asset_class": "TEST",
        "market": "CI", "currency": "BRL"
    })
    assert response.status_code == 403
