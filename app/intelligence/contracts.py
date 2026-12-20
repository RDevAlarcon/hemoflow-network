"""Contratos públicos experimentales, separados de los esquemas clínicos."""
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

WARNINGS = [
    "Datos completamente sintéticos; sin validación clínica ni evidencia de generalización real.",
    "Supervisión humana obligatoria; no modifica decisiones clínicas ni inventario.",
    "Bias test negativo: subestimación media de 1.8089 unidades semanales.",
    "O negativo: WAPE test 20.59%; no ofrece garantía de disponibilidad ni intervalos de confianza.",
]
INSTRUCTIONS = [
    r".\.venv\Scripts\python.exe -m app.intelligence.synthetic",
    r".\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-ml.txt",
    r".\.venv\Scripts\python.exe -m app.intelligence.training",
    "Si el directorio ya existe, usar --output con un directorio nuevo bajo data/synthetic.",
    "Verificar los artefactos aprobados antes de configurar su ubicación; nunca sobrescribir para forzar métricas.",
]


class ExperimentalResponse(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    experimental: Literal[True] = True
    data_origin: Literal["synthetic"] = "synthetic"
    model_id: Literal["moving_28"] = "moving_28"
    warnings: list[str] = Field(default_factory=lambda: list(WARNINGS))


class StatusResponse(ExperimentalResponse):
    status: Literal["available", "unavailable", "corrupt"]
    detail: str
    horizon_days: Literal[7] = 7
    required_history_days: Literal[28] = 28
    instructions: list[str] = Field(default_factory=lambda: list(INSTRUCTIONS))


class ForecastResponse(ExperimentalResponse):
    status: Literal["ok", "insufficient_data"]
    institution_code: str
    blood_group: str
    component: Literal["RBC"] = "RBC"
    reference_date: date
    horizon_days: Literal[7] = 7
    target_start: date
    target_end: date
    history_start: date | None
    history_end: date | None
    history_days: int = Field(ge=0, le=28)
    historical_mean_daily: float | None = Field(ge=0)
    weekly_prediction: float | None = Field(ge=0)
    method: str = "max(0, 7 * mean_28)"
    explanation: str


class MetricValues(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    mae: float = Field(ge=0)
    rmse: float = Field(ge=0)
    wape: float | None = Field(ge=0)
    bias: float


class FoldResult(BaseModel):
    fold: int
    training: MetricValues
    validation: MetricValues
    fit_seconds: float
    inference_seconds: float


class CandidateResult(BaseModel):
    name: str
    mean_mae: float
    std_mae: float
    fold_mae: list[float]
    mean_train_mae: float
    folds: list[FoldResult]
    best_parameters: dict[str, Any] = Field(default_factory=dict)
    search_seconds: float | None = None


class FoldDates(BaseModel):
    fold: int
    train_start: date
    train_end: date
    validation_start: date
    validation_end: date
    train_rows: int
    validation_rows: int
    gap_dates: int


class ModelsResponse(ExperimentalResponse):
    candidates: list[CandidateResult]
    folds: list[FoldDates]
    selection: dict[str, Any]
    interpretation: dict[str, str]


class SegmentResult(BaseModel):
    rows: int
    selected: MetricValues
    baseline: MetricValues


class PredictionPoint(BaseModel):
    date: date
    institution_code: str
    blood_group: str
    component: Literal["RBC"]
    target: float
    prediction: float
    baseline: float


class EvaluationResponse(ExperimentalResponse):
    selected: MetricValues
    baseline: MetricValues
    segments: dict[str, dict[str, SegmentResult]]
    final_fit_seconds: float
    inference_seconds: float
    predictions: list[PredictionPoint]
    evaluation_method: str = "rolling-origin; selección congelada antes del test"


class DailyPoint(BaseModel):
    date: date
    institution_code: str
    blood_group: str
    component: Literal["RBC"]
    opening_stock: int = Field(ge=0)
    units_received: int = Field(ge=0)
    units_requested: int = Field(ge=0)
    units_fulfilled: int = Field(ge=0)
    units_expired: int = Field(ge=0)
    units_unfulfilled: int = Field(ge=0)
    closing_stock: int = Field(ge=0)
    safety_stock: int = Field(ge=0)


class DatasetResponse(ExperimentalResponse):
    dataset_sha256: str
    records: int
    dates: int
    date_start: date
    date_end: date
    institutions: list[str]
    blood_groups: list[str]
    statistics: dict[str, Any]
    history: list[DailyPoint]
