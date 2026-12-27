from app.database.base import Base
from app import models  # noqa: F401


def test_initial_models_are_registered() -> None:
    assert {"users", "assets", "data_sources"}.issubset(Base.metadata.tables)


def test_asset_ticker_is_unique_per_market() -> None:
    asset_table = Base.metadata.tables["assets"]
    constraints = {constraint.name for constraint in asset_table.constraints}
    assert "uq_assets_ticker_market" in constraints


def test_private_portfolio_tables_are_registered_with_owner_constraints() -> None:
    assert {"portfolios", "portfolio_transactions", "watchlist_items"}.issubset(Base.metadata.tables)
    portfolios = Base.metadata.tables["portfolios"]
    transactions = Base.metadata.tables["portfolio_transactions"]
    watchlist = Base.metadata.tables["watchlist_items"]
    assert "uq_portfolios_id_user" in {c.name for c in portfolios.constraints}
    assert "fk_portfolio_transactions_owner" in {c.name for c in transactions.constraints}
    assert "uq_portfolio_transactions_user_idempotency" in {c.name for c in transactions.constraints}
    assert "uq_watchlist_user_asset" in {c.name for c in watchlist.constraints}
