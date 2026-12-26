"""Database queries for the asset catalog."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.asset import Asset


class AssetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, asset_id: int, *, include_inactive: bool = False) -> Asset | None:
        statement = select(Asset).where(Asset.id == asset_id)
        if not include_inactive:
            statement = statement.where(Asset.is_active.is_(True))
        return self.db.scalar(statement)

    def list(
        self,
        *,
        limit: int,
        offset: int,
        ticker: str | None = None,
        asset_class: str | None = None,
        market: str | None = None,
        query: str | None = None,
        include_inactive: bool = False,
    ) -> tuple[list[Asset], int]:
        filters = []
        if not include_inactive:
            filters.append(Asset.is_active.is_(True))
        if ticker:
            filters.append(Asset.ticker.ilike(f"%{ticker}%"))
        if asset_class:
            filters.append(Asset.asset_class == asset_class)
        if market:
            filters.append(Asset.market == market)
        if query:
            search = f"%{query}%"
            filters.append(or_(Asset.ticker.ilike(search), Asset.name.ilike(search)))

        base_statement = select(Asset).where(*filters)
        total_statement = select(func.count()).select_from(Asset).where(*filters)
        items = list(
            self.db.scalars(
                base_statement.order_by(Asset.ticker.asc(), Asset.id.asc()).limit(limit).offset(offset)
            ).all()
        )
        total = self.db.scalar(total_statement) or 0
        return items, total
