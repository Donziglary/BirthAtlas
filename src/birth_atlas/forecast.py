"""Global birth-count forecaster with rolling-origin backtest and conformal intervals."""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

HORIZONS = range(1, 6)
ORIGINS = range(2008, 2016)   # every origin has all 5 targets observed (<= 2020)
FEATURES = ["h", "log_births", "g1", "g3", "g5"]


def _panel(df):
    """year x country matrix of log births (gaps stay NaN)."""
    wide = df.pivot(index="Year", columns="Country Code", values="Births")
    wide = wide.reindex(range(wide.index.min(), wide.index.max() + 1))
    return np.log(wide.where(wide > 0))


def _features(logb, t, h):
    x = pd.DataFrame({"log_births": logb.loc[t]})
    for k in (1, 3, 5):
        x[f"g{k}"] = (logb.loc[t] - logb.loc[t - k]) / k
    x["h"] = h
    return x.dropna()


def predict(logb, origin):
    """All methods, using only data up to `origin`."""
    seen = logb.loc[:origin]
    train = []
    for t in range(seen.index.min() + 5, origin):
        for h in HORIZONS:
            if t + h <= origin:           # no leakage: target must be known
                x = _features(seen, t, h)
                x["y"] = seen.loc[t + h] - seen.loc[t]
                train.append(x.dropna())
    train = pd.concat(train)
    # Model learns only the correction to the drift baseline.
    model = HistGradientBoostingRegressor(
        loss="absolute_error", max_depth=3, learning_rate=0.03,
        max_iter=200, min_samples_leaf=50, random_state=42)
    model.fit(train[FEATURES], train["y"] - train["g5"] * train["h"])

    out = []
    for h in HORIZONS:
        x = _features(seen, origin, h)
        last, drift = x["log_births"], x["g5"] * h
        out.append(pd.DataFrame({
            "code": x.index, "origin": origin, "h": h, "year": origin + h,
            "persistence": last, "drift": last + drift,
            "model": last + drift + model.predict(x[FEATURES])}))
    return pd.concat(out, ignore_index=True)


def backtest(logb):
    res = pd.concat([predict(logb, o) for o in ORIGINS], ignore_index=True)
    actual = logb.stack().rename("actual").rename_axis(["year", "code"]).reset_index().dropna()
    return res.merge(actual, on=["year", "code"])


def wape(res, method):
    a, p = np.exp(res["actual"]), np.exp(res[method])
    return float(100 * (a - p).abs().sum() / a.sum())


def half_width(res, method, h, level):
    """Conformal-style quantile of absolute log errors at horizon h."""
    r = res[res["h"] == h]
    return float(np.quantile((r["actual"] - r[method]).abs(), level))


def coverage(res, method, level):
    """Calibrate only on errors already observed at each test origin."""
    hits = []
    for o in ORIGINS:
        for h in HORIZONS:
            past = res[res["year"] <= o]
            if (past["h"] == h).any():
                test = res[(res["origin"] == o) & (res["h"] == h)]
                err = (test["actual"] - test[method]).abs()
                hits.extend(err <= half_width(past, method, h, level))
    return float(100 * np.mean(hits))


def build_forecast(df, level=0.8):
    logb = _panel(df)
    res = backtest(logb)
    scores = {m: round(wape(res, m), 2) for m in ("persistence", "drift", "model")}
    best = min(scores, key=scores.get)   # ship whichever actually wins
    last_year = int(logb.index.max())
    future = predict(logb, last_year)
    names = df.drop_duplicates("Country Code").set_index("Country Code")["Country Name"]
    q = {h: half_width(res, best, h, level) for h in HORIZONS}

    countries = {}
    for code, g in future.groupby("code"):
        hist = np.exp(logb[code].dropna())
        countries[code] = {
            "name": names[code],
            "history": [[int(y), round(float(v))] for y, v in hist.items()],
            "forecast": [[int(r.year),
                          round(float(np.exp(getattr(r, best)))),
                          round(float(np.exp(getattr(r, best) - q[r.h]))),
                          round(float(np.exp(getattr(r, best) + q[r.h])))]
                         for r in g.itertuples()]}
    return {"method": best, "wape": scores, "level": round(level * 100),
            "coverage": round(coverage(res, best, level), 1),
            "origin": last_year, "countries": countries}
