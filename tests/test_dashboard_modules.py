"""Módulos de presentación con PostgreSQL real; no escrituras HTTP."""
from datetime import date
import json

import pytest
from sqlalchemy import event, text

from test_dashboard import client as client_fixture, prepared as setup_fixture, Session, engine
from app.intelligence.inference import IntelligenceService, get_intelligence_service
from app.main import app
from app.schemas import ReservationRequest
from app.services.core import reserve


@pytest.fixture
def prepared():
    yield from setup_fixture.__wrapped__()


@pytest.fixture
def client(prepared):
    yield from client_fixture.__wrapped__(prepared)


@pytest.mark.parametrize('module,content', [
    ('network','Disponibilidad en la red hospitalaria'), ('requests','Nueva solicitud transfusional'),
    ('inventory','Disponibilidad efectiva'), ('donors','Planificación semanal de abastecimiento'),
    ('audit','Trazabilidad registrada'), ('intelligence','Experimento sintético 2025'),
])
def test_six_modules_are_functional(client, module, content):
    response = client.get('/dashboard/'+module)
    assert response.status_code == 200
    assert content in response.text
    assert 'INTERFAZ PENDIENTE' not in response.text


def test_inventory_filters_isolation_and_registered_vs_effective(client):
    response = client.get('/dashboard/inventory', params={'institution_code':'DASH-A','q':'DASH-2'})
    assert response.status_code == 200
    assert 'DASH-2' in response.text and 'Vencida · no utilizable' in response.text
    assert 'disponible' in response.text
    response = client.get('/dashboard/inventory?institution_code=DASH-A&component=plaquetas&group=O%2B')
    assert 'DASH-4' in response.text and '>DASH-B1<' not in response.text
    assert client.get('/dashboard/inventory?group=INVALID').status_code == 422
    assert client.get('/dashboard/inventory?page=0').status_code == 422
    assert client.get('/dashboard/inventory?sort=DROP').status_code == 422
    assert client.get('/dashboard/inventory?institution_code=SYN-HOSP-01').status_code == 404
    assert 'No hay unidades' in client.get('/dashboard/inventory?q=NO-SUCH-UNIT').text


def test_inventory_pagination_and_threshold_source(client):
    with Session() as db:
        assert db.execute(text('SELECT current_database()')).scalar() == 'hemoflow_test'
        owner = db.execute(text("SELECT id FROM institutions WHERE code='DASH-A'")).scalar()
        for i in range(22):
            db.execute(text("""INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,
                component,state,extraction_date,expiration_date,reservation_date_known)
                VALUES (:unit,:owner,'O-','globulos_rojos','disponible','2026-12-01','2027-01-12',true)"""),
                       {'unit':f'DASH-PAGE-{i:02d}', 'owner':owner})
        db.commit()
    first = client.get('/dashboard/inventory?institution_code=DASH-A&q=DASH-PAGE&sort=unit_id')
    second = client.get('/dashboard/inventory?institution_code=DASH-A&q=DASH-PAGE&sort=unit_id&page=2')
    assert 'DASH-PAGE-00' in first.text and 'DASH-PAGE-20' not in first.text
    assert 'DASH-PAGE-20' in second.text and 'DASH-PAGE-00' not in second.text
    assert '22 resultados' in second.text and 'Política del establecimiento' in second.text


def test_real_request_result_and_duplicate_lookup_do_not_repeat_reservation(client):
    with Session() as db:
        payload = ReservationRequest(request_id='DASH-REQUEST',requesting_institution_code='DASH-A',
            patient_id='FICTITIOUS-ONLY',recipient_group='O-',component='globulos_rojos',quantity=1)
        reserve(db,payload,date(2026,12,16))
    try:
        for _ in range(2):
            response = client.get('/dashboard/requests?request_id=DASH-REQUEST')
            assert response.status_code == 200
            assert '>Reservada</strong>' in response.text and 'DASH-1' in response.text
            assert 'FICTITIOUS-ONLY' not in response.text
        with Session() as db:
            assert db.execute(text("SELECT count(*) FROM reservations r JOIN blood_requests b ON b.id=r.request_id WHERE b.request_id='DASH-REQUEST'")).scalar() == 1
        assert client.post('/dashboard/requests').status_code == 405
    finally:
        with Session() as db:
            db.execute(text("DELETE FROM audit_events WHERE request_id='DASH-REQUEST'"))
            db.execute(text("DELETE FROM reservations WHERE request_id IN (SELECT id FROM blood_requests WHERE request_id='DASH-REQUEST')"))
            db.execute(text("DELETE FROM blood_requests WHERE request_id='DASH-REQUEST'"))
            db.execute(text("DELETE FROM idempotency_keys WHERE request_id='DASH-REQUEST'"))
            db.commit()


def test_request_empty_network_readonly_and_recorded_evidence(client):
    assert 'Solicitud no encontrada' in client.get('/dashboard/requests?request_id=ABSENT').text
    network = client.get('/dashboard/network?institution_code=DASH-A&group=O-&quantity=2')
    assert network.status_code == 200
    assert 'Unidades compatibles vigentes' in network.text
    assert 'EVIDENCIA GRABADA' in network.text
    assert 'no es ejecución en vivo'.upper() in network.text
    assert 'Acciones deshabilitadas' in network.text
    assert client.post('/dashboard/network').status_code == 405


def test_audit_real_filters_redact_payloads(client):
    with Session() as db:
        assert db.execute(text('SELECT current_database()')).scalar() == 'hemoflow_test'
        unit = db.execute(text("SELECT id FROM blood_units WHERE unit_id='DASH-1'")).scalar()
        db.execute(text("""INSERT INTO audit_events(unit_id,new_state,reason,source,occurred_at,logistics)
            VALUES (:unit,'disponible','password=VERY-PRIVATE','dashboard.test',
            '2026-12-16T12:00:00Z',CAST(:data AS jsonb))"""),
            {'unit':unit,'data':json.dumps({'patient_id':'PRIVATE-PATIENT','token':'PRIVATE-TOKEN'})})
        db.commit()
    try:
        response = client.get('/dashboard/audit?event_type=dashboard.test&entity=unidad&start=2026-12-16&end=2026-12-16')
        assert response.status_code == 200
        assert 'DASH-1' in response.text and 'Detalle sensible omitido' in response.text
        for forbidden in ('VERY-PRIVATE','PRIVATE-PATIENT','PRIVATE-TOKEN'):
            assert forbidden not in response.text
        assert 'Todavía no existen eventos registrados' in client.get('/dashboard/audit?event_type=ABSENT').text
        assert client.get('/dashboard/audit?start=&end=').status_code == 200
        assert client.get('/dashboard/audit?start=2026-12-17&end=2026-12-16').status_code == 422
    finally:
        with Session() as db:
            db.execute(text("DELETE FROM audit_events WHERE source='dashboard.test'"))
            db.commit()


def test_intelligence_remains_available_without_pg_and_handles_absent_artifacts(client, tmp_path):
    custom = IntelligenceService(tmp_path/'absent-dataset',tmp_path/'absent-results')
    app.dependency_overrides[get_intelligence_service] = lambda:custom
    response = client.get('/dashboard/intelligence')
    assert response.status_code == 200 and 'Experimento sintético 2025' in response.text
    assert client.get('/intelligence/status').json()['status'] == 'unavailable'
    assert client.get('/dashboard/inventory?institution_code=DASH-A').status_code == 200
    app.dependency_overrides.pop(get_intelligence_service)
    prediction = client.get('/intelligence/forecast',params={'institution_code':'SYN-HOSP-01',
                         'blood_group':'O-','reference_date':'2025-12-24'})
    assert prediction.json()['weekly_prediction'] == 10.75


def test_all_get_modules_only_read_and_preserve_counts(client):
    statements=[]
    def record(_conn,_cursor,statement,_params,_context,_many):
        statements.append(statement.strip().upper())
    event.listen(engine,'before_cursor_execute',record)
    try:
        for module in ('network','requests','inventory','donors','audit','alerts','intelligence'):
            assert client.get('/dashboard/'+module,params={'institution_code':'DASH-A'}).status_code == 200
    finally:
        event.remove(engine,'before_cursor_execute',record)
    assert statements and all(s.startswith(('SELECT','SET')) for s in statements)


def test_intelligence_local_script_is_readonly_safe_and_consumes_all_contracts(client):
    script=client.get('/dashboard-static/intelligence.js')
    assert script.status_code==200 and 'innerHTML' not in script.text
    for endpoint in ('status','models','forecast','evaluation','dataset/summary'):
        assert '/intelligence/'+endpoint in script.text
    assert 'POST' not in script.text and 'createElementNS' in script.text


def test_swagger_tag_order_and_executive_links(client):
    tags=[tag['name'] for tag in client.get('/openapi.json').json()['tags']]
    assert tags[:10]==['system','inventory','thresholds','reservations','maintenance','alerts',
                      'donors','recommendations','network','intelligence-experimental']
    overview=client.get('/dashboard?institution_code=DASH-A').text
    assert '/dashboard/alerts?' in overview and '/dashboard/inventory?soon=true' in overview
