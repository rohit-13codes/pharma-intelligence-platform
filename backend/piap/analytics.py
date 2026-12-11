from datetime import date
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from piap.models import Market, MonthlySale, Product


class MarketOption(BaseModel):
    code: str
    name: str


class RevenuePoint(BaseModel):
    month: date
    revenue: Decimal


class TherapyRevenue(BaseModel):
    name: str
    revenue: Decimal


class ProductRevenue(BaseModel):
    sku: str
    name: str
    therapy: str
    units: int
    revenue: Decimal


class Dashboard(BaseModel):
    revenue: Decimal
    revenue_growth: float | None
    units: int
    active_products: int
    active_markets: int
    markets: list[MarketOption]
    trend: list[RevenuePoint]
    therapies: list[TherapyRevenue]
    products: list[ProductRevenue]


def shift_month(month: date, offset: int) -> date:
    year, zero_based_month = divmod(month.year * 12 + month.month - 1 + offset, 12)
    return date(year, zero_based_month + 1, 1)


def dashboard(session: Session, months: int, market: str | None) -> Dashboard:
    sale = MonthlySale
    markets = [MarketOption(code=code, name=name) for code, name in session.execute(
        select(Market.code, Market.name).order_by(Market.name)
    )]
    scope = () if market is None else (sale.market == market,)
    latest = session.scalar(select(func.max(sale.month)).where(*scope))
    result = Dashboard(revenue=Decimal("0"), revenue_growth=None, units=0,
                       active_products=0, active_markets=0, markets=markets,
                       trend=[], therapies=[], products=[])
    if latest is None:
        return result

    start = shift_month(latest, 1 - months)
    previous_start = shift_month(start, -months)
    current_scope = (*scope, sale.month.between(start, latest))
    monthly = dict(session.execute(select(sale.month, func.sum(sale.revenue))
                   .where(*current_scope).group_by(sale.month)).all())
    previous = session.scalar(select(func.sum(sale.revenue)).where(
        *scope, sale.month >= previous_start, sale.month < start
    ))
    result.trend = [
        RevenuePoint(month=month, revenue=monthly.get(month, Decimal("0")))
        for month in (shift_month(start, index) for index in range(months))
    ]
    result.revenue = sum(monthly.values(), Decimal("0"))
    if previous:
        result.revenue_growth = round(float((result.revenue / previous - 1) * 100), 2)

    result.units, result.active_products, result.active_markets = session.execute(
        select(func.coalesce(func.sum(sale.units), 0), func.count(func.distinct(sale.sku)),
               func.count(func.distinct(sale.market))).where(*current_scope, sale.units > 0)
    ).one()
    revenue = func.sum(sale.revenue)
    result.therapies = [
        TherapyRevenue(name=name, revenue=total) for name, total in session.execute(
            select(Product.therapy, revenue).join(sale).where(*current_scope)
            .group_by(Product.therapy).order_by(revenue.desc(), Product.therapy)
        )
    ]
    result.products = [
        ProductRevenue(sku=sku, name=name, therapy=therapy, units=units, revenue=total)
        for sku, name, therapy, units, total in session.execute(
            select(Product.sku, Product.name, Product.therapy, func.sum(sale.units), revenue)
            .join(sale).where(*current_scope).group_by(Product.sku)
            .order_by(revenue.desc(), Product.sku).limit(10)
        )
    ]
    return result
