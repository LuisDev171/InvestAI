"""Authenticated endpoints for virtual portfolios and personal watchlists."""
from typing import Annotated
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.api.dependencies.auth import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.modules.portfolios.schemas import (PortfolioCreate, PortfolioRead, PortfolioTransactionCreate,
    PortfolioTransactionRead, PositionRead, WatchlistCreate, WatchlistRead)
from app.modules.portfolios.service import PortfolioService
router = APIRouter(tags=["portfolios"])
Db = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]

@router.get("/portfolios", response_model=list[PortfolioRead])
def list_portfolios(db: Db, user: CurrentUser):
    return PortfolioService(db).list_portfolios(user.id)

@router.post("/portfolios", response_model=PortfolioRead, status_code=status.HTTP_201_CREATED)
def create_portfolio(payload: PortfolioCreate, db: Db, user: CurrentUser):
    return PortfolioService(db).create_portfolio(user.id, payload)

@router.get("/portfolios/{portfolio_id}", response_model=PortfolioRead)
def get_portfolio(portfolio_id: int, db: Db, user: CurrentUser):
    return PortfolioService(db).get_portfolio(user.id, portfolio_id)

@router.post("/portfolios/{portfolio_id}/deactivate", response_model=PortfolioRead)
def deactivate_portfolio(portfolio_id: int, db: Db, user: CurrentUser):
    return PortfolioService(db).deactivate_portfolio(user.id, portfolio_id)

@router.post("/portfolios/{portfolio_id}/transactions", response_model=PortfolioTransactionRead, status_code=status.HTTP_201_CREATED)
def create_transaction(portfolio_id: int, payload: PortfolioTransactionCreate, db: Db, user: CurrentUser):
    return PortfolioService(db).create_transaction(user.id, portfolio_id, payload)

@router.get("/portfolios/{portfolio_id}/transactions", response_model=list[PortfolioTransactionRead])
def list_transactions(portfolio_id: int, db: Db, user: CurrentUser):
    return PortfolioService(db).list_transactions(user.id, portfolio_id)

@router.get("/portfolios/{portfolio_id}/positions", response_model=list[PositionRead])
def list_positions(portfolio_id: int, db: Db, user: CurrentUser):
    return PortfolioService(db).list_positions(user.id, portfolio_id)

@router.get("/watchlist", response_model=list[WatchlistRead])
def list_watchlist(db: Db, user: CurrentUser):
    return PortfolioService(db).list_watchlist(user.id)

@router.post("/watchlist", response_model=WatchlistRead, status_code=status.HTTP_201_CREATED)
def add_watchlist_item(payload: WatchlistCreate, db: Db, user: CurrentUser):
    return PortfolioService(db).add_watchlist_item(user.id, payload.asset_id)

@router.delete("/watchlist/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_watchlist_item(asset_id: int, db: Db, user: CurrentUser):
    PortfolioService(db).remove_watchlist_item(user.id, asset_id)
