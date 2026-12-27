"""Provider contract, data-quality, and protected ingestion tests."""
from datetime import date, timedelta
import os
import uuid
from decimal import Decimal

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from redis import Redis

from app.api.dependencies.provider_resilience import get_provider_resilience
from app.database.base import Base
from types import SimpleNamespace
from app.api.dependencies.auth import get_current_user
from app.database.session import get_db
from app.main import app
from app.integrations.market_data.base import ProviderError, ProviderObservation
from app.integrations.market_data.mock import MockMarketDataProvider
from app.modules.market_data.quality import assess_observations
from app.security.provider_resilience import ProviderPermit, RedisProviderResilience


class FakeProviderResilience:
    def __init__(self, *, allowed=True, state="closed"):
        self.allowed = allowed
        self.state = state
        self.events = []

    def acquire(self, provider):
        self.events.append(("acquire", provider))
        return ProviderPermit(self.allowed, self.state, "probe-token" if self.state == "half_open" else None)

    def record_success(self, provider, permit):
        self.events.append(("success", provider))

    def record_failure(self, provider, permit):
        self.events.append(("failure", provider))


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # SQLite legacy transaction mode does not BEGIN on SELECT. Explicitly
    # begin outer transactions so released SAVEPOINTs cannot commit alone.
    @event.listens_for(engine, "connect")
    def _sqlite_disable_legacy_transaction_control(dbapi_connection, _record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _sqlite_emit_begin(connection):
        connection.exec_driver_sql("BEGIN")

    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    guard = FakeProviderResilience()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="ADMIN")
    app.dependency_overrides[get_provider_resilience] = lambda: guard
    try:
        with TestClient(app) as test_client:
            test_client.app.state.test_engine = engine
            yield test_client, guard
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_provider_resilience, None)
        if hasattr(app.state, "test_engine"):
            delattr(app.state, "test_engine")
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_inputs(client, provider_type="MOCK"):
    source = client.post(
        "/api/v1/data-sources",
        json={"name": "Demo Provider", "provider_type": provider_type},
    )
    assert source.status_code == 201, source.text
    asset = client.post(
        "/api/v1/assets",
        json={
            "ticker": "DEMO1",
            "name": "Demo Asset",
            "asset_class": "TEST",
            "market": "CI",
            "currency": "BRL",
        },
    )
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
    first = provider.fetch_observations(
        symbol=" demo1 ", start_date=start, end_date=start + timedelta(days=4)
    )
    second = provider.fetch_observations(
        symbol="DEMO1", start_date=start, end_date=start + timedelta(days=4)
    )
    assert first == second
    assert all(item.currency == "BRL" and item.provider_symbol == "DEMO1" for item in first)
    assert all(item.value > 0 for item in first)


def test_mock_provider_rejects_invalid_range_and_symbol():
    provider = MockMarketDataProvider()
    with pytest.raises(ProviderError):
        provider.fetch_observations(
            symbol=" ",
            start_date=date(2026, 1, 2),
            end_date=date(2026, 1, 1),
        )
    with pytest.raises(ProviderError):
        provider.fetch_observations(
            symbol=" ",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 1),
        )


def test_quality_rejects_future_wrong_currency_and_duplicate_rows():
    today = date.today()
    good = ProviderObservation(today - timedelta(days=1), Decimal("10"), "BRL")
    duplicate = ProviderObservation(today - timedelta(days=1), Decimal("11"), "BRL")
    future = ProviderObservation(today + timedelta(days=1), Decimal("12"), "BRL")
    wrong_currency = ProviderObservation(today - timedelta(days=2), Decimal("12"), "USD")
    result = assess_observations(
        [good, duplicate, future, wrong_currency],
        expected_currency="BRL",
        as_of=today,
    )
    assert len(result.accepted) == 1
    assert {issue.code for issue in result.issues} == {
        "DUPLICATE_IN_BATCH",
        "FUTURE_DATE",
        "CURRENCY_MISMATCH",
    }


def test_mock_ingestion_uses_provider_guard_and_is_idempotent(client):
    http, guard = client
    asset_id, source_id = create_inputs(http)
    reference_day = previous_business_day(date.today())
    payload = {
        "asset_id": asset_id,
        "data_source_id": source_id,
        "symbol": "DEMO1",
        "start_date": reference_day.isoformat(),
        "end_date": reference_day.isoformat(),
    }
    first = http.post("/api/v1/market-data/ingestions/mock", json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["received"] == 1
    assert first.json()["inserted"] == 1
    assert guard.events == [
        ("acquire", "InvestAI deterministic mock"),
        ("success", "InvestAI deterministic mock"),
    ]

    second = http.post("/api/v1/market-data/ingestions/mock", json=payload)
    assert second.status_code == 200, second.text
    assert second.json()["inserted"] == 0
    assert second.json()["duplicates"] == 1
    quotes = http.get("/api/v1/market-data/quotes", params={"asset_id": asset_id})
    assert quotes.json()["total"] == 1
    quote = quotes.json()["items"][0]
    assert quote["data_source_id"] == source_id
    assert quote["provider_symbol"] == "DEMO1"
    assert quote["data_status"] in {"UNVERIFIED", "STALE"}


def test_mock_ingestion_fails_closed_when_circuit_is_open(client):
    http, guard = client
    guard.allowed = False
    guard.state = "open"
    asset_id, source_id = create_inputs(http)
    today = date.today().isoformat()
    response = http.post(
        "/api/v1/market-data/ingestions/mock",
        json={
            "asset_id": asset_id,
            "data_source_id": source_id,
            "symbol": "DEMO1",
            "start_date": today,
            "end_date": today,
        },
    )
    assert response.status_code == 503
    assert guard.events == [("acquire", "InvestAI deterministic mock")]


def test_mock_ingestion_is_rate_limited(client):
    http, guard = client
    guard.allowed = False
    guard.state = "rate_limited"
    asset_id, source_id = create_inputs(http)
    today = date.today().isoformat()
    response = http.post(
        "/api/v1/market-data/ingestions/mock",
        json={
            "asset_id": asset_id,
            "data_source_id": source_id,
            "symbol": "DEMO1",
            "start_date": today,
            "end_date": today,
        },
    )
    assert response.status_code == 429
    assert response.headers["retry-after"] == "1"


def test_invalid_symbol_does_not_consume_provider_permit(client):
    http, guard = client
    asset_id, source_id = create_inputs(http)
    today = date.today().isoformat()
    response = http.post(
        "/api/v1/market-data/ingestions/mock",
        json={
            "asset_id": asset_id,
            "data_source_id": source_id,
            "symbol": "   ",
            "start_date": today,
            "end_date": today,
        },
    )
    assert response.status_code == 422
    assert guard.events == []


def test_mock_ingestion_refuses_non_mock_sources(client):
    http, _ = client
    asset_id, source_id = create_inputs(http, provider_type="HTTP_API")
    today = date.today().isoformat()
    response = http.post(
        "/api/v1/market-data/ingestions/mock",
        json={
            "asset_id": asset_id,
            "data_source_id": source_id,
            "symbol": "DEMO1",
            "start_date": today,
            "end_date": today,
        },
    )
    assert response.status_code == 422


def test_ingestion_rejects_ranges_over_one_year(client):
    http, _ = client
    asset_id, source_id = create_inputs(http)
    response = http.post(
        "/api/v1/market-data/ingestions/mock",
        json={
            "asset_id": asset_id,
            "data_source_id": source_id,
            "symbol": "DEMO1",
            "start_date": "2025-01-01",
            "end_date": "2026-01-03",
        },
    )
    assert response.status_code == 422


def test_mock_ingestion_returns_503_if_redis_guard_is_unavailable(client):
    http, _ = client

    def unavailable():
        raise HTTPException(
            status_code=503,
            detail="Proteção compartilhada de provedores indisponível.",
        )

    app.dependency_overrides[get_provider_resilience] = unavailable
    try:
        asset_id, source_id = create_inputs(http)
        today = date.today().isoformat()
        response = http.post(
            "/api/v1/market-data/ingestions/mock",
            json={
                "asset_id": asset_id,
                "data_source_id": source_id,
                "symbol": "DEMO1",
                "start_date": today,
                "end_date": today,
            },
        )
        assert response.status_code == 503
    finally:
        app.dependency_overrides[get_provider_resilience] = lambda: FakeProviderResilience()



def test_real_redis_rate_limit_is_enforced_by_ingestion_endpoint(client):
    redis_url = os.getenv("REDIS_URL")
    if not redis_url:
        pytest.skip("REDIS_URL não configurada.")
    redis_client = Redis.from_url(
        redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2
    )
    namespace = f"investai:test:{uuid.uuid4().hex}"
    guard = RedisProviderResilience(
        redis_client,
        namespace=namespace,
        rate_capacity=1,
        rate_refill_per_second=0.001,
    )
    http, _ = client
    app.dependency_overrides[get_provider_resilience] = lambda: guard
    try:
        asset_id, source_id = create_inputs(http)
        previous_day = previous_business_day(date.today())
        payload = {
            "asset_id": asset_id,
            "data_source_id": source_id,
            "symbol": "DEMO1",
            "start_date": previous_day.isoformat(),
            "end_date": previous_day.isoformat(),
        }
        first = http.post("/api/v1/market-data/ingestions/mock", json=payload)
        second = http.post("/api/v1/market-data/ingestions/mock", json=payload)
        assert first.status_code == 200, first.text
        assert second.status_code == 429, second.text
        assert second.headers["retry-after"] == "1"
    finally:
        app.dependency_overrides.pop(get_provider_resilience, None)
        for key in redis_client.scan_iter(match=f"{namespace}:*"):
            redis_client.delete(key)
        redis_client.close()


def test_ingestion_rolls_back_all_quotes_when_a_later_insert_fails(client):
    http, _ = client
    asset_id, source_id = create_inputs(http)
    end = previous_business_day(date.today())
    start = end - timedelta(days=4)
    payload = {
        "asset_id": asset_id,
        "data_source_id": source_id,
        "symbol": "DEMO1",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }

    engine = http.app.state.test_engine
    inserted_attempts = 0

    def fail_second_quote_insert(connection, cursor, statement, parameters, context, executemany):
        nonlocal inserted_attempts
        if statement.lstrip().upper().startswith("INSERT INTO MARKET_QUOTES"):
            inserted_attempts += 1
            if inserted_attempts == 2:
                raise RuntimeError("simulated persistence failure")

    event.listen(engine, "before_cursor_execute", fail_second_quote_insert)
    try:
        with pytest.raises(RuntimeError, match="simulated persistence failure"):
            http.post("/api/v1/market-data/ingestions/mock", json=payload)
    finally:
        event.remove(engine, "before_cursor_execute", fail_second_quote_insert)

    quotes = http.get("/api/v1/market-data/quotes", params={"asset_id": asset_id})
    assert quotes.status_code == 200, quotes.text
    assert quotes.json()["total"] == 0
    assert inserted_attempts == 2
