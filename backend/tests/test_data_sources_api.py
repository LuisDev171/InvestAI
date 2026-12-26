"""Data-source registry API tests using an isolated SQLite database."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database.base import Base
from types import SimpleNamespace
from app.api.dependencies.auth import get_current_user
from app.database.session import get_db
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="ADMIN")
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_source_crud_and_soft_deactivation(client):
    created = client.post("/api/v1/data-sources", json={"name": "Provider Demo", "provider_type": "MOCK", "base_url": "https://data.example.test"})
    assert created.status_code == 201, created.text
    source_id = created.json()["id"]
    assert client.get("/api/v1/data-sources").json()["total"] == 1
    updated = client.patch(f"/api/v1/data-sources/{source_id}", json={"description": "Fonte de teste"})
    assert updated.status_code == 200
    assert updated.json()["description"] == "Fonte de teste"
    deactivated = client.delete(f"/api/v1/data-sources/{source_id}")
    assert deactivated.status_code == 200 and deactivated.json()["is_active"] is False
    assert client.get("/api/v1/data-sources").json()["total"] == 0
    assert client.get("/api/v1/data-sources", params={"include_inactive": "true"}).json()["total"] == 1


def test_source_rejects_http_and_local_urls(client):
    for url in ("http://data.example.test", "https://localhost/api", "https://127.0.0.1/api"):
        response = client.post("/api/v1/data-sources", json={"name": "Bad " + str(len(url)), "provider_type": "MOCK", "base_url": url})
        assert response.status_code == 422


def test_duplicate_source_name_returns_conflict(client):
    payload = {"name": "Same Provider", "provider_type": "MOCK"}
    assert client.post("/api/v1/data-sources", json=payload).status_code == 201
    assert client.post("/api/v1/data-sources", json=payload).status_code == 409


def test_missing_source_returns_404(client):
    assert client.get("/api/v1/data-sources/999").status_code == 404
