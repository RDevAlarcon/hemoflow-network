from app.testing import test_engine as make_test_engine
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from threading import Barrier

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.schemas import ReservationRequest
from app.services.core import reserve
from app.services.maintenance import maintain
from app.services.network import create_transfer, reserve_transfer, dispatch_transfer, receive_transfer, cancel_transfer, expire_transfers


Session = sessionmaker(bind=make_test_engine(pool_size=4, max_overflow=0))


def test_concurrent_clinical_and_network_reservation():
    setup = Session()
    try:
        assert setup.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
        for table in [
            "audit_events",
            "network_transfer_units",
            "network_transfers",
            "transfusions",
            "reservations",
            "idempotency_keys",
            "blood_requests",
            "thresholds",
            "blood_units",
            "institutions",
        ]:
            setup.execute(text(f"DELETE FROM {table}"))
        setup.execute(text("INSERT INTO institutions(code,name) VALUES ('CLIN','Clinical'),('DEST','Destination')"))
        source_id = setup.execute(text("SELECT id FROM institutions WHERE code='CLIN'")).scalar()
        setup.execute(
            text("INSERT INTO thresholds(component,blood_group,minimum_stock) VALUES ('globulos_rojos','O+',0)")
        )
        setup.execute(
            text("""INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,
                extraction_date,expiration_date,state,reservation_date_known)
                VALUES ('RACE-1',:institution,'O+','globulos_rojos',
                '2026-12-01','2027-02-01','disponible',true)"""),
            {"institution": source_id},
        )
        setup.commit()
        create_transfer(setup, "RACE-NETWORK", "CLIN", "DEST", "O+", "globulos_rojos", 1)
    finally:
        setup.close()

    barrier = Barrier(2)

    def clinical_operation():
        session = Session()
        try:
            barrier.wait(timeout=10)
            return reserve(
                session,
                ReservationRequest(
                    request_id="RACE-CLINICAL",
                    requesting_institution_code="CLIN",
                    patient_id="RACE-PATIENT",
                    recipient_group="O+",
                    component="globulos_rojos",
                    quantity=1,
                ),
                date(2026, 12, 16),
            )
        finally:
            session.close()

    def network_operation():
        session = Session()
        try:
            barrier.wait(timeout=10)
            try:
                return reserve_transfer(session, "TRF-RACE-NETWORK", date(2026, 12, 16))
            except ValueError as exc:
                session.rollback()
                return exc
        finally:
            session.close()

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            clinical, network = pool.submit(clinical_operation), pool.submit(network_operation)
            clinical_result = clinical.result(timeout=20)
            network_result = network.result(timeout=20)

        assert clinical_result["status"] == "reserved" or isinstance(network_result, dict)
        assert (clinical_result["status"] == "reserved") + isinstance(network_result, dict) == 1

        verify = Session()
        try:
            assert verify.execute(text("SELECT count(*) FROM blood_units WHERE unit_id='RACE-1' AND state='reservada'")).scalar() == 1
            assert verify.execute(text("SELECT count(*) FROM reservations WHERE unit_id=(SELECT id FROM blood_units WHERE unit_id='RACE-1')")).scalar() + verify.execute(text("SELECT count(*) FROM network_transfer_units WHERE unit_id=(SELECT id FROM blood_units WHERE unit_id='RACE-1')")).scalar() == 1
        finally:
            verify.close()
    finally:
        cleanup = Session()
        try:
            assert cleanup.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
            for table in ["audit_events", "network_transfer_units", "network_transfers", "reservations", "idempotency_keys", "blood_requests", "blood_units", "thresholds", "institutions"]:
                cleanup.execute(text(f"DELETE FROM {table}"))
            cleanup.commit()
        finally:
            cleanup.close()


def _prepare_network_competition(unit_count):
    session = Session()
    assert session.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
    for table in ["audit_events", "network_transfer_units", "network_transfers", "reservations", "idempotency_keys", "blood_requests", "thresholds", "blood_units", "institutions"]:
        session.execute(text(f"DELETE FROM {table}"))
    session.execute(text("INSERT INTO institutions(code,name) VALUES ('SRC-B','Source'),('DST-B','Destination 1'),('DST-C','Destination 2')"))
    source_id = session.execute(text("SELECT id FROM institutions WHERE code='SRC-B'")).scalar()
    safety_stock = 0 if unit_count <= 3 else 10
    session.execute(text("INSERT INTO thresholds(component,blood_group,minimum_stock) VALUES ('globulos_rojos','O+',:minimum)"), {"minimum": safety_stock})
    for index in range(unit_count):
        session.execute(text("""INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known)
            VALUES (:unit,:source,'O+','globulos_rojos','2026-12-01','2027-02-01','disponible',true)"""), {"unit": f"NETWORK-RACE-{index}", "source": source_id})
    session.commit()
    create_transfer(session, "NETWORK-RACE-1", "SRC-B", "DST-B", "O+", "globulos_rojos", 1 if unit_count == 1 else 2)
    create_transfer(session, "NETWORK-RACE-2", "SRC-B", "DST-C", "O+", "globulos_rojos", 1 if unit_count == 1 else 2)
    session.close()


def test_concurrent_maintenance_preserves_in_transit_units():
    _prepare_network_competition(3)
    try:
        with Session() as session:
            assert session.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
            session.execute(text("UPDATE network_transfers SET quantity=3"))
            session.commit()
            reserve_transfer(session, "TRF-NETWORK-RACE-1", date(2026, 12, 16))
            dispatch_transfer(session, "TRF-NETWORK-RACE-1", date(2026, 12, 16))
            session.execute(text("UPDATE network_transfers SET reserved_at='2026-12-15 00:00:00+00'"))
            session.commit()
        barrier = Barrier(2)
        now = datetime(2026, 12, 16, 1, tzinfo=timezone.utc)

        def maintenance(logistic):
            with Session() as session:
                session.execute(text("SET LOCAL statement_timeout='10s'"))
                barrier.wait(timeout=10)
                if logistic:
                    return expire_transfers(session, now, now.date())
                return maintain(session, now.date(), now)

        with ThreadPoolExecutor(max_workers=2) as pool:
            clinical = pool.submit(maintenance, False)
            logistic = pool.submit(maintenance, True)
            assert clinical.result(timeout=20) == {"discarded_unit_ids": [], "released_unit_ids": []}
            assert logistic.result(timeout=20) == {"expired": []}
        with Session() as session:
            assert session.execute(text("SELECT state FROM network_transfers WHERE transfer_id='TRF-NETWORK-RACE-1'")).scalar() == "EN_TRANSITO"
            assert session.execute(text("SELECT count(*) FROM blood_units WHERE state='reservada' AND owner_institution_id=(SELECT id FROM institutions WHERE code='SRC-B')")).scalar() == 3
            assert session.execute(text("SELECT count(*) FROM blood_units")).scalar() == 3
            assert session.execute(text("SELECT count(*) FROM audit_events WHERE source IN ('maintenance','network')")).scalar() == 0
            result = reserve(session, ReservationRequest(request_id="H-CLINICAL", requesting_institution_code="SRC-B", patient_id="H", recipient_group="O+", component="globulos_rojos", quantity=1), now.date())
            assert result["status"] == "rejected"
            try:
                reserve_transfer(session, "TRF-NETWORK-RACE-2", now.date())
            except ValueError as exc:
                assert "insuficiente" in str(exc)
                session.rollback()
            else:
                raise AssertionError("reserva logística sobre unidades en tránsito")
            receive_transfer(session, "TRF-NETWORK-RACE-1", now.date())
            assert session.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible' AND owner_institution_id=(SELECT id FROM institutions WHERE code='DST-B')")).scalar() == 3
            assert session.execute(text("SELECT count(*) FROM blood_units")).scalar() == 3
    finally:
        _cleanup_network_competition()


def _run_competing_transfers():
    barrier = Barrier(2)

    def operation(transfer_id):
        session = Session()
        try:
            barrier.wait(timeout=10)
            try:
                return reserve_transfer(session, transfer_id, date(2026, 12, 16))
            except ValueError as exc:
                session.rollback()
                return exc
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(operation, "TRF-NETWORK-RACE-1")
        second = pool.submit(operation, "TRF-NETWORK-RACE-2")
        return first.result(timeout=20), second.result(timeout=20)


def _cleanup_network_competition():
    session = Session()
    try:
        assert session.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
        for table in ["audit_events", "network_transfer_units", "network_transfers", "reservations", "idempotency_keys", "blood_requests", "blood_units", "thresholds", "institutions"]:
            session.execute(text(f"DELETE FROM {table}"))
        session.commit()
    finally:
        session.close()


def test_concurrent_network_reservations_single_unit():
    _prepare_network_competition(1)
    try:
        results = _run_competing_transfers()
        assert sum(isinstance(result, dict) for result in results) == 1
        assert sum(isinstance(result, ValueError) for result in results) == 1
        session = Session()
        try:
            assert session.execute(text("SELECT count(*) FROM network_transfer_units")).scalar() == 1
            assert session.execute(text("SELECT count(*) FROM blood_units WHERE state='reservada'")).scalar() == 1
            assert session.execute(text("SELECT count(*) FROM audit_events WHERE logistics->>'operation'='reserve'")).scalar() == 1
        finally:
            session.close()
    finally:
        _cleanup_network_competition()


def test_concurrent_network_reservations_preserve_safety_stock():
    _prepare_network_competition(12)
    try:
        results = _run_competing_transfers()
        assert sum(isinstance(result, dict) for result in results) == 1
        assert sum(isinstance(result, ValueError) for result in results) == 1
        session = Session()
        try:
            assert session.execute(text("SELECT count(*) FROM network_transfer_units")).scalar() == 2
            assert session.execute(text("SELECT count(*) FROM blood_units WHERE state='reservada'")).scalar() == 2
            assert session.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar() == 10
            assert session.execute(text("SELECT count(*) FROM network_transfer_units GROUP BY unit_id HAVING count(*) > 1")).first() is None
        finally:
            session.close()
    finally:
        _cleanup_network_competition()


def test_concurrent_network_reservations_are_atomic():
    _prepare_network_competition(15)
    try:
        session = Session()
        session.execute(text("UPDATE network_transfers SET quantity=3"))
        session.commit()
        session.close()
        results = _run_competing_transfers()
        assert sum(isinstance(result, dict) for result in results) == 1
        assert sum(isinstance(result, ValueError) for result in results) == 1
        verify = Session()
        try:
            assert verify.execute(text("SELECT count(*) FROM network_transfer_units")).scalar() == 3
            assert verify.execute(text("SELECT count(*) FROM blood_units WHERE state='reservada'")).scalar() == 3
            assert verify.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar() == 12
            assert verify.execute(text("SELECT count(*) FROM network_transfer_units GROUP BY unit_id HAVING count(*) > 1")).first() is None
            assert verify.execute(text("SELECT count(*) FROM audit_events WHERE source='network'")).scalar() == 0
        finally:
            verify.close()
    finally:
        _cleanup_network_competition()


def test_concurrent_network_receipt_is_idempotent():
    _prepare_network_competition(3)
    try:
        session = Session()
        session.execute(text("UPDATE network_transfers SET quantity=3"))
        session.commit()
        assert reserve_transfer(session, "TRF-NETWORK-RACE-1", date(2026, 12, 16))["status"] == "RESERVADA"
        assert dispatch_transfer(session, "TRF-NETWORK-RACE-1", date(2026, 12, 16))["status"] == "EN_TRANSITO"
        session.close()
        barrier = Barrier(2)

        def receive_operation():
            connection = Session()
            try:
                barrier.wait(timeout=10)
                try:
                    return receive_transfer(connection, "TRF-NETWORK-RACE-1", date(2026, 12, 16))
                except ValueError as exc:
                    connection.rollback()
                    return exc
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(receive_operation)
            second = pool.submit(receive_operation)
            results = [first.result(timeout=20), second.result(timeout=20)]
        assert sum(isinstance(result, dict) for result in results) == 1
        assert sum(isinstance(result, ValueError) for result in results) == 1
        verify = Session()
        try:
            assert verify.execute(text("SELECT state FROM network_transfers WHERE transfer_id='TRF-NETWORK-RACE-1'")).scalar() == "RECIBIDA"
            assert verify.execute(text("SELECT count(*) FROM blood_units WHERE owner_institution_id=(SELECT id FROM institutions WHERE code='DST-B') AND state='disponible'")).scalar() == 3
            assert verify.execute(text("SELECT count(*) FROM blood_units WHERE owner_institution_id=(SELECT id FROM institutions WHERE code='SRC-B')")).scalar() == 0
            assert verify.execute(text("SELECT count(*) FROM blood_units")).scalar() == 3
            assert verify.execute(text("SELECT count(*) FROM audit_events WHERE reason='recepción de transferencia'")).scalar() == 3
        finally:
            verify.close()

        repeat = Session()
        try:
            try:
                receive_transfer(repeat, "TRF-NETWORK-RACE-1", date(2026, 12, 16))
            except ValueError:
                repeat.rollback()
            assert repeat.execute(text("SELECT count(*) FROM audit_events WHERE reason='recepción de transferencia'")).scalar() == 3
        finally:
            repeat.close()
    finally:
        _cleanup_network_competition()


def test_concurrent_network_cancel_and_dispatch():
    _prepare_network_competition(3)
    try:
        session = Session()
        session.execute(text("UPDATE network_transfers SET quantity=3"))
        session.commit()
        assert reserve_transfer(session, "TRF-NETWORK-RACE-1", date(2026, 12, 16))["status"] == "RESERVADA"
        session.close()
        barrier = Barrier(2)

        def operation(action):
            connection = Session()
            try:
                barrier.wait(timeout=10)
                try:
                    if action == "cancel":
                        return cancel_transfer(connection, "TRF-NETWORK-RACE-1", date(2026, 12, 16))
                    return dispatch_transfer(connection, "TRF-NETWORK-RACE-1", date(2026, 12, 16))
                except ValueError as exc:
                    connection.rollback()
                    return exc
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            cancel = pool.submit(operation, "cancel")
            dispatch = pool.submit(operation, "dispatch")
            results = [cancel.result(timeout=20), dispatch.result(timeout=20)]
        assert sum(isinstance(result, dict) for result in results) == 1
        assert sum(isinstance(result, ValueError) for result in results) == 1
        verify = Session()
        try:
            state = verify.execute(text("SELECT state FROM network_transfers WHERE transfer_id='TRF-NETWORK-RACE-1'")).scalar()
            assert state in {"CANCELADA", "EN_TRANSITO"}
            assert verify.execute(text("SELECT count(*) FROM blood_units")).scalar() == 3
            if state == "CANCELADA":
                assert verify.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar() == 3
            else:
                assert verify.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar() == 0
            assert verify.execute(text("SELECT count(*) FROM network_transfer_units")).scalar() == 3
        finally:
            verify.close()
    finally:
        _cleanup_network_competition()


def test_concurrent_network_expiration_and_dispatch():
    _prepare_network_competition(3)
    try:
        session = Session()
        session.execute(text("UPDATE network_transfers SET quantity=3"))
        session.commit()
        assert reserve_transfer(session, "TRF-NETWORK-RACE-1", date(2026, 12, 16))["status"] == "RESERVADA"
        reference_time = datetime.now(timezone.utc)
        session.execute(text("UPDATE network_transfers SET reserved_at=:at WHERE transfer_id='TRF-NETWORK-RACE-1'"), {"at": reference_time - timedelta(hours=24)})
        session.commit()
        session.close()
        barrier = Barrier(2)

        def operation(action):
            connection = Session()
            try:
                barrier.wait(timeout=10)
                try:
                    if action == "expire":
                        return expire_transfers(connection, reference_time, date(2026, 12, 16))
                    return dispatch_transfer(connection, "TRF-NETWORK-RACE-1", date(2026, 12, 16))
                except ValueError as exc:
                    connection.rollback()
                    return exc
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            expiry = pool.submit(operation, "expire")
            dispatch = pool.submit(operation, "dispatch")
            expiry_result = expiry.result(timeout=20)
            dispatch_result = dispatch.result(timeout=20)
        assert expiry_result == {"expired": ["TRF-NETWORK-RACE-1"]}
        assert isinstance(dispatch_result, ValueError)
        verify = Session()
        try:
            assert verify.execute(text("SELECT state FROM network_transfers WHERE transfer_id='TRF-NETWORK-RACE-1'")).scalar() == "EXPIRADA"
            assert verify.execute(text("SELECT count(*) FROM blood_units WHERE state='disponible'")).scalar() == 3
            assert verify.execute(text("SELECT count(*) FROM network_transfer_units")).scalar() == 3
            first_audit = verify.execute(text("SELECT count(*) FROM audit_events WHERE reason='expiración de transferencia'")).scalar()
            assert first_audit == 3
            assert expire_transfers(verify, reference_time, date(2026, 12, 16)) == {"expired": []}
            assert verify.execute(text("SELECT count(*) FROM audit_events WHERE reason='expiración de transferencia'")).scalar() == first_audit
        finally:
            verify.close()
    finally:
        _cleanup_network_competition()
