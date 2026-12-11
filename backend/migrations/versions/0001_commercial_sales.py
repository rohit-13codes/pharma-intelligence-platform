"""Create the commercial sales schema."""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "products",
        sa.Column("sku", sa.String(24), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("therapy", sa.String(60), nullable=False),
    )
    op.create_table(
        "markets",
        sa.Column("code", sa.String(16), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False, unique=True),
    )
    op.create_table(
        "monthly_sales",
        sa.Column("month", sa.Date(), primary_key=True),
        sa.Column("sku", sa.String(24), sa.ForeignKey("products.sku"), primary_key=True),
        sa.Column("market", sa.String(16), sa.ForeignKey("markets.code"), primary_key=True),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("revenue", sa.Numeric(14, 2), nullable=False),
        sa.CheckConstraint("EXTRACT(DAY FROM month) = 1", name="sale_month_start"),
        sa.CheckConstraint("units >= 0 AND revenue >= 0", name="sale_nonnegative"),
    )


def downgrade():
    op.drop_table("monthly_sales")
    op.drop_table("markets")
    op.drop_table("products")
