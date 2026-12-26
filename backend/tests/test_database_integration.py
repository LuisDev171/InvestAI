"""Integration checks against the PostgreSQL service used by CI."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database.session import engine


def test_postgres_connection_and_migrated_tables() -> None:
    with engine.connect() as connection:
        current_database = connection.execute(text("SELECT current_database()")).scalar_one()
        tables = set(connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).scalars())

    assert current_database == "investai"
    assert {"users", "data_sources", "assets", "alembic_version"}.issubset(tables)


def test_asset_ticker_market_unique_constraint_is_enforced() -> None:
    ticker = "INVESTAI-CI-UNIQUE-001"
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO assets (ticker, name, asset_class, market, currency, is_active) "
                "VALUES (:ticker, 'CI Test Asset', 'TEST', 'CI', 'BRL', true)"
            ),
            {"ticker": ticker},
        )

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO assets (ticker, name, asset_class, market, currency, is_active) "
                    "VALUES (:ticker, 'Duplicate CI Test Asset', 'TEST', 'CI', 'BRL', true)"
                ),
                {"ticker": ticker},
            )

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM assets WHERE ticker = :ticker"), {"ticker": ticker})
