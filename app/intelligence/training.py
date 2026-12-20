"""Entrenamiento offline acotado; ejecutar con python -m app.intelligence.training."""
import argparse
import ctypes
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from app.intelligence.baseline import DATASET_SHA256, baseline_predictions

EXPECTED_SHA = DATASET_SHA256
THREAD_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
              "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS")


def available_memory():
    if os.name == "nt":
        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in
                ("total", "available", "page_total", "page_available", "virtual_total",
                 "virtual_available", "extended")]
        memory = Memory()
        memory.length = ctypes.sizeof(memory)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            raise RuntimeError("Cannot determine available memory")
        return memory.available
    return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")


def save_json(path, content):
    path.write_text(json.dumps(content, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def finalize_hashes(output):
    save_json(output / "artifact_hashes.json", {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(output.iterdir())
        if path.is_file() and path.name != "artifact_hashes.json"})


def check_resources(output):
    if (output / "STOP").exists() or available_memory() < 1024**3:
        raise RuntimeError("Resource stop: memory below 1 GiB or time budget reached")


def pipeline(estimator, scaled=False):
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    from app.intelligence.features import CATEGORICAL, NUMERIC

    preprocessing = ColumnTransformer([
        ("numeric", StandardScaler() if scaled else "passthrough", NUMERIC),
        ("categories", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
    ])
    return Pipeline([("preprocess", preprocessing), ("model", estimator)])


def run_training(dataset, output):
    # Imported only in a worker whose environment already limits native threads.
    import joblib
    import numpy as np
    import pandas as pd
    from sklearn.base import clone
    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.inspection import permutation_importance
    from sklearn.linear_model import LinearRegression, Ridge
    from sklearn.metrics import make_scorer
    from sklearn.model_selection import GridSearchCV, RandomizedSearchCV
    from threadpoolctl import threadpool_info, threadpool_limits

    from app.intelligence.evaluation import choose_model, metrics, nonnegative
    from app.intelligence.features import (
        FEATURES, build_features, chronological_split, temporal_folds,
    )
    from app.intelligence.synthetic import Config, generate, validate_artifacts

    start = time.perf_counter()
    memory_initial = available_memory()
    check_resources(output)
    if hashlib.sha256(dataset.read_bytes()).hexdigest() != EXPECTED_SHA:
        raise ValueError("Dataset hash differs from approved Gate 5B.1")
    metadata, _ = validate_artifacts(dataset.parent)
    # Reproduce all 14,600 rows from seed 42 before touching any model.
    raw = pd.read_csv(dataset)
    reproduced, _ = generate(Config())
    pd.testing.assert_frame_equal(raw, pd.DataFrame(reproduced), check_dtype=False)
    featured = build_features(raw)
    development, test, purged = chronological_split(raw, featured)
    folds, descriptions = temporal_folds(development)
    x, y = development[FEATURES], development["target"]
    versions = {name: importlib.metadata.version(name) for name in
                ("numpy", "pandas", "scikit-learn", "scipy", "joblib", "threadpoolctl")}
    config = {"seed": 42, "dataset_sha256": EXPECTED_SHA, "versions": versions,
              "python": sys.version, "features": FEATURES, "prediction_policy": "clip at zero",
              "folds": descriptions, "n_jobs": 1, "pre_dispatch": 1, "max_native_threads": 2,
              "raw_rows": len(raw), "featured_rows": len(featured),
              "development_rows": len(development), "test_rows": len(test),
              "purged_rows": len(purged), "raw_development_end": "2025-10-19",
              "raw_test_start": "2025-10-20", "metadata_policy": metadata["policy_version"],
              "development_first": str(development["date"].min().date()),
              "development_last": str(development["date"].max().date()),
              "test_first": str(test["date"].min().date()),
              "test_last": str(test["date"].max().date()),
              "initial_available_bytes": memory_initial}
    save_json(output / "configuration.json", config)

    def loss(actual, predicted):
        return metrics(actual, predicted)["mae"]

    scorer = make_scorer(loss, greater_is_better=False)
    results, best_parameters, estimators = [], {}, {}

    def evaluate(name, estimator=None, window=None):
        fold_results = []
        for number, (train, validation) in enumerate(folds, 1):
            check_resources(output)
            fit_start = time.perf_counter()
            model = clone(estimator) if estimator is not None else None
            if model is not None:
                model.fit(x.iloc[train], y.iloc[train])
            fit_seconds = time.perf_counter() - fit_start
            predict_start = time.perf_counter()
            prediction = (model.predict(x.iloc[validation]) if model is not None
                          else baseline_predictions(x.iloc[validation][f"mean_{window}"]))
            predict_seconds = time.perf_counter() - predict_start
            train_prediction = (model.predict(x.iloc[train]) if model is not None
                                else baseline_predictions(x.iloc[train][f"mean_{window}"]))
            fold_results.append({"fold": number, "validation": metrics(y.iloc[validation], prediction),
                                 "training": metrics(y.iloc[train], train_prediction),
                                 "fit_seconds": fit_seconds, "inference_seconds": predict_seconds})
        errors = [f["validation"]["mae"] for f in fold_results]
        result = {"name": name, "mean_mae": float(np.mean(errors)),
                  "std_mae": float(np.std(errors)), "fold_mae": errors, "folds": fold_results,
                  "mean_train_mae": float(np.mean([f["training"]["mae"] for f in fold_results]))}
        results.append(result)
        save_json(output / "cross_validation.json", results)
        print("CV_COMPLETED", name, round(result["mean_mae"], 5), flush=True)

    with threadpool_limits(limits=2):
        for window in (7, 14, 28):
            evaluate(f"moving_{window}", window=window)
        linear = pipeline(LinearRegression(n_jobs=1), scaled=True)
        estimators["linear"] = linear
        best_parameters["linear"] = {}
        evaluate("linear", linear)
        candidates = [
            ("ridge", pipeline(Ridge(), scaled=True),
             {"model__alpha": [.01, .1, 1, 10, 100, 1000, 10000]}, False),
            ("random_forest", pipeline(RandomForestRegressor(random_state=42, n_jobs=1)), {
                "model__n_estimators": [50, 100, 150], "model__max_depth": [4, 8, 12, None],
                "model__min_samples_leaf": [2, 5, 10],
                "model__max_features": [.5, .75, 1.0]}, True),
            ("hist_gradient", pipeline(HistGradientBoostingRegressor(
                random_state=42, early_stopping=False)), {
                "model__learning_rate": [.03, .05, .1], "model__max_iter": [50, 100, 150],
                "model__max_leaf_nodes": [15, 31], "model__min_samples_leaf": [10, 20, 40],
                "model__l2_regularization": [0, .1, 1, 10]}, True),
        ]
        for name, estimator, space, randomized in candidates:
            check_resources(output)
            search_args = dict(scoring=scorer, cv=folds, n_jobs=1, pre_dispatch=1,
                               refit=False, return_train_score=True, error_score="raise")
            if randomized:
                search = RandomizedSearchCV(estimator, space, n_iter=10,
                                            random_state=42, **search_args)
            else:
                search = GridSearchCV(estimator, space, **search_args)
            search_start = time.perf_counter()
            search.fit(x, y)
            check_resources(output)
            pd.DataFrame(search.cv_results_).to_csv(output / f"search_{name}.csv", index=False)
            best_parameters[name] = search.best_params_
            chosen = clone(estimator).set_params(**search.best_params_)
            estimators[name] = chosen
            evaluate(name, chosen)
            results[-1]["search_seconds"] = time.perf_counter() - search_start
            results[-1]["best_parameters"] = search.best_params_
            save_json(output / "cross_validation.json", results)
        selection = choose_model(results)
        name = selection["selected"]
        best_baseline = selection["baseline"]
        frozen = {**selection, "hyperparameters": best_parameters.get(name, {}),
                  "prediction_policy": "clip at zero", "frozen_before_test": True}
        save_json(output / "frozen_selection.json", frozen)
        # Interpretability uses only the last temporal validation fold, never final test.
        if not name.startswith("moving_"):
            train, validation = folds[-1]
            interpreter = clone(estimators[name]).fit(x.iloc[train], y.iloc[train])
            sample = np.random.default_rng(42).choice(validation, min(800, len(validation)), False)
            importance = permutation_importance(interpreter, x.iloc[sample], y.iloc[sample],
                                                scoring=scorer, n_repeats=3, random_state=42,
                                                n_jobs=1)
            pd.DataFrame({"feature": FEATURES, "mae_increase": importance.importances_mean,
                          "std": importance.importances_std}).sort_values(
                              "mae_increase", ascending=False).to_csv(
                                  output / "permutation_importance.csv", index=False)
        else:
            save_json(output / "interpretability.json", {
                "method": "baseline formula", "formula": f"7 * mean_{name.split('_')[1]}",
                "permutation": "not applicable to fitted multivariate model"})
        check_resources(output)
        # Final fitting uses only purged development; no reselection after this line.
        fit_start = time.perf_counter()
        model = None if name.startswith("moving_") else clone(estimators[name]).fit(x, y)
        final_fit_seconds = time.perf_counter() - fit_start
        predict_start = time.perf_counter()
        prediction = (baseline_predictions(test[f"mean_{name.split('_')[1]}"]) if model is None
                      else model.predict(test[FEATURES]))
        inference_seconds = time.perf_counter() - predict_start
        prediction = nonnegative(prediction)
        baseline_prediction = nonnegative(baseline_predictions(
            test[f"mean_{best_baseline.split('_')[1]}"]))
        if model is not None:
            joblib.dump(model, output / "selected_model.joblib", compress=3)
        predictions = test[["date", "institution_code", "blood_group", "component", "target"]].copy()
        predictions["prediction"], predictions["baseline"] = prediction, baseline_prediction
        predictions.to_csv(output / "test_predictions.csv", index=False)
        final_metrics = {"selected": metrics(test["target"], prediction),
                         "baseline": metrics(test["target"], baseline_prediction),
                         "final_fit_seconds": final_fit_seconds,
                         "inference_seconds": inference_seconds, "segments": {}}
        for column in ("institution_code", "blood_group"):
            final_metrics["segments"][column] = {
                key: {"selected": metrics(group["target"], group["prediction"]),
                      "baseline": metrics(group["target"], group["baseline"]), "rows": len(group)}
                for key, group in predictions.groupby(column)}
        save_json(output / "test_metrics.json", final_metrics)
        config["threadpools"] = [{k: p[k] for k in ("internal_api", "num_threads")}
                                 for p in threadpool_info()]
    config["final_available_bytes"] = available_memory()
    config["total_training_seconds"] = time.perf_counter() - start
    check_resources(output)
    save_json(output / "configuration.json", config)
    save_json(output / "artifact_hashes.json", {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir())
        if p.is_file() and p.name not in ("artifact_hashes.json", "resources.json", "worker.log")})
    print("TRAINING_PASS", json.dumps({"selected": name, "test": final_metrics["selected"],
                                      "seconds": config["total_training_seconds"]}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/synthetic/gate5b1/daily.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/synthetic/gate5b2"))
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2] / "data/synthetic"
    output = args.output.resolve()
    if not output.is_relative_to(root.resolve()) or output == root.resolve():
        parser.error("Output must be a dedicated directory under data/synthetic")
    if args.worker:
        try:
            run_training(args.dataset, output)
        except Exception as error:
            save_json(output / "failure.json", {"status": "PARTIAL", "error": str(error)})
            raise
        return
    if output.exists():
        parser.error("Output exists; use a new directory, no overwriting")
    initial = available_memory()
    if initial < 1024**3:
        parser.error("PARTIAL: available memory below 1 GiB")
    output.mkdir(parents=True)
    environment = dict(os.environ, **{key: "2" for key in THREAD_ENV})
    started, minimum, stopped = time.perf_counter(), initial, None
    with (output / "worker.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-m", "app.intelligence.training", "--worker",
                                    "--dataset", str(args.dataset), "--output", str(output)],
                                   env=environment, stdout=log, stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                current = available_memory()
                minimum = min(minimum, current)
                if current < 1024**3 or time.perf_counter() - started > 20 * 60:
                    stopped = "memory below 1 GiB" if current < 1024**3 else "20 minute budget"
                    (output / "STOP").write_text(stopped, encoding="utf-8")
                    try:
                        process.wait(timeout=5)  # Worker stops at the next operation boundary.
                    except subprocess.TimeoutExpired:
                        process.terminate()  # Only this worker; no DB or shared service involved.
                        process.wait(timeout=10)
                    break
                time.sleep(.5)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
    resource_result = {"initial_available_bytes": initial, "minimum_available_bytes": minimum,
                       "final_available_bytes": available_memory(), "stop_reason": stopped,
                       "worker_exit": process.returncode, "wall_seconds": time.perf_counter() - started,
                       "status": "PASS" if process.returncode == 0 and stopped is None else "PARTIAL"}
    save_json(output / "resources.json", resource_result)
    finalize_hashes(output)  # Includes closed log and final supervisor resource measurements.
    print(json.dumps(resource_result, indent=2))
    print((output / "worker.log").read_text(encoding="utf-8")[-8000:])
    raise SystemExit(0 if resource_result["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
