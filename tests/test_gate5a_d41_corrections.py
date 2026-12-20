from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
from threading import Barrier

from fastapi import HTTPException
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.main import discard
from app.services.alerts import expiry_alerts
from app.services.core import reserve
from app.services.maintenance import maintain
from app.services.recommendations import weekly_recommendations
from app.services.transfusions import transfuse_clinical, TransfusionRejected
from test_gate5a_final_audit import isolated_case as isolated_case, request
from test_gate5a_concurrency import Session

ANCHOR = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
REF = date(2026, 12, 16)
pytestmark = pytest.mark.usefixtures("isolated_case")


def clinical_reservation():
    with Session() as db:
        assert db.execute(text("SELECT current_database(),current_user")).one() == (
            "hemoflow_test",
            "hemoflow_test_app",
        )
        reserve(db, request("D41-CLINICAL"), REF, ANCHOR)
        return db.execute(text("SELECT id FROM reservations")).scalar_one()


@pytest.mark.parametrize(
    "reference,instant,expected",
    [
        (date(2026, 12, 16), datetime(2026, 12, 16, 13, tzinfo=timezone.utc), "transfundida"),
        (date(2026, 12, 17), datetime(2026, 12, 17, 3, tzinfo=timezone.utc), "descartada"),
        (date(2026, 12, 18), datetime(2026, 12, 18, 3, tzinfo=timezone.utc), "descartada"),
    ],
)
def test_transfusion_expiration_date_boundaries(reference, instant, expected):
    identifier = clinical_reservation()
    with Session() as db:
        db.execute(text("UPDATE blood_units SET expiration_date='2026-12-17'"))
        db.commit()
        if expected == "transfundida":
            assert transfuse_clinical(db, identifier, reference, instant)["status"] == "transfused"
        else:
            with pytest.raises(TransfusionRejected, match="vencida"):
                transfuse_clinical(db, identifier, reference, instant)
            db.rollback()
    with Session() as independent:
        assert independent.execute(text("SELECT state FROM blood_units")).scalar_one() == expected
        assert independent.execute(text("SELECT count(*) FROM transfusions")).scalar_one() == (
            1 if expected == "transfundida" else 0
        )
        event = independent.execute(
            text(
                "SELECT occurred_at,logistics,request_id FROM audit_events WHERE source LIKE 'transfusion%' ORDER BY id DESC LIMIT 1"
            )
        ).one()
        assert (
            event[0] == instant
            and event[1]["evaluation_date"] == reference.isoformat()
            and event[2] == "D41-CLINICAL"
        )


@pytest.mark.parametrize(
    "elapsed,expected",
    [
        (timedelta(hours=23, minutes=59, seconds=59), "transfundida"),
        (timedelta(hours=24), "disponible"),
        (timedelta(hours=25), "disponible"),
    ],
)
def test_clinical_reservation_24_hour_boundaries(elapsed, expected):
    identifier = clinical_reservation()
    now = ANCHOR + elapsed
    with Session() as db:
        if expected == "transfundida":
            transfuse_clinical(db, identifier, now.date(), now)
        else:
            with pytest.raises(TransfusionRejected, match="caducada"):
                transfuse_clinical(db, identifier, now.date(), now)
            db.rollback()
    with Session() as db:
        assert db.execute(text("SELECT state FROM blood_units")).scalar_one() == expected
        released = db.execute(text("SELECT released_at FROM reservations")).scalar_one()
        assert released == (now if expected == "disponible" else None)
        assert db.execute(text("SELECT count(*) FROM transfusions")).scalar_one() == (
            1 if expected == "transfundida" else 0
        )


def test_expired_unit_and_expired_reservation_are_discarded():
    identifier = clinical_reservation()
    with Session() as db:
        db.execute(text("UPDATE blood_units SET expiration_date='2026-12-17'"))
        db.commit()
        with pytest.raises(TransfusionRejected, match="vencida"):
            transfuse_clinical(db, identifier, date(2026, 12, 17), ANCHOR + timedelta(hours=24))
        db.rollback()
    with Session() as db:
        assert db.execute(text("SELECT state FROM blood_units")).scalar_one() == "descartada"
        assert db.execute(text("SELECT count(*) FROM transfusions")).scalar_one() == 0
        assert (
            db.execute(
                text("SELECT count(*) FROM audit_events WHERE source='transfusion.expiry'")
            ).scalar_one()
            == 1
        )


def test_historical_reservation_is_not_invented_or_released():
    identifier = clinical_reservation()
    with Session() as db:
        db.execute(text("UPDATE reservations SET reserved_at=NULL"))
        db.execute(text("UPDATE blood_units SET reservation_at=NULL,reservation_date_known=false"))
        db.commit()
        with pytest.raises(TransfusionRejected, match="historica"):
            transfuse_clinical(db, identifier, date(2026, 12, 19), ANCHOR + timedelta(days=3))
        db.rollback()
        assert db.execute(
            text("SELECT state,reservation_at,reservation_date_known FROM blood_units")
        ).one() == ("reservada", None, False)
        assert db.execute(text("SELECT reserved_at,released_at FROM reservations")).one() == (
            None,
            None,
        )
        assert db.execute(text("SELECT count(*) FROM transfusions")).scalar_one() == 0


def test_expiry_audit_failure_rolls_back_discard_then_retry_is_idempotent():
    item = request("D41-EXPIRED-RETRY")
    with Session() as db:
        db.execute(text("UPDATE blood_units SET expiration_date='2026-12-16'"))
        db.commit()
        db.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT d41_audit_failure CHECK (source <> 'core.expiry')"
            )
        )
        with pytest.raises(IntegrityError):
            reserve(db, item, REF, ANCHOR)
        db.rollback()
    with Session() as independent:
        assert (
            independent.execute(text("SELECT state FROM blood_units")).scalar_one() == "disponible"
        )
        assert independent.execute(text("SELECT count(*) FROM idempotency_keys")).scalar_one() == 0
        assert (
            independent.execute(
                text("SELECT count(*) FROM audit_events WHERE source='core.expiry'")
            ).scalar_one()
            == 0
        )
        first = reserve(independent, item, REF, ANCHOR)
        second = reserve(
            independent,
            item.model_copy(update={"requested_at": ANCHOR + timedelta(hours=1)}),
            REF,
            ANCHOR + timedelta(hours=1),
        )
        assert first == second and first["status"] == "rejected"
        assert (
            independent.execute(
                text("SELECT count(*) FROM audit_events WHERE source='core.expiry'")
            ).scalar_one()
            == 1
        )


def test_mandatory_discard_survives_later_allocation_rollback():
    try:
        with Session() as db:
            db.execute(text("UPDATE blood_units SET expiration_date='2026-12-16'"))
            db.execute(
                text("""INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known)
                SELECT 'D41-VALID',id,'O+','globulos_rojos','2026-12-01','2027-02-01','disponible',true FROM institutions WHERE code='SRC-B'""")
            )
            db.commit()
            db.execute(
                text(
                    "ALTER TABLE audit_events ADD CONSTRAINT d41_allocation_failure CHECK (source <> 'core')"
                )
            )
            with pytest.raises(IntegrityError):
                reserve(db, request("D41-LATER-FAILURE"), REF, ANCHOR)
            db.rollback()
        with Session() as db:
            states = dict(db.execute(text("SELECT unit_id,state FROM blood_units")).all())
            assert states == {"NETWORK-RACE-0": "descartada", "D41-VALID": "disponible"}
            assert db.execute(text("SELECT count(*) FROM reservations")).scalar_one() == 0
            assert db.execute(text("SELECT count(*) FROM blood_requests")).scalar_one() == 0
            assert (
                db.execute(
                    text("SELECT count(*) FROM audit_events WHERE source='core.expiry'")
                ).scalar_one()
                == 1
            )
            assert (
                db.execute(
                    text("SELECT count(*) FROM audit_events WHERE source='core'")
                ).scalar_one()
                == 0
            )
    finally:
        with Session() as db:
            db.execute(
                text("ALTER TABLE audit_events DROP CONSTRAINT IF EXISTS d41_allocation_failure")
            )
            db.commit()


def test_transfusion_audit_failure_rolls_back_all_changes():
    identifier = clinical_reservation()
    with Session() as db:
        db.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT d41_transfusion_audit CHECK (source <> 'transfusion')"
            )
        )
        with pytest.raises(IntegrityError):
            transfuse_clinical(db, identifier, REF, ANCHOR + timedelta(hours=1))
        db.rollback()
    with Session() as db:
        assert db.execute(text("SELECT state FROM blood_units")).scalar_one() == "reservada"
        assert db.execute(text("SELECT count(*) FROM transfusions")).scalar_one() == 0
        assert (
            db.execute(
                text("SELECT count(*) FROM audit_events WHERE source='transfusion'")
            ).scalar_one()
            == 0
        )


def concurrent_actions(identifier, reference, now, second):
    barrier = Barrier(2)

    def action(which):
        with Session() as db:
            db.execute(text("SET LOCAL statement_timeout='12s'"))
            pid = db.execute(text("SELECT pg_backend_pid()")).scalar_one()
            barrier.wait(timeout=5)
            try:
                if which == 0 or second == "transfusion":
                    result = transfuse_clinical(db, identifier, reference, now)
                elif second == "manual":
                    result = discard("NETWORK-RACE-0", db)
                else:
                    result = maintain(db, reference, now)
                return pid, result
            except (TransfusionRejected, HTTPException) as error:
                db.rollback()
                return pid, error

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(action, 0)
        other = pool.submit(action, 1)
        results = [first.result(timeout=20), other.result(timeout=20)]
    assert results[0][0] != results[1][0]
    return [result for _, result in results]


def test_concurrent_double_transfusion_has_one_effective_transition():
    identifier = clinical_reservation()
    results = concurrent_actions(identifier, REF, ANCHOR + timedelta(hours=1), "transfusion")
    assert sum(isinstance(r, dict) for r in results) == 1
    assert sum(isinstance(r, TransfusionRejected) for r in results) == 1
    with Session() as db:
        assert db.execute(text("SELECT count(*) FROM transfusions")).scalar_one() == 1
        assert (
            db.execute(
                text("SELECT count(*) FROM audit_events WHERE new_state='transfundida'")
            ).scalar_one()
            == 1
        )


@pytest.mark.parametrize("expired,expected", [(False, "disponible"), (True, "descartada")])
def test_concurrent_transfusion_and_maintenance_at_24h(expired, expected):
    identifier = clinical_reservation()
    if expired:
        with Session() as db:
            db.execute(text("UPDATE blood_units SET expiration_date='2026-12-17'"))
            db.commit()
    results = concurrent_actions(
        identifier, date(2026, 12, 17), ANCHOR + timedelta(hours=24), "maintenance"
    )
    assert isinstance(results[0], TransfusionRejected)
    with Session() as db:
        assert db.execute(text("SELECT state FROM blood_units")).scalar_one() == expected
        assert db.execute(text("SELECT count(*) FROM transfusions")).scalar_one() == 0
        assert (
            db.execute(
                text("SELECT count(*) FROM audit_events WHERE unit_id=(SELECT id FROM blood_units WHERE unit_id='NETWORK-RACE-0') AND previous_state='reservada' AND new_state=:state"),
                {"state": expected},
            ).scalar_one()
            == 1
        )


def test_concurrent_transfusion_and_manual_discard_are_exclusive():
    identifier = clinical_reservation()
    results = concurrent_actions(identifier, REF, ANCHOR + timedelta(hours=1), "manual")
    assert sum(isinstance(r, dict) for r in results) == 1
    with Session() as db:
        state = db.execute(text("SELECT state FROM blood_units")).scalar_one()
        assert state in ("transfundida", "descartada")
        assert db.execute(text("SELECT count(*) FROM transfusions")).scalar_one() == (
            1 if state == "transfundida" else 0
        )
        assert (
            db.execute(
                text(
                    "SELECT count(*) FROM audit_events WHERE new_state IN ('transfundida','descartada')"
                )
            ).scalar_one()
            == 1
        )


@pytest.mark.parametrize(
    "component,expiration,kind",
    [
        ("globulos_rojos", "2026-12-15", "expired"),
        ("globulos_rojos", "2026-12-16", "expired"),
        ("globulos_rojos", "2026-12-19", "expiry"),
        ("globulos_rojos", "2026-12-20", None),
        ("plasma", "2026-12-16", "expired"),
        ("plasma", "2026-12-19", "expiry"),
        ("plasma", "2026-12-20", None),
        ("plaquetas", "2026-12-16", "expired"),
        ("plaquetas", "2026-12-17", "expiry"),
        ("plaquetas", "2026-12-18", None),
    ],
)
def test_expiry_classification_is_unique_at_all_component_boundaries(component, expiration, kind):
    with Session() as db:
        db.execute(
            text("UPDATE blood_units SET component=:component,expiration_date=:expiration"),
            {"component": component, "expiration": date.fromisoformat(expiration)},
        )
        db.commit()
        rows = [r for r in expiry_alerts(db, REF) if r["unit_id"] == "NETWORK-RACE-0"]
        assert len(rows) == (0 if kind is None else 1)
        if rows:
            assert rows[0]["alert_type"] == kind


def test_weekly_quantities_deduplicate_conflicts_and_segment_without_side_effects(tmp_path):
    base = tmp_path / "02_banco_sangre"
    base.mkdir()

    def item(
        identifier,
        quantity,
        owner="SRC-B",
        group="O+",
        component="globulos_rojos",
        timestamp="2026-12-16T12:00:00Z",
    ):
        return {
            "request_id": identifier,
            "establecimiento_deis": owner,
            "paciente_id": "P",
            "tipo_identificador": 7,
            "receptor_grupo": group,
            "componente": component,
            "cantidad": quantity,
            "fecha_hora": timestamp,
        }

    lines = [
        item("ONE", 3),
        item("ONE", 3, timestamp="2026-12-16T13:00:00Z"),
        item("ONE", 8),
        item("REMOTE", 4, owner="DST-B"),
        item("PLASMA", 9, component="plasma"),
        item("OTHER-GROUP", 2, group="A+"),
        item("INVALID", -1),
    ]
    (base / "solicitudes.jsonl").write_text(
        "\n".join(json.dumps(row) for row in lines), encoding="utf-8"
    )
    with Session() as db:
        first = weekly_recommendations(db, REF, tmp_path, "SRC-B")
        second = weekly_recommendations(db, REF, tmp_path, "SRC-B")
        assert first == second
        by = {row["blood_group"]: row for row in first}
        assert by["O+"]["requested_units_observed"] == 3 and by["O+"]["demand_projected"] == 21
        assert by["A+"]["requested_units_observed"] == 2 and by["A+"]["demand_projected"] == 14
        assert by["O+"]["duplicate_retries"] == 1 and by["O+"]["conflicting_retries"] == 1
        assert by["O+"]["invalid_observations"] == 1 and by["O+"]["confirmed_incoming"] == 0
        assert by["O+"]["recommended_units"] == 20
        all_institutions = weekly_recommendations(db, REF, tmp_path)
        assert (
            next(row for row in all_institutions if row["blood_group"] == "O+")[
                "requested_units_observed"
            ]
            == 7
        )
        db.execute(text("UPDATE blood_units SET expiration_date='2026-12-20'"))
        db.commit()
        projected = next(
            row
            for row in weekly_recommendations(db, REF, tmp_path, "SRC-B")
            if row["blood_group"] == "O+"
        )
        assert projected["inventory_utilizable"] == 0 and projected["recommended_units"] == 21
        assert db.execute(text("SELECT count(*) FROM blood_requests")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM reservations")).scalar_one() == 0


def test_weekly_no_history_is_a_conservative_nonnegative_fallback(tmp_path):
    base = tmp_path / "02_banco_sangre"
    base.mkdir()
    (base / "solicitudes.jsonl").write_text("", encoding="utf-8")
    with Session() as db:
        row = next(
            row
            for row in weekly_recommendations(db, REF, tmp_path, "SRC-B")
            if row["blood_group"] == "O+"
        )
        assert (
            row["observations"] == 0
            and row["demand_projected"] == 0
            and row["recommended_units"] == 0
        )
