"""Single-location inventory diagnostics and explainable decision rules."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from math import ceil, sqrt

import numpy as np
from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.orm import Session

from piap.commerce_models import PurchaseLine, PurchaseOrder, SupplierLeadTime
from piap.integrity_models import CostLayer, LayerAllocation, Quarantine
from piap.operations_models import Batch, Medicine, SaleRecord, StockMovement, SupplierMedicine
from piap.retail_analytics import batch_costs, utc_today

LOOKBACK = 90
LEAD_DAYS = 14
REVIEW_DAYS = 30
SERVICE_Z = 1.645


def abc_classes(annual_revenue: dict[str, Decimal]) -> dict[str, str]:
    total = sum(annual_revenue.values())
    cumulative = Decimal(0)
    classes = {}
    for sku, revenue in sorted(annual_revenue.items(), key=lambda row: (-row[1], row[0])):
        prior_share = cumulative / total if total else Decimal(1)
        classes[sku] = "A" if revenue and prior_share < Decimal("0.8") else (
            "B" if revenue and prior_share < Decimal("0.95") else "C")
        cumulative += revenue
    return classes


def stock_policy(daily_units: np.ndarray, eligible: int, lead_days: int = LEAD_DAYS) -> dict:
    average = float(daily_units.mean())
    deviation = float(daily_units.std(ddof=1))
    variation = deviation / average if average else None
    safety = ceil(SERVICE_Z * deviation * sqrt(lead_days))
    reorder = ceil(lead_days * average + safety)
    target = ceil((lead_days + REVIEW_DAYS) * average + safety)
    return {
        "daily_units": average, "daily_stddev": deviation, "demand_cv": variation,
        "xyz": None if variation is None else "X" if variation <= 0.5 else "Y" if variation <= 1 else "Z",
        "safety_stock": safety, "reorder_point": reorder, "order_target": target,
        "purchase_units": max(0, target - eligible) if average and eligible <= reorder else 0,
        "days_cover": eligible / average if average else None,
    }


def ledger_turnover(stock_now: int, movements: list, as_of: date) -> tuple[float | None, float]:
    """Reconstruct daily closing physical units from the current batch snapshot."""
    start = as_of - timedelta(days=LOOKBACK)
    opening = stock_now - sum(row.delta for row in movements)
    unit_days = opening * LOOKBACK
    sold = 0
    for row in movements:
        if start <= row.day < as_of:
            unit_days += row.delta * (as_of - row.day).days
            sold += row.sold
    average = unit_days / LOOKBACK
    return (round(sold / average, 4) if average > 0 else None), average


def inventory_snapshot(session: Session, fallback_lead_days: int = LEAD_DAYS) -> tuple[date, list[dict]]:
    as_of = utc_today()
    window_start = as_of - timedelta(days=LOOKBACK)
    annual_start = as_of - timedelta(days=365)
    medicines = list(session.scalars(select(Medicine).where(Medicine.active).order_by(Medicine.sku)))
    if not medicines:
        return as_of, []
    units_by_sku = defaultdict(lambda: np.zeros(LOOKBACK))
    annual_revenue = {item.sku: Decimal(0) for item in medicines}
    sales = (
        select(SaleRecord.sku, SaleRecord.sold_on, func.sum(SaleRecord.quantity).label("units"),
               func.sum(SaleRecord.quantity * SaleRecord.unit_price).label("revenue"))
        .join(Medicine, Medicine.sku == SaleRecord.sku)
        .where(Medicine.active, SaleRecord.sold_on >= annual_start, SaleRecord.sold_on < as_of)
        .group_by(SaleRecord.sku, SaleRecord.sold_on)
    )
    for row in session.execute(sales):
        annual_revenue[row.sku] += row.revenue
        if row.sold_on >= window_start:
            units_by_sku[row.sku][(row.sold_on - window_start).days] = row.units
    abc = abc_classes(annual_revenue)

    lots = defaultdict(list)
    for batch in session.scalars(select(Batch).where(Batch.quantity > 0)):
        lots[batch.sku].append(batch)

    movements = defaultdict(list)
    day = cast(func.timezone("UTC", StockMovement.occurred_at), Date)
    delta = case(
        (StockMovement.kind.in_(("receipt", "release")), StockMovement.quantity),
        ((StockMovement.kind == "return") & Quarantine.movement_id.is_(None), StockMovement.quantity),
        (StockMovement.kind.in_(("sale", "disposal")), -StockMovement.quantity),
        else_=0,
    )
    sold = case((StockMovement.kind == "sale", StockMovement.quantity), else_=0)
    movement_stmt = (
        select(StockMovement.sku, day.label("day"), func.sum(delta).label("delta"),
               func.sum(sold).label("sold"))
        .outerjoin(Quarantine, Quarantine.movement_id == StockMovement.id)
        .where(day >= window_start)
        .group_by(StockMovement.sku, day)
    )
    for row in session.execute(movement_stmt):
        movements[row.sku].append(row)

    cost = batch_costs()
    disposed_cost = case((Quarantine.disposition_id.is_not(None), Quarantine.unit_cost),
                         (LayerAllocation.movement_id.is_not(None), CostLayer.unit_cost),
                         else_=cost.c.cost)
    expired_disposals = defaultdict(lambda: {"units": 0, "costed_units": 0, "loss": Decimal(0)})
    for row in session.execute(
        select(StockMovement.sku, StockMovement.quantity, disposed_cost.label("cost"))
        .join(Batch, Batch.batch_number == StockMovement.batch_number)
        .outerjoin(cost, cost.c.batch_number == StockMovement.batch_number)
        .outerjoin(LayerAllocation, LayerAllocation.movement_id == StockMovement.id)
        .outerjoin(CostLayer, CostLayer.id == LayerAllocation.layer_id)
        .outerjoin(Quarantine, Quarantine.disposition_id == StockMovement.id)
        .where(StockMovement.kind.in_(("disposal", "quar_dispose")), day > Batch.expires_on,
               day >= annual_start, day < as_of)
    ):
        aggregate = expired_disposals[row.sku]
        aggregate["units"] += row.quantity
        if row.cost is not None:
            aggregate["costed_units"] += row.quantity
            aggregate["loss"] += row.quantity * row.cost

    supplier_days = dict(session.execute(
        select(SupplierMedicine.sku, func.min(SupplierLeadTime.days))
        .join(SupplierLeadTime, SupplierLeadTime.supplier_code == SupplierMedicine.supplier_code)
        .group_by(SupplierMedicine.sku)
    ).all())
    inbound = defaultdict(list)
    for receipt in session.execute(
        select(PurchaseLine.sku, PurchaseOrder.expected_on, (PurchaseLine.quantity - PurchaseLine.received).label("units"))
        .join(PurchaseOrder, PurchaseOrder.number == PurchaseLine.order_number)
        .where(PurchaseOrder.status.in_(("Ordered", "Partially Received")),
               PurchaseOrder.expected_on >= as_of, PurchaseLine.quantity > PurchaseLine.received)
    ):
        inbound[receipt.sku].append(receipt)

    rows = []
    demand_coverage_start = session.scalar(select(func.min(SaleRecord.sold_on)))
    demand_covered = demand_coverage_start is not None and demand_coverage_start <= window_start
    for item in medicines:
        stock = lots[item.sku]
        expired = sum(b.quantity for b in stock if b.expires_on < as_of)
        near_expiry = sum(b.quantity for b in stock if as_of <= b.expires_on <= as_of + timedelta(days=30))
        eligible = sum(b.quantity for b in stock if b.expires_on >= as_of)
        demand = units_by_sku[item.sku]
        lead_days = supplier_days.get(item.sku, fallback_lead_days)
        inbound_units = sum(row.units for row in inbound[item.sku]
                            if row.expected_on <= as_of + timedelta(days=lead_days))
        position = eligible + inbound_units
        policy = stock_policy(demand, position, lead_days) if demand_covered else dict.fromkeys(
            ("daily_units", "daily_stddev", "demand_cv", "xyz", "safety_stock",
             "reorder_point", "order_target", "purchase_units", "days_cover"))
        if demand_covered and policy["daily_units"]:
            policy["days_cover"] = eligible / policy["daily_units"]
        turnover, average_stock = ledger_turnover(eligible + expired, movements[item.sku], as_of)
        disposal = expired_disposals[item.sku]
        rows.append({
            "sku": item.sku, "name": item.name, "category": item.category, "abc": abc[item.sku],
            "revenue_365d": str(annual_revenue[item.sku]), "eligible": eligible, "expired": expired,
            "lead_days": lead_days, "inbound_units": inbound_units, "inventory_position": position,
            "near_expiry": near_expiry, "expired_replacement_value": str(expired * item.purchase_price),
            "expired_disposed_units": disposal["units"], "costed_disposed_units": disposal["costed_units"],
            "expired_disposal_cost": str(disposal["loss"]) if disposal["costed_units"] else None,
            "turnover_90d": turnover, "average_physical_90d": round(average_stock, 2),
            "shortage": bool(demand_covered and policy["daily_units"] > 0 and
                             eligible < lead_days * policy["daily_units"]),
            "excess": bool(demand_covered and policy["daily_units"] > 0 and eligible > policy["order_target"]),
            "dead_stock": bool(demand_covered and eligible and not demand.any()),
            **policy,
        })
    return as_of, rows


def recommendations(rows: list[dict]) -> list[dict]:
    result = []
    for row in rows:
        def add(kind, priority, reason, calculation, limitations, purchase_units=None):
            result.append({
                "id": f'{row["sku"]}/{kind}', "sku": row["sku"], "name": row["name"],
                "category": row["category"], "kind": kind, "priority": priority,
                "reason": reason, "calculation": calculation, "limitations": limitations,
                "purchase_units": purchase_units,
            })

        lead_days = row.get("lead_days", LEAD_DAYS)
        inbound_units = row.get("inbound_units", 0)
        position = row.get("inventory_position", row["eligible"])
        if row["purchase_units"]:
            add("Replenishment", "High" if row["shortage"] else "Medium",
                "Inventory position is at or below the reorder point.",
                f'{row["eligible"]} sellable + {inbound_units} expected inbound = {position} inventory position. '
                f'Order {row["order_target"]} target − {position} position = {row["purchase_units"]} units.',
                f'Uses {lead_days} lead days and a {REVIEW_DAYS}-day review cycle. '
                "Review overdue orders and lot expiries separately.",
                row["purchase_units"])
        if row["shortage"]:
            add("Shortage", "High", "Estimated demand during lead time exceeds stock.",
                f'{row["days_cover"]:.1f} days of cover vs {lead_days} assumed lead days.',
                "Uses trailing sales and can understate demand when stockouts suppress sales.")
        if row["excess"]:
            add("Excess stock", "Medium", "Sellable stock exceeds the order-up-to target.",
                f'{row["eligible"]} on hand − {row["order_target"]} target = '
                f'{row["eligible"] - row["order_target"]} excess units.',
                "Threshold uses observed demand and assumed lead and review times.")
        if row["dead_stock"]:
            add("Dead stock", "Medium", "Sellable stock has no recorded demand in the lookback.",
                f'{row["eligible"]} sellable units and 0 units sold over {LOOKBACK} complete days.',
                "Review new items, temporarily unavailable items and unrecorded demand.")
        if row["near_expiry"]:
            add("Near expiry", "High", "Review lots due to expire soon.",
                f'{row["near_expiry"]} stocked units expire within 30 days.',
                "This is gross exposure. Future sales and disposals can change the remaining quantity.")
    return result
