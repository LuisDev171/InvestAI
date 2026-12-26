from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "investai-api"}


def test_unknown_route_returns_not_found() -> None:
    response = client.get("/route-that-does-not-exist")

    assert response.status_code == 404


def test_openapi_schema_is_available() -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "InvestAI API"
    assert "/health" in schema["paths"]
    assert "/api/v1/assets" in schema["paths"]
    assert "/api/v1/assets/{asset_id}" in schema["paths"]
    assert {"get", "post"}.issubset(schema["paths"]["/api/v1/assets"].keys())
