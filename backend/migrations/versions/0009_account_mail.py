"""durable account email delivery queue"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "auth_mail_queue",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("recipient", sa.String(254), nullable=False),
        sa.Column("purpose", sa.String(12), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.CheckConstraint("purpose IN ('verify', 'reset', 'approved')", name="auth_mail_purpose"),
    )
    op.create_index("ix_auth_mail_queue_next_attempt_at", "auth_mail_queue", ["next_attempt_at"])


def downgrade():
    op.drop_table("auth_mail_queue")
