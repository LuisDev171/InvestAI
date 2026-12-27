"""Real PostgreSQL race test for single-use refresh-token rotation."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from threading import Barrier
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.auth_session import AuthSession
from app.models.user import User
from app.modules.auth.routes import refresh
from app.modules.auth.schemas import RefreshRequest
from app.security.tokens import new_refresh_token, token_digest, utcnow
from redis import Redis
from types import SimpleNamespace

def test_postgres_refresh_token_can_only_be_rotated_once_under_concurrency():
    url = os.getenv("TEST_POSTGRES_URL")
    if not url:
        pytest.skip("TEST_POSTGRES_URL não configurada; requer PostgreSQL real.")
    engine = create_engine(url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    redis = Redis.from_url(os.getenv('REDIS_URL', 'redis://localhost:6379/15'), decode_responses=True)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(redis_client=redis)),
                              client=SimpleNamespace(host='postgres-concurrency-test'))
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
    barrier = Barrier(2)
    def attempt():
        db = factory()
        try:
            barrier.wait(timeout=10)
            return refresh(RefreshRequest(refresh_token=raw_token), request, db)
        except HTTPException as exc:
            return exc.status_code
        finally:
            db.close()
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: attempt(), range(2)))
        successes = [item for item in results if not isinstance(item, int)]
        failures = [item for item in results if isinstance(item, int)]
        assert len(successes) == 1, results
        assert failures == [401], results
    finally:
        with factory.begin() as db:
            db.query(AuthSession).filter(AuthSession.id == session_id).delete()
            db.query(User).filter(User.id == user_id).delete()
        redis.close()
        engine.dispose()
