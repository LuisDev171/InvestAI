"""Concurrent sell operations must not oversell a portfolio on PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import os
from threading import Barrier
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app.models.asset import Asset
from app.models.portfolio import Portfolio
from app.models.portfolio_transaction import PortfolioTransaction
from app.models.user import User
from app.modules.portfolios.schemas import PortfolioTransactionCreate
from app.modules.portfolios.service import PortfolioService

def test_postgres_concurrent_sells_cannot_oversell():
    url = os.getenv("TEST_POSTGRES_URL")
    if not url:
        pytest.skip("TEST_POSTGRES_URL não configurada; requer PostgreSQL real.")
    engine = create_engine(url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    suffix = uuid4().hex[:12]
    with factory.begin() as db:
        user = User(email=f"portfolio-race-{suffix}@example.test", display_name="Portfolio race",
                    password_hash=None, role="USER", is_active=True)
        asset = Asset(ticker=f"PR{suffix.upper()}", name="Portfolio concurrency asset",
                      asset_class="TEST", market="CI", currency="BRL", is_active=True)
        db.add_all([user, asset])
        db.flush()
        portfolio = Portfolio(user_id=user.id, name="Concurrency test", is_active=True)
        db.add(portfolio)
        db.flush()
        user_id, asset_id, portfolio_id = user.id, asset.id, portfolio.id
    try:
        with factory() as db:
            bought = PortfolioService(db).create_transaction(user_id, portfolio_id,
                PortfolioTransactionCreate(asset_id=asset_id, side="BUY", quantity=Decimal("10"),
                    unit_price=Decimal("10"), currency="BRL", idempotency_key=f"initial-buy-{suffix}",
                    executed_at=datetime.now(timezone.utc)))
            assert bought.id
        barrier = Barrier(2)
        def sell(index):
            db = factory()
            try:
                barrier.wait(timeout=10)
                return PortfolioService(db).create_transaction(user_id, portfolio_id,
                    PortfolioTransactionCreate(asset_id=asset_id, side="SELL", quantity=Decimal("7"),
                        unit_price=Decimal("11"), currency="BRL",
                        idempotency_key=f"parallel-sell-{index}-{suffix}",
                        executed_at=datetime.now(timezone.utc)))
            except HTTPException as exc:
                return exc.status_code
            finally:
                db.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(sell, (1, 2)))
        assert sum(not isinstance(result, int) for result in results) == 1, results
        assert [result for result in results if isinstance(result, int)] == [409], results
        with factory() as db:
            balance = db.scalar(select(PortfolioTransaction.quantity).where(
                PortfolioTransaction.portfolio_id == portfolio_id,
                PortfolioTransaction.side == "BUY").limit(1))
            sells = db.scalar(select(PortfolioTransaction.quantity).where(
                PortfolioTransaction.portfolio_id == portfolio_id,
                PortfolioTransaction.side == "SELL"))
            assert balance - sells == Decimal("3.0000000000")
    finally:
        with factory.begin() as db:
            db.query(Portfolio).filter(Portfolio.id == portfolio_id).delete()
            db.query(User).filter(User.id == user_id).delete()
            db.query(Asset).filter(Asset.id == asset_id).delete()
        engine.dispose()
