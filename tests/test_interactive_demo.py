"""Pruebas demo reales en esquema desechable; jamás reinician public/demo."""
import subprocess
import sys
from datetime import timedelta
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest
from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.engine import URL

from app.config import Settings, get_settings
from app.demo.actions import router
from app.demo.security import (
    COOKIE, DemoBoundaryMiddleware, demo_engine, verify_demo, write_session,
)
from app.demo.seed import initialize, NOW, REFERENCE
from app.services.alerts import eligible_donors, stock_alerts
from app.services.transfusions import transfuse_clinical, TransfusionRejected
from app.security_output import controlled_environment


@pytest.fixture(scope='module')
def demo_settings():
    private=dotenv_values('.env')
    demo=dotenv_values('.env.demo')
    settings=Settings(database_url=demo['DATABASE_URL'],demo_mode=True,
                      demo_csrf_secret=demo['DEMO_CSRF_SECRET'],
                      demo_database_allowed_port=int(demo.get('DEMO_DATABASE_ALLOWED_PORT','55430')),
                      demo_api_port=int(demo.get('DEMO_API_PORT','8032')))
    assert settings.demo_mode
    admin=dict(host='127.0.0.1',port=settings.demo_database_allowed_port,user='postgres',password=private['POSTGRES_PASSWORD'],dbname='hemoflow_demo')
    schema='hemoflow_demo_validation_'+uuid4().hex
    settings=settings.model_copy(update={'demo_validation_schema':schema})
    with psycopg.connect(**admin,autocommit=True) as db:
        assert db.execute('SELECT current_database()').fetchone()[0]=='hemoflow_demo'
        db.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    migration=URL.create('postgresql+psycopg',username='postgres',password=private['POSTGRES_PASSWORD'],
        host='127.0.0.1',port=settings.demo_database_allowed_port,database='hemoflow_demo',query={'options':'-csearch_path='+schema})
    env=controlled_environment({'MIGRATION_DATABASE_URL':migration.render_as_string(hide_password=False),
                                'DATABASE_URL':demo['DATABASE_URL']})
    engine=demo_engine(settings.database_url)
    def isolated(connection,_record):
        with connection.cursor() as cursor:
            cursor.execute('SELECT current_database(),current_user')
            assert cursor.fetchone()==('hemoflow_demo','hemoflow_demo_app')
            cursor.execute("SELECT set_config('search_path',%s,false)",(schema,))
            cursor.execute('SELECT current_schema()')
            assert cursor.fetchone()[0]==schema
        connection.commit()
    try:
        result=subprocess.run([sys.executable,'-m','alembic','upgrade','head'],env=env,capture_output=True)
        assert result.returncode==0,'Migración aislada demo falló (salida privada no expuesta)'
        with psycopg.connect(**admin) as db:
            db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO hemoflow_demo_app').format(sql.Identifier(schema)))
            db.execute(sql.SQL('GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA {} TO hemoflow_demo_app').format(sql.Identifier(schema)))
            db.execute(sql.SQL('GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA {} TO hemoflow_demo_app').format(sql.Identifier(schema)))
        engine.dispose()
        event.listen(engine,'connect',isolated)
        yield settings
    finally:
        event.remove(engine,'connect',isolated)
        engine.dispose()
        assert schema.startswith('hemoflow_demo_validation_')
        with psycopg.connect(**admin,autocommit=True) as db:
            assert db.execute('SELECT current_database()').fetchone()[0]=='hemoflow_demo'
            db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


@pytest.fixture
def client(demo_settings):
    with write_session(demo_settings,exclusive=True) as db:
        assert db.execute(text('SELECT current_schema()')).scalar().startswith('hemoflow_demo_validation_')
        initialize(db,demo_settings,reset=True)
    app=FastAPI()
    app.add_middleware(DemoBoundaryMiddleware,settings=demo_settings)
    app.include_router(router)
    app.dependency_overrides[get_settings]=lambda:demo_settings
    @app.get('/')
    def cookie_page():
        return {'isolated_test':True}
    with TestClient(app,base_url=f'http://127.0.0.1:{demo_settings.demo_api_port}') as c:
        c.get('/')
        yield c


def post(client,action,values=None,**changes):
    return client.post('/demo/actions/'+action,data={
        'csrf_token':client.cookies[COOKIE],'confirm':'SI',**(values or {}),**changes},
        headers={'Origin':str(client.base_url).rstrip('/'),'Accept':'application/json'})


def clinical(identifier='DEMO-INITIAL',group='O-',quantity=30):
    return {'request_id':identifier,'institution_code':'DEMO-A','patient_id':'DEMO-P1',
            'blood_group':group,'quantity':str(quantity),'component':'globulos_rojos',
            'reference_date':'2026-12-16'}


def test_mode_identity_and_cross_database_permissions(demo_settings):
    with write_session(demo_settings) as db:
        verify_demo(db,demo_settings)
        assert not db.execute(text("SELECT rolsuper OR rolcreatedb OR rolcreaterole FROM pg_roles WHERE rolname=current_user")).scalar()
        assert not db.execute(text("SELECT has_database_privilege(current_user,'hemoflow','CONNECT') OR has_database_privilege(current_user,'hemoflow_test','CONNECT')")).scalar()
        assert not db.execute(text("SELECT has_database_privilege('hemoflow_app','hemoflow_demo','CONNECT') OR has_database_privilege('hemoflow_test_app','hemoflow_demo','CONNECT')")).scalar()
    for value in (demo_settings.model_copy(update={'demo_mode':False}),
                  demo_settings.model_copy(update={'database_url':'postgresql+psycopg://invalid@127.0.0.1:55430/hemoflow'})):
        with pytest.raises(HTTPException):
            with write_session(value):
                pytest.fail('No debe abrir sesión autorizada')


@pytest.mark.parametrize('component,extraction,expected',[
    ('globulos_rojos','2026-11-05','2026-12-17'),('plaquetas','2026-12-12','2026-12-17'),
    ('plasma','2026-12-01','2027-12-01')])
def test_donation_real_expiration_and_audit(client,demo_settings,component,extraction,expected):
    values={'unit_id':'DEMO-REGISTER','institution_code':'DEMO-A','blood_group':'AB+',
            'component':component,'extraction_date':extraction}
    result=post(client,'donation',values)
    assert result.status_code==200 and result.json()['result']['expiration_date']==expected
    assert post(client,'donation',values).status_code==409
    with write_session(demo_settings) as db:
        assert db.execute(text("SELECT count(*) FROM audit_events WHERE source='demo.donation'")).scalar()==1


def test_confirmation_origin_csrf_and_legacy_write_rejection(client):
    assert post(client,'reserve',clinical(),confirm='').status_code==422
    assert post(client,'reserve',clinical(),csrf_token='forged').status_code==403
    assert client.post('/demo/actions/reserve',data=clinical(),headers={'Origin':'http://evil.invalid'}).status_code==403
    assert client.post('/reservations',json={}).status_code==403
    assert post(client,'reserve',clinical(),quantity='0').status_code==422


def test_real_clinical_priority_expiry_and_idempotence(client,demo_settings):
    result=post(client,'reserve',clinical('DEMO-PRIORITY','A+',2))
    assert result.status_code==200
    body=result.json()['result']
    assert body['reserved_unit_ids']==['DEMO-A-EARLY','DEMO-A-LATE']
    assert post(client,'reserve',clinical('DEMO-PRIORITY','A+',2)).json()['result']==body
    assert post(client,'reserve',clinical('DEMO-PRIORITY','A+',3)).status_code==409
    with write_session(demo_settings) as db:
        assert db.execute(text("SELECT state FROM blood_units WHERE unit_id='DEMO-EXPIRED'")).scalar()=='descartada'
        assert db.execute(text("SELECT count(*) FROM blood_units WHERE blood_group='O-' AND state='disponible'")).scalar()==50


def test_insufficient_incompatible_maintenance_and_donors(client,demo_settings):
    rejected=post(client,'reserve',clinical()).json()['result']
    assert rejected['compatible_available']==12 and rejected['deficit']==18
    # B- cannot use B+; no O- remains locally after reserving all twelve clinically.
    assert post(client,'reserve',clinical('DEMO-LOCAL','O-',12)).status_code==200
    assert post(client,'reserve',clinical('DEMO-INCOMPAT','B-',1)).status_code==409
    assert post(client,'maintain').status_code==200
    with write_session(demo_settings) as db:
        donors=eligible_donors(db,'A+',REFERENCE)
        assert [r['donor_id'] for r in donors]==['DEMO-D-OLD','DEMO-D-90']
        assert stock_alerts(db,REFERENCE,'DEMO-A')


def test_complete_interhospital_flow_30_12_18(client,demo_settings):
    original=post(client,'reserve',clinical())
    assert original.status_code==409 and original.json()['result']['deficit']==18
    ids=[]
    for source,count in [('DEMO-B',10),('DEMO-C',8)]:
        created=post(client,'transfer-create',{'request_id':source,'source':source,
            'destination':'DEMO-A','blood_group':'O-','quantity':str(count)})
        transfer=created.json()['result']['transfer_id']
        ids.append(transfer)
        assert post(client,'transfer-reserve',{'transfer_id':transfer}).status_code==200
        assert post(client,'transfer-dispatch',{'transfer_id':transfer}).status_code==200
    assert post(client,'reserve',clinical('DEMO-DURING')).json()['result']['compatible_available']==12
    with write_session(demo_settings) as db:
        assert db.execute(text("SELECT count(*) FROM network_transfers WHERE state='EN_TRANSITO'")).scalar()==2
    for transfer in ids:
        assert post(client,'transfer-receive',{'transfer_id':transfer}).status_code==200
        assert post(client,'transfer-receive',{'transfer_id':transfer}).status_code==409
    final=post(client,'reserve',clinical('DEMO-FINAL')).json()['result']
    assert len(final['reserved_unit_ids'])==30
    assert post(client,'reserve',clinical()).json()['result']==original.json()['result']
    with write_session(demo_settings) as db:
        assert db.execute(text("SELECT count(*),count(DISTINCT unit_id) FROM blood_units WHERE blood_group='O-'")).one()==(50,50)
        assert db.execute(text("SELECT count(*) FROM blood_units WHERE blood_group='O-' AND state='disponible'")).scalar()==20
        assert db.execute(text("SELECT count(*) FROM audit_events WHERE source='network.lifecycle'")).scalar()>=22


def test_initialize_idempotent_and_reset_exclusive_safe(client,demo_settings):
    with write_session(demo_settings,exclusive=True) as db:
        assert initialize(db,demo_settings)['status']=='already_initialized'
        assert db.execute(text('SELECT count(*) FROM blood_units')).scalar()==56
        assert db.execute(text('SELECT count(*) FROM donors')).scalar()==6
    with write_session(demo_settings):
        with pytest.raises(HTTPException):
            with write_session(demo_settings,exclusive=True):
                pytest.fail('No debe reiniciar con operación activa')


def test_expired_reserved_unit_cannot_be_transfused_before_maintenance(client,demo_settings):
    result=post(client,'reserve',clinical('DEMO-EXPIRED-TRANSFUSION','A+',1))
    reservation=result.json()['result']['reservation_details'][0]['id']
    with write_session(demo_settings) as db:
        with pytest.raises(TransfusionRejected):
            transfuse_clinical(db,reservation,REFERENCE+timedelta(days=1),NOW+timedelta(days=1))
        assert db.execute(text("SELECT state FROM blood_units WHERE unit_id='DEMO-A-EARLY'")).scalar()=='descartada'
        assert db.execute(text('SELECT count(*) FROM transfusions')).scalar()==0


def test_varied_seed_dates_and_clinical_fefo(client,demo_settings):
    with write_session(demo_settings) as db:
        expected=list(db.execute(text("""SELECT u.unit_id FROM blood_units u
            JOIN institutions i ON i.id=u.owner_institution_id
            WHERE i.code='DEMO-A' AND u.blood_group='O-'
            ORDER BY u.expiration_date,u.unit_id LIMIT 2""")).scalars())
        assert db.execute(text("SELECT count(DISTINCT expiration_date) FROM blood_units WHERE blood_group='O-'")).scalar()==3
    result=post(client,'reserve',clinical('FEFO-VARIED','O-',2))
    assert result.status_code==200
    assert result.json()['result']['reserved_unit_ids']==expected


def test_contextual_html_confirmations_use_real_results(client):
    def html(action,values):
        return client.post('/demo/actions/'+action,data={'csrf_token':client.cookies[COOKIE],
            'confirm':'SI',**values},headers={'Origin':str(client.base_url).rstrip('/'),'Accept':'text/html'})
    rejected=html('reserve',clinical('HTML-REJECT'))
    assert rejected.status_code==409
    assert 'Solicitud rechazada por stock insuficiente' in rejected.text
    assert 'reservada correctamente' not in rejected.text
    assert 'Volver a solicitudes transfusionales' in rejected.text and 'HTML-REJECT' in rejected.text
    created=post(client,'transfer-create',{'request_id':'HTML-NET','source':'DEMO-B',
        'destination':'DEMO-A','blood_group':'O-','quantity':'3'})
    transfer=created.json()['result']['transfer_id']
    for action,title in [('transfer-reserve','Unidades reservadas para traslado'),
                         ('transfer-dispatch','Despacho confirmado'),('transfer-receive','Recepción confirmada')]:
        response=html(action,{'transfer_id':transfer})
        assert response.status_code==200 and title in response.text
        assert 'Volver a red hospitalaria' in response.text and transfer in response.text
        assert 'No se contactó' not in response.text and 'Resultado demostrativo' not in response.text
    assert 'incorporadas disponibles: 3' in response.text and 'descartadas por vencimiento: 0' in response.text


def test_network_context_fefo_confirmation_and_audit(client,demo_settings):
    import re
    from starlette.requests import Request
    from app.presentation.modules import audit_data,network_data
    from app.presentation.routes import MODULES,templates
    assert post(client,'transfer-create',{'request_id':'SAME-INSTITUTION','source':'DEMO-A',
        'destination':'DEMO-A','blood_group':'O-','quantity':'1'}).status_code==422
    assert post(client,'reserve',clinical()).status_code==409
    with write_session(demo_settings) as db:
        expected=list(db.execute(text("""SELECT u.unit_id FROM blood_units u
            JOIN institutions i ON i.id=u.owner_institution_id WHERE i.code='DEMO-B'
            AND u.blood_group='O-' ORDER BY u.expiration_date,u.unit_id LIMIT 3""")).scalars())
        data=network_data(db,'DEMO-A','O-',18,'',1,'DEMO-INITIAL')
        assert data['availability_context']['local_available']==12
        assert data['availability_context']['pending']==18
        assert {r['code'] for r in data['network_stock']}=={'DEMO-B','DEMO-C'}
        assert data['availability_context']['received']==0
    created=post(client,'transfer-create',{'request_id':'FEFO-NET','source':'DEMO-B',
        'destination':'DEMO-A','blood_group':'O-','quantity':'3'})
    transfer=created.json()['result']['transfer_id']
    assert post(client,'transfer-reserve',{'transfer_id':transfer}).status_code==200
    with write_session(demo_settings) as db:
        data=network_data(db,'DEMO-A','O-',18,transfer,1,'DEMO-INITIAL')
        assert {u['unit_id'] for u in data['transfers']['rows'][0]['units']}==set(expected)
        request=Request({'type':'http','method':'GET','path':'/dashboard/network','query_string':b'',
            'headers':[],'scheme':'http','server':('127.0.0.1',8032)})
        rendered=templates.env.get_template('modules.html').render(request=request,modules=MODULES,
            active='network',title='Red hospitalaria',description='',reference=REFERENCE,
            groups=['O-'],demo_enabled=True,**data)
        forms=re.findall(r'<form class="demo-action-form transfer-action-form".*?</form>',rendered,re.S)
        assert len(forms)==1 and forms[0].count('name="confirm"')==1
        assert 'transfer-dispatch' in forms[0] and 'transfer-cancel' in forms[0]
        assert 'button danger' in forms[0]
        assert 'name="source"' in rendered and 'name="destination"' in rendered
        assert all((u['expiration_date']-REFERENCE).days==1
                   and u['expiry_label']=='Próxima a vencer'
                   for u in data['transfers']['rows'][0]['units'])
    assert post(client,'transfer-dispatch',{'transfer_id':transfer}).status_code==200
    with write_session(demo_settings) as db:
        context=network_data(db,'DEMO-A','O-',18,'',1,'DEMO-INITIAL')['availability_context']
        assert context['local_available']==12 and context['in_transit']==3
    assert post(client,'transfer-receive',{'transfer_id':transfer}).status_code==200
    with write_session(demo_settings) as db:
        context=network_data(db,'DEMO-A','O-',18,'',1,'DEMO-INITIAL')['availability_context']
        assert context['local_available']==15 and context['received']==3 and context['pending']==15
        events=audit_data(db,'network','',None,None,1)['audit']['rows']
        assert len(events)==3
        assert all(e['entity']=='unidad' and e['transfer_id']==transfer for e in events)
        assert all(e['origin'] and e['destination'] and e['correlation']=='FEFO-NET' for e in events)
        assert all(e['link_explanation'] for e in events)
        # Presentation enrichment never rewrites historical rows.
        assert db.execute(text("SELECT count(*) FROM audit_events WHERE source='network' AND request_id IS NULL AND institution_id IS NULL")).scalar()==3
