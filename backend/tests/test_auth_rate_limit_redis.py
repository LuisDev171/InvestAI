"""Concurrency checks for Redis-backed credential rate limits."""
from concurrent.futures import ThreadPoolExecutor
import os
from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi import HTTPException
from redis import Redis
from app.security.auth_rate_limit import enforce_auth_rate_limit

def test_auth_rate_limit_is_atomic_under_concurrency():
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        pytest.skip("REDIS_URL não configurada; requer Redis real.")
    redis = Redis.from_url(redis_url, decode_responses=True)
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(redis_client=redis)),
        client=SimpleNamespace(host=f"auth-rate-concurrency-{uuid4().hex}")
    )
    identity = f"race-{uuid4().hex}@example.com"
    def attempt():
        try:
            enforce_auth_rate_limit(request, action="login", identity=identity,
                                    limit=5, window_seconds=60,
                                    ip_limit=100, ip_window_seconds=60)
            return True
        except HTTPException as exc:
            assert exc.status_code == 429
            return False
    try:
        with ThreadPoolExecutor(max_workers=20) as pool:
            outcomes = list(pool.map(lambda _: attempt(), range(20)))
        assert sum(outcomes) == 5
        assert outcomes.count(False) == 15
    finally:
        redis.close()
