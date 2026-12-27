"""Add user-owned virtual portfolios, immutable ledger and watchlists.
Revision ID: 0004_virtual_portfolios
Revises: 0003_secure_identity
"""
from alembic import op
import sqlalchemy as sa
revision = "0004_virtual_portfolios"
down_revision = "0003_secure_identity"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "portfolios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("id", "user_id", name="uq_portfolios_id_user"),
    )
    op.create_index("ix_portfolios_user_id", "portfolios", ["user_id"])
    op.create_table(
        "portfolio_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("portfolio_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("side", sa.String(4), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 10), nullable=False),
        sa.Column("unit_price", sa.Numeric(24, 10), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id", "user_id"], ["portfolios.id", "portfolios.user_id"],
                                ondelete="CASCADE", name="fk_portfolio_transactions_owner"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_portfolio_transactions_user_idempotency"),
        sa.CheckConstraint("side IN ('BUY', 'SELL')", name="ck_portfolio_transactions_side"),
        sa.CheckConstraint("quantity > 0", name="ck_portfolio_transactions_quantity_positive"),
        sa.CheckConstraint("unit_price > 0", name="ck_portfolio_transactions_price_positive"),
    )
    for column in ("portfolio_id", "user_id", "asset_id"):
        op.create_index(f"ix_portfolio_transactions_{column}", "portfolio_transactions", [column])
    op.create_table(
        "watchlist_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "asset_id", name="uq_watchlist_user_asset"),
    )
    op.create_index("ix_watchlist_items_user_id", "watchlist_items", ["user_id"])
    op.create_index("ix_watchlist_items_asset_id", "watchlist_items", ["asset_id"])

def downgrade() -> None:
    op.drop_index("ix_watchlist_items_asset_id", table_name="watchlist_items")
    op.drop_index("ix_watchlist_items_user_id", table_name="watchlist_items")
    op.drop_table("watchlist_items")
    for column in ("asset_id", "user_id", "portfolio_id"):
        op.drop_index(f"ix_portfolio_transactions_{column}", table_name="portfolio_transactions")
    op.drop_table("portfolio_transactions")
    op.drop_index("ix_portfolios_user_id", table_name="portfolios")
    op.drop_table("portfolios")
