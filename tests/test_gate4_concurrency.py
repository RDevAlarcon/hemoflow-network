from concurrent.futures import ThreadPoolExecutor
from datetime import date
import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.schemas import ReservationRequest
from app.services.core import reserve

URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://hemoflow_app:REDACTED_LEGACY_SECRET_SET_ENV@127.0.0.1:55430/hemoflow_test",
)
Session = sessionmaker(bind=create_engine(URL, pool_size=20, max_overflow=0))


def reset_one(unit="C4-1"):
    s = Session()
    assert s.execute(text("SELECT current_database()")).scalar() == "hemoflow_test", (
        "fixture destructivo fuera de hemoflow_test"
    )
    for table in [
        "audit_events",
        "transfusions",
        "reservations",
        "idempotency_keys",
        "blood_requests",
        "blood_units",
        "institutions",
    ]:
        s.execute(text(f"DELETE FROM {table}"))
    s.execute(text("INSERT INTO institutions(code,name) VALUES ('C4','Gate4')"))
    inst = s.execute(text("SELECT id FROM institutions WHERE code='C4'")).scalar()
    s.execute(
        text(
            "INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known) VALUES (:u,:i,'O+','globulos_rojos','2026-12-01','2027-02-01','disponible',true)"
        ),
        {"u": unit, "i": inst},
    )
    s.commit()
    s.close()


def call(rid, patient, group="O+", quantity=1):
    s = Session()
    try:
        return reserve(
            s,
            ReservationRequest(
                request_id=rid,
                requesting_institution_code="C4",
                patient_id=patient,
                recipient_group=group,
                component="globulos_rojos",
                quantity=quantity,
            ),
            date(2026, 12, 16),
        )
    finally:
        s.close()


def test_ten_distinct_requests_one_unit():
    reset_one()
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda n: call(f"C4-{n}", f"P{n}"), range(10)))
    assert sum(r["status"] == "reserved" for r in results) == 1
    assert sum(r["status"] == "rejected" for r in results) == 9
    s = Session()
    assert s.execute(text("SELECT count(*) FROM reservations")).scalar() == 1
    assert s.execute(text("SELECT count(*) FROM blood_units WHERE state='reservada'")).scalar() == 1
    s.close()


def test_same_request_id_returns_one_original_result():
    reset_one()
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda n: call("C4-SAME", "P-SAME"), range(10)))
    assert all(r == results[0] for r in results)
    s = Session()
    assert s.execute(text("SELECT count(*) FROM reservations")).scalar() == 1
    assert (
        s.execute(text("SELECT count(*) FROM audit_events WHERE request_id='C4-SAME'")).scalar()
        == 1
    )
    s.close()


def test_same_request_id_different_payload_conflicts():
    reset_one()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(call, "C4-CONFLICT", patient) for patient in ["P1", "P2"]]
        results = []
        for future in futures:
            try:
                results.append(future.result())
            except ValueError as exc:
                results.append(exc)
    assert sum(isinstance(r, ValueError) for r in results) == 1
    assert sum(isinstance(r, dict) for r in results) == 1


def test_defense_30_o_negative_with_12_is_atomic():
    reset_one()
    s = Session()
    inst = s.execute(text("SELECT id FROM institutions WHERE code='C4'")).scalar()
    s.execute(text("DELETE FROM blood_units"))
    for n in range(12):
        s.execute(
            text(
                "INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known) VALUES (:u,:i,'O-','globulos_rojos','2026-12-01','2027-02-01','disponible',true)"
            ),
            {"u": f"O-{n}", "i": inst},
        )
    s.commit()
    result = call("C4-DEFENSE", "P-DEF", "O-", 30)
    s.close()
    assert result["status"] == "rejected" and result["requested_quantity"] == 30
    assert result["compatible_available"] == 12 and result["deficit"] == 18
    assert result["reserved_unit_ids"] == []
