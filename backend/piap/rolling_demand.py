"""Lightweight rolling-origin demand forecasts written to a separate Day 4 artifact."""

import argparse
import json
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd

from piap.db import ROOT, SessionLocal, settings
from piap.forecasting import metrics
from piap.retail_analytics import daily_sales, utc_today

ARTIFACT = ROOT / ".local" / "day4-demand.json"
DAYS = 30
WINDOWS = 4


def sba(history, alpha=0.1):
    events = np.flatnonzero(history > 0)
    if not len(events):
        return 0.0
    size = float(history[events[0]])
    interval = float(events[0] + 1)
    for previous, current in zip(events, events[1:]):
        size += alpha * (history[current] - size)
        interval += alpha * (current - previous - interval)
    return (1 - alpha / 2) * size / interval


def predict(model, history, horizon):
    if model == "Seasonal naive":
        return np.resize(history[-7:], horizon)
    if model == "Naive":
        value = history[-1]
    elif model == "Trailing mean":
        value = history[-28:].mean()
    else:
        value = sba(history)
    return np.full(horizon, value)


def rolling(series, sku=False):
    values = series.to_numpy(dtype=float)
    history_end = len(values) - DAYS * WINDOWS
    first_train = values[:max(0, history_end)]
    positive = int(np.count_nonzero(first_train))
    if len(first_train) < 90 or positive < (12 if sku else 30):
        return None
    adi = len(first_train) / positive
    sizes = first_train[first_train > 0]
    cv2 = np.square(sizes.std(ddof=1) / sizes.mean())
    models = ["Naive", "Trailing mean", "Seasonal naive"]
    if sku and adi >= 1.32:
        models.append("SBA")
    windows = []
    scored = {name: [] for name in models}
    for origin in range(history_end, len(values), DAYS):
        start = series.index[origin].date().isoformat()
        end = series.index[origin + DAYS - 1].date().isoformat()
        actual = values[origin:origin + DAYS]
        scores = {}
        for name in models:
            prediction = predict(name, values[:origin], DAYS)
            scored[name].append(prediction)
            scores[name] = metrics(actual, prediction)
        windows.append({"start": start, "end": end, "metrics": scores})
    validation = values[history_end:-DAYS]
    comparison = []
    for name in models:
        comparison.append({
            "model": name, "validation": metrics(validation, np.concatenate(scored[name][:-1])),
            "test": windows[-1]["metrics"][name],
        })
    winner = min(comparison, key=lambda row: row["validation"]["mae"])["model"]
    future = pd.date_range(series.index[-1] + pd.Timedelta(days=1), periods=DAYS)
    forecast = predict(winner, values, DAYS)
    return {
        "history_end": series.index[-1].date().isoformat(), "model": winner,
        "adi": round(adi, 3), "demand_size_cv_squared": round(float(cv2), 3),
        "windows": windows, "comparison": comparison, "total_units": round(float(forecast.sum()), 2),
        "points": [{"date": day.date().isoformat(), "units": round(float(value), 2)}
                   for day, value in zip(future, forecast)],
    }


def train(output):
    cutoff = utc_today() - timedelta(days=1)
    with SessionLocal() as session:
        daily = daily_sales(session, cutoff)
    if daily.empty:
        raise ValueError("No completed retail sales days are available")
    calendar = pd.date_range(daily["sold_on"].min(), daily["sold_on"].max())
    report = {"schema": 1, "scopes": {}, "skus": {}}
    for category, group in [(None, daily), *daily.groupby("category", sort=True)]:
        series = group.groupby("sold_on")["units"].sum().reindex(calendar, fill_value=0)
        report["scopes"][category or ""] = rolling(series)
    for sku, group in daily.groupby("sku", sort=True):
        sku_calendar = calendar[calendar >= group["sold_on"].min()]
        series = group.set_index("sold_on")["units"].reindex(sku_calendar, fill_value=0)
        result = rolling(series, sku=True)
        if result:
            report["skus"][sku] = result
    if not report["scopes"][""]:
        raise ValueError("Insufficient portfolio history for rolling-origin evaluation")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, suffix=".json", delete=False, mode="w", encoding="utf-8") as temp:
        temporary = Path(temp.name)
    try:
        temporary.write_text(json.dumps(report, allow_nan=False, separators=(",", ":")), encoding="utf-8")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return report


@lru_cache(maxsize=2)
def read_artifact(path, modified_ns, size):
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("schema") != 1:
        raise ValueError("Unsupported Day 4 forecast schema")
    return report


def saved_demand():
    path = settings.demand_artifact or ARTIFACT
    try:
        stat = path.stat()
        return read_artifact(path, stat.st_mtime_ns, stat.st_size)
    except FileNotFoundError:
        return {"scopes": {}, "skus": {}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ARTIFACT)
    args = parser.parse_args()
    report = train(args.output)
    print(json.dumps({"sku_scopes": len(report["skus"]),
                      "sba_selected": sum(row["model"] == "SBA" for row in report["skus"].values()),
                      "portfolio": report["scopes"][""]["comparison"],
                      "windows": [{key: window[key] for key in ("start", "end")}
                                  for window in report["scopes"][""]["windows"]]}, indent=2))


if __name__ == "__main__":
    main()
