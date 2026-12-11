"""Accrual-style retail summaries and physical inventory values in USD."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from sqlalchemy import Date, case, cast, func, literal, select, text, tuple_

from piap.commerce_models import (
    GoodsReceipt, GoodsReceiptMovement, HistoricalSaleCost, InvoiceAllocation, InvoiceReturn, InvoiceReturnLine, InvoiceReversal, PurchaseOrder, SupplierLeadTime,
)
from piap.integrity_models import CostLayer, LayerAllocation, Quarantine
from piap.operations import Database, encode, today
from piap.operations_models import Batch, Medicine, SaleRecord, StockMovement, Supplier
from piap.retail_analytics import batch_costs

router = APIRouter(prefix="/api/commerce", tags=["Financial analytics"])


def period(statement, column, start, end):
    if start and end and start > end:
        raise HTTPException(422, "Start date must be on or before end date")
    if start:
        statement = statement.where(column >= start)
    return statement.where(column <= end) if end else statement


def movement_date():
    return cast(func.timezone("UTC", StockMovement.occurred_at), Date)


def retail_events():
    costs = batch_costs()
    allocation = InvoiceAllocation
    attributable = case(
        (allocation.reference.is_not(None), allocation.unit_cost),
        (LayerAllocation.movement_id.is_not(None), CostLayer.unit_cost),
        else_=func.coalesce(HistoricalSaleCost.unit_cost, costs.c.cost),
    )
    sales = (
        select(SaleRecord.sold_on.label("day"), SaleRecord.sku, Medicine.category,
               SaleRecord.quantity.label("units"),
               func.coalesce(allocation.net, SaleRecord.quantity * SaleRecord.unit_price).label("net"),
               (SaleRecord.quantity * attributable).label("cost"),
               literal(False).label("returned"))
        .join(Medicine, SaleRecord.sku == Medicine.sku)
        .outerjoin(allocation, allocation.reference == SaleRecord.reference)
        .outerjoin(HistoricalSaleCost, HistoricalSaleCost.reference == SaleRecord.reference)
        .outerjoin(StockMovement, StockMovement.id == SaleRecord.movement_id)
        .outerjoin(costs, costs.c.batch_number == StockMovement.batch_number)
        .outerjoin(LayerAllocation, LayerAllocation.movement_id == StockMovement.id)
        .outerjoin(CostLayer, CostLayer.id == LayerAllocation.layer_id)
    )
    reversals = (
        select(InvoiceReversal.returned_on, SaleRecord.sku, Medicine.category, -SaleRecord.quantity,
               -allocation.net, -SaleRecord.quantity * allocation.unit_cost, literal(True))
        .select_from(InvoiceReversal)
        .join(allocation, allocation.invoice_number == InvoiceReversal.invoice_number)
        .join(SaleRecord, SaleRecord.reference == allocation.reference)
        .join(Medicine, Medicine.sku == SaleRecord.sku)
    )
    partial = (
        select(InvoiceReturn.returned_on, SaleRecord.sku, Medicine.category, -InvoiceReturnLine.quantity,
               -InvoiceReturnLine.net, -InvoiceReturnLine.quantity * allocation.unit_cost, literal(True))
        .join(InvoiceReturnLine, InvoiceReturnLine.return_id == InvoiceReturn.id)
        .join(allocation, allocation.reference == InvoiceReturnLine.reference)
        .join(SaleRecord, SaleRecord.reference == allocation.reference)
        .join(Medicine, Medicine.sku == SaleRecord.sku)
    )
    return sales.union_all(reversals, partial).subquery()


def retail_fields(rows):
    return [
        func.coalesce(func.sum(rows.net), 0).label("revenue"),
        func.coalesce(func.sum(rows.units), 0).label("units"),
        func.coalesce(func.sum(case((rows.returned, -rows.net), else_=0)), 0).label("returns"),
        func.coalesce(func.sum(rows.cost), 0).label("covered_cogs"),
        func.count().filter(rows.cost.is_(None)).label("unknown_cost_events"),
    ]


def costed_totals(row):
    cogs = row["covered_cogs"] if not row["unknown_cost_events"] else None
    profit = row["revenue"] - cogs if cogs is not None else None
    return {**row, "cogs": cogs, "gross_profit": profit,
            "gross_margin": round(100 * profit / row["revenue"], 2)
            if profit is not None and row["revenue"] > 0 else None}


def retail_totals(session, events, start=None, end=None, group=None):
    rows = events.c
    stmt = period(select(*retail_fields(rows)).select_from(events), rows.day, start, end)
    if group is not None:
        stmt = stmt.add_columns(group.label("group")).group_by(group).order_by(group)
    results = [costed_totals(row) for row in session.execute(stmt).mappings()]
    return results if group is not None else results[0]


def financial_retail_totals(session, start, end):
    rows = retail_events().c
    dimensions = {"month": func.to_char(rows.day, "YYYY-MM"), "sku": rows.sku, "category": rows.category}
    keys = [value.label(key) for key, value in dimensions.items()]
    groups = [tuple_(value) for value in dimensions.values()]
    stmt = period(select(*keys, *retail_fields(rows)).group_by(func.grouping_sets(tuple_(), *groups))
                  .order_by(*keys), rows.day, start, end)
    grouped = {key: [] for key in dimensions}
    summary = {}
    for row in session.execute(stmt).mappings():
        totals = costed_totals({key: value for key, value in row.items() if key not in dimensions})
        # Each grouping set populates at most one of the non-null dimensions.
        dimension = next((key for key in dimensions if row[key] is not None), None)
        if dimension is None:
            summary = totals
        else:
            grouped[dimension].append({**totals, "group": row[dimension]})
    return summary, grouped


def disposal_costs():
    known = batch_costs()
    unit_cost = case((Quarantine.disposition_id.is_not(None), Quarantine.unit_cost),
                     (LayerAllocation.movement_id.is_not(None), CostLayer.unit_cost),
                     else_=known.c.cost)
    return (
        select(movement_date().label("day"), Batch.expires_on, StockMovement.quantity,
               unit_cost.label("unit_cost"), StockMovement.kind)
        .join(Batch, Batch.batch_number == StockMovement.batch_number)
        .outerjoin(known, known.c.batch_number == Batch.batch_number)
        .outerjoin(LayerAllocation, LayerAllocation.movement_id == StockMovement.id)
        .outerjoin(CostLayer, CostLayer.id == LayerAllocation.layer_id)
        .outerjoin(Quarantine, Quarantine.disposition_id == StockMovement.id)
        .where(StockMovement.kind.in_(("disposal", "quar_dispose")))
    ).subquery()


def disposal_totals(disposals):
    return (func.coalesce(func.sum(disposals.c.quantity * disposals.c.unit_cost), 0).label("amount"),
            func.coalesce(func.sum(disposals.c.quantity).filter(disposals.c.unit_cost.is_(None)), 0).label("unknown"))


def inventory_value(session, start, end):
    layers = (
        select(CostLayer.batch_number, func.sum(CostLayer.available).label("units"),
               func.sum(CostLayer.available * CostLayer.unit_cost).label("value"),
               func.sum(CostLayer.available).filter(CostLayer.unit_cost.is_(None)).label("unknown"))
        .group_by(CostLayer.batch_number).subquery()
    )
    mismatch = Batch.quantity != func.coalesce(layers.c.units, 0)
    unknown = case((mismatch, Batch.quantity), else_=func.coalesce(layers.c.unknown, 0))
    available = session.execute(
        select(func.coalesce(func.sum(layers.c.value).filter(~mismatch), 0).label("amount"),
               func.coalesce(func.sum(unknown), 0).label("unknown"))
        .outerjoin(layers, layers.c.batch_number == Batch.batch_number)
        .where(Batch.quantity > 0)
    ).one()
    held = session.execute(
        select(func.coalesce(func.sum(Quarantine.quantity * Quarantine.unit_cost), 0).label("amount"),
               func.coalesce(func.sum(Quarantine.quantity).filter(Quarantine.unit_cost.is_(None)), 0).label("unknown"))
        .where(Quarantine.status == "Pending")
    ).one()
    disposals = disposal_costs()
    expense = select(*disposal_totals(disposals)).select_from(disposals)
    loss = session.execute(period(expense.where(disposals.c.day > disposals.c.expires_on),
                                  disposals.c.day, start, end)).one()
    return_loss = session.execute(period(expense.where(disposals.c.kind == "quar_dispose"),
                                         disposals.c.day, start, end)).one()
    return {
        "inventory_valuation": available.amount if not available.unknown else None,
        "inventory_unknown_cost_units": available.unknown,
        "quarantine_valuation": held.amount if not held.unknown else None,
        "quarantine_unknown_cost_units": held.unknown,
        "expiry_losses": loss.amount if not loss.unknown else None,
        "expiry_unknown_cost_units": loss.unknown,
        "quarantine_disposal_cost": return_loss.amount if not return_loss.unknown else None,
        "quarantine_disposal_unknown_cost_units": return_loss.unknown,
    }


def finance(session, start, end):
    day = movement_date()
    receipt_spend = period(
        select(func.coalesce(func.sum(StockMovement.quantity * StockMovement.unit_price), 0))
        .where(StockMovement.kind == "receipt"), day, start, end,
    )
    month = func.to_char(day, "YYYY-MM")
    spend = dict(session.execute(period(
        select(month, func.sum(StockMovement.quantity * StockMovement.unit_price))
        .where(StockMovement.kind == "receipt").group_by(month), day, start, end,
    )).all())
    disposals = disposal_costs()
    disposal_month = func.to_char(disposals.c.day, "YYYY-MM")
    expiry = {row.month: None if row.unknown else row.amount for row in session.execute(period(
        select(disposal_month.label("month"), *disposal_totals(disposals))
        .where(disposals.c.day > disposals.c.expires_on).group_by(disposal_month), disposals.c.day, start, end,
    ))}
    summary, grouped = financial_retail_totals(session, start, end)
    months = {row["group"]: row for row in grouped["month"]}
    monthly = []
    for key in sorted(months.keys() | spend.keys() | expiry.keys()):
        retail = months.get(key, {
            "group": key, "revenue": 0, "units": 0, "returns": 0, "covered_cogs": 0,
            "unknown_cost_events": 0, "cogs": 0, "gross_profit": 0, "gross_margin": None,
        })
        monthly.append({**retail, "purchase_expenditure": spend.get(key, 0), "expiry_losses": expiry.get(key, 0)})
    return {
        "currency": "USD", "start": start, "end": end, "inventory_as_of": today(),
        "summary": {**summary,
                    "purchase_expenditure": session.scalar(receipt_spend),
                    **inventory_value(session, start, end)},
        "monthly": monthly,
        "products": grouped["sku"],
        "categories": grouped["category"],
    }


def supplier_performance(session, start, end):
    day = movement_date()
    scheduled = StockMovement.expected_on.is_not(None)
    stmt = (
        select(Supplier.code, Supplier.name, SupplierLeadTime.days.label("configured_lead_days"),
               func.count(StockMovement.id).label("receipt_lines"),
               func.sum(StockMovement.quantity).label("units"),
               func.sum(StockMovement.quantity * StockMovement.unit_price).label("spend"),
               func.count().filter(scheduled).label("scheduled_lines"),
               func.count().filter(scheduled, day <= StockMovement.expected_on).label("on_time_lines"),
               func.round(func.avg(GoodsReceipt.received_on - PurchaseOrder.ordered_on), 2).label("mean_lead_days"),
               func.count(GoodsReceipt.receipt_key).label("lead_time_lines"))
        .outerjoin(SupplierLeadTime, SupplierLeadTime.supplier_code == Supplier.code)
        .join(StockMovement, StockMovement.supplier_code == Supplier.code)
        .outerjoin(GoodsReceiptMovement, GoodsReceiptMovement.movement_id == StockMovement.id)
        .outerjoin(GoodsReceipt, (GoodsReceipt.order_number == GoodsReceiptMovement.order_number)
                   & (GoodsReceipt.receipt_key == GoodsReceiptMovement.receipt_key))
        .outerjoin(PurchaseOrder, PurchaseOrder.number == GoodsReceipt.order_number)
        .where(StockMovement.kind == "receipt")
        .group_by(Supplier.code, Supplier.name, SupplierLeadTime.days).order_by(Supplier.code)
    )
    rows = session.execute(period(stmt, day, start, end)).mappings()
    return [{**row, "on_time_rate": round(Decimal(100) * row.on_time_lines / row.scheduled_lines, 2)
             if row.scheduled_lines else None} for row in rows]


@router.get("/financials")
def financials(session: Database, start: date | None = None, end: date | None = None):
    with session.begin():
        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        return encode(finance(session, start, end))


@router.get("/supplier-performance")
def supplier_summary(session: Database, start: date | None = None, end: date | None = None):
    return encode(supplier_performance(session, start, end))
