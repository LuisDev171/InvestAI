import json
import logging
import os

from fastapi.testclient import TestClient
from redis import Redis
import pytest

from types import SimpleNamespace\nfrom app.api.dependencies.auth import get_current_user\nfrom app.main import app
from app.security.provider_resilience import RedisProviderResilience

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "investai-api"}


def test_readiness_is_unavailable_without_redis_client() -> None:
    if hasattr(app.state, "redis_client"):
        delattr(app.state, "redis_client")
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "dependency": "redis"}


def test_readiness_checks_redis_ping() -> None:
    class HealthyRedis:
        def ping(self):
            return True
    app.state.redis_client = HealthyRedis()
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "dependencies": "redis,postgresql"}
    delattr(app.state, "redis_client")


def test_readiness_fails_when_redis_is_unavailable() -> None:
    class BrokenRedis:
        def ping(self):
            raise OSError("redis unavailable")
    app.state.redis_client = BrokenRedis()
    response = client.get("/ready")
    assert response.status_code == 503
    delattr(app.state, "redis_client")


def test_readiness_fails_when_postgresql_is_unavailable(monkeypatch) -> None:
    class HealthyRedis:
        def ping(self):
            return True

    def broken_connect():
        raise OSError("postgresql unavailable")

    app.state.redis_client = HealthyRedis()
    monkeypatch.setattr("app.api.routes.health.engine.connect", broken_connect)
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "dependency": "postgresql"}
    delattr(app.state, "redis_client")


def test_readiness_recovers_after_postgresql_returns(monkeypatch) -> None:
    from app.api.routes import health as health_module

    class HealthyRedis:
        def ping(self):
            return True

    real_connect = health_module.engine.connect
    attempts = {"count": 0}

    def unavailable_once():
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise OSError("temporary postgres outage")
        return real_connect()

    app.state.redis_client = HealthyRedis()
    monkeypatch.setattr(health_module.engine, "connect", unavailable_once)
    first = client.get("/ready")
    second = client.get("/ready")
    assert first.status_code == 503
    assert second.status_code == 200
    delattr(app.state, "redis_client")


def test_lifespan_initializes_and_closes_redis(monkeypatch) -> None:
    class FakeRedis:
        closed = False

        def ping(self):
            return True

        def eval(self, *args, **kwargs):
            return 1

        def close(self):
            self.closed = True

    fake = FakeRedis()
    monkeypatch.setattr("app.core.lifespan.Redis.from_url", lambda *args, **kwargs: fake)
    with TestClient(app) as lifespan_client:
        assert app.state.redis_client is fake
        assert isinstance(app.state.provider_resilience, RedisProviderResilience)
        assert lifespan_client.get("/ready").status_code == 200
    assert fake.closed is True
    assert not hasattr(app.state, "redis_client")
    assert not hasattr(app.state, "provider_resilience")


def test_http_request_has_server_generated_correlation_id_and_safe_log(caplog) -> None:
    caplog.set_level(logging.INFO, logger="investai.access")
    response = client.get(
        "/health?access_token=should-not-be-logged",
        headers={"authorization": "Bearer secret-value"},
    )
    request_id = response.headers["x-request-id"]
    assert len(request_id) == 36
    assert json.loads(caplog.records[-1].message)["request_id"] == request_id
    assert "should-not-be-logged" not in caplog.text
    assert "secret-value" not in caplog.text
    record = json.loads(caplog.records[-1].message)
    assert record["route"] == "/health"
    assert record["status_code"] == 200
    assert "duration_seconds" in record


def test_metrics_endpoint_requires_admin_and_exposes_prometheus_metrics() -> None:
    client.get("/health")
    assert client.get("/metrics").status_code == 401
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="ADMIN")
    try:
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]
        assert "investai_http_requests_total" in response.text
        assert "investai_http_request_duration_seconds" in response.text
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_unknown_route_returns_not_found() -> None:
    response = client.get("/route-that-does-not-exist")
    assert response.status_code == 404


def test_openapi_schema_is_available() -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "InvestAI API"
    assert "/health" in schema["paths"]
    assert "/ready" in schema["paths"]
    assert "/api/v1/assets" in schema["paths"]
    assert "/api/v1/assets/{asset_id}" in schema["paths"]
    assert {"get", "post"}.issubset(schema["paths"]["/api/v1/assets"].keys())



def test_readiness_with_real_postgresql_and_redis() -> None:
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        pytest.skip("REDIS_URL não configurada.")
    redis_client = Redis.from_url(
        redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2
    )
    try:
        assert redis_client.ping() is True
        app.state.redis_client = redis_client
        response = client.get("/ready")
        assert response.status_code == 200, response.text
        assert response.json() == {
            "status": "ready",
            "dependencies": "redis,postgresql",
        }
    finally:
        if hasattr(app.state, "redis_client"):
            delattr(app.state, "redis_client")
        redis_client.close()
