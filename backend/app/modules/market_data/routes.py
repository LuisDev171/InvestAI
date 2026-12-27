"""HTTP endpoints for historical observations and controlled ingestion."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.api.dependencies.auth import require_roles
from app.api.dependencies.provider_resilience import get_provider_resilience
from app.database.session import get_db
from app.modules.market_data.ingestion import MarketDataIngestionService
from app.modules.market_data.ingestion_schemas import MockIngestionRequest, MockIngestionResponse
from app.modules.market_data.schemas import MarketQuoteCreate, MarketQuoteListResponse, MarketQuoteRead
from app.modules.market_data.service import MarketQuoteService
from app.security.provider_resilience import RedisProviderResilience
router = APIRouter(prefix="/market-data", tags=["market-data"])
_admin = Depends(require_roles("ADMIN"))

@router.get("/quotes", response_model=MarketQuoteListResponse)
def list_quotes(db: Annotated[Session, Depends(get_db)], asset_id: int | None = Query(default=None, gt=0),
                data_source_id: int | None = Query(default=None, gt=0),
                limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0)):
    items, total = MarketQuoteService(db).list(asset_id=asset_id, data_source_id=data_source_id,
                                                limit=limit, offset=offset)
    return MarketQuoteListResponse(items=items, total=total)

@router.post("/quotes", response_model=MarketQuoteRead, status_code=status.HTTP_201_CREATED)
def create_quote(payload: MarketQuoteCreate, db: Annotated[Session, Depends(get_db)],
                 _admin: object = _admin):
    return MarketQuoteService(db).create(payload)

@router.post("/ingestions/mock", response_model=MockIngestionResponse)
def ingest_mock(payload: MockIngestionRequest, db: Annotated[Session, Depends(get_db)],
                resilience: Annotated[RedisProviderResilience, Depends(get_provider_resilience)],
                _admin: object = _admin):
    return MarketDataIngestionService(db, resilience).ingest(**payload.model_dump())
