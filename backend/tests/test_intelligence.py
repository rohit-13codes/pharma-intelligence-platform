from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from piap.db import SessionLocal, settings
from piap.forecasting import HORIZONS, compare, features, metrics
from piap.intelligence_api import projected_increases
from piap.inventory_intelligence import abc_classes, inventory_snapshot, ledger_turnover, recommendations, stock_policy
from piap.main import app
from piap.operations_models import Batch, Medicine, SaleRecord, StockMovement, Supplier, SupplierMedicine
from piap.retail_analytics import growth, iqr_outliers, retail_report, utc_today
from piap.train_forecasts import train

client = TestClient(app)
BASE = "/api/intelligence"


def get(endpoint, **params):
    response = client.get(f"{BASE}/{endpoint}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_analytics_formulas():
    assert growth(Decimal("120"), Decimal("100")) == 20
    assert growth(Decimal("0"), Decimal("100")) == -100
    assert growth(Decimal("120"), Decimal("0")) is None
    assert iqr_outliers(pd.Series([1, 1, 1, 1, 5])) == (1, 1, 1)
    assert iqr_outliers(pd.Series(dtype=float)) == (0, None, None)


def test_inventory_formulas_and_reasons():
    assert abc_classes({"a": Decimal(80), "b": Decimal(15), "c": Decimal(5), "d": Decimal(0)}) == {
        "a": "A", "b": "B", "c": "C", "d": "C",
    }
    policy = stock_policy(np.full(90, 2), 25)
    assert (policy["xyz"], policy["safety_stock"], policy["reorder_point"], policy["order_target"]) == (
        "X", 0, 28, 88,
    )
    assert policy["purchase_units"] == 63
    assert stock_policy(np.full(90, 2), 29)["purchase_units"] == 0
    assert stock_policy(np.zeros(90), 0)["xyz"] is None
    today = date(2026, 12, 9)
    movements = [
        SimpleNamespace(day=today - timedelta(days=90), delta=100, sold=0),
        SimpleNamespace(day=today - timedelta(days=30), delta=-30, sold=30),
        SimpleNamespace(day=today, delta=-5, sold=5),
    ]
    assert ledger_turnover(65, movements, today) == (0.3333, 90)
    row = {
        **policy, "sku": "A", "name": "Demo", "category": "Demo", "eligible": 25,
        "shortage": True, "excess": False, "dead_stock": False, "near_expiry": 3,
    }
    items = recommendations([row])
    assert {item["kind"] for item in items} == {"Replenishment", "Shortage", "Near expiry"}
    assert items[0]["purchase_units"] == 63
    assert all(item["priority"] and item["calculation"] and item["reason"] and item["limitations"] for item in items)


def test_forecast_accuracy_and_chronological_selection():
    assert metrics([10, 20], [12, 18]) == {"mae": 2, "rmse": 2, "wape_pct": 13.333333, "bias_pct": 0}
    assert metrics([0, 0], [1, 1])["wape_pct"] is None
    days = pd.date_range("2025-01-01", periods=450)
    history = pd.Series(30 + days.day_of_week, index=days, dtype=float)
    assert features(list(range(1, 29)), days[28])[:6] == [28, 22, 15, 1, 25, 14.5]
    assert compare(history.iloc[:200]) == (None, {})
    first, models = compare(history)
    altered = history.copy()
    altered.iloc[-90:] += 1000
    second, _ = compare(altered)
    assert first["splits"]["train"][1] < first["splits"]["validation"][0]
    assert first["splits"]["validation"][1] < first["splits"]["test"][0]
    assert [row["model"] for row in first["forecasts"]] == [row["model"] for row in second["forecasts"]]
    assert [row["validation"] for row in first["evaluation"]] == [row["validation"] for row in second["evaluation"]]
    assert set(models) == {row["model"] for row in first["evaluation"]}
    for horizon, forecast in zip(HORIZONS, first["forecasts"]):
        scores = [row for row in first["evaluation"] if row["horizon"] == horizon]
        assert len(forecast["points"]) == horizon
        assert forecast["points"][0]["date"] > first["history_end"]
        assert all(point["units"] >= 0 for point in forecast["points"])
        assert forecast["model"] == min(scores, key=lambda row: row["validation"]["mae"])["model"]
        assert next(row for row in scores if row["model"] == "Linear Regression")["test"]["mae"] < 0.01


def test_retail_endpoints_reconcile_with_postgres():
    report = get("analytics", months=6)
    start = date.fromisoformat(report["start"] + "-01")
    end = (pd.Period(report["end"], freq="M") + 1).start_time.date()
    with SessionLocal() as session:
        expected = session.execute(
            select(func.sum(SaleRecord.quantity), func.sum(SaleRecord.quantity * SaleRecord.unit_price))
            .where(SaleRecord.sold_on >= start, SaleRecord.sold_on < end)
        ).one()
    assert report["totals"]["units"] == expected[0] == sum(row["units"] for row in report["trend"])
    assert Decimal(report["totals"]["revenue"]) == expected[1] == sum(Decimal(row["revenue"]) for row in report["categories"])
    category = report["categories"][0]
    assert get("analytics", category=category["category"], months=6)["totals"]["units"] == category["units"]
    quality = get("quality", category=category["category"])
    assert quality["lines"] > 0 and quality["duplicate_references"] == 0
    assert sum(row["days"] for row in quality["seasonality"] if row["dimension"] == "weekday") > 0
    assert get("quality", category="Unlisted Demo Category")["lines"] == 0
    assert client.get(f"{BASE}/analytics?months=0").status_code == 422


def test_batch_cost_attribution_and_expired_disposal():
    today = utc_today()
    prior_month = (pd.Period(today, freq="M") - 1).start_time.date()
    key = f"QA-D3-{uuid4().hex[:10]}"
    cost = Decimal("2.00")
    with SessionLocal() as session:
        session.add(Medicine(sku=key, name=key, category=key, generic_name=key, brand=key,
                             manufacturer=key, purchase_price=Decimal("3.50"), selling_price=Decimal("5"), reorder_level=0))
        session.add(Supplier(code=key, name=key, contact_name=key, email="qa@example.com", phone="0", address=key))
        session.flush()
        session.add(SupplierMedicine(supplier_code=key, sku=key))
        session.add(Batch(batch_number=key, sku=key, manufactured_on=prior_month-timedelta(days=30),
                          expires_on=prior_month+timedelta(days=1), quantity=4))
        session.flush()

        def movement(kind, day, units, price, supplier=None):
            return StockMovement(batch_number=key, sku=key, kind=kind,
                                 occurred_at=datetime.combine(day, time(12), timezone.utc),
                                 quantity=units, unit_price=price, supplier_code=supplier)

        sale = movement("sale", prior_month, 3, Decimal("5.00"))
        session.add_all([sale, movement("receipt", prior_month-timedelta(days=1), 9, cost, key),
                         movement("disposal", prior_month+timedelta(days=2), 2, Decimal(0))])
        session.flush()
        session.add_all([
            SaleRecord(reference=f"{key}-costed", sku=key, sold_on=prior_month,
                       quantity=3, unit_price=Decimal("5.00"), movement_id=sale.id),
            SaleRecord(reference=f"{key}-import", sku=key, sold_on=prior_month,
                       quantity=1, unit_price=Decimal("5.00")),
        ])
        session.flush()
        totals = retail_report(session, 2, key, key)["totals"]
        assert totals == {
            "revenue": "20.00", "units": 4, "lines": 2, "costed_lines": 1, "costed_revenue": "15.00",
            "known_gross_profit": "9.00", "known_margin_pct": 60.0,
        }
        row = next(row for row in inventory_snapshot(session)[1] if row["sku"] == key)
        assert row["expired_replacement_value"] == "14.00"
        assert row["expired_disposal_cost"] == "4.00"
        assert row["costed_disposed_units"] == 2
        session.add(movement("receipt", prior_month-timedelta(days=1), 1, Decimal("2.50"), key))
        session.flush()
        assert retail_report(session, 2, key, key)["totals"]["known_margin_pct"] is None


def test_inventory_and_insights_filters():
    stock = get("inventory", category="Cardiovascular", page=1)
    assert stock["total"] > stock["size"]
    assert all(row["category"] == "Cardiovascular" for row in stock["items"])
    more = get("inventory", category="Cardiovascular", page=2)
    assert {row["sku"] for row in stock["items"]}.isdisjoint(row["sku"] for row in more["items"])
    shortage = get("inventory", category="Cardiovascular", status="shortage", xyz="Z")
    assert shortage["total"] == shortage["counts"]["shortage"] > 0
    assert all(row["shortage"] and row["xyz"] == "Z" for row in shortage["items"])
    insights = get("insights", category="Cardiovascular", priority="High", kind="Replenishment")
    assert insights["total"] > 0
    assert all(row["priority"] == "High" and row["purchase_units"] > 0 for row in insights["items"])
    assert get("insights", q="Unlisted Demo SKU")["total"] == 0
    assert client.get(f"{BASE}/inventory?page=0").status_code == 422


def test_demand_increase_requires_current_forecast_and_exceeds_error_threshold():
    as_of = date(2026, 12, 9)
    forecast = {"horizon": 30, "total_units": 133, "model": "Naive"}
    result = {
        "history_end": "2026-12-08", "history": [{"units": 4}] * 30,
        "forecasts": [forecast],
        "evaluation": [{"horizon": 30, "model": "Naive", "validation": {"wape_pct": 10}}],
    }
    scopes = [{"category": "Demo", "result": result}]
    items, current = projected_increases(scopes, as_of)
    assert current and items[0]["kind"] == "Demand increase"
    assert "10.8%" in items[0]["calculation"]
    forecast["total_units"] = 131
    assert projected_increases(scopes, as_of) == ([], True)
    assert projected_increases(scopes, as_of + timedelta(days=3)) == ([], False)


def test_offline_artifact_and_forecast_endpoint(tmp_path, monkeypatch):
    artifact = tmp_path / "forecast.zip"
    monkeypatch.setattr(settings, "forecast_artifact", artifact)
    assert get("forecasts")["result"] is None
    artifact.write_bytes(b"invalid")
    assert client.get(f"{BASE}/forecasts").status_code == 503
    report = train(artifact)
    with ZipFile(artifact) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == {"report.json", "models.joblib"}
    forecast = get("forecasts")
    assert forecast["result"] == report["scopes"][0]["result"]
    assert get("forecasts", category="Cardiovascular")["result"]
    assert get("forecasts", category="Unlisted Demo Category")["result"] is None
