from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from test_gate5a_concurrency import Session, _prepare_network_competition, _cleanup_network_competition
from app.services.network import reserve_transfer
from app.services.alerts import stock_alerts
from app.services.recommendations import weekly_recommendations
from app.importers.official import import_official


def test_logistics_audit_failure_rolls_back_reservation():
    _prepare_network_competition(3)
    try:
        with Session() as db:
            assert db.execute(text('SELECT current_database()')).scalar() == 'hemoflow_test'
            db.execute(text("UPDATE network_transfers SET quantity=2 WHERE transfer_id='TRF-NETWORK-RACE-1'"))
            db.commit()
            second_unit = db.execute(text("SELECT id FROM blood_units WHERE unit_id='NETWORK-RACE-1'")).scalar()
            db.execute(text(f"ALTER TABLE audit_events ADD CONSTRAINT test_reject_reserve CHECK (reason <> 'reserve' OR unit_id <> {int(second_unit)})"))
            with pytest.raises(IntegrityError):
                reserve_transfer(db, 'TRF-NETWORK-RACE-1', date(2026, 12, 16))
            db.rollback()
            assert db.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar() == 3
            assert db.execute(text('SELECT count(*) FROM network_transfer_units')).scalar() == 0
            assert db.execute(text("SELECT state FROM network_transfers WHERE transfer_id='TRF-NETWORK-RACE-1'")).scalar() == 'SOLICITADA'
            assert db.execute(text("SELECT count(*) FROM audit_events WHERE logistics->>'operation'='reserve'")).scalar() == 0
    finally:
        _cleanup_network_competition()


def test_institutional_alerts_and_recommendations_exclude_remote_stock():
    _prepare_network_competition(12)
    try:
        with Session() as db:
            alerts = stock_alerts(db, date(2026, 12, 16), 'DST-B')
            assert alerts[0]['stock'] == 0 and alerts[0]['deficit'] == 10
            assert stock_alerts(db, date(2026, 12, 16), 'SRC-B') == []
            local = weekly_recommendations(db, date(2026, 12, 16), Path('data/official'), 'DST-B')
            remote = weekly_recommendations(db, date(2026, 12, 16), Path('data/official'), 'SRC-B')
            assert next(r for r in local if r['blood_group'] == 'O+')['inventory_utilizable'] == 0
            assert next(r for r in remote if r['blood_group'] == 'O+')['inventory_utilizable'] == 12
    finally:
        _cleanup_network_competition()


def test_official_establishment_import_is_idempotent():
    _cleanup_network_competition()
    try:
        with Session() as db:
            assert db.execute(text('SELECT current_database()')).scalar() == 'hemoflow_test'
            first = import_official(db, Path('data/official'))
            before = db.execute(text('SELECT code,name,region_code,commune_code FROM institutions ORDER BY code')).all()
            second = import_official(db, Path('data/official'))
            assert db.execute(text('SELECT code,name,region_code,commune_code FROM institutions ORDER BY code')).all() == before
            assert first['requests_executed'] == second['requests_executed'] == 0
            assert second['units']['imported'] == 0
            assert len(before) == first['establishments']
            print('OFFICIAL_RECONCILIATION', first)
            for row in weekly_recommendations(db, date(2026, 12, 16), Path('data/official')):
                print('WEEKLY', row['blood_group'], row['demand_projected'], row['inventory_utilizable'], row['stock_safety'], row['recommended_units'])
    finally:
        _cleanup_network_competition()
