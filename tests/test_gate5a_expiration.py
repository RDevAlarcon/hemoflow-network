from app.testing import test_engine as make_test_engine
from datetime import datetime, timezone

from sqlalchemy import text

from app.services.network import create_transfer, expire_transfers, reserve_transfer


def test_transfer_expiration_releases_units_and_is_idempotent():
    engine = make_test_engine()
    with engine.begin() as db:
        assert db.execute(text("SELECT current_database()")).scalar() == "hemoflow_test"
        db.execute(text("DELETE FROM audit_events"))
        db.execute(text("DELETE FROM reservations"))
        db.execute(text("DELETE FROM transfusions"))
        db.execute(text("DELETE FROM network_transfer_units"))
        db.execute(text("DELETE FROM network_transfers"))
        db.execute(text("DELETE FROM blood_units"))
        db.execute(text("DELETE FROM institutions"))
        db.execute(text("INSERT INTO institutions(code,name) VALUES ('SRC','Source'),('DST','Destination')"))
        db.execute(text("INSERT INTO thresholds(component,blood_group,minimum_stock) VALUES ('globulos_rojos','O+',0) ON CONFLICT (component,blood_group) DO UPDATE SET minimum_stock=0"))
        src = db.execute(text("SELECT id FROM institutions WHERE code='SRC'")).scalar()
        db.execute(text("INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known) VALUES ('N-EXP',:src,'O+','globulos_rojos','2026-12-01','2027-01-31','disponible',true)"), {"src": src})
    with engine.connect() as db:
        try:
            assert create_transfer(db, "exp-1", "SRC", "DST", "O+", "globulos_rojos", 1)["status"] == "SOLICITADA"
            assert reserve_transfer(db, "TRF-exp-1", datetime(2026, 12, 16).date())["status"] == "RESERVADA"
            db.execute(text("UPDATE network_transfers SET reserved_at=:at WHERE transfer_id='TRF-exp-1'"), {"at": datetime(2026, 12, 15, tzinfo=timezone.utc)})
            db.commit()
            assert expire_transfers(db, datetime(2026, 12, 16, tzinfo=timezone.utc), datetime(2026, 12, 16).date())["expired"] == ["TRF-exp-1"]
            assert expire_transfers(db, datetime(2026, 12, 16, tzinfo=timezone.utc), datetime(2026, 12, 16).date())["expired"] == []
            assert db.execute(text("SELECT state FROM blood_units WHERE unit_id='N-EXP'")).scalar() == "disponible"
        finally:
            db.rollback()
            with db.begin():
                db.execute(text("DELETE FROM audit_events"))
                db.execute(text("DELETE FROM network_transfer_units"))
                db.execute(text("DELETE FROM network_transfers"))
                db.execute(text("DELETE FROM blood_units"))
                db.execute(text("DELETE FROM institutions"))
