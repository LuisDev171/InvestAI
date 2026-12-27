"""Real PostgreSQL race test for single-use refresh-cookie rotation."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response
from redis import Redis
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from app.models.auth_session import AuthSession
from app.models.user import User
from app.modules.auth.routes import refresh
from app.security.csrf import issue_csrf_token
from app.security.tokens import new_refresh_token, token_digest, utcnow


def _refresh_request(raw_token: str, csrf_token: str, redis: Redis) -> Request:
    cookie = f"investai_refresh={raw_token}; investai_csrf={csrf_token}".encode()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/auth/refresh",
        "raw_path": b"/api/v1/auth/refresh",
        "query_string": b"",
        "headers": [
            (b"origin", b"http://localhost:5173"),
            (b"x-csrf-token", csrf_token.encode()),
            (b"cookie", cookie),
        ],
        "client": ("127.0.0.1", 43123),
        "server": ("testserver", 80),
        "app": SimpleNamespace(state=SimpleNamespace(redis_client=redis)),
    }
    return Request(scope)


def test_postgres_refresh_cookie_can_only_rotate_once_under_concurrency():
    url = os.getenv("TEST_POSTGRES_URL")
    if not url:
        pytest.skip("TEST_POSTGRES_URL não configurada; requer PostgreSQL real.")
    engine = create_engine(url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    redis = Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/15"), decode_responses=True)
    suffix = uuid4().hex
    raw_token = new_refresh_token()
    with factory.begin() as db:
        user = User(email=f"refresh-{suffix}@example.test", display_name="Refresh race",
                    password_hash=None, role="USER", is_active=True)
        db.add(user)
        db.flush()
        session_id = str(uuid4())
        db.add(AuthSession(id=session_id, user_id=user.id, refresh_token_hash=token_digest(raw_token),
                           expires_at=utcnow() + timedelta(days=1)))
        user_id = user.id
    csrf_token = issue_csrf_token(session_id, raw_token)
    barrier = Barrier(2)

    def attempt():
        db = factory()
        try:
            barrier.wait(timeout=10)
            request = _refresh_request(raw_token, csrf_token, redis)
            return refresh(request, Response(), db)
        except HTTPException as exc:
            return exc.status_code
        finally:
            db.close()

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: attempt(), range(2)))
        from fastapi.responses import JSONResponse
        successes = [item for item in results if not isinstance(item, (int, JSONResponse))]
        failures = [item.status_code if isinstance(item, JSONResponse) else item
                    for item in results if isinstance(item, (int, JSONResponse))]
        assert len(successes) == 1, results
        assert failures == [401], results
    finally:
        with factory.begin() as db:
            db.query(AuthSession).filter(AuthSession.id == session_id).delete()
            db.query(User).filter(User.id == user_id).delete()
        redis.close()
        engine.dispose()
