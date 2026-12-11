"""Generate a deterministic, fictional commercial portfolio."""

import math
import random
from datetime import date
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert

from piap.db import SessionLocal
from piap.models import Market, MonthlySale, Product

PRODUCTS = (
    ("CV-01", "Cardevia", "Cardiovascular", 7600, "28.40"),
    ("CV-02", "Vascorel", "Cardiovascular", 5100, "19.75"),
    ("MT-01", "Glucentra", "Metabolic", 6500, "32.60"),
    ("MT-02", "Metavelle", "Metabolic", 3900, "24.80"),
    ("RS-01", "Aerolixa", "Respiratory", 4600, "26.15"),
    ("IM-01", "Immunessa", "Immunology", 1250, "114.50"),
    ("ON-01", "Oncavelle", "Oncology", 340, "285.00"),
    ("ON-02", "Cellunova", "Oncology", 280, "212.30"),
)
MARKETS = (
    ("north", "North", 1.00),
    ("south", "South", 0.75),
    ("east", "East", 0.58),
    ("west", "West", 0.86),
)


def seed() -> int:
    rng = random.Random(42017)
    rows = []
    for index in range(24):
        month = date(2024 + index // 12, index % 12 + 1, 1)
        for sku, _, therapy, volume, price in PRODUCTS:
            seasonal_weight = 0.24 if therapy == "Respiratory" else 0.08
            season = 1 + seasonal_weight * math.cos((month.month - 1) * math.tau / 12)
            for code, _, share in MARKETS:
                units = round(volume * share * season * (1 + 0.012 * index) * rng.uniform(.91, 1.09))
                net_price = Decimal(price) * Decimal(rng.randint(88, 98)) / 100
                rows.append(dict(month=month, sku=sku, market=code, units=units,
                                 revenue=(units * net_price).quantize(Decimal(".01"))))

    with SessionLocal.begin() as session:
        session.execute(insert(Product).on_conflict_do_nothing(), [
            dict(sku=sku, name=name, therapy=therapy) for sku, name, therapy, _, _ in PRODUCTS
        ])
        session.execute(insert(Market).on_conflict_do_nothing(), [
            dict(code=code, name=name) for code, name, _ in MARKETS
        ])
        session.execute(insert(MonthlySale).on_conflict_do_nothing(), rows)
    return len(rows)


if __name__ == "__main__":
    print(f"Synthetic sales available for {seed()} product-market-month keys.")
