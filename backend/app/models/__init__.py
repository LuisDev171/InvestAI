"""Import all ORM models here so Alembic can discover their metadata."""
from app.models.asset import Asset
from app.models.auth_session import AuthSession
from app.models.data_source import DataSource
from app.models.market_quote import MarketQuote
from app.models.portfolio import Portfolio
from app.models.portfolio_transaction import PortfolioTransaction
from app.models.user import User
from app.models.watchlist_item import WatchlistItem
__all__ = ["Asset", "AuthSession", "DataSource", "MarketQuote", "Portfolio",
           "PortfolioTransaction", "User", "WatchlistItem"]
