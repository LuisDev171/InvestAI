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
    app.state.auth_test_session_factory = factory
    app.state.account_action_test_messages = []
    app.state.account_email_sender = lambda email, purpose, token: app.state.account_action_test_messages.append((email, purpose, token))
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        if hasattr(app.state, "auth_test_session_factory"):
            delattr(app.state, "auth_test_session_factory")
        for attribute in ("account_email_sender", "account_action_test_messages"):
            if hasattr(app.state, attribute):
                delattr(app.state, attribute)
        Base.metadata.drop_all(bind=engine)
        engine.dispose()

def register(client, email=None):
    from uuid import uuid4
    email = email or f"user-{uuid4().hex}@example.com"
    response = client.post("/api/v1/auth/register", json={
        "email": email, "display_name": "Test User", "password": "A-very-long-test-password-2026"
    })
    assert response.status_code == 202, response.text
    messages = app.state.account_action_test_messages
    matching = [item for item in messages if item[0] == email and item[1] == "email_verification"]
    if matching:
        confirmation = client.post("/api/v1/auth/email/verification/confirm",
                                   json={"token": matching[-1][2]})
        assert confirmation.status_code == 200, confirmation.text
    return client.post("/api/v1/auth/login", json={
        "email": email, "password": "A-very-long-test-password-2026"
    })

def test_register_sets_http_only_refresh_cookie_and_returns_access_only(client):
    response = register(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["access_token"]
    assert "refresh_token" not in body
    refresh_cookie = response.cookies.get("investai_refresh")
    csrf_cookie = response.cookies.get("investai_csrf")
    assert refresh_cookie and csrf_cookie
    assert response.headers.get_list("set-cookie")
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "USER"
    assert "password" not in body["user"] and "password_hash" not in body["user"]
    from sqlalchemy import select
    from app.models.user import User
    from app.models.auth_session import AuthSession
    from app.security.tokens import token_digest
    with app.state.auth_test_session_factory() as db:
        user = db.scalar(select(User).where(User.email == body["user"]["email"]))
        session = db.scalar(select(AuthSession).where(AuthSession.user_id == user.id))
        assert user.password_hash != "A-very-long-test-password-2026"
        assert user.password_hash.startswith("$argon2id$")
        assert session.refresh_token_hash == token_digest(refresh_cookie)
        assert session.refresh_token_hash != refresh_cookie
    # Verify that the stored Argon2id hash can authenticate the same account.
    login = client.post("/api/v1/auth/login", json={
        "email": body["user"]["email"], "password": "A-very-long-test-password-2026"
    })
    assert login.status_code == 200
    assert login.json()["access_token"] != body["access_token"]

def test_registration_rejects_duplicate_email_and_short_password(client):
    from uuid import uuid4
    email = f"duplicate-{uuid4().hex}@example.com"
    assert register(client, email).status_code == 200
    duplicate = client.post("/api/v1/auth/register", json={
        "email": email, "display_name": "Test User", "password": "A-very-long-test-password-2026"
    })
    assert duplicate.status_code == 202
    weak = client.post("/api/v1/auth/register", json={
        "email": f"weak-{uuid4().hex}@example.com", "display_name": "Weak User", "password": "short"
    })
    assert weak.status_code == 422

def test_login_uses_generic_error_for_unknown_user_and_wrong_password(client):
    assert client.post("/api/v1/auth/login", json={
        "email": "nobody@example.com", "password": "incorrect"
    }).status_code == 401
    created = register(client)
    wrong = client.post("/api/v1/auth/login", json={
        "email": created.json()["user"]["email"], "password": "incorrect"
    })
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "E-mail ou senha inválidos."

def test_me_requires_valid_bearer_token_and_logout_revokes_session(client):
    created = register(client)
    access = created.json()["access_token"]
    assert client.get("/api/v1/auth/me").status_code == 401
    headers = {"Authorization": f"Bearer {access}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    assert "investai_refresh=" in ";".join(logout.headers.get_list("set-cookie"))
    assert "investai_csrf=" in ";".join(logout.headers.get_list("set-cookie"))
    assert client.cookies.get("investai_refresh") is None
    assert client.cookies.get("investai_csrf") is None
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

def test_refresh_rotates_token_and_old_refresh_token_cannot_be_reused(client):
    created = register(client).json()
    first = client.cookies.get("investai_refresh")
    first_csrf = client.cookies.get("investai_csrf")
    rotated = client.post("/api/v1/auth/refresh", headers={
        "Origin": "http://localhost:5173", "X-CSRF-Token": first_csrf
    })
    assert rotated.status_code == 200, rotated.text
    second = rotated.cookies.get("investai_refresh")
    assert second and second != first
    assert "refresh_token" not in rotated.json()
    rotated_csrf = rotated.cookies.get("investai_csrf")
    replay = client.post("/api/v1/auth/refresh", cookies={
        "investai_refresh": first, "investai_csrf": rotated_csrf
    }, headers={"Origin": "http://localhost:5173", "X-CSRF-Token": rotated_csrf})
    assert replay.status_code == 401
    assert client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {rotated.json()['access_token']}"
    }).status_code == 200

def test_invalid_access_tokens_and_invalid_refresh_tokens_are_rejected(client):
    assert client.get("/api/v1/auth/me", headers={
        "Authorization": "Bearer not-a-jwt"
    }).status_code == 401
    assert client.post("/api/v1/auth/refresh", cookies={
        "investai_refresh": "x" * 48, "investai_csrf": "invalid"
    }, headers={"Origin": "http://localhost:5173", "X-CSRF-Token": "invalid"}).status_code == 401

def test_user_role_cannot_mutate_global_catalog(client):
    account = register(client).json()
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    response = client.post("/api/v1/assets", headers=headers, json={
        "ticker": "DENY1", "name": "Denied", "asset_class": "TEST",
        "market": "CI", "currency": "BRL"
    })
    assert response.status_code == 403

def test_login_rate_limit_uses_shared_redis_and_returns_retry_after(client):
    from uuid import uuid4
    email = f"rate-limit-{uuid4().hex}@example.com"
    responses = [client.post("/api/v1/auth/login", json={
        "email": email, "password": "wrong-password-value"
    }) for _ in range(11)]
    assert all(response.status_code == 401 for response in responses[:10])
    assert responses[10].status_code == 429
    assert int(responses[10].headers["Retry-After"]) > 0

def test_database_role_overrides_token_role_claim(client):
    from app.security.tokens import create_access_token, decode_access_token
    account = register(client).json()
    claims = decode_access_token(account["access_token"])
    elevated_claim = create_access_token(int(claims["sub"]), claims["sid"], "ADMIN")
    response = client.post("/api/v1/assets", headers={
        "Authorization": f"Bearer {elevated_claim}"
    }, json={
        "ticker": "CLAIM1", "name": "Role claim must not grant access",
        "asset_class": "TEST", "market": "CI", "currency": "BRL"
    })
    assert response.status_code == 403

def test_regular_user_cannot_write_sources_or_market_data(client):
    account = register(client).json()
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    source = {"name": "Blocked source", "provider_type": "MOCK"}
    assert client.post("/api/v1/data-sources", headers=headers, json=source).status_code == 403
    assert client.patch("/api/v1/data-sources/1", headers=headers,
                        json={"name": "Blocked update"}).status_code == 403
    assert client.delete("/api/v1/data-sources/1", headers=headers).status_code == 403
    quote = {"asset_id": 1, "data_source_id": 1, "reference_date": "2026-12-25",
             "value": "10.00", "currency": "BRL", "unit": "PRICE", "frequency": "DAILY"}
    assert client.post("/api/v1/market-data/quotes", headers=headers, json=quote).status_code == 403
    ingestion = {"asset_id": 1, "data_source_id": 1, "symbol": "TEST",
                 "start_date": "2026-12-20", "end_date": "2026-12-25"}
    assert client.post("/api/v1/market-data/ingestions/mock",
                       headers=headers, json=ingestion).status_code == 403

def test_each_user_receives_only_own_profile(client):
    first = register(client, "first-user@example.com").json()
    second = register(client, "second-user@example.com").json()
    first_profile = client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {first['access_token']}"
    })
    second_profile = client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {second['access_token']}"
    })
    assert first_profile.status_code == second_profile.status_code == 200
    assert first_profile.json()["id"] != second_profile.json()["id"]
    assert first_profile.json()["email"] == "first-user@example.com"
    assert second_profile.json()["email"] == "second-user@example.com"

def test_expired_access_token_and_cross_user_session_binding_are_rejected(client):
    from datetime import datetime, timedelta, timezone
    import jwt
    from app.core.config import get_settings
    from app.security.tokens import create_access_token, decode_access_token
    first = register(client, "session-owner@example.com").json()
    second = register(client, "different-user@example.com").json()
    first_claims = decode_access_token(first["access_token"])
    second_claims = decode_access_token(second["access_token"])
    expired_claims = dict(first_claims)
    expired_claims["exp"] = datetime.now(timezone.utc) - timedelta(minutes=1)
    expired = jwt.encode(expired_claims, get_settings().auth_secret_key, algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {expired}"
    }).status_code == 401
    mismatched_session = create_access_token(
        int(second_claims["sub"]), first_claims["sid"], "USER"
    )
    assert client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {mismatched_session}"
    }).status_code == 401

def test_authentication_fails_closed_when_redis_is_unavailable(client):
    from redis.exceptions import RedisError
    original = app.state.redis_client
    class BrokenRedis:
        def eval(self, *args, **kwargs):
            raise RedisError("redis unavailable")
    app.state.redis_client = BrokenRedis()
    try:
        response = client.post("/api/v1/auth/login", json={
            "email": "redis-outage@example.com", "password": "any-password-value"
        })
        assert response.status_code == 503
    finally:
        app.state.redis_client = original


def test_refresh_rejects_missing_or_mismatched_csrf_and_untrusted_origin(client):
    created = register(client)
    csrf = created.cookies.get("investai_csrf")
    assert csrf
    mismatch = client.post("/api/v1/auth/refresh", headers={
        "Origin": "http://localhost:5173", "X-CSRF-Token": "wrong-token"
    })
    assert mismatch.status_code == 403
    missing = client.post("/api/v1/auth/refresh", headers={
        "Origin": "http://localhost:5173"
    })
    assert missing.status_code == 401
    untrusted = client.post("/api/v1/auth/refresh", headers={
        "Origin": "https://untrusted.example", "X-CSRF-Token": csrf
    })
    assert untrusted.status_code == 403


def test_refresh_csrf_token_is_bound_to_session(client):
    first = register(client, "csrf-first@example.com")
    first_csrf = first.cookies.get("investai_csrf")
    second = register(client, "csrf-second@example.com")
    second_refresh = second.cookies.get("investai_refresh")
    assert first_csrf and second_refresh
    response = client.post("/api/v1/auth/refresh", cookies={
        "investai_refresh": second_refresh, "investai_csrf": first_csrf
    }, headers={"Origin": "http://localhost:5173", "X-CSRF-Token": first_csrf})
    assert response.status_code == 403


def test_refresh_csrf_value_rotates_with_refresh_token(client):
    created = register(client)
    old_refresh = client.cookies.get("investai_refresh")
    old_csrf = client.cookies.get("investai_csrf")
    assert old_refresh and old_csrf

    rotated = client.post("/api/v1/auth/refresh", headers={
        "Origin": "http://localhost:5173", "X-CSRF-Token": old_csrf
    })
    assert rotated.status_code == 200, rotated.text
    new_refresh = rotated.cookies.get("investai_refresh")
    new_csrf = rotated.cookies.get("investai_csrf")
    assert new_refresh and new_csrf
    assert new_refresh != old_refresh
    assert new_csrf != old_csrf

    stale_csrf = client.post("/api/v1/auth/refresh", cookies={
        "investai_refresh": new_refresh, "investai_csrf": old_csrf
    }, headers={"Origin": "http://localhost:5173", "X-CSRF-Token": old_csrf})
    assert stale_csrf.status_code == 403

    # A fresh login creates an independent session and fresh cookie pair.
    relogin = client.post("/api/v1/auth/login", json={
        "email": created.json()["user"]["email"],
        "password": "A-very-long-test-password-2026",
    })
    assert relogin.status_code == 200
    assert relogin.cookies.get("investai_refresh")
    assert relogin.cookies.get("investai_csrf")


def test_failed_logout_clears_refresh_and_csrf_cookies(client):
    created = register(client)
    assert created.cookies.get("investai_refresh")
    assert created.cookies.get("investai_csrf")
    response = client.post("/api/v1/auth/logout", headers={
        "Authorization": "Bearer invalid-token"
    })
    assert response.status_code == 401
    assert client.cookies.get("investai_refresh") is None
    assert client.cookies.get("investai_csrf") is None
    set_cookie = ";".join(response.headers.get_list("set-cookie"))
    assert "investai_refresh=" in set_cookie
    assert "investai_csrf=" in set_cookie


def test_password_reset_uses_generic_response_and_revokes_all_sessions(client):
    account = register(client, "reset-flow@example.com").json()
    access = account["access_token"]
    requested = client.post("/api/v1/auth/password/forgot", json={
        "email": "reset-flow@example.com"
    })
    unknown = client.post("/api/v1/auth/password/forgot", json={
        "email": "unknown-reset@example.com"
    })
    assert requested.status_code == unknown.status_code == 202
    assert requested.json()["message"] == unknown.json()["message"]
    token = [item for item in app.state.account_action_test_messages
             if item[0] == "reset-flow@example.com" and item[1] == "password_reset"][-1][2]
    changed = client.post("/api/v1/auth/password/reset", json={
        "token": token, "new_password": "A-new-secure-password-2026"
    })
    assert changed.status_code == 200, changed.text
    assert client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {access}"
    }).status_code == 401
    login = client.post("/api/v1/auth/login", json={
        "email": "reset-flow@example.com", "password": "A-new-secure-password-2026"
    })
    assert login.status_code == 200
    assert client.post("/api/v1/auth/login", json={
        "email": "reset-flow@example.com", "password": "A-very-long-test-password-2026"
    }).status_code == 401


def test_account_action_token_is_single_use(client):
    register(client, "single-use@example.com")
    requested = client.post("/api/v1/auth/password/forgot", json={
        "email": "single-use@example.com"
    })
    assert requested.status_code == 202
    token = [item for item in app.state.account_action_test_messages
             if item[0] == "single-use@example.com" and item[1] == "password_reset"][-1][2]
    payload = {"token": token, "new_password": "Another-secure-password-2026"}
    assert client.post("/api/v1/auth/password/reset", json=payload).status_code == 200
    replay = client.post("/api/v1/auth/password/reset", json=payload)
    assert replay.status_code == 400


def test_registration_does_not_create_session_before_email_confirmation(client):
    from sqlalchemy import select
    from app.models.user import User
    from app.models.auth_session import AuthSession
    email = "pending-verification@example.com"
    response = client.post("/api/v1/auth/register", json={
        "email": email, "display_name": "Pending User",
        "password": "A-very-long-test-password-2026",
    })
    assert response.status_code == 202
    with app.state.auth_test_session_factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None and user.email_verified is False
        assert db.scalar(select(AuthSession).where(AuthSession.user_id == user.id)) is None
    blocked = client.post("/api/v1/auth/login", json={
        "email": email, "password": "A-very-long-test-password-2026",
    })
    assert blocked.status_code == 401
    token = [item for item in app.state.account_action_test_messages
             if item[0] == email and item[1] == "email_verification"][-1][2]
    assert client.post("/api/v1/auth/email/verification/confirm",
                       json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/login", json={
        "email": email, "password": "A-very-long-test-password-2026",
    }).status_code == 200
