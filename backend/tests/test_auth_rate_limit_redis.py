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


def test_identity_limit_is_shared_across_different_source_ips():
    """Changing IPs must not reset the per-identity credential attempt budget."""
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        pytest.skip("REDIS_URL não configurada; requer Redis real.")
    redis = Redis.from_url(redis_url, decode_responses=True)
    identity = f"cross-ip-{uuid4().hex}@example.com"

    def request_for(ip: str):
        return SimpleNamespace(
            app=SimpleNamespace(state=SimpleNamespace(redis_client=redis)),
            client=SimpleNamespace(host=ip),
        )

    outcomes = []
    try:
        # Six attempts from six source IPs: only the first five should pass
        # the identity bucket, even though no individual IP reaches its limit.
        for index in range(6):
            request = request_for(f"cross-ip-test-{uuid4().hex}-{index}")
            try:
                enforce_auth_rate_limit(
                    request,
                    action="login",
                    identity=identity,
                    limit=5,
                    window_seconds=60,
                    ip_limit=100,
                    ip_window_seconds=60,
                )
                outcomes.append("allowed")
            except HTTPException as exc:
                assert exc.status_code == 429
                assert int(exc.headers["Retry-After"]) > 0
                outcomes.append("limited")

        assert outcomes == ["allowed"] * 5 + ["limited"]
    finally:
        redis.close()


def test_ip_limit_is_shared_across_distinct_identities():
    """A single source IP keeps its own budget across multiple account names."""
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        pytest.skip("REDIS_URL não configurada; requer Redis real.")
    redis = Redis.from_url(redis_url, decode_responses=True)
    source_ip = f"shared-ip-test-{uuid4().hex}"
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(redis_client=redis)),
        client=SimpleNamespace(host=source_ip),
    )

    outcomes = []
    try:
        for index in range(6):
            try:
                enforce_auth_rate_limit(
                    request,
                    action="login",
                    identity=f"distinct-{uuid4().hex}-{index}@example.com",
                    limit=100,
                    window_seconds=60,
                    ip_limit=5,
                    ip_window_seconds=60,
                )
                outcomes.append("allowed")
            except HTTPException as exc:
                assert exc.status_code == 429
                assert int(exc.headers["Retry-After"]) > 0
                outcomes.append("limited")

        assert outcomes == ["allowed"] * 5 + ["limited"]
    finally:
        redis.close()
