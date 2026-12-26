"""Use cases for storing and retrieving provenance-aware observations."""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models.asset import Asset
from app.models.data_source import DataSource
from app.models.market_quote import MarketQuote
from app.modules.market_data.repository import MarketQuoteRepository
from app.modules.market_data.schemas import MarketQuoteCreate


class MarketQuoteService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = MarketQuoteRepository(db)

    def list(self, **filters):
        return self.repository.list(**filters)

    def create(self, payload: MarketQuoteCreate):
        asset = self.db.scalar(select(Asset).where(Asset.id == payload.asset_id, Asset.is_active.is_(True)))
        if asset is None:
            raise HTTPException(status_code=422, detail="Ativo inexistente ou inativo.")
        source = self.db.scalar(select(DataSource).where(DataSource.id == payload.data_source_id, DataSource.is_active.is_(True)))
        if source is None:
            raise HTTPException(status_code=422, detail="Fonte de dados inexistente ou inativa.")
        if payload.currency != asset.currency:
            raise HTTPException(status_code=422, detail="A moeda da observação deve corresponder à moeda cadastrada no ativo.")
        observation = MarketQuote(**payload.model_dump())
        self.db.add(observation)
        try:
            self.db.commit()
            self.db.refresh(observation)
            return observation
        except IntegrityError as exc:
            self.db.rollback()
            original = str(getattr(exc, "orig", exc)).lower()
            if "uq_market_quotes_observation" in original or "market_quotes.asset_id, market_quotes.data_source_id, market_quotes.reference_date, market_quotes.frequency, market_quotes.unit" in original:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Essa observação já foi registrada para o ativo, fonte e período informados.") from exc
            raise
