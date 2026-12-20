import json
from datetime import date, datetime, timezone
from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.db import SessionLocal
from app.schemas import ReservationRequest, UnitCreate, InstitutionalThresholdUpdate, BloodGroup
from app.services.thresholds import effective_thresholds, change_threshold, resolve_threshold, institution, InstitutionNotFound
from app.domain.rules import expiration_date
from app.services.core import reserve
from app.services.maintenance import maintain
from app.services.transfusions import transfuse_clinical, TransfusionRejected
from app.services.alerts import expiry_alerts, stock_alerts, eligible_donors
from app.services.recommendations import weekly_recommendations
from app.services.network import (
    institutions, availability, create_transfer, reserve_transfer, get_transfer,
    dispatch_transfer, receive_transfer, cancel_transfer,
    expire_transfers,
)
from pathlib import Path
from app.config import get_settings
from app.db import database_ready
from app.intelligence.api import router as intelligence_router

settings = get_settings()
app = FastAPI(title="HemoFlow Network", version=settings.app_version)
app.include_router(intelligence_router)


@app.exception_handler(InstitutionNotFound)
async def missing_institution(_request, _error):
    return JSONResponse(status_code=404, content={'detail': 'establecimiento inexistente'})


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    try:
        database_ready()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ok", "service": "hemoflow-network", "version": settings.app_version}


def session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.post("/units", status_code=201, tags=["inventory"])
def create_unit(payload: UnitCreate, db=Depends(session)):
    try:
        db.execute(
            text(
                "INSERT INTO institutions(code,name) VALUES (:code,:name) ON CONFLICT (code) DO NOTHING"
            ),
            {"code": payload.owner_institution_code, "name": "Institución ficticia"},
        )
        inst = db.execute(
            text("SELECT id FROM institutions WHERE code=:code"),
            {"code": payload.owner_institution_code},
        ).scalar()
        expires = expiration_date(payload.extraction_date, payload.component)
        db.execute(
            text(
                "INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known) VALUES (:id,:inst,:group,:component,:extract,:expire,:state,true)"
            ),
            {
                "id": payload.unit_id,
                "inst": inst,
                "group": payload.blood_group,
                "component": payload.component,
                "extract": payload.extraction_date,
                "expire": expires,
                "state": payload.state,
            },
        )
        db.commit()
        return {"unit_id": payload.unit_id, "expiration_date": expires, "state": payload.state}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc


@app.get("/inventory", tags=["inventory"])
def inventory(institution_code: str | None = None, db=Depends(session)):
    if institution_code is not None:
        institution(db, institution_code)
    rows = (
        db.execute(
            text(
                "SELECT unit_id,blood_group,component,extraction_date,expiration_date,state FROM blood_units WHERE (CAST(:institution AS text) IS NULL OR owner_institution_id=(SELECT id FROM institutions WHERE code=:institution)) ORDER BY unit_id"
            ), {'institution': institution_code}
        )
        .mappings()
        .all()
    )
    return [{**dict(row), **(resolve_threshold(db, institution_code, row['blood_group']) if institution_code is not None and row['component']=='globulos_rojos' else {})} for row in rows]


@app.get('/institutions/{code}/thresholds', tags=['thresholds'])
def get_institution_thresholds(code: str, db=Depends(session)):
    return effective_thresholds(db, code)


@app.put('/institutions/{code}/thresholds/{group}', tags=['thresholds'])
def put_institution_threshold(code: str, group: BloodGroup, payload: InstitutionalThresholdUpdate, db=Depends(session)):
    return change_threshold(db, code, group, payload.minimum_stock)


@app.delete('/institutions/{code}/thresholds/{group}', tags=['thresholds'])
def delete_institution_threshold(code: str, group: BloodGroup, db=Depends(session)):
    return change_threshold(db, code, group, delete=True)


@app.post("/reservations", tags=["reservations"])
def create_reservation(payload: ReservationRequest, db=Depends(session)):
    try:
        return reserve(db, payload, settings.reference_date)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, "solicitud no procesada") from exc


@app.get("/requests/{request_id}", tags=["reservations"])
def get_request(request_id: str, db=Depends(session)):
    row = db.execute(
        text("SELECT response_body FROM idempotency_keys WHERE request_id=:id"), {"id": request_id}
    ).scalar()
    if row is None:
        raise HTTPException(404, "solicitud no encontrada")
    return json.loads(row)


@app.post("/maintenance", tags=["maintenance"])
def run_maintenance(db=Depends(session)):
    return maintain(db, settings.reference_date)


@app.post("/reservations/{reservation_id}/transfuse", tags=["reservations"])
def transfuse(reservation_id: int, db=Depends(session)):
    try:
        return transfuse_clinical(db, reservation_id, settings.reference_date, datetime.now(timezone.utc))
    except TransfusionRejected as exc:
        db.rollback()  # Cannot undo a mandatory discard/release already committed.
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, 'transfusion no procesada') from exc


@app.post("/units/{unit_id}/discard", tags=["inventory"])
def discard(unit_id: str, db=Depends(session)):
    row = (
        db.execute(
            text("SELECT id,state FROM blood_units WHERE unit_id=:id FOR UPDATE"), {"id": unit_id}
        )
        .mappings()
        .first()
    )
    if not row or row["state"] not in ("disponible", "reservada"):
        raise HTTPException(409, "unidad no puede descartarse")
    db.execute(text("UPDATE blood_units SET state='descartada' WHERE id=:id"), {"id": row["id"]})
    db.execute(
        text(
            "INSERT INTO audit_events(unit_id,previous_state,new_state,reason,source) VALUES (:uid,:old,'descartada','descarte autorizado','api')"
        ),
        {"uid": row["id"], "old": row["state"]},
    )
    db.commit()
    return {"unit_id": unit_id, "status": "discarded"}


def reference_date(value: str | None = None):
    if value is None:
        return settings.reference_date
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(422, "reference_date debe usar YYYY-MM-DD") from exc


@app.get("/alerts/expiry", tags=["alerts"])
def get_expiry_alerts(reference: str | None = None, db=Depends(session)):
    return expiry_alerts(db, reference_date(reference))


@app.get("/alerts/stock", tags=["alerts"])
def get_stock_alerts(reference: str | None = None, institution_code: str | None = None, db=Depends(session)):
    return stock_alerts(db, reference_date(reference), institution_code)


@app.get("/donors/{group}/eligible", tags=["donors"])
def get_eligible_donors(group: str, reference: str | None = None, db=Depends(session)):
    return eligible_donors(db, group, reference_date(reference))


@app.get("/recommendations/weekly", tags=["recommendations"])
def get_weekly_recommendations(reference: str | None = None, institution_code: str | None = None, db=Depends(session)):
    return weekly_recommendations(db, reference_date(reference), Path("data/official"), institution_code)


@app.get("/network/institutions", tags=["network"])
def network_institutions(db=Depends(session)):
    return institutions(db)


@app.get("/network/availability", tags=["network"])
def network_availability(
    requester: str,
    group: str,
    component: str,
    quantity: int,
    reference: str | None = None,
    db=Depends(session),
):
    if quantity <= 0:
        raise HTTPException(422, "quantity debe ser positiva")
    return availability(db, requester, group, component, quantity, reference_date(reference))


@app.post("/network/transfers", tags=["network"])
def network_create(payload: dict, db=Depends(session)):
    try:
        return create_transfer(
            db,
            payload["request_id"],
            payload["source"],
            payload["destination"],
            payload["recipient_group"],
            payload["component"],
            payload["quantity"],
        )
    except (KeyError, ValueError) as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@app.post("/network/transfers/{transfer_id}/reserve", tags=["network"])
def network_reserve(transfer_id: str, reference: str | None = None, db=Depends(session)):
    try:
        return reserve_transfer(db, transfer_id, reference_date(reference))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@app.get("/network/transfers/{transfer_id}", tags=["network"])
def network_get_transfer(transfer_id: str, db=Depends(session)):
    try:
        return get_transfer(db, transfer_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/network/transfers/{transfer_id}/dispatch", tags=["network"])
def network_dispatch(transfer_id: str, reference: str | None = None, db=Depends(session)):
    try:
        return dispatch_transfer(db, transfer_id, reference_date(reference))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@app.post("/network/transfers/{transfer_id}/receive", tags=["network"])
def network_receive(transfer_id: str, reference: str | None = None, db=Depends(session)):
    try:
        return receive_transfer(db, transfer_id, reference_date(reference))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@app.post("/network/transfers/{transfer_id}/cancel", tags=["network"])
def network_cancel(transfer_id: str, reference: str | None = None, db=Depends(session)):
    try:
        return cancel_transfer(db, transfer_id, reference_date(reference))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@app.post("/network/maintenance/expire", tags=["network"])
def network_expire(db=Depends(session)):
    return expire_transfers(db, reference=reference_date(None))
