"""Read-only Day 3 APIs backed by PostgreSQL and offline forecast results."""

import json
from collections import Counter
from datetime import date
from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Literal
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, text

from piap.db import ROOT, SessionLocal, settings
from piap.intelligence_schemas import DataQuality, ForecastReport, InsightsReport, InventoryReport, RetailReport
from piap.inventory_intelligence import LEAD_DAYS, inventory_snapshot, recommendations
from piap.operations_models import Medicine
from piap.retail_analytics import eda, retail_report, utc_today

router = APIRouter(prefix="/api/intelligence", tags=["intelligence"])
Category = Annotated[str | None, Query(min_length=1, max_length=80)]
Search = Annotated[str, Query(max_length=100)]
Page = Annotated[int, Query(ge=1)]
SIZE = 20
KINDS = ("Replenishment", "Shortage", "Excess stock", "Dead stock", "Near expiry", "Demand increase")


def read_snapshot(session):
    session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))


@router.get("/categories", response_model=list[str])
def categories():
    with SessionLocal() as session:
        return list(session.scalars(select(Medicine.category).distinct().order_by(Medicine.category)))


@router.get("/analytics", response_model=RetailReport)
def analytics(
    months: Annotated[int, Query(ge=1, le=24)] = 12, category: Category = None,
    sku: Annotated[str | None, Query(min_length=1, max_length=32)] = None,
):
    with SessionLocal() as session, session.begin():
        read_snapshot(session)
        return retail_report(session, months, category, sku)


@router.get("/quality", response_model=DataQuality)
def quality(category: Category = None):
    with SessionLocal() as session, session.begin():
        read_snapshot(session)
        return eda(session, category)


@lru_cache(maxsize=2)
def read_forecasts(path, modified_ns, size):
    with ZipFile(path) as archive:
        payload = json.loads(archive.read("report.json"))
    if payload.get("schema") != 1 or not isinstance(payload.get("scopes"), list):
        raise ValueError("Unsupported forecast artifact schema")
    return payload["scopes"]


def forecast_scopes():
    path = settings.forecast_artifact or ROOT / ".local" / "day3-forecasts.zip"
    try:
        stat = path.stat()
        return read_forecasts(path, stat.st_mtime_ns, stat.st_size)
    except FileNotFoundError:
        return []
    except (OSError, BadZipFile, KeyError, ValueError):
        raise HTTPException(503, "The saved forecast artifact could not be read.") from None


def forecast_age(result, as_of):
    return (as_of - date.fromisoformat(result["history_end"])).days


@router.get("/forecasts", response_model=ForecastReport)
def forecasts(category: Category = None):
    scopes = forecast_scopes()
    result = next((row["result"] for row in scopes if row["category"] == category), None)
    return {
        "category": category, "categories": [row["category"] for row in scopes if row["category"] is not None],
        "result": result, "days_since_history": forecast_age(result, utc_today()) if result else None,
    }


def matches(row, category, query):
    return (not category or category == row["category"]) and (
        query in (row["sku"] or "").casefold() or query in row["name"].casefold())


def page_rows(rows, page):
    start = (page - 1) * SIZE
    return {"items": rows[start:start + SIZE], "total": len(rows), "page": page, "size": SIZE}


@router.get("/inventory", response_model=InventoryReport)
def inventory(
    category: Category = None, q: Search = "", page: Page = 1,
    status: Literal["all", "shortage", "excess", "dead_stock", "near_expiry", "expired"] = "all",
    abc: Literal["A", "B", "C"] | None = None,
    xyz: Literal["X", "Y", "Z", "unclassified"] | None = None,
):
    with SessionLocal() as session, session.begin():
        read_snapshot(session)
        as_of, rows = inventory_snapshot(session)
    selected = [row for row in rows if matches(row, category, q.strip().casefold())
                and (abc is None or abc == row["abc"])
                and (xyz is None or xyz == (row["xyz"] or "unclassified"))]
    counts = {key: sum(bool(row[key]) for row in selected)
              for key in ("shortage", "excess", "dead_stock", "near_expiry", "expired")}
    costs = [Decimal(row["expired_disposal_cost"]) for row in selected if row["expired_disposal_cost"] is not None]
    return {
        "as_of": as_of, **page_rows([row for row in selected if status == "all" or row[status]], page),
        "counts": counts,
        "expired_replacement_value": str(sum((Decimal(row["expired_replacement_value"]) for row in selected), Decimal(0))),
        "expired_disposal_cost": str(sum(costs)) if costs else None,
        "expired_disposed_units": sum(row["expired_disposed_units"] for row in selected),
        "costed_disposed_units": sum(row["costed_disposed_units"] for row in selected),
    }


def projected_increases(scopes, as_of):
    rows = []
    current = False
    for scope in scopes:
        result = scope["result"]
        if not result or forecast_age(result, as_of) != 1:
            continue
        current = True
        category = scope["category"]
        if category is None:
            continue
        forecast = next(row for row in result["forecasts"] if row["horizon"] == 30)
        evaluation = next(row for row in result["evaluation"]
                          if row["horizon"] == 30 and row["model"] == forecast["model"])
        past = sum(row["units"] for row in result["history"][-30:])
        if not past:
            continue
        increase = 100 * (forecast["total_units"] / past - 1)
        threshold = max(5, evaluation["validation"]["wape_pct"] or 0)
        if increase >= threshold:
            rows.append({
                "id": f'category/{category}/demand-increase', "sku": None, "name": category,
                "category": category, "kind": "Demand increase", "priority": "Medium",
                "reason": "Forecast demand exceeds the recent run rate and the review threshold.",
                "calculation": f'{forecast["total_units"]:,.0f} forecast units vs {past:,.0f} actual '
                               f'units over 30 days = {increase:.1f}% growth (threshold {threshold:.1f}%).',
                "limitations": f'{forecast["model"]} category forecast. The threshold uses validation error '
                               "as a review heuristic. It does not measure statistical significance.",
                "purchase_units": None,
            })
    return rows, current


@router.get("/insights", response_model=InsightsReport)
def insights(
    category: Category = None, q: Search = "", page: Page = 1,
    kind: Literal["All", "Replenishment", "Shortage", "Excess stock", "Dead stock",
                  "Near expiry", "Demand increase"] = "All",
    priority: Literal["All", "High", "Medium"] = "All",
    lead_days: Annotated[int, Query(ge=1, le=365)] = LEAD_DAYS,
):
    with SessionLocal() as session, session.begin():
        read_snapshot(session)
        as_of, stock = inventory_snapshot(session, lead_days)
    try:
        demand, current = projected_increases(forecast_scopes(), as_of)
    except HTTPException:
        demand, current = [], False
    selected = [row for row in [*recommendations(stock), *demand]
                if matches(row, category, q.strip().casefold())
                and (priority == "All" or priority == row["priority"])]
    counts = Counter(row["kind"] for row in selected)
    selected.sort(key=lambda row: (row["priority"] != "High", KINDS.index(row["kind"]), row["id"]))
    return {
        "as_of": as_of, "current_forecast": current, "counts": {key: counts[key] for key in KINDS},
        **page_rows([row for row in selected if kind == "All" or kind == row["kind"]], page),
    }



@router.get("/rolling-demand")
def rolling_demand(sku: Annotated[str | None, Query(max_length=32)] = None, category: Category = None):
    from piap.rolling_demand import saved_demand

    try:
        report = saved_demand()
    except (ValueError, OSError):
        raise HTTPException(503, "The rolling-demand artifact could not be read") from None
    if sku and category:
        raise HTTPException(422, "Choose either a SKU or a category")
    result = report["skus"].get(sku) if sku else report["scopes"].get(category or "")
    return {"sku": sku, "category": category, "result": result,
            "days_since_history": forecast_age(result, utc_today()) if result else None}
