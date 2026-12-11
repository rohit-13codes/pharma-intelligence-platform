from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "products"

    sku: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    therapy: Mapped[str] = mapped_column(String(60))


class Market(Base):
    __tablename__ = "markets"

    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)


class MonthlySale(Base):
    __tablename__ = "monthly_sales"
    __table_args__ = (
        CheckConstraint("EXTRACT(DAY FROM month) = 1", name="sale_month_start"),
        CheckConstraint("units >= 0 AND revenue >= 0", name="sale_nonnegative"),
    )

    month: Mapped[date] = mapped_column(Date, primary_key=True)
    sku: Mapped[str] = mapped_column(ForeignKey("products.sku"), primary_key=True)
    market: Mapped[str] = mapped_column(ForeignKey("markets.code"), primary_key=True)
    units: Mapped[int] = mapped_column(Integer)
    revenue: Mapped[Decimal] = mapped_column(Numeric(14, 2))
