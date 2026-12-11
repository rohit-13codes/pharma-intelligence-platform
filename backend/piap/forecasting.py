"""Fixed-origin forecasts and chronological evaluation of daily retail units."""

from math import cos, pi, sin

import numpy as np
import pandas as pd

HORIZONS = (7, 30, 90)
MAX_HORIZON = max(HORIZONS)
MIN_DAYS = 360
MIN_POSITIVE_DAYS = 90


def metrics(actual, predicted) -> dict:
    actual = np.asarray(actual, dtype=float)
    error = np.asarray(predicted, dtype=float) - actual
    total = np.abs(actual).sum()
    return {
        "mae": round(float(np.abs(error).mean()), 6),
        "rmse": round(float(np.sqrt(np.square(error).mean())), 6),
        "wape_pct": round(float(100 * np.abs(error).sum() / total), 6) if total else None,
        "bias_pct": round(float(100 * error.sum() / total), 6) if total else None,
    }


def features(history, day) -> list[float]:
    week = 2 * pi * day.day_of_week / 7
    year = 2 * pi * (day.day_of_year - 1) / (366 if day.is_leap_year else 365)
    return [history[-1], history[-7], history[-14], history[-28],
            np.mean(history[-7:]), np.mean(history[-28:]), sin(week), cos(week), sin(year), cos(year)]


def candidates():
    # Keep sklearn and its native dependencies out of the API process.
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import LinearRegression

    return {
        "Naive": None,
        "Moving Average": None,
        "Linear Regression": LinearRegression(),
        "Random Forest": RandomForestRegressor(
            n_estimators=64, max_depth=8, min_samples_leaf=5, n_jobs=1, random_state=42),
        "Gradient Boosting": GradientBoostingRegressor(
            n_estimators=80, max_depth=2, min_samples_leaf=5, random_state=42),
    }


def forecast(name, model, past: pd.Series, future: pd.DatetimeIndex) -> list[float]:
    history = past.to_list()
    if model is not None:
        design = [features(history[:i], past.index[i]) for i in range(28, len(past))]
        model.fit(design, history[28:])

    predictions = []
    for day in future:
        if name == "Naive":
            prediction = history[-1]
        elif name == "Moving Average":
            prediction = np.mean(history[-28:])
        else:
            prediction = model.predict([features(history, day)])[0]
        prediction = max(0.0, float(prediction))
        predictions.append(prediction)
        history.append(prediction)
    return predictions


def compare(series: pd.Series) -> tuple[dict | None, dict]:
    """Refit before test/future origins; future actuals never enter recursive features."""
    train = series.iloc[:-2 * MAX_HORIZON]
    validation = series.iloc[-2 * MAX_HORIZON:-MAX_HORIZON]
    test = series.iloc[-MAX_HORIZON:]
    if len(series) < MIN_DAYS or int((train > 0).sum()) < MIN_POSITIVE_DAYS:
        return None, {}
    if validation.sum() == 0:
        return None, {}

    results = []
    models = candidates()
    for name, model in models.items():
        validation_predictions = forecast(name, model, train, validation.index)
        test_predictions = forecast(name, model, series.iloc[:-MAX_HORIZON], test.index)
        for horizon in HORIZONS:
            results.append({
                "model": name, "horizon": horizon,
                "validation": metrics(validation.iloc[:horizon], validation_predictions[:horizon]),
                "test": metrics(test.iloc[:horizon], test_predictions[:horizon]),
            })
    chosen = {
        horizon: min(
            (row for row in results if row["horizon"] == horizon),
            key=lambda row: (row["validation"]["mae"], row["model"] != "Naive"),
        )["model"] for horizon in HORIZONS
    }
    future = pd.date_range(series.index[-1] + pd.Timedelta(days=1), periods=MAX_HORIZON)
    future_predictions = {name: forecast(name, model, series, future) for name, model in models.items()}

    def dates(values):
        return [values.index[0].date().isoformat(), values.index[-1].date().isoformat()]

    return {
        "history_end": series.index[-1].date().isoformat(),
        "splits": {"train": dates(train), "validation": dates(validation), "test": dates(test)},
        "history": [{"date": day.date().isoformat(), "units": int(value)}
                    for day, value in series.iloc[-90:].items()],
        "evaluation": results,
        "forecasts": [{
            "horizon": horizon, "model": chosen[horizon],
            "total_units": round(sum(future_predictions[chosen[horizon]][:horizon]), 2),
            "points": [{"date": date.date().isoformat(), "units": round(value, 2)}
                       for date, value in zip(future[:horizon], future_predictions[chosen[horizon]])],
        } for horizon in HORIZONS],
    }, models
