"""Application use cases for asset catalog operations."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models.asset import Asset
from app.models.data_source import DataSource
from app.modules.assets.repository import AssetRepository
from app.modules.assets.schemas import AssetCreate, AssetUpdate


class AssetService:
    DUPLICATE_ASSET_CONSTRAINT = "uq_assets_ticker_market"

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = AssetRepository(db)

    def list_assets(self, **filters):
        return self.repository.list(**filters)

    def get_asset(self, asset_id: int) -> Asset:
        asset = self.repository.get_by_id(asset_id)
        if asset is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ativo não encontrado.")
        return asset

    def _validate_source(self, source_id: int | None) -> None:
        if source_id is not None and self.db.scalar(
            select(DataSource.id).where(DataSource.id == source_id, DataSource.is_active.is_(True))
        ) is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="A fonte de dados informada não existe ou está inativa.")

    def create_asset(self, payload: AssetCreate) -> Asset:
        self._validate_source(payload.source_id)
        asset = Asset(**payload.model_dump())
        self.db.add(asset)
        return self._save(asset)

    def update_asset(self, asset_id: int, payload: AssetUpdate) -> Asset:
        asset = self.get_asset(asset_id)
        changes = payload.model_dump(exclude_unset=True)
        if "source_id" in changes:
            self._validate_source(changes["source_id"])
        for field, value in changes.items():
            setattr(asset, field, value)
        return self._save(asset)

    def deactivate_asset(self, asset_id: int) -> Asset:
        asset = self.get_asset(asset_id)
        asset.is_active = False
        return self._save(asset)

    @classmethod
    def _is_duplicate_asset_error(cls, exc: IntegrityError) -> bool:
        original = exc.orig
        diagnostic = getattr(original, "diag", None)
        constraint_name = getattr(diagnostic, "constraint_name", None)
        if constraint_name:
            return constraint_name == cls.DUPLICATE_ASSET_CONSTRAINT

        # SQLite is used by isolated API tests and reports the columns instead
        # of the named PostgreSQL constraint.
        message = str(original).lower()
        return "unique constraint failed: assets.ticker, assets.market" in message

    def _save(self, asset: Asset) -> Asset:
        try:
            self.db.commit()
            self.db.refresh(asset)
            return asset
        except IntegrityError as exc:
            self.db.rollback()
            if self._is_duplicate_asset_error(exc):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Já existe um ativo com esse ticker e mercado.",
                ) from exc
            raise
