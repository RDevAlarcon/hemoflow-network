from datetime import date
from pathlib import Path
import os
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.services.alerts import expiry_alerts, stock_alerts, eligible_donors
from app.services.recommendations import weekly_recommendations

URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://hemoflow_app:REDACTED_LEGACY_SECRET_SET_ENV@127.0.0.1:55430/hemoflow_test",
)
Session = sessionmaker(bind=create_engine(URL))


@pytest.fixture()
def db():
    s = Session()
    for table in [
        "audit_events",
        "transfusions",
        "reservations",
        "idempotency_keys",
        "blood_requests",
        "blood_units",
        "donors",
        "thresholds",
        "institutions",
    ]:
        s.execute(text(f"DELETE FROM {table}"))
    s.execute(text("INSERT INTO institutions(code,name) VALUES ('G3','Gate 3')"))
    for group, minimum in [
        ("O-", 10),
        ("O+", 25),
        ("A-", 8),
        ("A+", 20),
        ("B-", 4),
        ("B+", 10),
        ("AB-", 2),
        ("AB+", 4),
    ]:
        s.execute(
            text(
                "INSERT INTO thresholds(component,blood_group,minimum_stock) VALUES ('globulos_rojos',:g,:m)"
            ),
            {"g": group, "m": minimum},
        )
    inst = s.execute(text("SELECT id FROM institutions WHERE code='G3'")).scalar()
    s.execute(
        text(
            "INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known) VALUES ('RBC-3',:i,'O+','globulos_rojos','2026-11-01','2026-12-19','disponible',true),('RBC-4',:i,'A+','globulos_rojos','2026-11-01','2026-12-20','disponible',true),('PLT-1',:i,'O+','plaquetas','2026-12-12','2026-12-17','disponible',true),('PLT-2',:i,'O+','plaquetas','2026-12-11','2026-12-18','disponible',true),('RES-1',:i,'B+','globulos_rojos','2026-11-01','2026-12-17','reservada',true),('OLD-1',:i,'AB+','globulos_rojos','2026-10-01','2026-12-10','transfundida',true),('DISC-1',:i,'AB-','globulos_rojos','2026-10-01','2026-12-10','descartada',true)"
        ),
        {"i": inst},
    )
    s.execute(
        text(
            "INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known) VALUES ('CA4-RBC',:i,'B+','globulos_rojos','2026-11-05','2026-12-17','disponible',true),('CA4-PLT',:i,'A+','plaquetas','2026-12-12','2026-12-17','disponible',true)"
        ),
        {"i": inst},
    )
    for donor, group, last, deferred in [
        ("D89", "O+", "2026-09-18", False),
        ("D90", "O+", "2026-09-17", False),
        ("DOLD", "O+", "2026-06-01", False),
        ("DDIFF", "O+", "2026-06-01", True),
        ("OTHER", "A+", "2026-06-01", False),
    ]:
        s.execute(
            text(
                "INSERT INTO donors(donor_id,blood_group,last_donation_date,deferred) VALUES (:d,:g,:l,:x)"
            ),
            {"d": donor, "g": group, "l": last, "x": deferred},
        )
    s.commit()
    yield s
    s.rollback()
    s.close()


def test_expiry_alert_windows_and_exclusions(db):
    alerts = expiry_alerts(db, date(2026, 12, 16))
    ids = {a["unit_id"] for a in alerts}
    assert "RBC-3" in ids and "PLT-1" in ids and "PLT-2" not in ids
    assert "OLD-1" not in ids and "DISC-1" not in ids
    assert all(a["state"] != "transfundida" for a in alerts if a["alert_type"] == "expiry")
    assert {a["unit_id"] for a in alerts} >= {"RBC-3", "PLT-1", "CA4-RBC", "CA4-PLT"}


def test_stock_alerts_strict_threshold_and_exclusions(db):
    alerts = stock_alerts(db, date(2026, 12, 16))
    by = {a["blood_group"]: a for a in alerts}
    assert by["O+"]["stock"] == 1 and by["O+"]["deficit"] == 24
    assert by["A+"]["stock"] == 1 and by["A+"]["deficit"] == 19
    assert by["B+"]["stock"] == 1 and by["B+"]["deficit"] == 9


def test_donor_eligibility_exact_90_and_order(db):
    donors = eligible_donors(db, "O+", date(2026, 12, 16))
    ids = [d["donor_id"] for d in donors]
    assert "D89" not in ids and "D90" in ids and "DDIFF" not in ids
    assert ids[0] == "DOLD"


def test_recommendation_is_reproducible_and_nonnegative(db):
    first = weekly_recommendations(db, date(2026, 12, 16), Path("data/official"))
    second = weekly_recommendations(db, date(2026, 12, 16), Path("data/official"))
    assert first == second and all(item["recommended_units"] >= 0 for item in first)
