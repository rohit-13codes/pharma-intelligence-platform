from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Numeric, String, UniqueConstraint, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from piap.models import Base


class Medicine(Base):
    __tablename__ = "medicines"
    __table_args__ = (
        CheckConstraint("purchase_price >= 0 AND selling_price >= 0 AND reorder_level >= 0",
                        name="medicine_nonnegative"),
    )

    sku: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    generic_name: Mapped[str] = mapped_column(String(100))
    brand: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(80), index=True)
    manufacturer: Mapped[str] = mapped_column(String(100))
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    reorder_level: Mapped[int]
    active: Mapped[bool] = mapped_column(server_default=text("true"))


class Supplier(Base):
    __tablename__ = "suppliers"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    contact_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str] = mapped_column(String(40))
    address: Mapped[str] = mapped_column(String(200))


class SupplierMedicine(Base):
    __tablename__ = "supplier_medicines"

    supplier_code: Mapped[str] = mapped_column(ForeignKey("suppliers.code"), primary_key=True)
    sku: Mapped[str] = mapped_column(ForeignKey("medicines.sku"), primary_key=True)


class Batch(Base):
    __tablename__ = "batches"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="batch_nonnegative"),
        CheckConstraint("manufactured_on < expires_on", name="batch_date_order"),
        UniqueConstraint("batch_number", "sku", name="batch_number_sku"),
        Index("ix_batches_fefo", "sku", "expires_on", "batch_number"),
        Index("ix_batches_expiry", "expires_on"),
    )

    batch_number: Mapped[str] = mapped_column(String(40), primary_key=True)
    sku: Mapped[str] = mapped_column(ForeignKey("medicines.sku"))
    manufactured_on: Mapped[date]
    expires_on: Mapped[date]
    quantity: Mapped[int] = mapped_column(server_default=text("0"))


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND unit_price >= 0", name="movement_values"),
        CheckConstraint(
            "(kind = 'receipt' AND supplier_code IS NOT NULL) OR "
            "(kind IN ('sale','disposal','return','release','quar_dispose') AND supplier_code IS NULL)",
            name="movement_kind_supplier",
        ),
        CheckConstraint("expected_on IS NULL OR kind = 'receipt'", name="movement_expected_receipt"),
        ForeignKeyConstraint(["batch_number", "sku"], ["batches.batch_number", "batches.sku"]),
        ForeignKeyConstraint(["supplier_code", "sku"], ["supplier_medicines.supplier_code", "supplier_medicines.sku"]),
        Index("ix_stock_movements_batch_kind", "batch_number", "kind"),
        Index("ix_stock_movements_sku_id", "sku", "id"),
        Index("ix_stock_movements_supplier_id", "supplier_code", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    batch_number: Mapped[str] = mapped_column(String(40))
    sku: Mapped[str] = mapped_column(String(32))
    supplier_code: Mapped[str | None] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(12))
    quantity: Mapped[int]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expected_on: Mapped[date | None]


class SaleRecord(Base):
    __tablename__ = "sale_records"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND unit_price >= 0", name="sale_record_values"),
        Index("ix_sale_records_date", "sold_on"),
        Index("ix_sale_records_sku_date", "sku", "sold_on"),
    )

    reference: Mapped[str] = mapped_column(String(50), primary_key=True)
    sku: Mapped[str] = mapped_column(ForeignKey("medicines.sku"))
    sold_on: Mapped[date]
    quantity: Mapped[int]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    movement_id: Mapped[int | None] = mapped_column(ForeignKey("stock_movements.id"), unique=True)
