import json
from datetime import date

from sqlalchemy import text

from test_gate5a_concurrency import Session, _cleanup_network_competition
from app.schemas import ReservationRequest
from app.services.core import reserve
from app.services.network import availability, create_transfer, reserve_transfer, dispatch_transfer, receive_transfer


def test_interhospital_network_resolves_30_unit_shortage():
    reference = date(2026, 12, 16)
    evidence = []
    with Session() as db:
        assert db.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
    _cleanup_network_competition()
    try:
        with Session() as db:
            assert db.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
            db.execute(text("INSERT INTO thresholds(component,blood_group,minimum_stock) VALUES ('globulos_rojos','O-',10)"))
            for code, count in [('DEMO-A', 12), ('DEMO-B', 20), ('DEMO-C', 18)]:
                db.execute(text("INSERT INTO institutions(code,name) VALUES (:code,:code)"), {'code': code})
                institution = db.execute(text("SELECT id FROM institutions WHERE code=:code"), {'code': code}).scalar_one()
                for index in range(count):
                    db.execute(text("""INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known)
                        VALUES (:unit,:owner,'O-','globulos_rojos','2026-12-01','2027-02-01','disponible',true)"""), {'unit': f'{code}-{index}', 'owner': institution})
            db.commit()

            def snapshot(stage, expected):
                available = dict(db.execute(text("SELECT i.code,count(*) FROM blood_units u JOIN institutions i ON i.id=u.owner_institution_id WHERE u.state='disponible' GROUP BY i.code")).all())
                counts = {code: available.get(code, 0) for code in ['DEMO-A', 'DEMO-B', 'DEMO-C']}
                assert list(counts.values()) == expected
                assert db.execute(text("SELECT count(*),count(DISTINCT unit_id) FROM blood_units")).one() == (50, 50)
                evidence.append({'stage': stage, 'available': counts, 'total': 50})

            original = ReservationRequest(request_id='DEMO-INITIAL', requesting_institution_code='DEMO-A', patient_id='DEMO-P', recipient_group='O-', component='globulos_rojos', quantity=30)
            snapshot('initial', [12, 20, 18])
            rejected = reserve(db, original, reference)
            assert rejected['status'] == 'rejected'
            assert rejected['compatible_available'] == 12
            assert rejected['deficit'] == 18
            assert rejected['reserved_unit_ids'] == []
            assert db.execute(text('SELECT count(*) FROM reservations')).scalar() == 0
            snapshot('rejected', [12, 20, 18])
            offers = availability(db, 'DEMO-A', 'O-', 'globulos_rojos', 18, reference)
            assert {r['institution_code']: r['transferable'] for r in offers} == {'DEMO-B': 10, 'DEMO-C': 8}
            for source, quantity in [('DEMO-B', 10), ('DEMO-C', 8)]:
                transfer = create_transfer(db, source, source, 'DEMO-A', 'O-', 'globulos_rojos', quantity)['transfer_id']
                assert len(reserve_transfer(db, transfer, reference)['units']) == quantity
                assert dispatch_transfer(db, transfer, reference)['status'] == 'EN_TRANSITO'
            snapshot('in_transit', [12, 10, 10])
            transit_request = original.model_copy(update={'request_id': 'DEMO-IN-TRANSIT'})
            assert reserve(db, transit_request, reference)['compatible_available'] == 12
            for source in ['DEMO-B', 'DEMO-C']:
                receive_transfer(db, f'TRF-{source}', reference)
            snapshot('received', [30, 10, 10])
            for operation, expected in [('create', 2), ('reserve', 18), ('dispatch', 2), ('receive', 18)]:
                assert db.execute(text("SELECT count(*) FROM audit_events WHERE logistics->>'operation'=:operation"), {'operation': operation}).scalar() == expected
            assert db.execute(text("SELECT count(*) FROM network_transfers WHERE state='RECIBIDA' AND dispatched_at IS NOT NULL AND received_at IS NOT NULL AND reserved_at IS NOT NULL")).scalar() == 2
            assert db.execute(text("SELECT count(*) FROM audit_events WHERE source='network'")).scalar() == 18
            assert db.execute(text("SELECT count(*) FROM network_transfer_units tu JOIN blood_units u ON u.id=tu.unit_id JOIN institutions i ON i.id=u.owner_institution_id WHERE i.code='DEMO-A'")).scalar() == 18
            accepted = reserve(db, original.model_copy(update={'request_id': 'DEMO-FINAL'}), reference)
            assert accepted['status'] == 'reserved'
            assert len(accepted['reserved_unit_ids']) == 30
            snapshot('clinical_reserved', [0, 10, 10])
            assert db.execute(text('SELECT count(*),count(DISTINCT unit_id) FROM reservations')).one() == (30, 30)
            assert db.execute(text("SELECT count(*) FROM audit_events WHERE request_id='DEMO-FINAL'")).scalar() == 30
            assert reserve(db, original, reference) == rejected
            assert db.execute(text('SELECT count(*) FROM reservations')).scalar() == 30
            print('DEMO_EVIDENCE=' + json.dumps(evidence))
    finally:
        _cleanup_network_competition()
