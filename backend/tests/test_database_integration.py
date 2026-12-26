"""Integration checks against the PostgreSQL service used by CI."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError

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
    assert {"users", "data_sources", "assets", "alembic_version"}.issubset(tables)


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
        with SessionLocal() as db:
            db.execute(delete(Asset).where(Asset.ticker == ticker))
            db.commit()
