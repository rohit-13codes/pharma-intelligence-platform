"""commerce"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint('movement_kind_supplier', 'stock_movements', type_='check')
    op.create_check_constraint(
        'movement_kind_supplier', 'stock_movements',
        "(kind = 'receipt' AND supplier_code IS NOT NULL) OR "
        "(kind IN ('sale','disposal','return') AND supplier_code IS NULL)",
    )

    op.create_table('imported_receipts',
        sa.Column('reference', sa.String(length=50), primary_key=True),
        sa.Column('movement_id', sa.BigInteger(), sa.ForeignKey('stock_movements.id'), nullable=False, unique=True),
    )
    op.create_table('import_runs',
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('dataset', sa.String(length=32), nullable=False),
    sa.Column('inserted', sa.Integer(), nullable=False),
    sa.Column('duplicates', sa.Integer(), nullable=False),
    sa.Column('imported_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_table('invoices',
    sa.Column('number', sa.String(length=40), nullable=False),
    sa.Column('sold_on', sa.Date(), nullable=False),
    sa.Column('discount_rate', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('tax_rate', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.PrimaryKeyConstraint('number')
    )
    op.create_index(op.f('ix_invoices_sold_on'), 'invoices', ['sold_on'], unique=False)
    op.create_table('invoice_reversals',
    sa.Column('invoice_number', sa.String(length=40), nullable=False),
    sa.Column('returned_on', sa.Date(), nullable=False),
    sa.Column('reason', sa.String(length=250), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['invoice_number'], ['invoices.number'], ),
    sa.PrimaryKeyConstraint('invoice_number')
    )
    op.create_index(op.f('ix_invoice_reversals_returned_on'), 'invoice_reversals', ['returned_on'], unique=False)
    op.create_table('purchase_orders',
    sa.Column('number', sa.String(length=40), nullable=False),
    sa.Column('supplier_code', sa.String(length=32), nullable=False),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('created_on', sa.Date(), nullable=False),
    sa.Column('expected_on', sa.Date(), nullable=False),
    sa.Column('ordered_on', sa.Date(), nullable=True),
    sa.CheckConstraint("status IN ('Draft','Pending','Approved','Ordered','Partially Received','Received','Cancelled')", name='purchase_order_status'),
    sa.ForeignKeyConstraint(['supplier_code'], ['suppliers.code'], ),
    sa.PrimaryKeyConstraint('number')
    )
    op.create_index(op.f('ix_purchase_orders_status'), 'purchase_orders', ['status'], unique=False)
    op.create_index(op.f('ix_purchase_orders_supplier_code'), 'purchase_orders', ['supplier_code'], unique=False)
    op.create_table('goods_receipts',
    sa.Column('order_number', sa.String(length=40), nullable=False),
    sa.Column('receipt_key', sa.String(length=32), nullable=False),
    sa.Column('payload_hash', sa.String(length=64), nullable=False),
    sa.Column('received_on', sa.Date(), nullable=False),
    sa.ForeignKeyConstraint(['order_number'], ['purchase_orders.number'], ),
    sa.PrimaryKeyConstraint('order_number', 'receipt_key')
    )
    op.create_table('purchase_order_events',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('order_number', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['order_number'], ['purchase_orders.number'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_purchase_order_events_order_number'), 'purchase_order_events', ['order_number'], unique=False)
    op.create_table('purchase_order_lines',
    sa.Column('order_number', sa.String(length=40), nullable=False),
    sa.Column('sku', sa.String(length=32), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('received', sa.Integer(), nullable=False),
    sa.Column('unit_cost', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.CheckConstraint('quantity > 0 AND received >= 0 AND received <= quantity AND unit_cost >= 0', name='purchase_line_values'),
    sa.ForeignKeyConstraint(['order_number'], ['purchase_orders.number'], ),
    sa.ForeignKeyConstraint(['sku'], ['medicines.sku'], ),
    sa.PrimaryKeyConstraint('order_number', 'sku')
    )
    op.create_table('goods_receipt_movements',
    sa.Column('movement_id', sa.BigInteger(), nullable=False),
    sa.Column('order_number', sa.String(length=40), nullable=False),
    sa.Column('receipt_key', sa.String(length=32), nullable=False),
    sa.ForeignKeyConstraint(['movement_id'], ['stock_movements.id'], ),
    sa.ForeignKeyConstraint(['order_number', 'receipt_key'], ['goods_receipts.order_number', 'goods_receipts.receipt_key'], ),
    sa.PrimaryKeyConstraint('movement_id')
    )
    op.create_table('historical_sale_costs',
    sa.Column('reference', sa.String(length=50), nullable=False),
    sa.Column('unit_cost', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('source', sa.String(length=150), nullable=False),
    sa.CheckConstraint('unit_cost >= 0', name='historical_sale_cost_nonnegative'),
    sa.ForeignKeyConstraint(['reference'], ['sale_records.reference'], ),
    sa.PrimaryKeyConstraint('reference')
    )
    op.create_table('invoice_allocations',
    sa.Column('reference', sa.String(length=50), nullable=False),
    sa.Column('invoice_number', sa.String(length=40), nullable=False),
    sa.Column('return_movement_id', sa.BigInteger(), nullable=True),
    sa.ForeignKeyConstraint(['return_movement_id'], ['stock_movements.id']),
    sa.UniqueConstraint('return_movement_id'),
    sa.Column('net', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('tax', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('unit_cost', sa.Numeric(precision=12, scale=2), nullable=True),
    sa.ForeignKeyConstraint(['invoice_number'], ['invoices.number'], ),
    sa.ForeignKeyConstraint(['reference'], ['sale_records.reference'], ),
    sa.PrimaryKeyConstraint('reference')
    )
    op.create_index(op.f('ix_invoice_allocations_invoice_number'), 'invoice_allocations', ['invoice_number'], unique=False)



def downgrade():
    op.execute("DO $guard$ BEGIN IF EXISTS (SELECT 1 FROM invoices) OR "
               "EXISTS (SELECT 1 FROM purchase_orders) OR EXISTS (SELECT 1 FROM import_runs) THEN "
               "RAISE EXCEPTION 'Day 4 records exist. Downgrade requires a reviewed archival migration.'; "
               "END IF; END $guard$")
    op.drop_constraint('movement_kind_supplier', 'stock_movements', type_='check')
    op.create_check_constraint(
        'movement_kind_supplier', 'stock_movements',
        "(kind = 'receipt' AND supplier_code IS NOT NULL) OR "
        "(kind IN ('sale','disposal') AND supplier_code IS NULL)",
    )

    op.drop_index(op.f('ix_invoice_allocations_invoice_number'), table_name='invoice_allocations')
    op.drop_table('invoice_allocations')
    op.drop_table('historical_sale_costs')
    op.drop_table('goods_receipt_movements')
    op.drop_table('purchase_order_lines')
    op.drop_index(op.f('ix_purchase_order_events_order_number'), table_name='purchase_order_events')
    op.drop_table('purchase_order_events')
    op.drop_table('goods_receipts')
    op.drop_index(op.f('ix_purchase_orders_supplier_code'), table_name='purchase_orders')
    op.drop_index(op.f('ix_purchase_orders_status'), table_name='purchase_orders')
    op.drop_table('purchase_orders')
    op.drop_index(op.f('ix_invoice_reversals_returned_on'), table_name='invoice_reversals')
    op.drop_table('invoice_reversals')
    op.drop_index(op.f('ix_invoices_sold_on'), table_name='invoices')
    op.drop_table('invoices')
    op.drop_table('import_runs')
    op.drop_table('imported_receipts')
