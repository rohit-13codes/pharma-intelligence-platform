"""Train PIAP models offline and atomically publish the local forecast artifact."""

import argparse
import json
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

import joblib
import pandas as pd

from piap.db import ROOT, SessionLocal
from piap.forecasting import compare
from piap.retail_analytics import daily_sales, utc_today

ARTIFACT = ROOT / ".local" / "day3-forecasts.zip"


def train(output: Path) -> dict:
    with SessionLocal() as session:
        daily = daily_sales(session, utc_today() - timedelta(days=1))
    if daily.empty:
        raise ValueError("No completed retail sales days are available.")
    calendar = pd.date_range(daily["sold_on"].min(), daily["sold_on"].max())
    report = {"schema": 1, "scopes": []}
    model_sets = []
    groups = [(None, daily), *daily.groupby("category", sort=True)]
    for category, group in groups:
        series = group.groupby("sold_on")["units"].sum().reindex(calendar, fill_value=0)
        result, models = compare(series)
        report["scopes"].append({"category": category, "result": result})
        model_sets.append({"category": category, "models": models})
    if report["scopes"][0]["result"] is None:
        raise ValueError("Insufficient portfolio history or demand for validation.")
    output.parent.mkdir(parents=True, exist_ok=True)
    buffer = BytesIO()
    joblib.dump(model_sets, buffer)
    with NamedTemporaryFile(dir=output.parent, suffix=".zip", delete=False) as temp:
        temporary_path = Path(temp.name)
    try:
        with ZipFile(temporary_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("report.json", json.dumps(report, allow_nan=False))
            archive.writestr("models.joblib", buffer.getvalue())
        temporary_path.replace(output)
    finally:
        temporary_path.unlink(missing_ok=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ARTIFACT)
    args = parser.parse_args()
    try:
        report = train(args.output)
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    portfolio = report["scopes"][0]["result"]
    print(json.dumps({
        "artifact": str(args.output), "splits": portfolio["splits"], "evaluation": portfolio["evaluation"],
        "winners": {row["horizon"]: row["model"] for row in portfolio["forecasts"]},
        "trained_scopes": sum(scope["result"] is not None for scope in report["scopes"]),
    }, indent=2))


if __name__ == "__main__":
    main()
