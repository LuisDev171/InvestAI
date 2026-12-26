"""Provider contract, data-quality, and ingestion tests."""
from datetime import date, timedelta
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.integrations.market_data.base import ProviderObservation
from app.integrations.market_data.mock import MockMarketDataProvider
from app.modules.market_data.quality import assess_observations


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
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_inputs(client, provider_type="MOCK"):
    source = client.post("/api/v1/data-sources", json={"name": "Demo Provider", "provider_type": provider_type})
    assert source.status_code == 201, source.text
    asset = client.post("/api/v1/assets", json={"ticker": "DEMO1", "name": "Demo Asset", "asset_class": "TEST", "market": "CI", "currency": "BRL"})
    assert asset.status_code == 201, asset.text
    return asset.json()["id"], source.json()["id"]


def previous_business_day(reference: date) -> date:
    current = reference
    while current.weekday() >= 5:
        current -= timedelta(days=1)
    return current


def test_mock_provider_is_deterministic():
    provider = MockMarketDataProvider()
    start = date(2026, 12, 21)
    first = provider.fetch_observations(symbol=" demo1 ", start_date=start, end_date=start + timedelta(days=4))
    second = provider.fetch_observations(symbol="DEMO1", start_date=start, end_date=start + timedelta(days=4))
    assert first == second
    assert all(item.currency == "BRL" and item.provider_symbol == "DEMO1" for item in first)
    assert all(item.value > 0 for item in first)


def test_mock_provider_rejects_invalid_range_and_symbol():
    provider = MockMarketDataProvider()
    with pytest.raises(Exception):
        provider.fetch_observations(symbol=" ", start_date=date(2026, 1, 2), end_date=date(2026, 1, 1))
    with pytest.raises(Exception):
        provider.fetch_observations(symbol=" ", start_date=date(2026, 1, 1), end_date=date(2026, 1, 1))


def test_quality_rejects_future_wrong_currency_and_duplicate_rows():
    today = date.today()
    good = ProviderObservation(today - timedelta(days=1), Decimal("10"), "BRL")
    duplicate = ProviderObservation(today - timedelta(days=1), Decimal("11"), "BRL")
    future = ProviderObservation(today + timedelta(days=1), Decimal("12"), "BRL")
    wrong_currency = ProviderObservation(today - timedelta(days=2), Decimal("12"), "USD")
    result = assess_observations([good, duplicate, future, wrong_currency], expected_currency="BRL", as_of=today)
    assert len(result.accepted) == 1
    assert {issue.code for issue in result.issues} == {"DUPLICATE_IN_BATCH", "FUTURE_DATE", "CURRENCY_MISMATCH"}


def test_mock_ingestion_persists_provenance_and_is_idempotent(client):
    asset_id, source_id = create_inputs(client)
    reference_day = previous_business_day(date.today())
    payload = {"asset_id": asset_id, "data_source_id": source_id, "symbol": "DEMO1", "start_date": reference_day.isoformat(), "end_date": reference_day.isoformat()}
    first = client.post("/api/v1/market-data/ingestions/mock", json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["received"] == 1
    assert first.json()["inserted"] == 1
    second = client.post("/api/v1/market-data/ingestions/mock", json=payload)
    assert second.status_code == 200, second.text
    assert second.json()["inserted"] == 0
    assert second.json()["duplicates"] == 1
    quotes = client.get("/api/v1/market-data/quotes", params={"asset_id": asset_id})
    assert quotes.json()["total"] == 1
    quote = quotes.json()["items"][0]
    assert quote["data_source_id"] == source_id
    assert quote["provider_symbol"] == "DEMO1"
    assert quote["data_status"] in {"UNVERIFIED", "STALE"}


def test_mock_ingestion_refuses_non_mock_sources(client):
    asset_id, source_id = create_inputs(client, provider_type="HTTP_API")
    today = date.today().isoformat()
    response = client.post("/api/v1/market-data/ingestions/mock", json={"asset_id": asset_id, "data_source_id": source_id, "symbol": "DEMO1", "start_date": today, "end_date": today})
    assert response.status_code == 422


def test_ingestion_rejects_ranges_over_one_year(client):
    asset_id, source_id = create_inputs(client)
    response = client.post("/api/v1/market-data/ingestions/mock", json={"asset_id": asset_id, "data_source_id": source_id, "symbol": "DEMO1", "start_date": "2025-01-01", "end_date": "2026-01-03"})
    assert response.status_code == 422
