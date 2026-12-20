"""Features al cierre t, objetivo t+1..t+7 y cortes por fechas únicas."""
import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit

CATEGORICAL = ["institution_code", "blood_group"]
NUMERIC = [
    "demand_t", "lag_1", "lag_7", "lag_14", "lag_28",
    "mean_7", "mean_14", "mean_28", "std_7", "std_14", "std_28",
    "weekday", "month", "year_sin", "year_cos", "week_sin", "week_cos",
    "closing_stock", "units_unfulfilled", "units_received", "units_expired", "safety_stock",
]
FEATURES = NUMERIC + CATEGORICAL


def build_features(raw):
    data = raw.copy()
    data["date"] = pd.to_datetime(data["date"])
    keys = ["institution_code", "blood_group", "component"]
    if data.duplicated(keys + ["date"]).any():
        raise ValueError("Duplicate series/date")
    data = data.sort_values(keys + ["date"]).reset_index(drop=True)
    grouped = data.groupby(keys, sort=False)
    if not grouped["date"].diff().dropna().eq(pd.Timedelta(days=1)).all():
        raise ValueError("Nonconsecutive daily series")
    demand = grouped["units_requested"]
    data["target"] = pd.concat([demand.shift(-i) for i in range(1, 8)], axis=1).sum(
        axis=1, min_count=7)
    data["demand_t"] = data["units_requested"]
    for lag in (1, 7, 14, 28):
        data[f"lag_{lag}"] = demand.shift(lag)
    for window in (7, 14, 28):
        data[f"mean_{window}"] = demand.transform(lambda x: x.rolling(window).mean())
        data[f"std_{window}"] = demand.transform(lambda x: x.rolling(window).std(ddof=0))
    data["weekday"] = data["date"].dt.dayofweek
    data["month"] = data["date"].dt.month
    angle = 2 * np.pi * data["date"].dt.dayofyear / 365.25
    data["year_sin"], data["year_cos"] = np.sin(angle), np.cos(angle)
    angle = 2 * np.pi * data["weekday"] / 7
    data["week_sin"], data["week_cos"] = np.sin(angle), np.cos(angle)
    return data.dropna(subset=FEATURES + ["target"]).sort_values(
        ["date", *keys]).reset_index(drop=True)


def chronological_split(raw, featured):
    dates = np.sort(pd.to_datetime(raw["date"]).unique())
    cut = int(len(dates) * .8)
    test_start = pd.Timestamp(dates[cut])
    development = featured.loc[featured["date"] + pd.Timedelta(days=7) < test_start].copy()
    test = featured.loc[featured["date"] >= test_start].copy()
    purged = featured.loc[(featured["date"] < test_start)
                          & (featured["date"] + pd.Timedelta(days=7) >= test_start)].copy()
    if development.empty or test.empty:
        raise ValueError("Insufficient development or test dates")
    assert development["date"].max() + pd.Timedelta(days=7) < test["date"].min()
    return development.reset_index(drop=True), test.reset_index(drop=True), purged


def temporal_folds(development):
    dates = np.sort(development["date"].unique())
    folds, descriptions = [], []
    splitter = TimeSeriesSplit(n_splits=5, test_size=28, gap=7)
    for number, (train_dates, validation_dates) in enumerate(splitter.split(dates), 1):
        train = np.flatnonzero(development["date"].isin(dates[train_dates]))
        validation = np.flatnonzero(development["date"].isin(dates[validation_dates]))
        last = development.iloc[train]["date"].max()
        first = development.iloc[validation]["date"].min()
        assert last + pd.Timedelta(days=7) < first
        folds.append((train, validation))
        descriptions.append({
            "fold": number, "train_start": str(pd.Timestamp(dates[train_dates[0]]).date()),
            "train_end": str(last.date()), "validation_start": str(first.date()),
            "validation_end": str(pd.Timestamp(dates[validation_dates[-1]]).date()),
            "train_rows": len(train), "validation_rows": len(validation), "gap_dates": 7,
        })
    return folds, descriptions
