"""Seed deterministic catalog and verified accounts for browser E2E tests."""
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.asset import Asset
from app.models.user import User
from app.security.passwords import hash_password

E2E_PASSWORD = "E2E-Strong-Password-2026!"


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

    for email, display_name in (
        ("e2e-primary@example.com", "Conta Primária E2E"),
        ("e2e-secondary@example.com", "Conta Secundária E2E"),
    ):
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            db.add(User(
                email=email,
                display_name=display_name,
                password_hash=hash_password(E2E_PASSWORD),
                role="USER",
                is_active=True,
                email_verified=True,
            ))
        else:
            # Keep repeated seed runs deterministic in local and CI environments.
            user.display_name = display_name
            user.password_hash = hash_password(E2E_PASSWORD)
            user.role = "USER"
            user.is_active = True
            user.email_verified = True
    db.commit()
