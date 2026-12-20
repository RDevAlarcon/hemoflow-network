"""Integración HTTP real ASGI, archivos reales; sin sustitución de transacciones."""
import csv
import hashlib
import inspect
import json
import math
import shutil
from datetime import date
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.intelligence.baseline import baseline_predictions, weekly_from_mean
from app.intelligence.inference import IntelligenceService, get_intelligence_service
from app.main import app


@pytest.fixture(scope="module")
def service():
    return IntelligenceService()


@pytest.fixture
def client(service):
    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_intelligence_service] = lambda: service
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def forecast_parameters(**overrides):
    return {"institution_code": "SYN-HOSP-01", "blood_group": "O-",
            "reference_date": "2025-12-24", **overrides}


def test_intelligence_status_and_five_read_only_openapi_contracts(client):
    result = client.get("/intelligence/status")
    assert result.status_code == 200
    assert result.json()["status"] == "available"
    schema = client.get("/openapi.json").json()
    paths = {path: value for path, value in schema["paths"].items()
             if path.startswith("/intelligence/")}
    assert len(paths) == 5
    assert all(set(methods) == {"get"} for methods in paths.values())
    assert all(methods["get"]["responses"]["200"]["content"]["application/json"]["schema"]
               for methods in paths.values())


def test_forecast_exact_frozen_formula_and_no_future_values(client, service):
    result = client.get("/intelligence/forecast", params=forecast_parameters())
    assert result.status_code == 200
    payload = result.json()
    assert payload["weekly_prediction"] == 10.75
    assert payload["history_days"] == 28
    assert payload["history_start"] == "2025-11-27"
    assert payload["history_end"] == "2025-12-24"
    assert payload["target_start"] == "2025-12-25"
    assert payload["target_end"] == "2025-12-31"
    assert "target" not in payload and "units_requested" not in payload
    rows = [row for row in service.snapshot().rows
            if row["institution_code"] == "SYN-HOSP-01" and row["blood_group"] == "O-"
            and "2025-11-27" <= row["date"] <= "2025-12-24"]
    assert payload["weekly_prediction"] == max(0, sum(r["units_requested"] for r in rows) / 4)
    assert payload["data_origin"] == "synthetic" and payload["experimental"] is True


def test_forecasts_match_all_2640_frozen_predictions(service):
    # Load once; forecast itself never uses these future labels/predictions.
    snapshot = service.snapshot()
    # Pure helper matches the selected training implementation on all saved means.
    for row in snapshot.predictions:
        day = date.fromisoformat(row["date"])
        history = [r["units_requested"] for r in snapshot.rows
                   if r["institution_code"] == row["institution_code"]
                   and r["blood_group"] == row["blood_group"]
                   and 0 <= (day - date.fromisoformat(r["date"])).days < 28]
        value = weekly_from_mean(sum(history) / 28)
        assert math.isclose(value, float(row["prediction"]), abs_tol=1e-12, rel_tol=0)
    assert baseline_predictions([-1, 0, 2]) == [0, 0, 14]


@pytest.mark.parametrize("reference,expected_status,history_days", [
    ("2025-01-01", "insufficient_data", 1), ("2025-01-27", "insufficient_data", 27),
    ("2025-01-28", "ok", 28), ("2025-12-31", "ok", 28),
])
def test_history_boundaries_no_imputation(client, reference, expected_status, history_days):
    response = client.get("/intelligence/forecast", params=forecast_parameters(reference_date=reference))
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == expected_status
    assert payload["history_days"] == history_days
    assert (payload["weekly_prediction"] is None) == (expected_status == "insufficient_data")


@pytest.mark.parametrize("overrides,status", [
    ({"institution_code": "999003"}, 422), ({"institution_code": "SYN-HOSP-99"}, 404),
    ({"institution_code": "../../.env"}, 422), ({"blood_group": "X+"}, 422),
    ({"reference_date": "2026-12-16"}, 422), ({"reference_date": "2024-12-31"}, 422),
    ({"reference_date": "2025-02-30"}, 422), ({"horizon_days": 8}, 422),
])
def test_invalid_forecast_parameters(client, overrides, status):
    response = client.get("/intelligence/forecast", params=forecast_parameters(**overrides))
    assert response.status_code == status


def test_dashboard_uses_real_comparison_evaluation_and_history(client):
    models = client.get("/intelligence/models")
    assert models.status_code == 200
    assert len(models.json()["candidates"]) == 7
    assert len(models.json()["folds"]) == 5
    assert models.json()["selection"]["selected"] == "moving_28"
    evaluation = client.get("/intelligence/evaluation")
    assert evaluation.status_code == 200
    assert evaluation.json()["selected"]["mae"] == pytest.approx(6.4676136363636365)
    assert evaluation.json()["segments"]["blood_group"]["O-"]["selected"]["wape"] == pytest.approx(
        .20588963740836141)
    assert len(evaluation.json()["predictions"]) == 2640
    summary = client.get("/intelligence/dataset/summary",
                         params={"institution_code": "SYN-HOSP-01", "blood_group": "O-"})
    assert summary.status_code == 200
    assert summary.json()["records"] == summary.json()["dates"] == 365
    assert all(r["institution_code"] == "SYN-HOSP-01" and r["blood_group"] == "O-"
               for r in summary.json()["history"])
    totals = summary.json()["statistics"]["totals"]
    assert totals["units_requested"] == totals["units_fulfilled"] + totals["units_unfulfilled"]


@pytest.mark.parametrize("state", ["absent", "corrupt", "corrupt_dataset", "wrong_selection"])
def test_missing_corrupt_artifacts_never_break_main_api(tmp_path, state):
    dataset, artifacts = tmp_path / "dataset", tmp_path / "experiment"
    if state != "absent":
        shutil.copytree("data/synthetic/gate5b1", dataset)
        shutil.copytree("data/synthetic/gate5b2", artifacts)
        if state == "corrupt":
            (artifacts / "test_metrics.json").write_text("{}", encoding="utf-8")
        elif state == "corrupt_dataset":
            with (dataset / "daily.csv").open("a", encoding="utf-8") as stream:
                stream.write("\n")
        else:
            path = artifacts / "frozen_selection.json"
            selection = json.loads(path.read_text())
            selection["selected"] = "random_forest"
            path.write_text(json.dumps(selection), encoding="utf-8")
            manifest_path = artifacts / "artifact_hashes.json"
            manifest = json.loads(manifest_path.read_text())
            manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    custom = IntelligenceService(dataset, artifacts)
    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_intelligence_service] = lambda: custom
    try:
        with TestClient(app) as client:
            assert client.get("/docs").status_code == 200
            assert client.get("/openapi.json").status_code == 200
            response = client.get("/intelligence/status")
            assert response.status_code == 200
            assert response.json()["status"] == ("unavailable" if state == "absent" else "corrupt")
            for path in ("models", "evaluation", "dataset/summary"):
                assert client.get("/intelligence/" + path).status_code == 503
            forecast = client.get("/intelligence/forecast", params=forecast_parameters())
            assert forecast.status_code == 503
            assert "instructions" in forecast.json()["detail"]
            assert str(tmp_path) not in forecast.text
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_cached_artifacts_are_rechecked_after_corruption(tmp_path):
    artifacts = tmp_path / "experiment"
    shutil.copytree("data/synthetic/gate5b2", artifacts)
    custom = IntelligenceService(artifacts_dir=artifacts)
    assert custom.status().status == "available"
    with (artifacts / "worker.log").open("a", encoding="utf-8") as stream:
        stream.write("corruption")
    assert custom.status().status == "corrupt"


def test_intelligence_has_no_clinical_session_dependency_or_optional_ml_imports():
    import app.intelligence.inference as inference
    source = inspect.getsource(inference)
    assert all(f"import {name}" not in source for name in ("numpy", "pandas", "sklearn", "joblib"))
    assert "app.db" not in source
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/intelligence/"):
            assert route.methods == {"GET"}
            assert [dependency.call for dependency in route.dependant.dependencies] == [
                get_intelligence_service]


def test_reads_leave_all_dataset_and_training_files_unchanged(client, service):
    paths = [p for directory in (service.dataset_dir, service.artifacts_dir)
             for p in directory.iterdir() if p.is_file()]
    before = {p: hashlib.sha256(p.read_bytes()).digest() for p in paths}
    for endpoint in ("status", "models", "evaluation", "dataset/summary"):
        assert client.get("/intelligence/" + endpoint).status_code == 200
    assert before == {p: hashlib.sha256(p.read_bytes()).digest() for p in paths}


def test_forecast_parameters_are_required(client):
    assert client.get("/intelligence/forecast").status_code == 422


def test_inference_uses_no_future_rows_by_independent_history_computation(service):
    # This origin precedes the final test; mean excludes every later date.
    reference = date(2025, 6, 1)
    with Path("data/synthetic/gate5b1/daily.csv").open(newline="") as stream:
        rows = [r for r in csv.DictReader(stream)
                if r["institution_code"] == "SYN-HOSP-03" and r["blood_group"] == "A+"
                and 0 <= (reference - date.fromisoformat(r["date"])).days < 28]
    assert len(rows) == 28
    result = service.forecast("SYN-HOSP-03", "A+", reference)
    assert result.weekly_prediction == pytest.approx(sum(int(r["units_requested"]) for r in rows) / 4)
