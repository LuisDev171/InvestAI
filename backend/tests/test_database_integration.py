"""Integration checks against the PostgreSQL service used by CI."""

from uuid import uuid4
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError

from app.api.dependencies.auth import get_current_user
from app.database.session import SessionLocal, engine, get_db
from app.main import app
from app.models.asset import Asset


def test_postgres_connection_and_migrated_tables() -> None:
    with engine.connect() as connection:
        current_database = connection.execute(text("SELECT current_database()")).scalar_one()
        tables = set(connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).scalars())

    assert current_database == "investai"
    assert {"users", "auth_sessions", "data_sources", "assets", "market_quotes", "alembic_version"}.issubset(tables)


def test_asset_ticker_market_unique_constraint_is_enforced() -> None:
    ticker = f"INVESTAI-CI-{uuid4().hex[:12].upper()}"
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO assets (ticker, name, asset_class, market, currency, is_active) "
                "VALUES (:ticker, 'CI Test Asset', 'TEST', 'CI', 'BRL', true)"
            ),
            {"ticker": ticker},
        )

    try:
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO assets (ticker, name, asset_class, market, currency, is_active) "
                        "VALUES (:ticker, 'Duplicate CI Test Asset', 'TEST', 'CI', 'BRL', true)"
                    ),
                    {"ticker": ticker},
                )
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM assets WHERE ticker = :ticker"), {"ticker": ticker})


def test_asset_api_create_patch_and_deactivate_on_postgres() -> None:
    ticker = f"INVESTAI-API-{uuid4().hex[:12].upper()}"

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="ADMIN")
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/assets",
                json={
                    "ticker": ticker,
                    "name": "PostgreSQL integration test",
                    "asset_class": "TEST",
                    "market": "CI",
                    "currency": "BRL",
                },
            )
            assert created.status_code == 201, created.text
            asset_id = created.json()["id"]

            updated = client.patch(
                f"/api/v1/assets/{asset_id}",
                json={"name": "PostgreSQL integration test updated"},
            )
            assert updated.status_code == 200, updated.text
            assert updated.json()["name"] == "PostgreSQL integration test updated"

            deactivated = client.delete(f"/api/v1/assets/{asset_id}")
            assert deactivated.status_code == 200, deactivated.text
            assert deactivated.json()["is_active"] is False
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        with SessionLocal() as db:
            db.execute(delete(Asset).where(Asset.ticker == ticker))
            db.commit()


def test_market_quote_migration_and_api_on_postgres() -> None:
    from uuid import uuid4
    from app.models.market_quote import MarketQuote
    from app.models.data_source import DataSource

    suffix = uuid4().hex[:10].upper()
    ticker = f"QCI-{suffix}"
    source_name = f"Quote CI {suffix}"
    source_id = None
    asset_id = None
    quote_id = None

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="ADMIN")
    try:
        with TestClient(app) as client:
            source_response = client.post("/api/v1/data-sources", json={"name": source_name, "provider_type": "MOCK"})
            assert source_response.status_code == 201, source_response.text
            source_id = source_response.json()["id"]
            asset_response = client.post("/api/v1/assets", json={"ticker": ticker, "name": "Quote PostgreSQL CI", "asset_class": "TEST", "market": "CI", "currency": "BRL"})
            assert asset_response.status_code == 201, asset_response.text
            asset_id = asset_response.json()["id"]
            quote_response = client.post("/api/v1/market-data/quotes", json={"asset_id": asset_id, "data_source_id": source_id, "reference_date": "2026-12-25", "value": "987.1234567890", "currency": "BRL", "unit": "PRICE", "frequency": "DAILY"})
            assert quote_response.status_code == 201, quote_response.text
            quote_id = quote_response.json()["id"]
            assert quote_response.json()["value"] == "987.1234567890"
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        with SessionLocal() as db:
            if quote_id is not None:
                db.execute(delete(MarketQuote).where(MarketQuote.id == quote_id))
            if asset_id is not None:
                db.execute(delete(Asset).where(Asset.id == asset_id))
            if source_id is not None:
                db.execute(delete(DataSource).where(DataSource.id == source_id))
            db.commit()
