from fastapi.testclient import TestClient

from app.main import app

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
    assert response.json() == {"status": "ready", "dependency": "redis"}
    delattr(app.state, "redis_client")

def test_readiness_fails_when_redis_is_unavailable() -> None:
    class BrokenRedis:
        def ping(self):
            raise OSError("redis unavailable")
    app.state.redis_client = BrokenRedis()
    response = client.get("/ready")
    assert response.status_code == 503
    delattr(app.state, "redis_client")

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
