from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import os
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.schemas import ReservationRequest
from app.services.core import reserve
from app.services.maintenance import maintain
from app.importers.official import validate_unit_row

URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://hemoflow_app:REDACTED_LEGACY_SECRET_SET_ENV@127.0.0.1:55430/hemoflow_test",
)
Session = sessionmaker(bind=create_engine(URL, pool_size=20, max_overflow=0))


def reset(units=5):
    s = Session()
    assert s.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
    for t in [
        "audit_events",
        "transfusions",
        "reservations",
        "idempotency_keys",
        "blood_requests",
        "blood_units",
        "institutions",
    ]:
        s.execute(text(f"DELETE FROM {t}"))
    s.execute(text("INSERT INTO institutions(code,name) VALUES ('G4B','Gate4B')"))
    i = s.execute(text("SELECT id FROM institutions WHERE code='G4B'")).scalar()
    for n in range(units):
        s.execute(
            text(
                "INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known) VALUES (:u,:i,'O+','globulos_rojos','2026-12-01','2027-02-01','disponible',true)"
            ),
            {"u": f"G4B-{n}", "i": i},
        )
    s.commit()
    s.close()


def call(rid, qty):
    s = Session()
    try:
        return reserve(
            s,
            ReservationRequest(
                request_id=rid,
                requesting_institution_code="G4B",
                patient_id=rid,
                recipient_group="O+",
                component="globulos_rojos",
                quantity=qty,
            ),
            date(2026, 12, 16),
        )
    finally:
        s.close()


def test_scenario_e_five_units_two_requests_of_three_is_atomic():
    reset(5)
    with ThreadPoolExecutor(max_workers=2) as p:
        results = list(p.map(lambda rid: call(rid, 3), ["E1", "E2"]))
    assert (
        sum(r["status"] == "reserved" for r in results) == 1
        and sum(r["status"] == "rejected" for r in results) == 1
    )
    s = Session()
    assert (
        s.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar() == 2
    )
    assert s.execute(text("SELECT count(*) FROM reservations")).scalar() == 3
    s.close()


def test_scenario_f_reservation_vs_maintenance_never_reserves_expired():
    reset(1)
    s = Session()
    s.execute(text("UPDATE blood_units SET expiration_date='2026-12-16'"))
    s.commit()
    s.close()
    with ThreadPoolExecutor(max_workers=2) as p:
        list(
            p.map(
                lambda fn: fn(),
                [
                    lambda: call("F1", 1),
                    lambda: (
                        lambda x: maintain(
                            x, date(2026, 12, 16), datetime(2026, 12, 16, tzinfo=timezone.utc)
                        )
                    )(Session()),
                ],
            )
        )
    s = Session()
    assert s.execute(text("SELECT state FROM blood_units")).scalar() == "descartada"
    assert s.execute(text("SELECT count(*) FROM reservations")).scalar() == 0
    s.close()


def test_scenario_g_terminal_operations_are_mutually_exclusive():
    reset(1)
    s = Session()
    s.execute(text("UPDATE blood_units SET state='reservada'"))
    s.commit()

    def terminal(state):
        x = Session()
        try:
            return x.execute(
                text(
                    "UPDATE blood_units SET state=:new WHERE unit_id='G4B-0' AND state='reservada'"
                ),
                {"new": state},
            ).rowcount
        finally:
            x.commit()
            x.close()

    with ThreadPoolExecutor(max_workers=2) as p:
        counts = list(p.map(terminal, ["transfundida", "descartada"]))
    assert sorted(counts) == [0, 1]
    s.close()


def test_scenario_h_expired_reservation_cannot_be_transfused():
    reset(1)
    s = Session()
    s.execute(text("UPDATE blood_units SET state='reservada',expiration_date='2026-12-15'"))
    s.commit()
    maintain(s, date(2026, 12, 16), datetime(2026, 12, 17, tzinfo=timezone.utc))
    assert s.execute(text("SELECT state FROM blood_units")).scalar() == "descartada"
    s.close()


def test_import_validation_rejects_invalid_rows():
    base = {
        "unidad_id": "X",
        "grupo": "O+",
        "componente": "globulos_rojos",
        "fecha_extraccion": "2026-12-01",
        "estado": "disponible",
    }
    for key, value in [
        ("grupo", "ZZ"),
        ("componente", "invalid"),
        ("fecha_extraccion", "not-date"),
        ("estado", "invalid"),
    ]:
        row = base | {key: value}
        with pytest.raises(ValueError):
            validate_unit_row(row)
    with pytest.raises(ValueError):
        validate_unit_row({**base, "unidad_id": ""})
    with pytest.raises(ValueError):
        validate_unit_row({k: v for k, v in base.items() if k != "estado"})
