"""PostgreSQL integration test for atomic market quote ingestion."""
from datetime import date, timedelta
import os
import uuid

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.integrations.market_data.mock import MockMarketDataProvider
from app.models.asset import Asset
from app.models.data_source import DataSource
from app.models.market_quote import MarketQuote
from app.modules.market_data.ingestion import MarketDataIngestionService
from app.security.provider_resilience import ProviderPermit


class AllowAllProviderResilience:
    def acquire(self, _provider):
        return ProviderPermit(True, "closed", None)

    def record_success(self, _provider, _permit):
        return None

    def record_failure(self, _provider, _permit):
        return None


def previous_business_day(value: date) -> date:
    while value.weekday() >= 5:
        value -= timedelta(days=1)
    return value


def test_postgres_ingestion_rolls_back_every_quote_after_later_insert_failure():
    database_url = os.getenv("TEST_POSTGRES_URL")
    if not database_url:
        pytest.skip("TEST_POSTGRES_URL não configurada; teste requer PostgreSQL real.")

    engine = create_engine(database_url, pool_pre_ping=True)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = TestingSession()
    suffix = uuid.uuid4().hex[:12].upper()
    source = DataSource(name=f"Atomicity CI {suffix}", provider_type="MOCK", is_active=True)
    asset = Asset(
        ticker=f"AT{suffix}",
        name="PostgreSQL Atomicity Test",
        asset_class="TEST",
        market="CI",
        currency="BRL",
        is_active=True,
    )
    db.add_all([source, asset])
    db.commit()
    attempts = 0

    def fail_second_quote_insert(_connection, _cursor, statement, _parameters, _context, _executemany):
        nonlocal attempts
        if statement.lstrip().lower().startswith("insert into market_quotes"):
            attempts += 1
            if attempts == 2:
                raise RuntimeError("simulated PostgreSQL persistence failure")

    event.listen(engine, "before_cursor_execute", fail_second_quote_insert)
    end_date = previous_business_day(date.today())
    start_date = end_date - timedelta(days=7)
    try:
        service = MarketDataIngestionService(
            db=db,
            resilience=AllowAllProviderResilience(),
            provider=MockMarketDataProvider(),
        )
        with pytest.raises(RuntimeError, match="simulated PostgreSQL persistence failure"):
            service.ingest(
                asset_id=asset.id,
                data_source_id=source.id,
                symbol=asset.ticker,
                start_date=start_date,
                end_date=end_date,
            )
    finally:
        event.remove(engine, "before_cursor_execute", fail_second_quote_insert)

    try:
        count = db.scalar(
            select(func.count()).select_from(MarketQuote).where(MarketQuote.asset_id == asset.id)
        )
        assert attempts == 2
        assert count == 0, "A failed ingestion must not leave partial quotes committed."
    finally:
        db.rollback()
        db.delete(asset)
        db.delete(source)
        db.commit()
        db.close()
        engine.dispose()
