"""Retail analytics. Commercial monthly aggregates are a separate source."""

from datetime import date, datetime, timezone
from decimal import Decimal

import numpy as np
import pandas as pd
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from piap.commerce_models import HistoricalSaleCost, InvoiceAllocation
from piap.integrity_models import CostLayer, LayerAllocation
from piap.operations_models import Medicine, SaleRecord, StockMovement


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


def batch_costs():
    """Only batches with a single observed receipt price have attributable cost."""
    return (
        select(StockMovement.batch_number, func.min(StockMovement.unit_price).label("cost"))
        .where(StockMovement.kind == "receipt")
        .group_by(StockMovement.batch_number)
        .having(func.min(StockMovement.unit_price) == func.max(StockMovement.unit_price))
        .subquery()
    )


def daily_sales(session: Session, cutoff: date) -> pd.DataFrame:
    stmt = (
        select(SaleRecord.sold_on, SaleRecord.sku, Medicine.category,
               func.sum(SaleRecord.quantity).label("units"))
        .join(Medicine, Medicine.sku == SaleRecord.sku)
        .where(SaleRecord.sold_on <= cutoff)
        .group_by(SaleRecord.sold_on, SaleRecord.sku, Medicine.category)
    )
    return pd.read_sql(stmt, session.connection(), parse_dates=["sold_on"])


def sales_lines(session: Session, cutoff: date, start: date | None = None,
                category: str | None = None, sku: str | None = None) -> pd.DataFrame:
    cost = batch_costs()
    actual = case((InvoiceAllocation.reference.is_not(None), InvoiceAllocation.unit_cost),
                  (LayerAllocation.movement_id.is_not(None), CostLayer.unit_cost),
                  else_=func.coalesce(HistoricalSaleCost.unit_cost, cost.c.cost))
    stmt = (
        select(SaleRecord.reference, SaleRecord.sold_on, SaleRecord.sku, Medicine.name,
               Medicine.category, SaleRecord.quantity, SaleRecord.unit_price, actual.label("cost"))
        .join(Medicine, Medicine.sku == SaleRecord.sku)
        .outerjoin(StockMovement, and_(StockMovement.id == SaleRecord.movement_id,
                                      StockMovement.sku == SaleRecord.sku,
                                      StockMovement.quantity == SaleRecord.quantity,
                                      StockMovement.kind == "sale"))
        .outerjoin(cost, cost.c.batch_number == StockMovement.batch_number)
        .outerjoin(InvoiceAllocation, InvoiceAllocation.reference == SaleRecord.reference)
        .outerjoin(HistoricalSaleCost, HistoricalSaleCost.reference == SaleRecord.reference)
        .outerjoin(LayerAllocation, LayerAllocation.movement_id == StockMovement.id)
        .outerjoin(CostLayer, CostLayer.id == LayerAllocation.layer_id)
        .where(SaleRecord.sold_on <= cutoff)
    )
    if start is not None:
        stmt = stmt.where(SaleRecord.sold_on >= start)
    if category:
        stmt = stmt.where(Medicine.category == category)
    if sku:
        stmt = stmt.where(SaleRecord.sku == sku)
    return pd.read_sql(stmt, session.connection(), parse_dates=["sold_on"], coerce_float=False)


def summarize_sales(frame: pd.DataFrame) -> dict:
    known = frame[frame["cost"].notna()]
    revenue = sum(frame["revenue"], Decimal(0))
    covered = sum(known["revenue"], Decimal(0))
    gross_profit = covered - sum(known["cost"] * known["quantity"], Decimal(0))
    return {
        "revenue": str(revenue),
        "units": int(frame["quantity"].sum()),
        "lines": len(frame),
        "costed_lines": len(known),
        "costed_revenue": str(covered),
        "known_gross_profit": str(gross_profit) if len(known) else None,
        "known_margin_pct": round(float(100 * gross_profit / covered), 2) if covered else None,
    }


def growth(current: Decimal, prior: Decimal | None) -> float | None:
    return round(float(100 * (current / prior - 1)), 2) if prior else None


def retail_report(session: Session, months: int, category: str | None, sku: str | None) -> dict:
    # Exclude the current UTC calendar month so growth compares complete periods.
    end = pd.Period(utc_today(), freq="M") - 1
    start = end - months + 1
    comparison_start = min((start - 12).start_time, pd.Timestamp(start.year - 1, 1, 1))
    first_sale = session.scalar(select(func.min(SaleRecord.sold_on)))
    first_month = pd.Period(first_sale, freq="M") if first_sale else None
    first_full_month = first_month
    if first_sale and first_sale.day != 1:
        first_full_month += 1
    frame = sales_lines(session, end.end_time.date(), comparison_start.date(), category, sku)
    frame["revenue"] = frame["quantity"] * frame["unit_price"]
    frame["month"] = frame["sold_on"].dt.to_period("M")
    selected = frame[frame["month"].between(start, end)]
    monthly = frame.groupby("month")["revenue"].sum().to_dict()
    units = frame.groupby("month")["quantity"].sum().to_dict()

    def previous(month):
        if first_full_month is None or month < first_full_month:
            return None
        return monthly.get(month, Decimal(0))

    trend = []
    for month in pd.period_range(start, end, freq="M"):
        revenue = monthly.get(month, Decimal(0))
        comparable = first_full_month is not None and month >= first_full_month
        trend.append({
            "period": str(month), "revenue": str(revenue), "units": int(units.get(month, 0)),
            "mom_pct": growth(revenue, previous(month - 1)) if comparable else None,
            "yoy_pct": growth(revenue, previous(month - 12)) if comparable else None,
        })

    years = []
    for year in range(start.year, end.year + 1):
        january = pd.Period(f"{year}-01", freq="M")
        december = january + 11
        if first_full_month is None or january < first_full_month or december > end:
            continue
        revenue = sum((monthly.get(january + offset, Decimal(0)) for offset in range(12)), Decimal(0))
        prior = None
        if january - 12 >= first_full_month:
            prior = sum((monthly.get(january - offset, Decimal(0)) for offset in range(1, 13)), Decimal(0))
        years.append({"period": str(year), "revenue": str(revenue), "yoy_pct": growth(revenue, prior)})

    categories = [{"category": str(key), **summarize_sales(group)}
                  for key, group in selected.groupby("category", sort=True)]
    catalog = select(Medicine.sku, Medicine.name, Medicine.category).where(Medicine.active)
    if category:
        catalog = catalog.where(Medicine.category == category)
    if sku:
        catalog = catalog.where(Medicine.sku == sku)
    totals = selected.groupby("sku", sort=False).agg(units=("quantity", "sum"), revenue=("revenue", "sum"))
    ranking = {row.sku: {"sku": row.sku, "name": row.name, "units": 0, "revenue": "0"}
               for row in session.execute(catalog)}
    names = selected.drop_duplicates("sku").set_index("sku")["name"]
    for key, row in totals.iterrows():
        ranking[key] = {"sku": key, "name": names[key], "units": int(row.units), "revenue": str(row.revenue)}
    return {
        "start": str(start), "end": str(end), "first_full_month": str(first_full_month) if first_full_month else None,
        "totals": summarize_sales(selected), "trend": trend, "yearly": years, "categories": categories,
        "top": sorted((row for row in ranking.values() if row["units"]),
                      key=lambda row: (-row["units"], row["sku"]))[:10],
        "slow": sorted(ranking.values(), key=lambda row: (row["units"], row["sku"]))[:10],
    }


def describe(values: pd.Series) -> dict:
    if values.empty:
        return {}
    return {key: float(value) for key, value in values.astype(float).describe().items()
            if np.isfinite(value)}


def iqr_outliers(values: pd.Series) -> tuple[int, float | None, float | None]:
    if values.empty:
        return 0, None, None
    q1, q3 = np.quantile(values, [0.25, 0.75])
    lower, upper = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    return int(((values < lower) | (values > upper)).sum()), float(lower), float(upper)


def eda(session: Session, category: str | None) -> dict:
    cutoff = utc_today()
    frame = sales_lines(session, cutoff, category=category)
    quantity = frame["quantity"].astype(float)
    price = frame["unit_price"].astype(float)
    quantity_outliers, lower, upper = iqr_outliers(quantity)
    daily = frame.groupby("sold_on")["quantity"].sum()
    if not daily.empty:
        calendar_start = session.scalar(select(func.min(SaleRecord.sold_on)))
        daily = daily.reindex(pd.date_range(calendar_start, cutoff), fill_value=0)
    # Exclude the current day, which can still be accumulating sales.
    complete = daily[daily.index < pd.Timestamp(cutoff)]
    price_outliers, price_lower, price_upper = iqr_outliers(price)
    daily_outliers, daily_lower, daily_upper = iqr_outliers(complete)
    seasonality = []
    for dimension, groups in (
        ("weekday", complete.groupby(complete.index.day_of_week) if len(complete) else []),
        ("month", complete.groupby(complete.index.month) if len(complete) else []),
    ):
        seasonality.extend({
            "dimension": dimension, "period": int(key), "days": len(values),
            "mean_units": round(float(values.mean()), 2),
        } for key, values in groups)
    return {
        "lines": len(frame), "missing": {key: int(value) for key, value in frame.isna().sum().items()},
        "duplicate_references": int(frame["reference"].duplicated().sum()),
        "matching_sale_attributes": int(frame.duplicated(
            subset=["sold_on", "sku", "quantity", "unit_price"]).sum()),
        "quantity_outliers": quantity_outliers,
        "quantity_iqr_lower": lower,
        "quantity_iqr_upper": upper,
        "price_outliers": price_outliers,
        "price_iqr_lower": price_lower,
        "price_iqr_upper": price_upper,
        "daily_outliers": daily_outliers,
        "daily_iqr_lower": daily_lower,
        "daily_iqr_upper": daily_upper,
        "quantity_summary": describe(quantity), "price_summary": describe(price),
        "daily_units_summary": describe(complete), "seasonality": seasonality,
        "zero_sales_days": int((complete == 0).sum()),
        "sales_start": str(complete.index.min().date()) if len(complete) else None,
        "sales_end": str(complete.index.max().date()) if len(complete) else None,
    }
