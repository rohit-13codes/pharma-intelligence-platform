from datetime import date, datetime, timedelta, timezone

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select, text

from piap.commerce_models import PurchaseLine, PurchaseOrder
from piap.finance import finance, period, retail_events, retail_totals, supplier_performance
from piap.intelligence_api import forecast_scopes, projected_increases
from piap.inventory_intelligence import inventory_snapshot, recommendations
from piap.operations import Database, inventory_query, today
from piap.operations_models import Batch, Medicine
from piap.report_pdf import pdf_report
from piap.retail_analytics import batch_costs
from piap.rolling_demand import saved_demand
from piap.tabular import spreadsheet
from piap.security import demand

router = APIRouter(prefix="/api/reports", tags=["Reports"])
Report = Literal["daily-sales", "monthly-sales", "inventory", "low-stock", "expiry",
                 "supplier-performance", "purchase-orders", "financial", "forecast", "recommendations"]
DATE_REPORTS = {"daily-sales", "monthly-sales", "supplier-performance", "purchase-orders", "financial"}


def headings(rows, empty_headers=()):
    if not rows:
        return [empty_headers]
    columns = list(rows[0])
    return [columns, *(tuple(row.get(key) for key in columns) for row in rows)]


def report_rows(session, report, start, end, sku=None):
    if report in {"daily-sales", "monthly-sales"}:
        events = retail_events()
        group = events.c.day if report == "daily-sales" else func.to_char(events.c.day, "YYYY-MM")
        rows = retail_totals(session, events, start, end, group)
        totals = retail_totals(session, events, start, end)
        return headings(rows, ("group", "revenue", "units")), list(totals.items())
    if report == "financial":
        values = finance(session, start, end)
        groups = [{"scope": scope, **row} for scope in ("monthly", "products", "categories")
                  for row in values[scope]]
        return headings(groups, ("scope", "group", "revenue")), list(values["summary"].items())
    if report == "supplier-performance":
        rows = supplier_performance(session, start, end)
        return headings(rows, ("code", "name", "receipt_lines")), [
            ("Receipt lines", sum(row["receipt_lines"] for row in rows)),
            ("Purchase expenditure", sum(row["spend"] for row in rows)),
        ]
    if report == "purchase-orders":
        stmt = (
            select(PurchaseOrder.number, PurchaseOrder.supplier_code, PurchaseOrder.status,
                   PurchaseOrder.created_on, PurchaseOrder.expected_on, PurchaseOrder.ordered_on,
                   PurchaseLine.sku, PurchaseLine.quantity, PurchaseLine.received, PurchaseLine.unit_cost,
                   (PurchaseLine.quantity * PurchaseLine.unit_cost).label("line_total"))
            .join(PurchaseLine, PurchaseLine.order_number == PurchaseOrder.number)
            .order_by(PurchaseOrder.created_on, PurchaseOrder.number, PurchaseLine.sku)
        )
        rows = session.execute(period(stmt, PurchaseOrder.created_on, start, end)).mappings().all()
        return headings(rows, ("number", "supplier_code", "status", "sku")), [
            ("Orders", len({row.number for row in rows})),
            ("Order line value including cancelled orders", sum(row.line_total for row in rows)),
        ]
    if report in {"inventory", "low-stock"}:
        stock = inventory_query(today())
        stmt = select(stock).order_by(stock.c.sku)
        if report == "low-stock":
            stmt = stmt.where(stock.c.active, stock.c.status.in_(("low", "out")))
        stock_rows = session.execute(stmt).mappings().all()
        rows = [{("catalog_replacement_value" if key == "valuation" else key): value
                 for key, value in row.items()} for row in stock_rows]
        return headings(rows, ("sku", "available")), [
            ("SKUs", len(rows)), ("Sellable units", sum(row.available for row in stock_rows)),
        ]
    if report == "expiry":
        costs = batch_costs()
        rows = session.execute(
            select(Batch.batch_number, Batch.sku, Medicine.name, Batch.expires_on, Batch.quantity,
                   costs.c.cost.label("unit_cost"))
            .join(Medicine, Medicine.sku == Batch.sku)
            .outerjoin(costs, costs.c.batch_number == Batch.batch_number)
            .where(Batch.quantity > 0, Batch.expires_on <= today() + timedelta(days=90))
            .order_by(Batch.expires_on, Batch.batch_number)
        ).mappings().all()
        return headings(rows, ("batch_number", "sku", "expires_on", "quantity")), [
            ("Units expired or expiring within 90 days", sum(row.quantity for row in rows)),
        ]
    if report == "recommendations":
        as_of, stock = inventory_snapshot(session)
        try:
            demand, _ = projected_increases(forecast_scopes(), as_of)
        except HTTPException:
            demand = []
        rows = [{key: value for key, value in row.items() if key != "id"}
                for row in [*recommendations(stock), *demand]]
        return headings(rows, ("sku", "name", "reason")), [("Recommendations", len(rows))]
    try:
        saved = saved_demand()
    except (OSError, ValueError):
        raise HTTPException(503, "The rolling-demand artifact could not be read") from None
    rows = []
    if not sku:
        rows.extend({"scope": scope["category"] or "Portfolio", "source": "Day 3 aggregate",
                     "history_end": scope["result"]["history_end"], "horizon": forecast["horizon"],
                     "model": forecast["model"], **point}
                    for scope in forecast_scopes() if scope["result"]
                    for forecast in scope["result"]["forecasts"] for point in forecast["points"])
    rolling = [(sku, saved["skus"].get(sku))] if sku else saved["scopes"].items()
    rows.extend({"scope": name or "Portfolio", "source": "Rolling origin", "history_end": forecast["history_end"],
                 "horizon": 30, "model": forecast["model"], **point}
                for name, forecast in rolling if forecast for point in forecast["points"])
    return headings(rows, ("scope", "source", "history_end", "horizon", "model", "date", "units")), [
        ("Forecast points", len(rows)),
    ]


@router.get("/{report}")
def download(report: Report, session: Database, request: Request, fmt: Literal["csv", "xlsx", "pdf"] = "csv",
             start: date | None = None, end: date | None = None,
             sku: Annotated[str | None, Query(pattern=r"^[A-Z0-9][A-Z0-9._-]{0,31}$")] = None):
    required = {
        "daily-sales": "finance.read", "monthly-sales": "finance.read", "financial": "finance.read",
        "inventory": "inventory.read", "low-stock": "inventory.read", "expiry": "inventory.read",
        "supplier-performance": "finance.read", "purchase-orders": "purchase.read",
        "forecast": "forecast.read", "recommendations": "forecast.read",
    }
    demand(request.state.principal, required[report])
    if report not in DATE_REPORTS and (start or end):
        raise HTTPException(422, "This report uses the current snapshot or saved forecast")
    if sku and report != "forecast":
        raise HTTPException(422, "The SKU filter is available on the forecast report")
    with session.begin():
        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        rows, totals = report_rows(session, report, start, end, sku)
    metadata = [
        ("PIAP report", report), ("Generated UTC", datetime.now(timezone.utc).isoformat()),
        ("Start date inclusive", start), ("End date inclusive", end), ("Currency", "USD"),
        ("Data notice", "PIAP demo may contain fictional synthetic data. For demonstration use."),
    ]
    if sku:
        metadata.append(("SKU", sku))
    if fmt == "pdf":
        return pdf_report(report, metadata, totals, rows)
    return spreadsheet(f"piap-{report}", fmt, [*metadata, *totals, (), *rows])
