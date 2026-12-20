from datetime import date, datetime, timezone, timedelta

from sqlalchemy import text

from app.demo.security import verify_demo
from app.domain.rules import expiration_date

REFERENCE = date(2026,12,16)
NOW = datetime(2026,12,16,12,tzinfo=timezone.utc)
TABLES = ('network_transfer_units','network_transfers','transfusions','reservations',
          'idempotency_keys','blood_requests','audit_events','blood_units','donors',
          'institutional_thresholds','thresholds','catalog_entries','institutions')


def initialize(db,settings,reset=False):
    verify_demo(db,settings)
    if reset:
        for table in TABLES:
            db.execute(text(f'DELETE FROM {table}'))  # Fixed allowlist; only guarded demo.
    elif db.execute(text("SELECT count(*) FROM audit_events WHERE source='demo.seed'")).scalar():
        return {'status':'already_initialized'}
    for code,name,count in [('DEMO-A','Hospital A · ficticio',12),
                            ('DEMO-B','Hospital B · ficticio',20),('DEMO-C','Hospital C · ficticio',18)]:
        db.execute(text('INSERT INTO institutions(code,name) VALUES (:code,:name) ON CONFLICT (code) DO NOTHING'),
                   {'code':code,'name':name})
        owner=db.execute(text('SELECT id FROM institutions WHERE code=:code'),{'code':code}).scalar_one()
        for i in range(count):
            # Future initializations only: deliberately non-ID order proves FEFO.
            extraction=(date(2026,11,5),date(2026,11,15),date(2026,12,1))[(count-i-1)%3]
            add_unit(db,f'{code}-O-{i:03d}',owner,'O-','globulos_rojos',extraction)
    for group,minimum in [('O-',10),('O+',25),('A-',8),('A+',20),('B-',4),('B+',10),('AB-',2),('AB+',4)]:
        db.execute(text("INSERT INTO thresholds(component,blood_group,minimum_stock) VALUES ('globulos_rojos',:g,:m) ON CONFLICT DO NOTHING"),{'g':group,'m':minimum})
    owner=db.execute(text("SELECT id FROM institutions WHERE code='DEMO-A'")).scalar_one()
    for identifier,group,component,extraction in [
        ('DEMO-EXPIRED','A-','globulos_rojos',date(2026,11,4)),
        ('DEMO-A-EARLY','A+','globulos_rojos',date(2026,11,5)),
        ('DEMO-A-LATE','A+','globulos_rojos',date(2026,12,1)),
        ('DEMO-B-COMPAT','B+','globulos_rojos',date(2026,12,1)),
        ('DEMO-PLATELET','A+','plaquetas',date(2026,12,12)),
        ('DEMO-PLASMA','AB+','plasma',date(2026,12,1)),
    ]:
        add_unit(db,identifier,owner,group,component,extraction)
    for identifier,group,days,deferred in [
        ('DEMO-D-OLD','A+',180,False),('DEMO-D-90','A+',90,False),
        ('DEMO-D-89','A+',89,False),('DEMO-D-DEFERRED','A+',190,True),
        ('DEMO-D-ON','O-',150,False),('DEMO-D-OP','O+',120,False),
    ]:
        db.execute(text('''INSERT INTO donors(donor_id,blood_group,last_donation_date,deferred)
            VALUES (:id,:g,:d,:deferred) ON CONFLICT DO NOTHING'''),
            {'id':identifier,'g':group,'d':REFERENCE-timedelta(days=days),'deferred':deferred})
    db.execute(text("INSERT INTO audit_events(new_state,reason,source) VALUES ('disponible','Inicialización determinista del escenario aislado','demo.seed')"))
    db.commit()
    return {'status':'initialized','o_negative_units':50,'additional_units':6,'donors':6}


def add_unit(db,identifier,owner,group,component,extraction):
    db.execute(text('''INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,
        extraction_date,expiration_date,state,reservation_date_known)
        VALUES (:id,:owner,:g,:c,:d,:e,'disponible',true) ON CONFLICT(unit_id) DO NOTHING'''),
        {'id':identifier,'owner':owner,'g':group,'c':component,'d':extraction,
         'e':expiration_date(extraction,component)})
