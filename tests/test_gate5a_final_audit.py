"""Closure regressions: failures are blockers, never skipped or xfailed."""
from collections import Counter
from datetime import date
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from app.main import app, session as api_session
from app.schemas import ReservationRequest
from app.services.alerts import expiry_alerts
from app.services.core import reserve
from app.services.recommendations import weekly_recommendations
from test_gate5a_concurrency import Session, _prepare_network_competition, _cleanup_network_competition

REFERENCE = date(2026, 12, 16)


@pytest.fixture
def isolated_case():
    # Existing fixtures omit transfusions in cleanup. This audit exercises that
    # table explicitly and cleans children first, exclusively in the test schema.
    with Session() as db:
        assert db.execute(text('SELECT current_database(),current_user')).one() == ('hemoflow_test', 'hemoflow_test_app')
        db.execute(text('DELETE FROM transfusions'))
        db.commit()
    _prepare_network_competition(1)

    def dependency():
        with Session() as db:
            yield db

    app.dependency_overrides[api_session] = dependency
    try:
        yield
    finally:
        app.dependency_overrides.pop(api_session, None)
        with Session() as db:
            assert db.execute(text('SELECT current_database(),current_user')).one() == ('hemoflow_test', 'hemoflow_test_app')
            db.execute(text('DELETE FROM transfusions'))
            db.commit()
        _cleanup_network_competition()


def request(identifier):
    return ReservationRequest(request_id=identifier, requesting_institution_code='SRC-B',
                              patient_id='FINAL-AUDIT', recipient_group='O+',
                              component='globulos_rojos', quantity=1)


def test_final_audit_rejects_transfusion_of_expired_unit(isolated_case):
    with Session() as db:
        reserve(db, request('FINAL-EXPIRED-UNIT'), REFERENCE)
        identifier = db.execute(text('SELECT id FROM reservations')).scalar_one()
        db.execute(text("UPDATE blood_units SET expiration_date='2026-12-16'"))
        db.commit()
    with TestClient(app) as client:
        response = client.post(f'/reservations/{identifier}/transfuse')
    assert response.status_code == 409
    with Session() as db:
        assert db.execute(text('SELECT state FROM blood_units')).scalar_one() == 'descartada'
        assert db.execute(text('SELECT count(*) FROM transfusions')).scalar_one() == 0


def test_final_audit_rejects_transfusion_of_expired_reservation(isolated_case):
    with Session() as db:
        reserve(db, request('FINAL-EXPIRED-RESERVATION'), REFERENCE)
        identifier = db.execute(text('SELECT id FROM reservations')).scalar_one()
        db.execute(text("UPDATE reservations SET reserved_at=now()-interval '25 hours'"))
        db.commit()
    with TestClient(app) as client:
        response = client.post(f'/reservations/{identifier}/transfuse')
    assert response.status_code == 409
    with Session() as db:
        assert db.execute(text('SELECT count(*) FROM transfusions')).scalar_one() == 0


def test_final_audit_exact_expiration_date_is_expired_alert(isolated_case):
    with Session() as db:
        db.execute(text("UPDATE blood_units SET expiration_date='2026-12-16'"))
        db.commit()
        alert = next(a for a in expiry_alerts(db, REFERENCE) if a['unit_id']=='NETWORK-RACE-0')
        assert alert['alert_type'] == 'expired'


def test_final_audit_rejected_reservation_discard_has_state_audit(isolated_case):
    with Session() as db:
        db.execute(text("UPDATE blood_units SET expiration_date='2026-12-16'"))
        db.commit()
        result = reserve(db, request('FINAL-DISCARD-AUDIT'), REFERENCE)
        assert result['status'] == 'rejected'
    with Session() as independent:
        assert independent.execute(text('SELECT state FROM blood_units')).scalar_one() == 'descartada'
        assert independent.execute(text("SELECT count(*) FROM audit_events WHERE unit_id IS NOT NULL AND previous_state='disponible' AND new_state='descartada'")).scalar_one() == 1


def test_final_audit_weekly_demand_sums_requested_units(isolated_case):
    seen = set()
    quantities = Counter()
    fields = ['request_id','establecimiento_deis','paciente_id','tipo_identificador',
              'receptor_grupo','componente','cantidad']
    path = Path('data/official/02_banco_sangre/solicitudes.jsonl')
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        item = json.loads(line)
        key = tuple(item[field] for field in fields)
        if key in seen:
            continue
        seen.add(key)
        if item['componente'] == 'globulos_rojos':
            quantities[item['receptor_grupo']] += item['cantidad']
    with Session() as db:
        rows = weekly_recommendations(db, REFERENCE, Path('data/official'))
    actual = {row['blood_group']: row['demand_projected'] for row in rows}
    expected = {group: quantities[group]*7 for group in actual}
    assert actual == expected
