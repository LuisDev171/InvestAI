"""API tests for the asset catalog using an isolated SQLite database."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from types import SimpleNamespace
from app.api.dependencies.auth import get_current_user
from app.database.session import get_db
from app.main import app
from app.modules.assets.service import AssetService


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="ADMIN")
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_current_user, None)
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def sample_asset(**overrides):
    payload = {
        "ticker": "PETR4",
        "name": "Petrobras PN",
        "asset_class": "ACAO",
        "market": "BR",
        "currency": "BRL",
        "description": "Ativo de teste para a API.",
    }
    payload.update(overrides)
    return payload


def test_create_and_retrieve_asset(client: TestClient) -> None:
    created = client.post("/api/v1/assets", json=sample_asset())

    assert created.status_code == 201
    body = created.json()
    assert body["ticker"] == "PETR4"
    assert body["is_active"] is True
    assert body["id"] > 0

    retrieved = client.get(f"/api/v1/assets/{body['id']}")
    assert retrieved.status_code == 200
    assert retrieved.json()["name"] == "Petrobras PN"


def test_asset_codes_are_normalized(client: TestClient) -> None:
    response = client.post(
        "/api/v1/assets",
        json=sample_asset(ticker=" petr4 ", asset_class=" acao ", market=" br ", currency="brl"),
    )

    assert response.status_code == 201
    assert response.json()["ticker"] == "PETR4"
    assert response.json()["asset_class"] == "ACAO"
    assert response.json()["currency"] == "BRL"


def test_list_assets_supports_search_filters_and_pagination(client: TestClient) -> None:
    client.post("/api/v1/assets", json=sample_asset())
    client.post("/api/v1/assets", json=sample_asset(ticker="VALE3", name="Vale ON"))
    client.post("/api/v1/assets", json=sample_asset(ticker="ITUB4", name="Itaú Unibanco"))

    response = client.get("/api/v1/assets", params={"q": "vale", "limit": 1, "offset": 0})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["ticker"] == "VALE3"
    assert body["limit"] == 1
    assert body["offset"] == 0


def test_duplicate_ticker_and_market_returns_conflict(client: TestClient) -> None:
    first = client.post("/api/v1/assets", json=sample_asset())
    second = client.post("/api/v1/assets", json=sample_asset(name="Duplicado"))

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["detail"] == "Já existe um ativo com esse ticker e mercado."


def test_update_and_soft_delete_asset(client: TestClient) -> None:
    created = client.post("/api/v1/assets", json=sample_asset())
    asset_id = created.json()["id"]

    updated = client.patch(f"/api/v1/assets/{asset_id}", json={"name": "Petrobras atualizada"})
    assert updated.status_code == 200
    assert updated.json()["name"] == "Petrobras atualizada"

    deleted = client.delete(f"/api/v1/assets/{asset_id}")
    assert deleted.status_code == 200
    assert deleted.json()["is_active"] is False

    default_list = client.get("/api/v1/assets")
    inclusive_list = client.get("/api/v1/assets", params={"include_inactive": "true"})
    assert default_list.json()["total"] == 0
    assert inclusive_list.json()["total"] == 1

    hidden_detail = client.get(f"/api/v1/assets/{asset_id}")
    assert hidden_detail.status_code == 404


def test_invalid_asset_payload_returns_validation_error(client: TestClient) -> None:
    response = client.post("/api/v1/assets", json=sample_asset(currency="BR"))

    assert response.status_code == 422


def test_missing_asset_returns_not_found(client: TestClient) -> None:
    response = client.get("/api/v1/assets/999999")

    assert response.status_code == 404


def test_update_requires_a_non_empty_payload(client: TestClient) -> None:
    created = client.post("/api/v1/assets", json=sample_asset())
    asset_id = created.json()["id"]

    empty_update = client.patch(f"/api/v1/assets/{asset_id}", json={})
    null_name = client.patch(f"/api/v1/assets/{asset_id}", json={"name": None})

    assert empty_update.status_code == 422
    assert null_name.status_code == 422


def test_invalid_data_source_returns_validation_error(client: TestClient) -> None:
    response = client.post("/api/v1/assets", json=sample_asset(source_id=99999))

    assert response.status_code == 422


def test_non_duplicate_integrity_error_is_not_mislabeled_as_conflict() -> None:
    error = IntegrityError("insert", {}, Exception("foreign key constraint failed"))
    assert AssetService._is_duplicate_asset_error(error) is False
