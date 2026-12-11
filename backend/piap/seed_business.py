"""Idempotent business demo data. Historical sales are imported independently of opening stock."""

import argparse
import random
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert

from piap.db import SessionLocal
from piap.operations_models import Batch, Medicine, SaleRecord, StockMovement, Supplier, SupplierMedicine

CATALOG = (
    ("Cardiovascular", "Amlodipine", "Cardivara"),
    ("Metabolic", "Metformin", "Glycendra"),
    ("Respiratory", "Salbutamol", "Aerolune"),
    ("Allergy", "Cetirizine", "Allerwyn"),
    ("Gastroenterology", "Omeprazole", "Gastrelia"),
    ("Analgesics", "Paracetamol", "Analvella"),
    ("Dermatology", "Clotrimazole", "Dermavira"),
    ("Supplements", "Cholecalciferol", "Solavena"),
)
MANUFACTURERS = ("Varden Laboratories", "Nerith Pharma", "Lumenwell Manufacturing", "Avenora Health")
DISTRICTS = ("Alder", "Briar", "Cedar", "Dale", "Elm", "Fern", "Grove", "Harbor", "Ivory", "Juniper")


def add(session, model, rows):
    for index in range(0, len(rows), 1000):
        session.execute(insert(model).on_conflict_do_nothing(), rows[index:index + 1000])


def seed_business(medicines: int, suppliers: int, sales: int, as_of: date, seed: int) -> dict[str, int]:
    if not (1 <= medicines <= 10000 and 1 <= suppliers <= 500 and 0 <= sales <= 1_000_000):
        raise ValueError("Use 1–10,000 medicines, 1–500 suppliers and 0–1,000,000 sales")
    catalog_rng = random.Random(seed)
    catalog = []
    supplier_rows = []
    relations = []
    batches = []
    receipts = []
    for i in range(suppliers):
        code = f"DEMO-SUP-{i + 1:03}"
        district, series = DISTRICTS[i % len(DISTRICTS)], i // len(DISTRICTS) + 1
        supplier_rows.append(dict(code=code, name=f"{district} Distribution {series}",
                                  contact_name=f"{district} Accounts", email=f"supplier{i + 1}@example.com",
                                  phone=f"+1 202-555-{100 + i:04}", address=f"{20 + i} Demo Commerce Drive"))

    for i in range(medicines):
        category, generic, brand = CATALOG[i % len(CATALOG)]
        variant = i // len(CATALOG) + 1
        sku = f"DEMO-MED-{i + 1:05}"
        cost = Decimal(catalog_rng.randint(150, 3700)) / 100
        price = (cost * Decimal("1.35")).quantize(Decimal("0.01"))
        catalog.append(dict(sku=sku, name=f"{brand} Pack {variant:03}", generic_name=generic, brand=brand,
                            category=category, manufacturer=MANUFACTURERS[variant % len(MANUFACTURERS)],
                            purchase_price=cost, selling_price=price, reorder_level=20))
        supplier_code = supplier_rows[i % suppliers]["code"]
        alternates = {supplier_code, supplier_rows[(i + 1) % suppliers]["code"]}
        relations.extend(dict(supplier_code=code, sku=sku) for code in sorted(alternates))
        for j in range(2):
            batch_number = f"DEMO-B-{i + 1:05}-{j + 1}"
            expires = as_of + timedelta(days=(-20, 18, 45, 75, 150)[(i + j) % 5] if j == 0 else 190 + i % 90)
            made = expires - timedelta(days=365)
            quantity = 0 if i % 13 == 0 else (5 if i % 11 == 0 else catalog_rng.randint(15, 210))
            batches.append(dict(batch_number=batch_number, sku=sku, manufactured_on=made,
                                expires_on=expires, quantity=quantity))
            if quantity:
                received = made + timedelta(days=10 + i % 7)
                receipts.append(dict(batch_number=batch_number, sku=sku, kind="receipt", quantity=quantity,
                                     supplier_code=supplier_code, unit_price=cost,
                                     occurred_at=datetime.combine(received, time(12), timezone.utc),
                                     expected_on=made + timedelta(days=14)))

    with SessionLocal.begin() as session:
        add(session, Supplier, supplier_rows)
        add(session, Medicine, catalog)
        add(session, SupplierMedicine, relations)
        created = set()
        for index in range(0, len(batches), 1000):
            created.update(session.scalars(insert(Batch).on_conflict_do_nothing().returning(Batch.batch_number),
                                           batches[index:index + 1000]))
        add(session, StockMovement, [row for row in receipts if row["batch_number"] in created])
        sales_rng = random.Random(seed + 1)
        for start in range(0, sales, 1000):
            rows = []
            for i in range(start, min(sales, start + 1000)):
                product = catalog[sales_rng.randrange(medicines)]
                rows.append(dict(reference=f"DEMO-SALE-{i + 1:07}", sku=product["sku"],
                                 sold_on=as_of - timedelta(days=sales_rng.randint(1, 730)),
                                 quantity=sales_rng.randint(1, 8), unit_price=product["selling_price"]))
            add(session, SaleRecord, rows)
    return {"medicine_keys": medicines, "supplier_keys": suppliers, "historical_sale_keys": sales}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--medicines", type=int, default=1000)
    parser.add_argument("--suppliers", type=int, default=50)
    parser.add_argument("--sales", type=int, default=100_000)
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    parser.add_argument("--seed", type=int, default=42018)
    args = parser.parse_args()
    try:
        print(seed_business(args.medicines, args.suppliers, args.sales, args.as_of, args.seed))
    except ValueError as error:
        parser.error(str(error))
