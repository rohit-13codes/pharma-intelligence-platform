"""partial returns and reporting indexes"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('invoice_returns',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('invoice_number', sa.String(length=40), nullable=False),
    sa.Column('return_key', sa.String(length=32), nullable=False),
    sa.Column('payload_hash', sa.String(length=64), nullable=False),
    sa.Column('returned_on', sa.Date(), nullable=False),
    sa.Column('reason', sa.String(length=250), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['invoice_number'], ['invoices.number'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('invoice_number', 'return_key', name='invoice_return_key')
    )
    op.create_index(op.f('ix_invoice_returns_invoice_number'), 'invoice_returns', ['invoice_number'], unique=False)
    op.create_index(op.f('ix_invoice_returns_returned_on'), 'invoice_returns', ['returned_on'], unique=False)
    op.create_table('invoice_return_lines',
    sa.Column('return_id', sa.BigInteger(), nullable=False),
    sa.Column('reference', sa.String(length=50), nullable=False),
    sa.Column('movement_id', sa.BigInteger(), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('net', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('tax', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.CheckConstraint('quantity > 0 AND net >= 0 AND tax >= 0', name='invoice_return_line_values'),
    sa.ForeignKeyConstraint(['movement_id'], ['stock_movements.id'], ),
    sa.ForeignKeyConstraint(['reference'], ['invoice_allocations.reference'], ),
    sa.ForeignKeyConstraint(['return_id'], ['invoice_returns.id'], ),
    sa.PrimaryKeyConstraint('return_id', 'reference'),
    sa.UniqueConstraint('movement_id')
    )
    op.create_index(op.f('ix_invoice_return_lines_reference'), 'invoice_return_lines', ['reference'], unique=False)
    op.create_index('ix_sale_records_date', 'sale_records', ['sold_on'], unique=False)
    op.create_index('ix_stock_movements_batch_kind', 'stock_movements', ['batch_number', 'kind'], unique=False)


def downgrade():
    op.execute("DO $guard$ BEGIN IF EXISTS (SELECT 1 FROM invoice_returns) THEN "
               "RAISE EXCEPTION 'Return records exist. Downgrade requires a reviewed archival migration.'; "
               "END IF; END $guard$")
    op.drop_index('ix_stock_movements_batch_kind', table_name='stock_movements')
    op.drop_index('ix_sale_records_date', table_name='sale_records')
    op.drop_index(op.f('ix_invoice_return_lines_reference'), table_name='invoice_return_lines')
    op.drop_table('invoice_return_lines')
    op.drop_index(op.f('ix_invoice_returns_returned_on'), table_name='invoice_returns')
    op.drop_index(op.f('ix_invoice_returns_invoice_number'), table_name='invoice_returns')
    op.drop_table('invoice_returns')
