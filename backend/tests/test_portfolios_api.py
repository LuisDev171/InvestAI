"""Owner-isolation and behavior tests for virtual portfolios and watchlists."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.asset import Asset

@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    def override_db():
        db = factory()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db] = override_db
    app.state.portfolio_test_session_factory = factory
    app.state.portfolio_action_test_messages = []
    app.state.account_email_sender = lambda email, purpose, token: app.state.portfolio_action_test_messages.append((email, purpose, token))
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        for attribute in ("portfolio_test_session_factory", "portfolio_action_test_messages", "account_email_sender"):
            if hasattr(app.state, attribute):
                delattr(app.state, attribute)
        Base.metadata.drop_all(bind=engine)
        engine.dispose()

def register(client, suffix=None):
    suffix = suffix or uuid4().hex
    email = f"portfolio-{suffix}@example.com"
    password = "A-very-long-test-password-2026"
    response = client.post("/api/v1/auth/register", json={
        "email": email, "display_name": "Portfolio Test", "password": password,
    })
    assert response.status_code == 202, response.text
    tokens = [item for item in app.state.portfolio_action_test_messages
              if item[0] == email and item[1] == "email_verification"]
    assert tokens, "Registration must issue an email-verification token."
    confirmed = client.post("/api/v1/auth/email/verification/confirm", json={"token": tokens[-1][2]})
    assert confirmed.status_code == 200, confirmed.text
    logged_in = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert logged_in.status_code == 200, logged_in.text
    return {"Authorization": f"Bearer {logged_in.json()['access_token']}"}

def seed_asset():
    factory = app.state.portfolio_test_session_factory
    with factory() as db:
        asset = Asset(ticker=f"SIM{uuid4().hex[:6].upper()}", name="Simulated Asset",
                      asset_class="TEST", market="CI", currency="BRL", is_active=True)
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return asset.id

def tx_payload(asset_id, *, side="BUY", quantity="10", price="12.50", key=None):
    return {"asset_id": asset_id, "side": side, "quantity": quantity, "unit_price": price,
            "currency": "BRL", "idempotency_key": key or uuid4().hex,
            "executed_at": datetime.now(timezone.utc).isoformat()}

def test_portfolio_transaction_ledger_positions_and_idempotency(client):
    headers = register(client)
    asset_id = seed_asset()
    created = client.post("/api/v1/portfolios", headers=headers, json={"name": "Minha carteira"})
    assert created.status_code == 201, created.text
    portfolio_id = created.json()["id"]
    payload = tx_payload(asset_id, key="buy-order-00000001")
    first = client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers, json=payload)
    replay = client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers, json=payload)
    assert first.status_code == replay.status_code == 201
    assert first.json()["id"] == replay.json()["id"]
    sell = client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers,
                       json=tx_payload(asset_id, side="SELL", quantity="4", key="sell-order-0000001"))
    assert sell.status_code == 201, sell.text
    oversell = client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers,
                           json=tx_payload(asset_id, side="SELL", quantity="7", key="sell-order-0000002"))
    assert oversell.status_code == 409
    positions = client.get(f"/api/v1/portfolios/{portfolio_id}/positions", headers=headers)
    assert positions.status_code == 200
    assert len(positions.json()) == 1
    assert Decimal(positions.json()[0]["quantity"]) == Decimal("6.0000000000")
    assert "net_cash_flow" in positions.json()[0]
    history = client.get(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers)
    assert len(history.json()) == 2

def test_users_cannot_read_or_mutate_another_users_portfolio_or_watchlist(client):
    owner = register(client)
    other = register(client)
    asset_id = seed_asset()
    portfolio = client.post("/api/v1/portfolios", headers=owner, json={"name": "Private"})
    portfolio_id = portfolio.json()["id"]
    assert client.get("/api/v1/portfolios", headers=other).json() == []
    assert client.get(f"/api/v1/portfolios/{portfolio_id}", headers=other).status_code == 404
    assert client.get(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=other).status_code == 404
    assert client.get(f"/api/v1/portfolios/{portfolio_id}/positions", headers=other).status_code == 404
    assert client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=other,
                       json=tx_payload(asset_id)).status_code == 404
    added = client.post("/api/v1/watchlist", headers=owner, json={"asset_id": asset_id})
    assert added.status_code == 201, added.text
    assert len(client.get("/api/v1/watchlist", headers=owner).json()) == 1
    assert client.get("/api/v1/watchlist", headers=other).json() == []
    assert client.delete(f"/api/v1/watchlist/{asset_id}", headers=other).status_code == 404
    assert len(client.get("/api/v1/watchlist", headers=owner).json()) == 1

def test_watchlist_duplicate_and_owner_scoped_removal(client):
    headers = register(client)
    asset_id = seed_asset()
    first = client.post("/api/v1/watchlist", headers=headers, json={"asset_id": asset_id})
    duplicate = client.post("/api/v1/watchlist", headers=headers, json={"asset_id": asset_id})
    assert first.status_code == 201
    assert duplicate.status_code == 409
    removed = client.delete(f"/api/v1/watchlist/{asset_id}", headers=headers)
    assert removed.status_code == 204
    assert client.delete(f"/api/v1/watchlist/{asset_id}", headers=headers).status_code == 404

def test_portfolio_rejects_bad_currency_and_idempotency_key_reuse(client):
    headers = register(client)
    asset_id = seed_asset()
    portfolio_id = client.post("/api/v1/portfolios", headers=headers, json={"name": "Validation"}).json()["id"]
    wrong_currency = client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers,
        json={**tx_payload(asset_id), "currency": "USD"})
    assert wrong_currency.status_code == 422
    payload = tx_payload(asset_id, key="same-key-000000001")
    assert client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers, json=payload).status_code == 201
    conflict = client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers,
        json={**payload, "quantity": "11"})
    assert conflict.status_code == 409

def test_deactivated_portfolio_rejects_new_transactions(client):
    headers = register(client)
    asset_id = seed_asset()
    portfolio_id = client.post("/api/v1/portfolios", headers=headers, json={"name": "Archived"}).json()["id"]
    deactivated = client.post(f"/api/v1/portfolios/{portfolio_id}/deactivate", headers=headers)
    assert deactivated.status_code == 200 and deactivated.json()["is_active"] is False
    rejected = client.post(f"/api/v1/portfolios/{portfolio_id}/transactions", headers=headers,
                           json=tx_payload(asset_id))
    assert rejected.status_code == 409

def test_portfolio_endpoints_require_authentication(client):
    assert client.get("/api/v1/portfolios").status_code == 401
    assert client.get("/api/v1/watchlist").status_code == 401
    assert client.post("/api/v1/portfolios", json={"name": "No auth"}).status_code == 401
