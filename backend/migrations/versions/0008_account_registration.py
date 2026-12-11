"""Add self-service registration without changing existing accounts."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("auth_users", sa.Column("full_name", sa.String(120)))
    op.add_column("auth_users", sa.Column("email", sa.String(254)))
    op.add_column("auth_users", sa.Column("registration_status", sa.String(12)))
    op.add_column("auth_users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.add_column("auth_users", sa.Column("reviewed_at", sa.DateTime(timezone=True)))
    op.create_unique_constraint("auth_users_email_key", "auth_users", ["email"])
    op.create_check_constraint(
        "auth_registration_state", "auth_users",
        "registration_status IS NULL OR (email IS NOT NULL AND full_name IS NOT NULL AND "
        "(registration_status = 'approved' OR (NOT active AND registration_status IN "
        "('unverified', 'pending', 'rejected'))))",
    )
    op.create_table(
        "auth_account_tokens",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("purpose", sa.String(12), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_account_tokens_user_id", "auth_account_tokens", ["user_id"])


def downgrade():
    op.drop_table("auth_account_tokens")
    op.drop_constraint("auth_registration_state", "auth_users")
    op.drop_constraint("auth_users_email_key", "auth_users")
    for name in ("reviewed_at", "email_verified_at", "registration_status", "email", "full_name"):
        op.drop_column("auth_users", name)
