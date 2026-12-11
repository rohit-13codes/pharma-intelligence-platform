from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import numpy as np
import pandas as pd
from openpyxl import Workbook, load_workbook
from sqlalchemy import select

from piap.commerce import amounts
from piap.db import SessionLocal
from piap.operations import today
from piap.operations_models import Batch, SaleRecord, StockMovement
from piap.rolling_demand import rolling, sba
from test_operations import client, post, product, register, rows


def test_decimal_invoice_calculation():
    assert amounts(Decimal("0.05"), Decimal("10"), Decimal("10")) == (Decimal("0.04"), Decimal("0.00"))
    assert amounts(Decimal("27.00"), Decimal("10"), Decimal("5")) == (Decimal("24.30"), Decimal("1.22"))


def test_invoice_fefo_reversal_and_finance(product):
    medicine, supplier = product
    sku, code = medicine["sku"], supplier["code"]
    soon = register(sku, "FIRST", 10, 2, code)
    late = register(sku, "SECOND", 30, 10, code)
    expired = register(sku, "EXPIRED", -1, 0, code, link=False)
    with SessionLocal.begin() as session:
        session.get(Batch, expired).quantity = 100
    body = {"discount_rate": "10", "tax_rate": "5", "items": [
        {"sku": sku, "quantity": 4, "unit_price": "5.00"},
        {"sku": sku, "quantity": 1, "unit_price": "7.00"},
    ]}
    post("/commerce/invoices", {**body, "items": [*body["items"], {"sku": sku, "quantity": 50, "unit_price": 2}]}, 409)
    with SessionLocal() as session:
        assert session.get(Batch, soon).quantity == 2 and session.get(Batch, late).quantity == 10
    quote = post("/commerce/invoices/preview", body, 200)
    invoice = post("/commerce/invoices", body)
    assert {key: invoice[key] for key in quote} == quote
    assert invoice["total"] == "25.52" and invoice["cogs"] == "10.00"
    assert [(row["batch_number"], row["quantity"]) for row in invoice["items"]] == [(soon, 2), (late, 2), (late, 1)]
    assert rows("/commerce/invoices", q=invoice["number"])["total"] == 1
    finance = rows("/commerce/financials", start=today(), end=today())
    line = next(row for row in finance["products"] if row["group"] == sku)
    assert (line["revenue"], line["cogs"], line["gross_profit"], line["gross_margin"]) == ("24.30", "10.00", "14.30", "58.85")
    route = "/commerce/invoices/" + invoice["number"] + "/reverse"
    assert post(route, {"reason": "Verified cancellation"}, 200)["reversal"]["reason"] == "Verified cancellation"
    post(route, {"reason": "Retry"}, 409)
    assert rows("/commerce/invoices", q=invoice["number"])["items"][0]["status"] == "Reversed"
    finance = rows("/commerce/financials", start=today(), end=today())
    line = next(row for row in finance["products"] if row["group"] == sku)
    assert (line["revenue"], line["returns"], line["cogs"], line["gross_margin"]) == ("0.00", "24.30", "0.00", None)
    with SessionLocal() as session:
        assert session.get(Batch, soon).quantity == 0
        assert session.get(Batch, late).quantity == 7
        assert session.get(Batch, expired).quantity == 100


def test_purchase_transitions_partial_receipt_idempotency(product, make_actor):
    medicine, supplier = product
    sku, code = medicine["sku"], supplier["code"]
    lot = register(sku, "DELIVERY", 50, 0, code, link=False)
    post(f"/suppliers/{code}/medicines", {"sku": sku})
    purchase = post("/commerce/purchase-orders", {"supplier_code": code, "expected_on": str(today()),
                                                   "items": [{"sku": sku, "quantity": 5, "unit_cost": "3.25"}]})
    assert purchase["status"] == "Draft"
    assert purchase["approval_mode"] == "Authenticated"
    route = "/commerce/purchase-orders/" + purchase["number"]
    post(route + "/status", {"status": "Approved"}, 409)
    post(route + "/status", {"status": "Pending"}, 200)
    reviewer = make_actor("manager")
    approved = client.post("/api" + route + "/status", json={"status": "Approved"},
                           headers={"Authorization": reviewer["bearer"]})
    assert approved.status_code == 200 and approved.json()["status"] == "Approved"
    assert post(route + "/status", {"status": "Ordered"}, 200)["status"] == "Ordered"
    first = {"receipt_key": "DELIVERY-1", "items": [{"batch_number": lot, "quantity": 2}]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(pool.map(lambda _: post(route + "/receipts", first), range(2)))
    assert all(receipt["status"] == "Partially Received" for receipt in receipts)
    assert all(receipt["items"][0]["received"] == 2 for receipt in receipts)
    post(route + "/receipts", {**first, "items": [{"batch_number": lot, "quantity": 1}]}, 409)
    post(route + "/status", {"status": "Cancelled"}, 409)
    second = {"receipt_key": "DELIVERY-2", "items": [{"batch_number": lot, "quantity": 3}]}
    post(route + "/receipts", {**second, "items": [{"batch_number": lot, "quantity": 4}]}, 409)
    assert post(route + "/receipts", second)["status"] == "Received"
    assert post(route + "/receipts", second)["items"][0]["received"] == 5
    with SessionLocal() as session:
        assert session.get(Batch, lot).quantity == 5
        movements = session.scalars(select(StockMovement).where(StockMovement.batch_number == lot)).all()
        assert [(movement.quantity, movement.unit_price) for movement in movements] == [
            (2, Decimal("3.25")), (3, Decimal("3.25")),
        ]
    performance = next(row for row in rows("/commerce/supplier-performance") if row["code"] == code)
    assert (performance["mean_lead_days"], performance["on_time_rate"], performance["spend"]) == ("0.00", "100.00", "16.25")


def upload(dataset, content, commit=False, filename="input.csv", mapping="{}"):
    return client.post(f"/api/imports/{dataset}", files={"file": (filename, content)},
                       data={"commit": str(commit).lower(), "mapping": mapping})


def workbook(*lines):
    book = Workbook()
    for row in lines:
        book.active.append(row)
    data = BytesIO()
    book.save(data)
    return data.getvalue()


def test_costed_csv_import_preview_rollback_and_idempotency(product):
    sku = product[0]["sku"]
    ref = uuid4().hex
    day = today() - timedelta(days=8)
    header = "reference,Product,sold_on,quantity,unit_price,unit_cost,cost_source\n"
    payload = header + f"{ref},{sku},{day},5,4.00,2.00,Source invoice\n"
    mapping = '{"sku":"Product"}'
    preview = upload("sales", payload, mapping=mapping)
    assert preview.status_code == 200 and preview.json()["inserted"] == 1
    with SessionLocal() as session:
        assert session.get(SaleRecord, ref) is None
    invalid = upload("sales", payload + f"{ref}-BAD,MISSING-TEST-SKU,{day},2,4.00,,\n", commit=True, mapping=mapping)
    assert invalid.status_code == 422 and invalid.json()["detail"][0]["row"] == 3
    with SessionLocal() as session:
        assert session.get(SaleRecord, ref) is None
    result = upload("sales", payload, commit=True, mapping=mapping)
    assert result.status_code == 200 and result.json()["inserted"] == 1
    assert upload("sales", payload, commit=True, mapping=mapping).json()["replayed"]
    assert upload("sales", payload.replace("4.00", "9.00"), commit=True, mapping=mapping).status_code == 422
    # An independently identified identical sale remains a distinct transaction.
    assert upload("sales", payload.replace(ref, ref + "-SECOND"), commit=True, mapping=mapping).status_code == 200
    finance = rows("/commerce/financials", start=day, end=day)
    line = next(row for row in finance["products"] if row["group"] == sku)
    assert (line["revenue"], line["cogs"], line["gross_profit"], line["gross_margin"]) == ("40.00", "20.00", "20.00", "50.00")


def test_excel_import_formula_rejection_and_reports(product):
    sku = product[0]["sku"]
    ref = uuid4().hex
    day = today() - timedelta(days=2)
    header = ("reference", "sku", "sold_on", "quantity", "unit_price")
    formula = workbook(header, (ref, sku, day, "=1+1", 4))
    assert upload("sales", formula, True, "book.xlsx").status_code == 422
    valid = workbook(header, (ref, sku, day, 2, 4))
    result = upload("sales", valid, True, "book.xlsx")
    assert result.status_code == 200, result.text
    assert upload("sales", valid, True, "book.xlsx").json()["replayed"]
    line = next(row for row in rows("/commerce/financials", start=day, end=day)["products"] if row["group"] == sku)
    assert line["revenue"] == "8.00" and line["cogs"] is None and line["gross_profit"] is None
    template = client.get("/api/imports/templates/sales?fmt=xlsx")
    assert load_workbook(BytesIO(template.content), read_only=True).active["A1"].value == "reference"
    assert upload("sales", b"x" * (2 * 1024 * 1024 + 1)).status_code == 413
    for kind in ("daily-sales", "monthly-sales", "inventory", "low-stock", "expiry", "supplier-performance",
                 "purchase-orders", "financial", "forecast", "recommendations"):
        response = client.get(f"/api/reports/{kind}")
        assert response.status_code == 200 and "synthetic" in response.text
    report = client.get("/api/reports/daily-sales", params={"start": day, "end": day, "fmt": "xlsx"})
    sheet = load_workbook(BytesIO(report.content), read_only=True).active
    values = list(sheet.values)
    assert values[1][0] == "Generated UTC" and values[2][1].date() == day
    assert any(row[0] == "revenue" for row in values)


def test_rolling_origin_no_holdout_leakage_and_intermittent_baseline():
    dates = pd.date_range("2025-01-01", periods=250)
    series = pd.Series(np.resize([0, 0, 0, 8], len(dates)), index=dates)
    outcome = rolling(series, sku=True)
    changed = series.copy()
    changed.iloc[-30:] *= 100
    second = rolling(changed, sku=True)
    assert outcome["adi"] >= 1.32
    assert sba(series.to_numpy()) > 0
    assert len(outcome["windows"]) == 4
    assert all(previous["end"] < following["start"] for previous, following in
               zip(outcome["windows"], outcome["windows"][1:]))
    assert outcome["model"] == second["model"]
    original_sba = next(row for row in outcome["comparison"] if row["model"] == "SBA")
    changed_sba = next(row for row in second["comparison"] if row["model"] == "SBA")
    assert original_sba["validation"] == changed_sba["validation"]
    assert original_sba["test"] != changed_sba["test"]


def test_partial_return_rounding_and_replay(product):
    sku, code = product[0]["sku"], product[1]["code"]
    lot = register(sku, "RETURN", 30, 10, code)
    invoice = post("/commerce/invoices", {"tax_rate": 10, "discount_rate": 10,
                                          "items": [{"sku": sku, "quantity": 3, "unit_price": "0.05"}]})
    ref = invoice["items"][0]["reference"]
    detail = "/commerce/invoices/" + invoice["number"]
    partial = {"reason": "Unopened demo stock", "return_key": "FIRST",
               "items": [{"reference": ref, "quantity": 1}]}
    assert post(detail + "/returns", partial)["items"][0]["returned"] == 1
    assert post(detail + "/returns", partial)["items"][0]["returned"] == 1
    post(detail + "/returns", {**partial, "reason": "Conflicting retry"}, 409)
    post(detail + "/returns", {**partial, "return_key": "OVER", "items": [{"reference": ref, "quantity": 3}]}, 409)
    post(detail + "/reverse", {"reason": "Already partly returned"}, 409)
    remaining = {**partial, "return_key": "FINAL", "items": [{"reference": ref, "quantity": 2}]}
    assert post(detail + "/returns", remaining)["items"][0]["returned"] == 3
    line = next(row for row in rows("/commerce/financials", start=today(), end=today())["products"] if row["group"] == sku)
    assert (line["revenue"], line["cogs"], line["returns"]) == ("0.00", "0.00", invoice["net"])
    with SessionLocal() as session:
        assert session.get(Batch, lot).quantity == 7


def test_csv_master_records_and_idempotent_historical_receipts():
    code = "D4-" + uuid4().hex[:10].upper()
    batch = code + "-B"
    day = today() - timedelta(days=1)
    datasets = {
        "medicines": "sku,name,generic_name,brand,category,manufacturer,purchase_price,selling_price,reorder_level\n"
                     f"{code},Fictional item,Generic,Demo,Demo,Demo,2.00,4.00,3\n",
        "suppliers": "code,name,contact_name,email,phone,address\n"
                     f"{code},Fictional supplier,Demo,qa@example.com,555-0100,Demo street\n",
        "batches": "batch_number,sku,manufactured_on,expires_on\n"
                   f"{batch},{code},{day},{today() + timedelta(days=3)}\n",
    }
    for name, csv_content in datasets.items():
        imported = upload(name, csv_content, True)
        assert imported.status_code == 200, imported.text
        assert upload(name, csv_content, True).json()["replayed"]
    post(f"/suppliers/{code}/medicines", {"sku": code})
    purchases = "reference,batch_number,supplier_code,quantity,unit_price,received_on\n" + (
        f"{code}-SOURCE,{batch},{code},7,1.25,{day}\n"
    )
    inserted = upload("purchases", purchases, True)
    assert inserted.status_code == 200, inserted.text
    assert upload("purchases", purchases, True).json()["replayed"]
    assert upload("purchases", purchases.replace("1.25", "1.26"), True).status_code == 422
    with SessionLocal() as session:
        assert session.get(Batch, batch).quantity == 7
        assert session.scalar(select(StockMovement).where(StockMovement.batch_number == batch)).unit_price == Decimal("1.25")


def test_supplier_lead_time_and_inbound_position(product, make_actor):
    from piap.inventory_intelligence import inventory_snapshot

    sku, code = product[0]["sku"], product[1]["code"]
    post(f"/suppliers/{code}/medicines", {"sku": sku})
    result = client.put(f"/api/commerce/suppliers/{code}/lead-time", json={"days": 6})
    assert result.status_code == 200 and result.json()["days"] == 6
    order = post("/commerce/purchase-orders", {"supplier_code": code, "expected_on": str(today() + timedelta(days=3)),
                                               "items": [{"sku": sku, "quantity": 7, "unit_cost": "2"}]})
    path = "/commerce/purchase-orders/" + order["number"] + "/status"
    post(path, {"status": "Pending"}, 200)
    reviewer = make_actor("manager")
    assert client.post("/api" + path, json={"status": "Approved"},
                       headers={"Authorization": reviewer["bearer"]}).status_code == 200
    post(path, {"status": "Ordered"}, 200)
    with SessionLocal() as session:
        _, stock = inventory_snapshot(session)
    row = next(item for item in stock if item["sku"] == sku)
    assert (row["lead_days"], row["inbound_units"], row["inventory_position"]) == (6, 7, 7)


def test_pdf_report_download():
    response = client.get("/api/reports/monthly-sales?fmt=pdf")
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    assert response.headers["content-disposition"] == 'attachment; filename="piap-monthly-sales.pdf"'


def test_multi_sku_invoice_and_receipt_layer_cost(product):
    first, supplier = product
    second = {**first, "sku": first["sku"] + "-ALT"}
    post("/medicines", second)
    distinct = register(first["sku"], "A", 25, 3, supplier["code"])
    mixed = register(second["sku"], "B", 25, 3, supplier["code"])
    post("/inventory/receipts", {"batch_number": mixed, "supplier_code": supplier["code"],
                                "unit_price": "3.00", "quantity": 1})
    invoice = post("/commerce/invoices", {"items": [
        {"sku": first["sku"], "quantity": 1, "unit_price": "5.00"},
        {"sku": second["sku"], "quantity": 2, "unit_price": "2.00"},
    ]})
    assert invoice["total"] == "9.00" and invoice["cogs"] == "6.00"
    assert [(row["batch_number"], row["unit_cost"]) for row in invoice["items"]] == [(distinct, "2.00"), (mixed, "2.00")]
    with SessionLocal() as session:
        assert session.get(Batch, distinct).quantity == 2
        assert session.get(Batch, mixed).quantity == 2
