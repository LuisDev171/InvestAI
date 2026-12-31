"""Add email verification state and one-time account action tokens.
Revision ID: 0005_account_action_tokens
Revises: 0004_virtual_portfolios
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_account_action_tokens"
down_revision = "0004_virtual_portfolios"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.create_table(
        "account_action_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_account_action_tokens_token_hash"),
        sa.CheckConstraint("purpose IN ('email_verification', 'password_reset')", name="ck_account_action_tokens_purpose"),
    )
    op.create_index("ix_account_action_tokens_user_purpose", "account_action_tokens", ["user_id", "purpose"])
    op.create_index("ix_account_action_tokens_expires_at", "account_action_tokens", ["expires_at"])

def downgrade() -> None:
    op.drop_index("ix_account_action_tokens_expires_at", table_name="account_action_tokens")
    op.drop_index("ix_account_action_tokens_user_purpose", table_name="account_action_tokens")
    op.drop_table("account_action_tokens")
    op.drop_column("users", "email_verified")
