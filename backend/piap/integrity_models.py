"""Additive links for authenticated decisions and physical stock traceability."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from piap.models import Base


class OrderCreator(Base):
    __tablename__ = "purchase_order_creators"
    order_number: Mapped[str] = mapped_column(ForeignKey("purchase_orders.number"), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))


class PurchaseDecision(Base):
    __tablename__ = "purchase_decisions"
    order_number: Mapped[str] = mapped_column(ForeignKey("purchase_orders.number"), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    outcome: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str | None] = mapped_column(String(250))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (CheckConstraint("outcome IN ('Approved','Rejected') AND (outcome <> 'Rejected' OR reason IS NOT NULL)",
                                      name="purchase_decision_values"),)


class Quarantine(Base):
    __tablename__ = "return_quarantine"
    movement_id: Mapped[int] = mapped_column(ForeignKey("stock_movements.id"), primary_key=True)
    sale_movement_id: Mapped[int] = mapped_column(ForeignKey("stock_movements.id"))
    batch_number: Mapped[str] = mapped_column(ForeignKey("batches.batch_number"), index=True)
    invoice_number: Mapped[str] = mapped_column(ForeignKey("invoices.number"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    quantity: Mapped[int]
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    reason: Mapped[str] = mapped_column(String(250))
    condition: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), index=True)
    inspector_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_users.id"))
    inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inspection_note: Mapped[str | None] = mapped_column(String(250))
    disposition_id: Mapped[int | None] = mapped_column(ForeignKey("stock_movements.id"), unique=True)
    __table_args__ = (CheckConstraint("quantity > 0 AND condition IN ('sealed','opened','damaged','unknown') "
                                      "AND status IN ('Pending','Released','Disposed')",
                                      name="return_quarantine_values"),)


class CostLayer(Base):
    __tablename__ = "inventory_cost_layers"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    batch_number: Mapped[str] = mapped_column(ForeignKey("batches.batch_number"), index=True)
    origin_movement_id: Mapped[int | None] = mapped_column(ForeignKey("stock_movements.id"), unique=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    quantity: Mapped[int]
    available: Mapped[int]
    __table_args__ = (CheckConstraint("available >= 0 AND quantity > 0 AND available <= quantity AND "
                                      "(unit_cost IS NULL OR unit_cost >= 0)", name="inventory_cost_layer_values"),)


class LayerAllocation(Base):
    __tablename__ = "inventory_layer_allocations"
    movement_id: Mapped[int] = mapped_column(ForeignKey("stock_movements.id"), primary_key=True)
    layer_id: Mapped[int] = mapped_column(ForeignKey("inventory_cost_layers.id"), index=True)
