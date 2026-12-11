import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func
from sqlalchemy.exc import OperationalError

from piap import main
from piap.db import SessionLocal
from piap.finance import financial_retail_totals, retail_events, retail_totals


def test_liveness_readiness_and_database_outage(monkeypatch):
    with TestClient(main.app) as api:
        assert api.get("/api/live").status_code == 200
        assert api.get("/api/health").status_code == 200

        def unavailable():
            raise OperationalError(None, None, Exception("private connection details"))

        monkeypatch.setattr(main, "SessionLocal", unavailable)
        ready = api.get("/api/health")
        assert ready.status_code == 503
        assert ready.json() == {"detail": "Database unavailable"}
        assert ready.headers["retry-after"] == "5"
        assert api.get("/api/live").status_code == 200
        assert api.get("/api/health", headers={"Host": "unexpected.test"}).status_code == 400


@pytest.mark.parametrize("dates", [(None, None), ("1900-01-01", "1900-01-02")])
def test_grouped_financial_totals_match_reference_queries(dates):
    from datetime import date

    start, end = [date.fromisoformat(value) if value else None for value in dates]
    with SessionLocal() as session:
        events = retail_events()
        summary, grouped = financial_retail_totals(session, start, end)
        assert summary == retail_totals(session, events, start, end)
        for key, expression in (("month", func.to_char(events.c.day, "YYYY-MM")),
                                ("sku", events.c.sku), ("category", events.c.category)):
            assert grouped[key] == retail_totals(session, events, start, end, expression)
