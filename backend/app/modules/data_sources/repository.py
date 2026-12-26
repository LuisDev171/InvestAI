"""Persistence queries for registered data sources."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models.data_source import DataSource


class DataSourceRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, source_id: int):
        return self.db.get(DataSource, source_id)

    def list(self, *, include_inactive: bool = False):
        query = select(DataSource)
        count = select(func.count()).select_from(DataSource)
        if not include_inactive:
            query = query.where(DataSource.is_active.is_(True))
            count = count.where(DataSource.is_active.is_(True))
        return list(self.db.scalars(query.order_by(DataSource.name.asc())).all()), self.db.scalar(count) or 0
