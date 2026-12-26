from app.database.base import Base
from app import models  # noqa: F401


def test_initial_models_are_registered() -> None:
    assert {"users", "assets", "data_sources"}.issubset(Base.metadata.tables)


def test_asset_ticker_is_unique_per_market() -> None:
    asset_table = Base.metadata.tables["assets"]
    constraints = {constraint.name for constraint in asset_table.constraints}
    assert "uq_assets_ticker_market" in constraints
