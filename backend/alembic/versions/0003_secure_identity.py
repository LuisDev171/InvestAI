"""Add password credentials, RBAC role and revocable refresh sessions.
Revision ID: 0003_secure_identity
Revises: 0002_market_quotes
"""
from alembic import op
import sqlalchemy as sa
revision = "0003_secure_identity"
down_revision = "0002_market_quotes"
branch_labels = None
depends_on = None

def upgrade() -> None:
    # Existing accounts have no credentials; they must reset/set a password.
    op.add_column("users", sa.Column("password_hash", sa.String(length=512), nullable=True))
    op.add_column("users", sa.Column("role", sa.String(length=20), nullable=False, server_default="USER"))
    op.create_check_constraint("ck_users_role_valid", "users", "role IN ('USER', 'ADMIN')")
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("refresh_token_hash", name="uq_auth_sessions_refresh_token_hash"),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])

def downgrade() -> None:
    op.drop_index("ix_auth_sessions_user_id", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_constraint("ck_users_role_valid", "users", type_="check")
    op.drop_column("users", "role")
    op.drop_column("users", "password_hash")
