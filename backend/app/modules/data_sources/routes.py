"""HTTP endpoints for data-source metadata."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.database.session import get_db\nfrom app.api.dependencies.auth import require_roles
from app.modules.data_sources.schemas import DataSourceCreate, DataSourceListResponse, DataSourceRead, DataSourceUpdate
from app.modules.data_sources.service import DataSourceService

router = APIRouter(prefix="/data-sources", tags=["data-sources"])


@router.get("", response_model=DataSourceListResponse)
def list_sources(db: Annotated[Session, Depends(get_db)], include_inactive: bool = Query(default=False)):
    items, total = DataSourceService(db).list(include_inactive)
    return DataSourceListResponse(items=items, total=total)


@router.get("/{source_id}", response_model=DataSourceRead)
def get_source(source_id: int, db: Annotated[Session, Depends(get_db)]):
    return DataSourceService(db).get(source_id)


@router.post("", response_model=DataSourceRead, status_code=status.HTTP_201_CREATED)
def create_source(payload: DataSourceCreate, db: Annotated[Session, Depends(get_db)], _admin: Annotated[object, Depends(require_roles("ADMIN"))]):
    return DataSourceService(db).create(payload)


@router.patch("/{source_id}", response_model=DataSourceRead)
def update_source(source_id: int, payload: DataSourceUpdate, db: Annotated[Session, Depends(get_db)], _admin: Annotated[object, Depends(require_roles("ADMIN"))]):
    return DataSourceService(db).update(source_id, payload)


@router.delete("/{source_id}", response_model=DataSourceRead)
def deactivate_source(source_id: int, db: Annotated[Session, Depends(get_db)], _admin: Annotated[object, Depends(require_roles("ADMIN"))]):
    return DataSourceService(db).deactivate(source_id)
