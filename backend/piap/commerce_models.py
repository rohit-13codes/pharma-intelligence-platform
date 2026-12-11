from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from piap.models import Base


class Invoice(Base):
    __tablename__ = "invoices"
    number: Mapped[str] = mapped_column(String(40), primary_key=True)
    sold_on: Mapped[date] = mapped_column(index=True)
    discount_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class InvoiceAllocation(Base):
    __tablename__ = "invoice_allocations"
    reference: Mapped[str] = mapped_column(ForeignKey("sale_records.reference"), primary_key=True)
    invoice_number: Mapped[str] = mapped_column(ForeignKey("invoices.number"), index=True)
    return_movement_id: Mapped[int | None] = mapped_column(ForeignKey("stock_movements.id"), unique=True)
    net: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))


class InvoiceReversal(Base):
    __tablename__ = "invoice_reversals"
    invoice_number: Mapped[str] = mapped_column(ForeignKey("invoices.number"), primary_key=True)
    returned_on: Mapped[date] = mapped_column(index=True)
    reason: Mapped[str] = mapped_column(String(250))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    number: Mapped[str] = mapped_column(String(40), primary_key=True)
    supplier_code: Mapped[str] = mapped_column(ForeignKey("suppliers.code"), index=True)
    status: Mapped[str] = mapped_column(String(24), index=True)
    created_on: Mapped[date]
    expected_on: Mapped[date]
    ordered_on: Mapped[date | None]
    __table_args__ = (
        CheckConstraint("status IN ('Draft','Pending','Approved','Ordered','Partially Received','Received','Cancelled','Rejected')",
                        name="purchase_order_status"),
    )


class PurchaseLine(Base):
    __tablename__ = "purchase_order_lines"
    order_number: Mapped[str] = mapped_column(ForeignKey("purchase_orders.number"), primary_key=True)
    sku: Mapped[str] = mapped_column(ForeignKey("medicines.sku"), primary_key=True)
    quantity: Mapped[int]
    received: Mapped[int]
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    __table_args__ = (
        CheckConstraint("quantity > 0 AND received >= 0 AND received <= quantity AND unit_cost >= 0",
                        name="purchase_line_values"),
    )


class PurchaseEvent(Base):
    __tablename__ = "purchase_order_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_number: Mapped[str] = mapped_column(ForeignKey("purchase_orders.number"), index=True)
    status: Mapped[str] = mapped_column(String(24))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"
    order_number: Mapped[str] = mapped_column(ForeignKey("purchase_orders.number"), primary_key=True)
    receipt_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    received_on: Mapped[date]


class GoodsReceiptMovement(Base):
    __tablename__ = "goods_receipt_movements"
    movement_id: Mapped[int] = mapped_column(ForeignKey("stock_movements.id"), primary_key=True)
    order_number: Mapped[str] = mapped_column(String(40))
    receipt_key: Mapped[str] = mapped_column(String(32))
    __table_args__ = (
        ForeignKeyConstraint(["order_number", "receipt_key"], ["goods_receipts.order_number", "goods_receipts.receipt_key"]),
    )


class HistoricalSaleCost(Base):
    __tablename__ = "historical_sale_costs"
    reference: Mapped[str] = mapped_column(ForeignKey("sale_records.reference"), primary_key=True)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    source: Mapped[str] = mapped_column(String(150))
    __table_args__ = (CheckConstraint("unit_cost >= 0", name="historical_sale_cost_nonnegative"),)


class ImportRun(Base):
    __tablename__ = "import_runs"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset: Mapped[str] = mapped_column(String(32))
    inserted: Mapped[int]
    duplicates: Mapped[int]
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ImportedReceipt(Base):
    __tablename__ = "imported_receipts"
    reference: Mapped[str] = mapped_column(String(50), primary_key=True)
    movement_id: Mapped[int] = mapped_column(ForeignKey("stock_movements.id"), unique=True)


class InvoiceReturn(Base):
    __tablename__ = "invoice_returns"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    invoice_number: Mapped[str] = mapped_column(ForeignKey("invoices.number"), index=True)
    return_key: Mapped[str] = mapped_column(String(32))
    payload_hash: Mapped[str] = mapped_column(String(64))
    returned_on: Mapped[date] = mapped_column(index=True)
    reason: Mapped[str] = mapped_column(String(250))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("invoice_number", "return_key", name="invoice_return_key"),)


class InvoiceReturnLine(Base):
    __tablename__ = "invoice_return_lines"
    return_id: Mapped[int] = mapped_column(ForeignKey("invoice_returns.id"), primary_key=True)
    reference: Mapped[str] = mapped_column(ForeignKey("invoice_allocations.reference"), primary_key=True, index=True)
    movement_id: Mapped[int] = mapped_column(ForeignKey("stock_movements.id"), unique=True)
    quantity: Mapped[int]
    net: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    __table_args__ = (CheckConstraint("quantity > 0 AND net >= 0 AND tax >= 0", name="invoice_return_line_values"),)



class SupplierLeadTime(Base):
    __tablename__ = "supplier_lead_times"
    supplier_code: Mapped[str] = mapped_column(ForeignKey("suppliers.code"), primary_key=True)
    days: Mapped[int]
    __table_args__ = (CheckConstraint("days BETWEEN 1 AND 365", name="supplier_lead_time_range"),)
