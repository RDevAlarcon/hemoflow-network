import os
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.schemas import ReservationRequest
from app.services.core import reserve
from app.services.maintenance import maintain

TEST_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://hemoflow_app:REDACTED_LEGACY_SECRET_SET_ENV@127.0.0.1:55430/hemoflow_test",
)
engine = create_engine(TEST_URL, pool_pre_ping=True)
TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def db():
    session = TestSession()
    session.execute(text("DELETE FROM audit_events"))
    session.execute(text("DELETE FROM transfusions"))
    session.execute(text("DELETE FROM reservations"))
    session.execute(text("DELETE FROM idempotency_keys"))
    session.execute(text("DELETE FROM blood_requests"))
    session.execute(text("DELETE FROM blood_units"))
    session.execute(text("DELETE FROM institutions"))
    session.commit()
    session.execute(text("INSERT INTO institutions(code,name) VALUES ('G2C','Gate 2C')"))
    session.commit()
    yield session
    session.rollback()
    session.close()


def add_unit(db, unit_id, state="disponible", expiration="2027-01-31", reservation_at=None):
    inst = db.execute(text("SELECT id FROM institutions WHERE code='G2C'")).scalar()
    db.execute(
        text("""INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,
        extraction_date,expiration_date,state,reservation_at,reservation_date_known)
        VALUES (:uid,:inst,'O+','globulos_rojos','2026-12-01',:exp,:state,:at,:known)"""),
        {
            "uid": unit_id,
            "inst": inst,
            "exp": expiration,
            "state": state,
            "at": reservation_at,
            "known": reservation_at is not None,
        },
    )
    db.commit()


def request(request_id):
    return ReservationRequest(
        request_id=request_id,
        requesting_institution_code="G2C",
        patient_id="P",
        recipient_group="O+",
        component="globulos_rojos",
        quantity=1,
    )


def add_request(db, request_id):
    inst = db.execute(text("SELECT id FROM institutions WHERE code='G2C'")).scalar()
    db.execute(
        text(
            "INSERT INTO blood_requests(request_id,requesting_institution_id,patient_id,identifier_type,recipient_group,component,quantity,functional_fingerprint,requested_at) VALUES (:rid,:inst,'P',7,'O+','globulos_rojos',1,:fp,now())"
        ),
        {"rid": request_id, "inst": inst, "fp": request_id},
    )
    db.commit()
    return db.execute(
        text("SELECT id FROM blood_requests WHERE request_id=:rid"), {"rid": request_id}
    ).scalar()


def test_ca5_repeated_request_creates_one_reservation(db):
    add_unit(db, "CA5-1")
    first = reserve(db, request("CA5"), date(2026, 12, 16))
    second = reserve(db, request("CA5"), date(2026, 12, 16))
    assert first == second
    assert db.execute(text("SELECT count(*) FROM reservations")).scalar() == 1
    assert (
        db.execute(text("SELECT count(*) FROM audit_events WHERE request_id='CA5'")).scalar() == 1
    )


def test_ca6_expired_unit_is_rejected_and_discard_persists(db):
    add_unit(db, "CA6-1", expiration="2026-12-16")
    result = reserve(db, request("CA6"), date(2026, 12, 16))
    assert result["status"] == "rejected"
    assert (
        db.execute(text("SELECT state FROM blood_units WHERE unit_id='CA6-1'")).scalar()
        == "descartada"
    )


@pytest.mark.parametrize(
    "elapsed,expected",
    [
        (timedelta(hours=23, minutes=59, seconds=59), "reservada"),
        (timedelta(hours=24), "disponible"),
        (timedelta(hours=25), "disponible"),
    ],
)
def test_reservation_time_boundaries(db, elapsed, expected):
    reserved_at = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
    uid = f"TIME-{elapsed.total_seconds()}"
    add_unit(db, uid, state="reservada", reservation_at=reserved_at)
    req_id = add_request(db, f"REQ-{uid}")
    db.execute(
        text(
            "INSERT INTO reservations(request_id,unit_id,reserved_at) SELECT :rid,id,:at FROM blood_units WHERE unit_id=:uid"
        ),
        {"rid": req_id, "at": reserved_at, "uid": uid},
    )
    db.commit()
    maintain(db, date(2026, 12, 16), reserved_at + elapsed)
    assert (
        db.execute(text("SELECT state FROM blood_units WHERE unit_id=:uid"), {"uid": uid}).scalar()
        == expected
    )


def test_expired_reservation_is_discarded(db):
    reserved_at = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
    add_unit(db, "TIME-EXPIRED", expiration="2026-12-16", reservation_at=reserved_at)
    req_id = add_request(db, "REQ-TIME-EXPIRED")
    db.execute(
        text(
            "INSERT INTO reservations(request_id,unit_id,reserved_at) SELECT :rid,id,:at FROM blood_units WHERE unit_id='TIME-EXPIRED'"
        ),
        {"rid": req_id, "at": reserved_at},
    )
    db.commit()
    maintain(db, date(2026, 12, 16), reserved_at + timedelta(hours=24))
    assert (
        db.execute(text("SELECT state FROM blood_units WHERE unit_id='TIME-EXPIRED'")).scalar()
        == "descartada"
    )


def test_historical_reservation_without_date_is_not_released(db):
    add_unit(db, "TIME-HIST", state="reservada", reservation_at=None)
    maintain(db, date(2026, 12, 16), datetime(2030, 1, 1, tzinfo=timezone.utc))
    row = db.execute(
        text("SELECT state,reservation_date_known FROM blood_units WHERE unit_id='TIME-HIST'")
    ).one()
    assert row == ("reservada", False)
