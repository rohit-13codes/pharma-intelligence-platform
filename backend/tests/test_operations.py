from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from piap.db import SessionLocal
from piap.main import app
from piap.operations_models import Batch, SaleRecord

client = TestClient(app)


def post(path, payload, expected=201):
    response = client.post(f"/api{path}", json=payload)
    assert response.status_code == expected, response.text
    return response.json()


@pytest.fixture
def product():
    marker = "QA-" + uuid4().hex[:10].upper()
    medicine = dict(sku=marker, name=f"Test medicine {marker}", generic_name="Demo generic", brand="Test brand",
                    category="Test catalog", manufacturer="Test manufacturer", purchase_price="2.50",
                    selling_price="4.75", reorder_level=5)
    supplier = dict(code=marker, name=f"Test supplier {marker}", contact_name="Test Contact",
                    email="qa@example.com", phone="+1 202-555-0199", address="Test street")
    post("/medicines", medicine)
    post("/suppliers", supplier)
    return medicine, supplier


def register(sku, suffix, expiry_offset, quantity, supplier, *, expected_offset=0, link=True):
    current = datetime.now(timezone.utc).date()
    number = f"{sku}-{suffix}"
    body = dict(batch_number=number, sku=sku, manufactured_on=str(current - timedelta(days=180)),
                expires_on=str(current + timedelta(days=expiry_offset)))
    post("/batches", body)
    if link:
        post(f"/suppliers/{supplier}/medicines", {"sku": sku})
        post("/inventory/receipts", dict(batch_number=number, supplier_code=supplier, quantity=quantity,
                                         unit_price="2.00",
                                         expected_on=str(current + timedelta(days=expected_offset))))
    return number


def rows(path, **params):
    response = client.get(f"/api{path}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_catalog_supplier_and_validation(product):
    medicine, supplier = product
    sku = medicine["sku"]
    post("/medicines", medicine, 409)
    post("/medicines", {**medicine, "sku": "invalid sku", "purchase_price": "-1"}, 422)
    assert rows("/medicines", q=sku, category="Test catalog", status="active", size=1)["total"] == 1
    assert rows("/medicines", q=sku, page=2, size=1)["items"] == []
    changes = {key: value for key, value in medicine.items() if key != "sku"}
    changes["purchase_price"] = "3.10"
    response = client.put(f"/api/medicines/{sku}", json=changes)
    assert response.status_code == 200, response.text
    assert rows(f"/medicines/{sku}")["purchase_price"] == "3.10"
    batch = register(sku, "B", 40, 0, supplier["code"], link=False)
    post("/inventory/receipts", dict(batch_number=batch, supplier_code=supplier["code"],
                                     quantity=3, unit_price="2"), 409)
    post(f"/medicines/{sku}/deactivate", None, 200)
    assert rows("/medicines", q=sku, status="inactive")["total"] == 1
    post("/inventory/issues", dict(sku=sku, quantity=1), 409)


def test_fefo_expiry_valuation_and_supplier_metrics(product):
    medicine, supplier = product
    sku, code = medicine["sku"], supplier["code"]
    later = register(sku, "LATE", 55, 4, code, expected_offset=-1)
    sooner = register(sku, "SOON", 25, 3, code)
    expired = register(sku, "EXPIRED", -1, 0, code, link=False)
    with SessionLocal.begin() as session:
        session.get(Batch, expired).quantity = 7
    post("/inventory/receipts", dict(batch_number=expired, supplier_code=code,
                                     quantity=1, unit_price="2.00"), 409)
    assert [row["batch_number"] for row in rows("/expiry", window="30", q=sku)["items"]] == [sooner]
    assert rows("/expiry", window="60", q=sku)["total"] == 2
    assert rows("/expiry", window="90", q=sku)["total"] == 2
    assert rows("/expiry", window="expired", q=sku)["items"][0]["batch_number"] == expired
    stock = rows("/inventory", q=sku)["items"][0]
    assert (stock["on_hand"], stock["available"], stock["expired"]) == (14, 7, 7)
    assert Decimal(stock["valuation"]) == Decimal("17.50")

    issued = post("/inventory/issues", dict(sku=sku, quantity=5))["allocations"]
    assert [(row["batch_number"], row["quantity"]) for row in issued] == [(sooner, 3), (later, 2)]
    post("/inventory/issues", dict(sku=sku, quantity=3), 409)
    assert rows("/inventory", q=sku, status="low")["items"][0]["available"] == 2
    assert rows("/inventory/movements", q=sku, kind="sale")["total"] == 2
    with SessionLocal() as session:
        assert session.scalar(select(func.sum(SaleRecord.quantity)).where(SaleRecord.sku == sku)) == 5
    profile = rows(f"/suppliers/{code}")
    assert profile["products"][0]["sku"] == sku
    assert profile["purchases"]["total"] == 2
    assert profile["metrics"] == {"receipts": 2, "units": 7, "spend": "14.00", "scheduled": 2, "on_time": 1}
    post("/inventory/issues", dict(sku=sku, quantity=7, kind="disposal", batch_number=expired))
    assert rows("/expiry", window="expired", q=sku)["total"] == 0
    post(f"/medicines/{sku}/deactivate", None, 200)
    final = rows("/inventory", q=sku)["items"][0]
    assert (final["on_hand"], final["available"], final["expired"], final["status"]) == (2, 0, 0, "inactive")


def test_concurrent_sales_cannot_overdraw(product):
    medicine, supplier = product
    sku = medicine["sku"]
    register(sku, "RACE", 35, 6, supplier["code"])
    barrier = Barrier(2)

    def try_sale():
        barrier.wait(timeout=10)
        with TestClient(app, headers={"Authorization": client.headers["Authorization"]}) as worker:
            return worker.post("/api/inventory/issues", json={"sku": sku, "quantity": 4}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: try_sale(), range(2)))
    assert sorted(outcomes) == [201, 409]
    assert rows("/inventory", q=sku)["items"][0]["available"] == 2
    assert rows("/inventory/movements", q=sku, kind="sale")["total"] == 1
