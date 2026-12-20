"""Cinco consultas GET independientes del dominio y la persistencia clínica."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.intelligence.contracts import (
    DatasetResponse, EvaluationResponse, ForecastResponse, ModelsResponse, StatusResponse,
)
from app.intelligence.inference import (
    ArtifactsUnavailable, IntelligenceService, InvalidForecast, get_intelligence_service,
)
from app.schemas import BloodGroup

router = APIRouter(prefix="/intelligence", tags=["intelligence-experimental"])


def guarded(operation):
    try:
        return operation()
    except ArtifactsUnavailable as error:
        raise HTTPException(503, detail=StatusResponse(
            status=error.state, detail="Artefactos no disponibles o sin integridad válida."
        ).model_dump(mode="json")) from None
    except InvalidForecast as error:
        raise HTTPException(error.code, detail=str(error)) from None


@router.get("/status", response_model=StatusResponse,
            summary="Disponibilidad experimental; nunca entrena automáticamente")
def intelligence_status(service: IntelligenceService = Depends(get_intelligence_service)):
    return service.status()


@router.get("/models", response_model=ModelsResponse,
            summary="Siete candidatos y cinco folds del experimento congelado")
def intelligence_models(service: IntelligenceService = Depends(get_intelligence_service)):
    return guarded(service.models)


@router.get("/forecast", response_model=ForecastResponse,
            summary="Demanda RBC semanal sintética al cierre de una fecha explícita")
def intelligence_forecast(
    institution_code: str = Query(min_length=1, max_length=32, pattern=r"^SYN-HOSP-\d{2}$"),
    blood_group: BloodGroup = Query(), reference_date: date = Query(),
    horizon_days: int = Query(default=7, ge=7, le=7),
    service: IntelligenceService = Depends(get_intelligence_service),
):
    return guarded(lambda: service.forecast(institution_code, blood_group, reference_date))


@router.get("/evaluation", response_model=EvaluationResponse,
            summary="Test independiente, segmentos y predicciones sintéticas observadas")
def intelligence_evaluation(service: IntelligenceService = Depends(get_intelligence_service)):
    return guarded(service.evaluation)


@router.get("/dataset/summary", response_model=DatasetResponse,
            summary="Estadísticas e historia sintética; sin registros oficiales")
def intelligence_dataset(
    institution_code: str | None = Query(default=None, max_length=32, pattern=r"^SYN-HOSP-\d{2}$"),
    blood_group: BloodGroup | None = None,
    service: IntelligenceService = Depends(get_intelligence_service),
):
    return guarded(lambda: service.dataset_summary(institution_code, blood_group))
