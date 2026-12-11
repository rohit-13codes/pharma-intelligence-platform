"""supplier lead times"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('supplier_lead_times',
    sa.Column('supplier_code', sa.String(length=32), nullable=False),
    sa.Column('days', sa.Integer(), nullable=False),
    sa.CheckConstraint('days BETWEEN 1 AND 365', name='supplier_lead_time_range'),
    sa.ForeignKeyConstraint(['supplier_code'], ['suppliers.code'], ),
    sa.PrimaryKeyConstraint('supplier_code')
    )


def downgrade():
    op.execute("DO $guard$ BEGIN IF EXISTS (SELECT 1 FROM supplier_lead_times) THEN "
               "RAISE EXCEPTION 'Supplier lead times exist. Archive them before downgrading.'; "
               "END IF; END $guard$")
    op.drop_table('supplier_lead_times')
