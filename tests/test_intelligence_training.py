"""Pruebas Intelligence puras: no conexiones PostgreSQL ni servicios Docker."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import Ridge
from sklearn.model_selection import ParameterSampler
from threadpoolctl import threadpool_limits

from app.intelligence.evaluation import choose_model, metrics, nonnegative
from app.intelligence.features import (
    FEATURES, NUMERIC, build_features, chronological_split, temporal_folds,
)
from app.intelligence.training import (
    EXPECTED_SHA, available_memory, check_resources, finalize_hashes, pipeline,
)


@pytest.fixture(scope="module")
def official_synthetic():
    import hashlib
    path = Path("data/synthetic/gate5b1/daily.csv")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == EXPECTED_SHA
    raw = pd.read_csv(path)
    featured = build_features(raw)
    return raw, featured


@pytest.fixture
def simple_series():
    rows = []
    for institution, scale in (("SYN-1", 0), ("SYN-2", 100)):
        for t, day in enumerate(pd.date_range("2025-01-01", periods=90)):
            rows.append(dict(date=day, institution_code=institution, blood_group="O-",
                             component="RBC", units_requested=t + scale, closing_stock=10,
                             units_unfulfilled=2, units_received=3, units_expired=0, safety_stock=5))
    return pd.DataFrame(rows)


def test_target_is_next_seven_days_not_today_or_fulfilled(simple_series):
    data = build_features(simple_series)
    row = data[(data.institution_code == "SYN-1") & (data.date == "2025-01-29")].iloc[0]
    assert row.target == sum(range(29, 36))
    assert row.demand_t == 28
    assert data.date.max() == pd.Timestamp("2025-03-24")  # final seven dates excluded
    assert len(data) == (90 - 28 - 7) * 2


def test_lags_rolling_and_series_isolation(simple_series):
    data = build_features(simple_series)
    rows = data[data.date == "2025-01-29"].set_index("institution_code")
    row = rows.loc["SYN-1"]
    assert [row[f"lag_{n}"] for n in (1, 7, 14, 28)] == [27, 21, 14, 0]
    assert row.mean_7 == np.mean(range(22, 29))
    assert row.std_7 == pytest.approx(np.std(range(22, 29)))
    assert rows.loc["SYN-2"].target - row.target == 700
    assert rows.loc["SYN-2"].mean_28 - row.mean_28 == 100


def test_future_changes_cannot_change_current_features(simple_series):
    initial = build_features(simple_series)
    perturbed = simple_series.copy()
    after = perturbed.date > pd.Timestamp("2025-02-15")
    for field in ("units_requested", "closing_stock", "units_received", "units_unfulfilled"):
        perturbed.loc[after, field] += 10000
    modified = build_features(perturbed)
    cutoff = initial.date <= pd.Timestamp("2025-02-15")
    pd.testing.assert_frame_equal(initial.loc[cutoff, FEATURES], modified.loc[cutoff, FEATURES])
    assert not initial.target.equals(modified.target)
    assert "target" not in FEATURES and "units_fulfilled" not in FEATURES


def test_raw_80_20_split_and_purged_horizons(official_synthetic):
    raw, featured = official_synthetic
    development, test, purged = chronological_split(raw, featured)
    dates = sorted(raw.date.unique())
    assert dates[int(len(dates) * .8)] == "2025-10-20"
    assert len(development) == 10280
    assert len(test) == 2640
    assert len(purged) == 280
    assert development.date.min() == pd.Timestamp("2025-01-29")
    assert development.date.max() == pd.Timestamp("2025-10-12")
    assert purged.date.min() == pd.Timestamp("2025-10-13")
    assert purged.date.max() == pd.Timestamp("2025-10-19")
    assert test.date.min() == pd.Timestamp("2025-10-20")
    assert test.date.max() == pd.Timestamp("2025-12-24")
    assert development.date.max() + pd.Timedelta(days=7) < test.date.min()


def test_five_shared_expanding_folds_have_seven_day_gap(official_synthetic):
    development, test, _ = chronological_split(*official_synthetic)
    folds, descriptions = temporal_folds(development)
    assert len(folds) == len(descriptions) == 5
    previous_train_dates = set()
    for train, validation in folds:
        a, b = development.iloc[train], development.iloc[validation]
        assert b.date.nunique() == 28
        assert (b.date.min() - a.date.max()).days == 8
        assert a.date.max() + pd.Timedelta(days=7) < b.date.min()
        assert b.date.max() + pd.Timedelta(days=7) < test.date.min()
        assert (a.groupby("date").size() == 40).all()
        assert (b.groupby("date").size() == 40).all()
        assert previous_train_dates.issubset(set(a.date))
        previous_train_dates = set(a.date)


def test_metrics_clipping_bias_and_zero_denominator():
    result = metrics([0, 2], [-3, 4])
    assert result == {"mae": 1., "rmse": np.sqrt(2), "wape": 1., "bias": 1.}
    assert metrics([0, 0], [0, 2])["wape"] is None
    assert metrics([4], [1])["bias"] == -3
    np.testing.assert_array_equal(nonnegative([-100, 0, 3]), [0, 0, 3])


@pytest.mark.parametrize("actual,predicted", [([], []), ([1], [1, 2]), ([-1], [0]),
                                                   ([1], [float("nan")]), ([float("inf")], [1])])
def test_invalid_metric_inputs(actual, predicted):
    with pytest.raises(ValueError):
        metrics(actual, predicted)


@pytest.mark.parametrize("learned,expected", [([9, 9, 9, 9, 9], "ridge"),
                                             ([9, 9, 9, 11, 11], "moving_7"),
                                             ([9.9]*5, "moving_7"), ([10]*5, "moving_7")])
def test_validation_only_selection_prefers_baseline_without_consistent_gain(learned, expected):
    results = [{"name": "moving_7", "fold_mae": [10]*5, "mean_mae": 10},
               {"name": "ridge", "fold_mae": learned, "mean_mae": float(np.mean(learned))}]
    assert choose_model(results)["selected"] == expected


def test_preprocessing_is_fit_only_on_training_and_reproducible(official_synthetic):
    development, _, _ = chronological_split(*official_synthetic)
    folds, _ = temporal_folds(development)
    train, validation = folds[0]
    with threadpool_limits(limits=2):
        first = pipeline(Ridge(alpha=10), scaled=True)
        second = pipeline(Ridge(alpha=10), scaled=True)
        x, y = development[FEATURES], development.target
        first.fit(x.iloc[train], y.iloc[train])
        second.fit(x.iloc[train], y.iloc[train])
        np.testing.assert_allclose(first.predict(x.iloc[validation]),
                                   second.predict(x.iloc[validation]), rtol=0, atol=0)
        scaler = first.named_steps["preprocess"].named_transformers_["numeric"]
        np.testing.assert_allclose(scaler.mean_, x.iloc[train][NUMERIC].mean())


def test_randomized_search_configuration_is_reproducible():
    space = {"n_estimators": [50, 100, 150], "max_depth": [4, 8, 12, None]}
    assert list(ParameterSampler(space, n_iter=10, random_state=42)) == list(
        ParameterSampler(space, n_iter=10, random_state=42))


def test_memory_measurement_available_without_services():
    assert available_memory() > 0


def test_explicit_resource_stop_is_honored_without_training(tmp_path):
    (tmp_path / "STOP").write_text("resource limit", encoding="utf-8")
    with pytest.raises(RuntimeError, match="Resource stop"):
        check_resources(tmp_path)


def test_artifact_hash_manifest_covers_final_log_and_resources(tmp_path):
    import hashlib
    import json
    (tmp_path / "worker.log").write_text("closed log", encoding="utf-8")
    (tmp_path / "resources.json").write_text('{}', encoding="utf-8")
    finalize_hashes(tmp_path)
    manifest = json.loads((tmp_path / "artifact_hashes.json").read_text())
    assert set(manifest) == {"worker.log", "resources.json"}
    for name, expected in manifest.items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == expected


@pytest.mark.parametrize("defect", ["duplicate", "missing_day"])
def test_invalid_series_rejected(simple_series, defect):
    raw = (pd.concat([simple_series, simple_series.iloc[[0]]]) if defect == "duplicate"
           else simple_series.drop(index=4))
    with pytest.raises(ValueError):
        build_features(raw)
