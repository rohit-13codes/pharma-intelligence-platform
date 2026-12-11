from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from piap.db import SessionLocal
from piap.main import app
from piap.models import MonthlySale
from piap.seed import seed

client = TestClient(app)


def test_seed_is_repeatable():
    with SessionLocal() as session:
        count = session.scalar(select(func.count()).select_from(MonthlySale))
    assert seed() == 768
    with SessionLocal() as session:
        assert session.scalar(select(func.count()).select_from(MonthlySale)) == count


def test_health_and_dashboard_reconcile():
    assert client.get("/api/health").json() == {"status": "ok"}
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert data["active_products"] == 8 and data["active_markets"] == 4
    assert data["units"] > 0 and data["revenue_growth"] > 0
    revenue = Decimal(data["revenue"])
    assert sum(Decimal(row["revenue"]) for row in data["trend"]) == revenue
    assert sum(Decimal(row["revenue"]) for row in data["therapies"]) == revenue
    assert sum(Decimal(row["revenue"]) for row in data["products"]) == revenue


def test_filters_and_validation():
    response = client.get("/api/dashboard", params={"months": 3, "market": "north"})
    assert response.status_code == 200
    data = response.json()
    assert [row["month"] for row in data["trend"]] == ["2025-10-01", "2025-11-01", "2025-12-01"]
    assert data["active_markets"] == 1 and len(data["markets"]) == 4
    assert Decimal(data["revenue"]) < Decimal(client.get("/api/dashboard").json()["revenue"])
    assert client.get("/api/dashboard?months=13").status_code == 422
    assert client.get("/api/dashboard?market=unknown").status_code == 404
