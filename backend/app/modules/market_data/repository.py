"""Queries for historical market observations."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models.market_quote import MarketQuote


class MarketQuoteRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(self, *, asset_id: int | None = None, data_source_id: int | None = None, limit: int = 100, offset: int = 0):
        query = select(MarketQuote)
        count = select(func.count()).select_from(MarketQuote)
        if asset_id is not None:
            query = query.where(MarketQuote.asset_id == asset_id)
            count = count.where(MarketQuote.asset_id == asset_id)
        if data_source_id is not None:
            query = query.where(MarketQuote.data_source_id == data_source_id)
            count = count.where(MarketQuote.data_source_id == data_source_id)
        items = list(self.db.scalars(query.order_by(MarketQuote.reference_date.desc(), MarketQuote.id.desc()).limit(limit).offset(offset)).all())
        return items, self.db.scalar(count) or 0
