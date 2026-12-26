"""Historical market data API contract tests."""
from datetime import date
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


def setup_instrument(client):
    source = client.post("/api/v1/data-sources", json={"name": "Market Data Mock", "provider_type": "MOCK"})
    assert source.status_code == 201, source.text
    asset = client.post("/api/v1/assets", json={"ticker": "TEST1", "name": "Test Instrument", "asset_class": "TEST", "market": "CI", "currency": "BRL"})
    assert asset.status_code == 201, asset.text
    return asset.json()["id"], source.json()["id"]


def quote_payload(asset_id, source_id, **overrides):
    payload = {"asset_id": asset_id, "data_source_id": source_id, "reference_date": "2026-12-25", "value": "123.4567891234", "currency": "BRL", "unit": "PRICE", "frequency": "DAILY"}
    payload.update(overrides)
    return payload


def test_create_and_list_quote_preserves_decimal_and_provenance(client):
    asset_id, source_id = setup_instrument(client)
    created = client.post("/api/v1/market-data/quotes", json=quote_payload(asset_id, source_id))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["asset_id"] == asset_id
    assert body["data_source_id"] == source_id
    assert body["reference_date"] == "2026-12-25"
    assert body["value"] == "123.4567891234"
    assert body["data_status"] == "UNVERIFIED"
    listed = client.get("/api/v1/market-data/quotes", params={"asset_id": asset_id})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


def test_duplicate_observation_returns_conflict(client):
    asset_id, source_id = setup_instrument(client)
    payload = quote_payload(asset_id, source_id)
    assert client.post("/api/v1/market-data/quotes", json=payload).status_code == 201
    duplicate = client.post("/api/v1/market-data/quotes", json=payload)
    assert duplicate.status_code == 409


def test_quote_requires_active_asset_and_source(client):
    asset_id, source_id = setup_instrument(client)
    client.delete(f"/api/v1/data-sources/{source_id}")
    response = client.post("/api/v1/market-data/quotes", json=quote_payload(asset_id, source_id))
    assert response.status_code == 422


def test_quote_rejects_non_positive_value_and_currency_mismatch(client):
    asset_id, source_id = setup_instrument(client)
    zero = client.post("/api/v1/market-data/quotes", json=quote_payload(asset_id, source_id, value="0"))
    mismatch = client.post("/api/v1/market-data/quotes", json=quote_payload(asset_id, source_id, currency="USD"))
    assert zero.status_code == 422
    assert mismatch.status_code == 422
