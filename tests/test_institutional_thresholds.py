from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from queue import Queue
from threading import Barrier
import time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, DataError

from app.main import app, session as api_session
from app.services.alerts import stock_alerts
from app.services.core import reserve
from app.services.network import availability, reserve_transfer
from app.services.recommendations import weekly_recommendations
from app.services.thresholds import change_threshold, resolve_threshold, ConfigurationIncomplete, InstitutionNotFound
from app.schemas import ReservationRequest
from test_gate5a_concurrency import Session, _prepare_network_competition, _cleanup_network_competition

REF = date(2026, 12, 16)


@pytest.fixture
def db():
    _prepare_network_competition(12)
    try:
        with Session() as connection:
            assert connection.execute(text('SELECT current_database(),current_user')).one() == ('hemoflow_test', 'hemoflow_test_app')
            try:
                yield connection
            finally:
                connection.rollback()
    finally:
        _cleanup_network_competition()


def test_global_inheritance_and_institutional_precedence(db):
    original = db.execute(text('SELECT blood_group,minimum_stock FROM thresholds ORDER BY blood_group')).all()
    assert resolve_threshold(db, 'SRC-B', 'O+')['effective_threshold'] == 10
    assert resolve_threshold(db, 'SRC-B', 'O+')['threshold_source'] == 'GLOBAL'
    assert change_threshold(db, 'SRC-B', 'O+', 4)['threshold_source'] == 'INSTITUTIONAL'
    assert resolve_threshold(db, 'SRC-B', 'O+')['effective_threshold'] == 4
    assert resolve_threshold(db, 'DST-B', 'O+')['effective_threshold'] == 10
    assert db.execute(text('SELECT blood_group,minimum_stock FROM thresholds ORDER BY blood_group')).all() == original


def test_explicit_zero_and_removal_restore_global(db):
    assert change_threshold(db, 'SRC-B', 'O+', 0)['effective_threshold'] == 0
    offer = next(r for r in availability(db, 'DST-B', 'O+', 'globulos_rojos', 20, REF) if r['institution_code']=='SRC-B')
    assert offer['transferable'] == 12
    assert offer['thresholds'][0]['threshold_source'] == 'INSTITUTIONAL'
    restored = change_threshold(db, 'SRC-B', 'O+', delete=True)
    assert restored['effective_threshold'] == 10 and restored['threshold_source'] == 'GLOBAL'


@pytest.mark.parametrize('value', [-1, 1.5, True, '10'])
def test_service_rejects_invalid_threshold(db, value):
    with pytest.raises(ValueError):
        change_threshold(db, 'SRC-B', 'O+', value)


def test_service_rejects_unknown_institution_and_group(db):
    with pytest.raises(InstitutionNotFound):
        change_threshold(db, 'MISSING', 'O+', 2)
    with pytest.raises(ValueError):
        change_threshold(db, 'SRC-B', 'INVALID', 2)


def test_missing_configuration_blocks_transfer(db):
    db.execute(text('DELETE FROM thresholds'))
    db.commit()
    offer = next(r for r in availability(db, 'DST-B', 'O+', 'globulos_rojos', 2, REF) if r['institution_code']=='SRC-B')
    assert offer['transferable'] == 0 and offer['configuration_incomplete']
    with pytest.raises(ConfigurationIncomplete):
        reserve_transfer(db, 'TRF-NETWORK-RACE-1', REF)
    db.rollback()
    assert db.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar() == 12


def test_institutional_alerts_recommendations_and_availability(db):
    change_threshold(db, 'SRC-B', 'O+', 15)
    alerts = stock_alerts(db, REF, 'SRC-B')
    alert = next(r for r in alerts if r['blood_group']=='O+')
    assert (alert['stock'], alert['minimum_stock'], alert['deficit'], alert['threshold_source']) == (12,15,3,'INSTITUTIONAL')
    recommendation = next(r for r in weekly_recommendations(db, REF, Path('data/official'), 'SRC-B') if r['blood_group']=='O+')
    assert recommendation['stock_safety']==15 and recommendation['recommended_units']==3
    assert recommendation['threshold_source']=='INSTITUTIONAL'
    with pytest.raises(ValueError, match='insuficiente'):
        reserve_transfer(db, 'TRF-NETWORK-RACE-1', REF)
    db.rollback()
    assert db.execute(text('SELECT count(*) FROM network_transfer_units')).scalar()==0


def test_safety_stock_does_not_block_local_clinical_reservation(db):
    change_threshold(db, 'SRC-B', 'O+', 15)
    result = reserve(db, ReservationRequest(request_id='THRESHOLD-CLINICAL', requesting_institution_code='SRC-B', patient_id='P', recipient_group='O+', component='globulos_rojos', quantity=12), REF)
    assert result['status']=='reserved' and len(result['reserved_unit_ids'])==12


def test_configuration_audits_only_effective_changes(db):
    change_threshold(db, 'SRC-B', 'O+', 3)
    change_threshold(db, 'SRC-B', 'O+', 3)
    change_threshold(db, 'SRC-B', 'O+', delete=True)
    change_threshold(db, 'SRC-B', 'O+', delete=True)
    events=db.execute(text("SELECT logistics,institution_id,occurred_at FROM audit_events WHERE source='thresholds' ORDER BY id")).all()
    assert len(events)==2
    assert events[0][0]['previous_effective']==10 and events[0][0]['new_effective']==3
    assert events[1][0]['previous_override']==3 and events[1][0]['new_source']=='GLOBAL'
    assert all(row[1] is not None and row[2].tzinfo is not None for row in events)


def test_threshold_api_validation_inventory_and_audit(db):
    def dependency():
        with Session() as connection:
            yield connection
    app.dependency_overrides[api_session]=dependency
    try:
        with TestClient(app) as client:
            assert client.get('/institutions/SRC-B/thresholds').status_code==200
            assert len(client.get('/institutions/SRC-B/thresholds').json())==8
            assert client.put('/institutions/SRC-B/thresholds/O+',json={'minimum_stock':0}).json()['effective_threshold']==0
            assert client.put('/institutions/SRC-B/thresholds/O+',json={'minimum_stock':-1}).status_code==422
            assert client.put('/institutions/SRC-B/thresholds/O+',json={'minimum_stock':True}).status_code==422
            assert client.put('/institutions/SRC-B/thresholds/INVALID',json={'minimum_stock':2}).status_code==422
            assert client.put('/institutions/MISSING/thresholds/O+',json={'minimum_stock':2}).status_code==404
            inventory=client.get('/inventory',params={'institution_code':'SRC-B'}).json()
            assert len(inventory)==12 and all(r['threshold_source']=='INSTITUTIONAL' and r['effective_threshold']==0 for r in inventory)
            assert client.get('/inventory',params={'institution_code':'DST-B'}).json()==[]
            restored=client.delete('/institutions/SRC-B/thresholds/O+')
            assert restored.status_code==200 and restored.json()['threshold_source']=='GLOBAL'
    finally:
        app.dependency_overrides.pop(api_session,None)


def test_concurrent_threshold_update_and_logistic_reservation(db):
    barrier=Barrier(2)
    pids=Queue()
    # Hold the provider row so both workers demonstrably wait on PostgreSQL locks.
    db.execute(text("SELECT id FROM institutions WHERE code='SRC-B' FOR UPDATE"))
    def operation(update):
        with Session() as connection:
            connection.execute(text("SET LOCAL statement_timeout='12s'"))
            pids.put(connection.execute(text('SELECT pg_backend_pid()')).scalar())
            barrier.wait(timeout=5)
            if update:
                return change_threshold(connection,'SRC-B','O+',12)
            try:
                return reserve_transfer(connection,'TRF-NETWORK-RACE-1',REF)
            except ValueError as exc:
                connection.rollback()
                return exc
    with ThreadPoolExecutor(max_workers=2) as pool:
        updated=pool.submit(operation,True)
        reserved=pool.submit(operation,False)
        worker_pids=[pids.get(timeout=5),pids.get(timeout=5)]
        deadline=time.monotonic()+5
        waiting=0
        while time.monotonic()<deadline:
            waiting=db.execute(text('SELECT count(DISTINCT pid) FROM pg_locks WHERE pid=ANY(:pids) AND NOT granted'), {'pids':worker_pids}).scalar()
            if waiting==2:
                break
            time.sleep(.01)
        db.commit()
        assert waiting==2
        update_result=updated.result(timeout=15)
        reservation_result=reserved.result(timeout=15)
    assert update_result['effective_threshold']==12
    if isinstance(reservation_result,dict):
        assert reservation_result['thresholds'][0]['effective_threshold']==10
        assert db.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar()==10
        assert db.execute(text('SELECT count(*) FROM network_transfer_units')).scalar()==2
    else:
        assert 'insuficiente' in str(reservation_result)
        assert db.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar()==12
        assert db.execute(text('SELECT count(*) FROM network_transfer_units')).scalar()==0
    assert db.execute(text("SELECT count(*) FROM audit_events WHERE source='thresholds'")).scalar()==1


def test_database_constraints(db):
    owner=db.execute(text("SELECT id FROM institutions WHERE code='SRC-B'")).scalar()
    for owner_id,group,minimum in [(owner,'O+',-1),(owner,'INVALID',1),(999999,'O+',1)]:
        with pytest.raises((IntegrityError, DataError)):
            db.execute(text('INSERT INTO institutional_thresholds(institution_id,blood_group,minimum_stock) VALUES (:id,:group,:minimum)'),{'id':owner_id,'group':group,'minimum':minimum})
            db.flush()
        db.rollback()
    change_threshold(db,'SRC-B','O+',1)
    with pytest.raises(IntegrityError):
        db.execute(text("INSERT INTO institutional_thresholds(institution_id,blood_group,minimum_stock) VALUES (:id,'O+',2)"),{'id':owner})
    db.rollback()
