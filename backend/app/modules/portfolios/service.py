"""Owner-scoped services for simulated portfolios and watchlists."""
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models.asset import Asset
from app.models.portfolio import Portfolio
from app.models.portfolio_transaction import PortfolioTransaction
from app.models.watchlist_item import WatchlistItem
from app.modules.portfolios.schemas import PortfolioCreate, PortfolioTransactionCreate

class PortfolioService:
    def __init__(self, db: Session): self.db = db

    def list_portfolios(self, user_id: int):
        return list(self.db.scalars(select(Portfolio).where(Portfolio.user_id == user_id).order_by(Portfolio.id)))

    def create_portfolio(self, user_id: int, payload: PortfolioCreate):
        item = Portfolio(user_id=user_id, name=payload.name, description=payload.description)
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    def get_portfolio(self, user_id: int, portfolio_id: int, *, lock: bool = False):
        query = select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.user_id == user_id)
        if lock: query = query.with_for_update()
        item = self.db.scalar(query)
        if item is None: raise HTTPException(status_code=404, detail="Carteira não encontrada.")
        return item

    def deactivate_portfolio(self, user_id: int, portfolio_id: int):
        item = self.get_portfolio(user_id, portfolio_id)
        item.is_active = False
        item.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(item)
        return item

    def create_transaction(self, user_id: int, portfolio_id: int, payload: PortfolioTransactionCreate):
        # The parent row lock serializes balance changes for a portfolio on PostgreSQL.
        portfolio = self.get_portfolio(user_id, portfolio_id, lock=True)
        if not portfolio.is_active:
            raise HTTPException(status_code=409, detail="A carteira está inativa.")
        existing = self.db.scalar(select(PortfolioTransaction).where(
            PortfolioTransaction.user_id == user_id,
            PortfolioTransaction.idempotency_key == payload.idempotency_key))
        if existing is not None:
            if self._same_transaction(existing, portfolio_id, payload): return existing
            raise HTTPException(status_code=409, detail="A chave de idempotência já foi usada com outros dados.")
        asset = self.db.scalar(select(Asset).where(Asset.id == payload.asset_id, Asset.is_active.is_(True)))
        if asset is None: raise HTTPException(status_code=404, detail="Ativo não encontrado ou inativo.")
        if asset.currency != payload.currency:
            raise HTTPException(status_code=422, detail="A moeda da operação deve corresponder à moeda do ativo.")
        signed_quantity = case((PortfolioTransaction.side == "BUY", PortfolioTransaction.quantity),
                               else_=-PortfolioTransaction.quantity)
        balance = self.db.scalar(select(func.coalesce(func.sum(signed_quantity), 0)).where(
            PortfolioTransaction.portfolio_id == portfolio_id,
            PortfolioTransaction.user_id == user_id,
            PortfolioTransaction.asset_id == payload.asset_id)) or Decimal("0")
        if payload.side == "SELL" and balance < payload.quantity:
            raise HTTPException(status_code=409, detail="Quantidade insuficiente na carteira simulada.")
        item = PortfolioTransaction(
            portfolio_id=portfolio_id, user_id=user_id, asset_id=payload.asset_id,
            side=payload.side, quantity=payload.quantity, unit_price=payload.unit_price,
            currency=payload.currency, idempotency_key=payload.idempotency_key,
            executed_at=payload.executed_at)
        self.db.add(item)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            duplicate = self.db.scalar(select(PortfolioTransaction).where(
                PortfolioTransaction.user_id == user_id,
                PortfolioTransaction.idempotency_key == payload.idempotency_key))
            if duplicate is not None and self._same_transaction(duplicate, portfolio_id, payload):
                return duplicate
            raise HTTPException(status_code=409, detail="Operação duplicada ou conflitante.")
        self.db.refresh(item)
        return item

    @staticmethod
    def _same_transaction(existing: PortfolioTransaction, portfolio_id: int, payload: PortfolioTransactionCreate) -> bool:
        stored_time = existing.executed_at
        if stored_time.tzinfo is None:
            stored_time = stored_time.replace(tzinfo=timezone.utc)
        requested_time = payload.executed_at.astimezone(timezone.utc)
        return (existing.portfolio_id == portfolio_id and existing.asset_id == payload.asset_id
                and existing.side == payload.side and existing.quantity == payload.quantity
                and existing.unit_price == payload.unit_price and existing.currency == payload.currency
                and stored_time.astimezone(timezone.utc) == requested_time)

    def list_transactions(self, user_id: int, portfolio_id: int):
        self.get_portfolio(user_id, portfolio_id)
        return list(self.db.scalars(select(PortfolioTransaction).where(
            PortfolioTransaction.user_id == user_id, PortfolioTransaction.portfolio_id == portfolio_id
        ).order_by(PortfolioTransaction.executed_at.desc(), PortfolioTransaction.id.desc())))

    def list_positions(self, user_id: int, portfolio_id: int):
        self.get_portfolio(user_id, portfolio_id)
        rows = self.db.execute(select(
            Asset.id, Asset.ticker, Asset.name, Asset.currency,
            func.coalesce(func.sum(case((PortfolioTransaction.side == "BUY", PortfolioTransaction.quantity),
                                        else_=-PortfolioTransaction.quantity)), 0).label("quantity"),
            func.coalesce(func.sum(case((PortfolioTransaction.side == "BUY",
                                        PortfolioTransaction.quantity * PortfolioTransaction.unit_price),
                                        else_=-(PortfolioTransaction.quantity * PortfolioTransaction.unit_price))), 0).label("net_cash_flow")
        ).join(PortfolioTransaction, PortfolioTransaction.asset_id == Asset.id)
         .where(PortfolioTransaction.user_id == user_id, PortfolioTransaction.portfolio_id == portfolio_id)
         .group_by(Asset.id, Asset.ticker, Asset.name, Asset.currency)).all()
        return [dict(asset_id=r.id, ticker=r.ticker, asset_name=r.name, quantity=r.quantity,
                     currency=r.currency, net_cash_flow=r.net_cash_flow) for r in rows if r.quantity > 0]

    def list_watchlist(self, user_id: int):
        rows = self.db.execute(select(WatchlistItem, Asset).join(Asset, Asset.id == WatchlistItem.asset_id)
            .where(WatchlistItem.user_id == user_id).order_by(WatchlistItem.id))
        return [dict(id=item.id, asset_id=asset.id, ticker=asset.ticker, asset_name=asset.name,
                     asset_class=asset.asset_class, currency=asset.currency, created_at=item.created_at)
                for item, asset in rows]

    def add_watchlist_item(self, user_id: int, asset_id: int):
        asset = self.db.scalar(select(Asset).where(Asset.id == asset_id, Asset.is_active.is_(True)))
        if asset is None: raise HTTPException(status_code=404, detail="Ativo não encontrado ou inativo.")
        item = WatchlistItem(user_id=user_id, asset_id=asset_id)
        self.db.add(item)
        try: self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise HTTPException(status_code=409, detail="Este ativo já está na sua watchlist.")
        self.db.refresh(item)
        return dict(id=item.id, asset_id=asset.id, ticker=asset.ticker, asset_name=asset.name,
                    asset_class=asset.asset_class, currency=asset.currency, created_at=item.created_at)

    def remove_watchlist_item(self, user_id: int, asset_id: int):
        item = self.db.scalar(select(WatchlistItem).where(
            WatchlistItem.user_id == user_id, WatchlistItem.asset_id == asset_id))
        if item is None: raise HTTPException(status_code=404, detail="Item não encontrado na sua watchlist.")
        self.db.delete(item)
        self.db.commit()
