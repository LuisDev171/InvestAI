"""Create provenance-aware historical market observations.

Revision ID: 0002_market_quotes
Revises: 0001_initial_schema
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_market_quotes"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market_quotes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("data_source_id", sa.Integer(), sa.ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reference_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(24, 10), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("unit", sa.String(30), nullable=False),
        sa.Column("frequency", sa.String(20), nullable=False),
        sa.Column("data_status", sa.String(20), nullable=False, server_default="UNVERIFIED"),
        sa.Column("external_id", sa.String(160), nullable=True),
        sa.Column("provider_symbol", sa.String(80), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("asset_id", "data_source_id", "reference_date", "frequency", "unit", name="uq_market_quotes_observation"),
        sa.CheckConstraint("value > 0", name="ck_market_quotes_value_positive"),
    )
    op.create_index("ix_market_quotes_id", "market_quotes", ["id"])
    op.create_index("ix_market_quotes_asset_id", "market_quotes", ["asset_id"])
    op.create_index("ix_market_quotes_data_source_id", "market_quotes", ["data_source_id"])
    op.create_index("ix_market_quotes_reference_date", "market_quotes", ["reference_date"])


def downgrade() -> None:
    op.drop_index("ix_market_quotes_reference_date", table_name="market_quotes")
    op.drop_index("ix_market_quotes_data_source_id", table_name="market_quotes")
    op.drop_index("ix_market_quotes_asset_id", table_name="market_quotes")
    op.drop_index("ix_market_quotes_id", table_name="market_quotes")
    op.drop_table("market_quotes")
