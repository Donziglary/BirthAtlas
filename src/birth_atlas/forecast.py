"""Rolling-origin birth-count forecaster with finite-sample conformal intervals."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

HORIZONS = range(1, 6)
FEATURES = ["h", "log_births", "g1", "g3", "g5"]
METHOD_LABELS = {
    "persistence": "Last value (persistence)",
    "drift": "Linear drift",
    "model": "Gradient boosting",
}


def _panel(df: pd.DataFrame) -> pd.DataFrame:
    """Build a year-by-country matrix of log births (gaps stay NaN)."""
    if df.duplicated(["Year", "Country Code"]).any():
        raise ValueError("Duplicate (Year, Country Code) rows found in forecast input.")
    wide = df.pivot(index="Year", columns="Country Code", values="Births").sort_index()
    if wide.empty:
        raise ValueError("Forecast input dataframe is empty.")
    full_index = range(int(wide.index.min()), int(wide.index.max()) + 1)
    return np.log(wide.reindex(full_index).where(lambda s: s > 0))


def _resolve_origins(logb: pd.DataFrame) -> range:
    min_year = int(logb.index.min())
    max_year = int(logb.index.max())
    last_origin = max_year - max(HORIZONS)
    first_origin = max(min_year + 6, last_origin - 7)
    if last_origin < first_origin:
        raise ValueError(
            f"Panel spanning {min_year}-{max_year} is too short for a 5-year rolling backtest "
            "(at least 12 years required)."
        )
    return range(first_origin, last_origin + 1)


def _features(logb: pd.DataFrame, t: int, h: int) -> pd.DataFrame:
    x = pd.DataFrame({"log_births": logb.loc[t]})
    for k in (1, 3, 5):
        x[f"g{k}"] = (logb.loc[t] - logb.loc[t - k]) / k
    x["h"] = h
    return x.dropna()


def predict(logb: pd.DataFrame, origin: int) -> pd.DataFrame:
    """Forecast horizons 1..5 using strictly observations at or before `origin`."""
    seen = logb.loc[:origin]
    train_parts = []
    for t in range(int(seen.index.min()) + 5, origin):
        for h in HORIZONS:
            if t + h <= origin:
                x = _features(seen, t, h)
                x["y"] = seen.loc[t + h] - seen.loc[t]
                valid = x.dropna()
                if not valid.empty:
                    train_parts.append(valid)

    if not train_parts:
        raise ValueError(f"Insufficient training observations up to origin={origin}.")
    train = pd.concat(train_parts, ignore_index=True)

    # Fit residual correction relative to the 5-year linear drift baseline.
    model = HistGradientBoostingRegressor(
        loss="absolute_error",
        max_depth=3,
        learning_rate=0.03,
        max_iter=200,
        min_samples_leaf=50,
        random_state=42,
    )
    model.fit(train[FEATURES], train["y"] - train["g5"] * train["h"])

    out = []
    for h in HORIZONS:
        x = _features(seen, origin, h)
        if x.empty:
            continue
        last = x["log_births"]
        drift = x["g5"] * h
        out.append(
            pd.DataFrame(
                {
                    "code": x.index,
                    "origin": origin,
                    "h": h,
                    "year": origin + h,
                    "persistence": last.to_numpy(),
                    "drift": (last + drift).to_numpy(),
                    "model": (last + drift + model.predict(x[FEATURES])).to_numpy(),
                }
            )
        )
    if not out:
        raise ValueError(f"No countries have complete 5-year lags at origin={origin}.")
    return pd.concat(out, ignore_index=True)


def backtest(logb: pd.DataFrame, origins: range | None = None) -> pd.DataFrame:
    selected_origins = origins if origins is not None else _resolve_origins(logb)
    res = pd.concat([predict(logb, o) for o in selected_origins], ignore_index=True)
    actual = (
        logb.stack()
        .rename("actual")
        .rename_axis(["year", "code"])
        .reset_index()
        .dropna()
    )
    return res.merge(actual, on=["year", "code"], how="inner")


def wape(res: pd.DataFrame, method: str) -> float:
    actual = np.exp(res["actual"])
    pred = np.exp(res[method])
    denom = float(actual.sum())
    if denom == 0.0:
        return float("nan")
    return float(100.0 * (actual - pred).abs().sum() / denom)


def half_width(res: pd.DataFrame, method: str, h: int, level: float) -> float:
    """Finite-sample split-conformal quantile of absolute log errors at horizon h."""
    subset = res[res["h"] == h]
    if subset.empty:
        return 0.0
    errors = (subset["actual"] - subset[method]).abs().to_numpy(dtype=float)
    n = len(errors)
    adj_level = min(1.0, math.ceil((n + 1) * level) / n)
    return float(np.quantile(errors, adj_level, method="linear"))


def coverage(res: pd.DataFrame, method: str, level: float, origins: range) -> float:
    """Compute empirical interval coverage using only settled prior errors."""
    hits: list[bool] = []
    for o in origins:
        for h in HORIZONS:
            past = res[res["year"] <= o]
            if (past["h"] == h).any():
                test = res[(res["origin"] == o) & (res["h"] == h)]
                if not test.empty:
                    err = (test["actual"] - test[method]).abs()
                    hw = half_width(past, method, h, level)
                    hits.extend((err <= hw).tolist())
    return float(100.0 * np.mean(hits)) if hits else float("nan")


def build_forecast(df: pd.DataFrame, level: float = 0.8) -> dict:
    """Run rolling-origin backtest, select best method by WAPE, and forecast 5 years ahead."""
    if not (0.0 < level < 1.0):
        raise ValueError(f"level must be between 0 and 1, got {level}.")

    logb = _panel(df)
    origins = _resolve_origins(logb)
    res = backtest(logb, origins=origins)

    scores = {m: round(wape(res, m), 2) for m in ("persistence", "drift", "model")}
    best = min(scores, key=scores.get)

    last_year = int(logb.index.max())
    future = predict(logb, last_year)
    names = df.drop_duplicates("Country Code").set_index("Country Code")["Country Name"]
    quantiles = {h: half_width(res, best, h, level) for h in HORIZONS}

    wape_by_horizon = {
        int(h): round(wape(res[res["h"] == h], best), 2)
        for h in HORIZONS
        if not res[res["h"] == h].empty
    }

    countries = {}
    for code, group in future.groupby("code"):
        history = np.exp(logb[code].dropna())
        countries[code] = {
            "name": str(names.get(code, code)),
            "history": [[int(y), round(float(v))] for y, v in history.items()],
            "forecast": [
                [
                    int(r.year),
                    round(float(np.exp(getattr(r, best)))),
                    round(float(np.exp(getattr(r, best) - quantiles[r.h]))),
                    round(float(np.exp(getattr(r, best) + quantiles[r.h]))),
                ]
                for r in group.sort_values("year").itertuples()
            ],
        }

    emp_cov = coverage(res, best, level, origins=origins)
    return {
        "method": best,
        "method_label": METHOD_LABELS[best],
        "wape": scores,
        "wape_by_horizon": wape_by_horizon,
        "level": round(level * 100),
        "coverage": round(emp_cov, 1) if math.isfinite(emp_cov) else None,
        "origin": last_year,
        "origins_evaluated": [int(min(origins)), int(max(origins))],
        "total_countries": int(logb.shape[1]),
        "excluded_countries": int(logb.shape[1] - len(countries)),
        "countries": countries,
    }