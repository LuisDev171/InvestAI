"""Seed one deterministic catalog asset for browser E2E tests."""
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.asset import Asset

with SessionLocal() as db:
    asset = db.scalar(select(Asset).where(Asset.ticker == "E2E01", Asset.market == "E2E"))
    if asset is None:
        db.add(Asset(
            ticker="E2E01",
            name="Ativo de teste E2E",
            asset_class="TEST",
            market="E2E",
            currency="BRL",
            description="Fixture exclusiva da suíte de navegador.",
            is_active=True,
        ))
        db.commit()
