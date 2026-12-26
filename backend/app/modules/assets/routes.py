"""HTTP endpoints for the asset catalog."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.api.dependencies.auth import require_roles
from app.database.session import get_db
from app.modules.assets.schemas import AssetCreate, AssetListResponse, AssetRead, AssetUpdate
from app.modules.assets.service import AssetService
router = APIRouter(prefix="/assets", tags=["assets"])
_admin = Depends(require_roles("ADMIN"))

@router.get("", response_model=AssetListResponse, summary="Listar e filtrar ativos")
def list_assets(db: Annotated[Session, Depends(get_db)], limit: int = Query(default=50, ge=1, le=100),
                offset: int = Query(default=0, ge=0), ticker: str | None = Query(default=None, max_length=30),
                asset_class: str | None = Query(default=None, max_length=60),
                market: str | None = Query(default=None, max_length=60),
                q: str | None = Query(default=None, max_length=180), include_inactive: bool = False) -> AssetListResponse:
    items, total = AssetService(db).list_assets(limit=limit, offset=offset,
        ticker=ticker.strip().upper() if ticker else None,
        asset_class=asset_class.strip().upper() if asset_class else None,
        market=market.strip().upper() if market else None, query=q.strip() if q else None,
        include_inactive=include_inactive)
    return AssetListResponse(items=items, total=total, limit=limit, offset=offset)

@router.get("/{asset_id}", response_model=AssetRead, summary="Consultar um ativo")
def get_asset(asset_id: int, db: Annotated[Session, Depends(get_db)]) -> AssetRead:
    return AssetService(db).get_asset(asset_id)

@router.post("", response_model=AssetRead, status_code=status.HTTP_201_CREATED, summary="Cadastrar um ativo")
def create_asset(payload: AssetCreate, db: Annotated[Session, Depends(get_db)], _admin: object = _admin) -> AssetRead:
    return AssetService(db).create_asset(payload)

@router.patch("/{asset_id}", response_model=AssetRead, summary="Atualizar parcialmente um ativo")
def update_asset(asset_id: int, payload: AssetUpdate, db: Annotated[Session, Depends(get_db)],
                 _admin: object = _admin) -> AssetRead:
    return AssetService(db).update_asset(asset_id, payload)

@router.delete("/{asset_id}", response_model=AssetRead, summary="Desativar um ativo")
def deactivate_asset(asset_id: int, db: Annotated[Session, Depends(get_db)],
                     _admin: object = _admin) -> AssetRead:
    return AssetService(db).deactivate_asset(asset_id)
