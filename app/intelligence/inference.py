"""Inferencia y lectura de evidencia local; sin SQL, Pandas, sklearn ni Joblib."""
import csv
import hashlib
import io
import json
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from threading import RLock

from app.intelligence.baseline import (
    DATASET_SHA256, HISTORY_DAYS, HORIZON_DAYS, MODEL_ID, weekly_from_mean,
)
from app.intelligence.contracts import (
    DatasetResponse, EvaluationResponse, ForecastResponse, ModelsResponse, StatusResponse,
)
from app.intelligence.synthetic import Config, FIELDS, GROUPS, INSTITUTIONS, QUANTITIES
from app.intelligence.synthetic import summarize, validate

ARTIFACT_NAMES = (
    "configuration.json", "cross_validation.json", "frozen_selection.json",
    "interpretability.json", "resources.json", "search_hist_gradient.csv",
    "search_random_forest.csv", "search_ridge.csv", "test_metrics.json",
    "test_predictions.csv", "worker.log",
)


class ArtifactsUnavailable(Exception):
    def __init__(self, state="unavailable"):
        self.state = state


class InvalidForecast(ValueError):
    def __init__(self, detail, code=422):
        super().__init__(detail)
        self.code = code


@dataclass(frozen=True)
class Snapshot:
    rows: tuple
    summary: dict
    configuration: dict
    comparison: list
    selection: dict
    interpretation: dict
    evaluation: dict
    predictions: tuple


class IntelligenceService:
    def __init__(self, dataset_dir=None, artifacts_dir=None):
        root = Path(__file__).resolve().parents[2] / "data/synthetic"
        self.dataset_dir = Path(dataset_dir) if dataset_dir is not None else root / "gate5b1"
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir is not None else root / "gate5b2"
        self._signature = None
        self._snapshot = None
        self._lock = RLock()

    def snapshot(self):
        # Every request rehashes content; cached validation cannot mask later corruption.
        with self._lock:
            try:
                dataset = {name: (self.dataset_dir / name).read_bytes() for name in
                           ("daily.csv", "batches.jsonl", "summary.json", "metadata.json")}
                artifacts = {name: (self.artifacts_dir / name).read_bytes() for name in
                             (*ARTIFACT_NAMES, "artifact_hashes.json")}
            except FileNotFoundError:
                raise ArtifactsUnavailable() from None
            except OSError:
                raise ArtifactsUnavailable("corrupt") from None
            signature = tuple(hashlib.sha256(value).digest()
                              for value in (*dataset.values(), *artifacts.values()))
            if signature == self._signature:
                return self._snapshot
            try:
                snapshot = self._validate_snapshot(dataset, artifacts)
            except (ValueError, TypeError, KeyError, OverflowError, csv.Error):
                raise ArtifactsUnavailable("corrupt") from None
            self._signature, self._snapshot = signature, snapshot
            return snapshot

    @staticmethod
    def _validate_snapshot(dataset, artifacts):
        if hashlib.sha256(dataset["daily.csv"]).hexdigest() != DATASET_SHA256:
            raise ValueError("Dataset mismatch")
        metadata = json.loads(dataset["metadata.json"])
        for name in ("daily.csv", "batches.jsonl", "summary.json"):
            if hashlib.sha256(dataset[name]).hexdigest() != metadata["sha256"][name]:
                raise ValueError("Dataset artifact mismatch")
        manifest = json.loads(artifacts["artifact_hashes.json"])
        if set(manifest) != set(ARTIFACT_NAMES):
            raise ValueError("Unexpected artifact manifest")
        for name in ARTIFACT_NAMES:
            if hashlib.sha256(artifacts[name]).hexdigest() != manifest[name]:
                raise ValueError("Training artifact mismatch")
        reader = csv.DictReader(io.StringIO(dataset["daily.csv"].decode("utf-8")))
        if tuple(reader.fieldnames) != FIELDS:
            raise ValueError("Dataset contract mismatch")
        rows = [{k: int(v) if k in QUANTITIES else v for k, v in row.items()} for row in reader]
        traces = [json.loads(line) for line in dataset["batches.jsonl"].splitlines()]
        config = metadata["config"]
        if config != {"seed": 42, "start": "2025-01-01", "days": 365}:
            raise ValueError("Unapproved simulation configuration")
        validate(rows, traces, Config())
        summary = json.loads(dataset["summary.json"])
        if summary != summarize(rows):
            raise ValueError("Summary mismatch")
        configuration = json.loads(artifacts["configuration.json"])
        selection = json.loads(artifacts["frozen_selection.json"])
        comparison = json.loads(artifacts["cross_validation.json"])
        interpretation = json.loads(artifacts["interpretability.json"])
        evaluation = json.loads(artifacts["test_metrics.json"])
        predictions = list(csv.DictReader(io.StringIO(
            artifacts["test_predictions.csv"].decode("utf-8"))))
        if (configuration["dataset_sha256"] != DATASET_SHA256
                or selection["selected"] != MODEL_ID or selection["baseline"] != MODEL_ID
                or selection["frozen_before_test"] is not True
                or len(comparison) != 7 or len(configuration["folds"]) != 5
                or len(predictions) != 2640):
            raise ValueError("Frozen experiment mismatch")
        ModelsResponse(candidates=comparison, folds=configuration["folds"],
                       selection=selection, interpretation=interpretation)
        EvaluationResponse(**evaluation, predictions=predictions)
        return Snapshot(tuple(rows), summary, configuration, comparison, selection,
                        interpretation, evaluation, tuple(predictions))

    def status(self):
        try:
            self.snapshot()
        except ArtifactsUnavailable as error:
            return StatusResponse(status=error.state, detail=(
                "Artefactos ausentes; generar/verificar explícitamente."
                if error.state == "unavailable" else "Integridad inválida; inferencia deshabilitada."))
        return StatusResponse(status="available", detail="Dataset y evidencia congelada verificados.")

    @staticmethod
    def _selection(institution_code, blood_group):
        if institution_code is not None and institution_code not in INSTITUTIONS:
            raise InvalidForecast("Establecimiento sintético desconocido; no admite instituciones oficiales.",
                                  404)
        if blood_group is not None and blood_group not in GROUPS:
            raise InvalidForecast("Grupo sanguíneo desconocido.")

    def forecast(self, institution_code, blood_group, reference_date):
        self._selection(institution_code, blood_group)
        snapshot = self.snapshot()
        first, last = date(2025, 1, 1), date(2025, 12, 31)
        if not first <= reference_date <= last:
            raise InvalidForecast("Fecha fuera del rango sintético 2025-01-01 a 2025-12-31.")
        start = reference_date - timedelta(days=HISTORY_DAYS - 1)
        history = [row for row in snapshot.rows
                   if row["institution_code"] == institution_code
                   and row["blood_group"] == blood_group
                   and start <= date.fromisoformat(row["date"]) <= reference_date]
        dates = {date.fromisoformat(row["date"]) for row in history}
        sufficient = dates == {start + timedelta(days=i) for i in range(HISTORY_DAYS)}
        mean = sum(row["units_requested"] for row in history) / HISTORY_DAYS if sufficient else None
        return ForecastResponse(
            status="ok" if sufficient else "insufficient_data", institution_code=institution_code,
            blood_group=blood_group, reference_date=reference_date,
            target_start=reference_date + timedelta(days=1),
            target_end=reference_date + timedelta(days=HORIZON_DAYS),
            history_start=min(dates) if dates else None, history_end=max(dates) if dates else None,
            history_days=len(dates), historical_mean_daily=mean,
            weekly_prediction=weekly_from_mean(mean) if sufficient else None,
            explanation=("Solo demanda solicitada de los 28 días hasta el cierre indicado."
                         if sufficient else "Se requieren 28 días consecutivos; no se imputan faltantes."),
        )

    def models(self):
        snapshot = self.snapshot()
        return ModelsResponse(candidates=snapshot.comparison, folds=snapshot.configuration["folds"],
                              selection=snapshot.selection, interpretation=snapshot.interpretation)

    def evaluation(self):
        snapshot = self.snapshot()
        return EvaluationResponse(**snapshot.evaluation, predictions=snapshot.predictions)

    def dataset_summary(self, institution_code=None, blood_group=None):
        self._selection(institution_code, blood_group)
        snapshot = self.snapshot()
        history = [row for row in snapshot.rows
                   if (institution_code is None or row["institution_code"] == institution_code)
                   and (blood_group is None or row["blood_group"] == blood_group)]
        return DatasetResponse(
            dataset_sha256=DATASET_SHA256, records=len(history),
            dates=len({row["date"] for row in history}), date_start=date(2025, 1, 1),
            date_end=date(2025, 12, 31), institutions=sorted({r["institution_code"] for r in history}),
            blood_groups=sorted({r["blood_group"] for r in history}),
            statistics=summarize(history), history=history,
        )


@lru_cache
def get_intelligence_service():
    # Lazy: no file read, training or optional ML dependency on app import/startup.
    return IntelligenceService()
