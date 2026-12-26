"""Use cases for data-source registry management."""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models.data_source import DataSource
from app.models.asset import Asset
from app.modules.data_sources.repository import DataSourceRepository
from app.modules.data_sources.schemas import DataSourceCreate, DataSourceUpdate


class DataSourceService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = DataSourceRepository(db)

    def list(self, include_inactive: bool = False):
        return self.repository.list(include_inactive=include_inactive)

    def get(self, source_id: int):
        source = self.repository.get(source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="Fonte de dados não encontrada.")
        return source

    def create(self, payload: DataSourceCreate):
        source = DataSource(**payload.model_dump())
        self.db.add(source)
        return self._save(source)

    def update(self, source_id: int, payload: DataSourceUpdate):
        source = self.get(source_id)
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(source, key, value)
        return self._save(source)

    def deactivate(self, source_id: int):
        source = self.get(source_id)
        source.is_active = False
        return self._save(source)

    def _save(self, source):
        try:
            self.db.commit()
            self.db.refresh(source)
            return source
        except IntegrityError as exc:
            self.db.rollback()
            message = str(getattr(exc, "orig", exc)).lower()
            if "uq_data_sources_name" in message or "data_sources.name" in message or "data_sources_name_key" in message:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Já existe uma fonte com esse nome.") from exc
            raise
