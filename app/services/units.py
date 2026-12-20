"""Registro compartido, extraído sin alterar R1 ni el contrato oficial."""
from sqlalchemy import text

from app.domain.rules import expiration_date


def register_unit(db,payload,audit=False):
    db.execute(text('INSERT INTO institutions(code,name) VALUES (:code,:name) ON CONFLICT (code) DO NOTHING'),
               {'code':payload.owner_institution_code,'name':'Institución ficticia'})
    owner=db.execute(text('SELECT id FROM institutions WHERE code=:code'),
                     {'code':payload.owner_institution_code}).scalar()
    expiration=expiration_date(payload.extraction_date,payload.component)
    db.execute(text('''INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,
        extraction_date,expiration_date,state,reservation_date_known)
        VALUES (:id,:owner,:group,:component,:date,:expiration,:state,true)'''),
        {'id':payload.unit_id,'owner':owner,'group':payload.blood_group,'component':payload.component,
         'date':payload.extraction_date,'expiration':expiration,'state':payload.state})
    if audit:
        unit=db.execute(text('SELECT id FROM blood_units WHERE unit_id=:id'),{'id':payload.unit_id}).scalar_one()
        db.execute(text('''INSERT INTO audit_events(unit_id,new_state,reason,institution_id,source)
            VALUES (:id,:state,'Registro de donación demostrativa',:owner,'demo.donation')'''),
            {'id':unit,'state':payload.state,'owner':owner})
    db.commit()
    return {'unit_id':payload.unit_id,'expiration_date':expiration,'state':payload.state,
            **({'extraction_date':payload.extraction_date} if audit else {})}
