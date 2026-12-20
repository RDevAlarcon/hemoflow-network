"""Dashboard: integración PostgreSQL real, lectura y plantillas escapadas."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.presentation.data import executive_summary
from app.presentation.routes import dashboard_session
from app.testing import test_engine as make_test_engine

engine = make_test_engine()
Session = sessionmaker(bind=engine)


@pytest.fixture
def prepared():
    with Session() as db:
        assert db.execute(text('SELECT current_database()')).scalar() == 'hemoflow_test'
        # Exact identifiers are confined to the guarded test schema.
        db.execute(text("""INSERT INTO institutions(code,name) VALUES
            ('DASH-A','<script>window.secret=1</script> Hospital ficticio'),
            ('DASH-B','Hospital ficticio B'),('DASH-EMPTY','Hospital sin inventario')"""))
        a = db.execute(text("SELECT id FROM institutions WHERE code='DASH-A'")).scalar()
        b = db.execute(text("SELECT id FROM institutions WHERE code='DASH-B'")).scalar()
        db.execute(text("""INSERT INTO institutional_thresholds(institution_id,blood_group,minimum_stock)
            VALUES (:a,'O-',3),(:b,'O-',0)"""), {'a': a, 'b': b})
        rows = [
            ('DASH-1', a, 'O-', 'globulos_rojos', 'disponible', '2027-01-01'),
            ('DASH-2', a, 'O-', 'globulos_rojos', 'disponible', '2026-12-16'),
            ('DASH-3', a, 'A+', 'globulos_rojos', 'reservada', '2026-12-17'),
            ('DASH-4', a, 'O+', 'plaquetas', 'disponible', '2026-12-17'),
            ('DASH-5', a, 'AB+', 'plasma', 'transfundida', '2027-01-01'),
            ('DASH-B1', b, 'O-', 'globulos_rojos', 'disponible', '2027-01-01'),
        ]
        for identifier, owner, group, component, state, expiration in rows:
            db.execute(text("""INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,
                component,state,extraction_date,expiration_date,reservation_date_known)
                VALUES (:id,:owner,:group,:component,:state,'2026-12-01',:expiry,true)"""),
                       dict(id=identifier, owner=owner, group=group, component=component,
                            state=state, expiry=expiration))
        db.commit()
    try:
        yield
    finally:
        with Session() as db:
            assert db.execute(text('SELECT current_database()')).scalar() == 'hemoflow_test'
            db.execute(text("DELETE FROM blood_units WHERE unit_id LIKE 'DASH-%'"))
            db.execute(text("DELETE FROM institutional_thresholds WHERE institution_id IN (SELECT id FROM institutions WHERE code LIKE 'DASH-%')"))
            db.execute(text("DELETE FROM institutions WHERE code LIKE 'DASH-%'"))
            db.commit()


@pytest.fixture
def client(prepared):
    def local_session():
        with Session() as db:
            yield db
    previous = dict(app.dependency_overrides)
    app.dependency_overrides[dashboard_session] = local_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_dashboard_real_metrics_reference_and_escape(client):
    response = client.get('/dashboard', params={'institution_code': 'DASH-A'})
    assert response.status_code == 200
    html = response.text
    assert 'data-indicator="1">5<' in html
    assert 'data-indicator="2">2<' in html
    assert 'data-indicator="3">1<' in html
    assert 'data-indicator="5">2<' in html
    assert '16-12-2026' in html
    assert '&lt;script&gt;window.secret=1&lt;/script&gt;' in html
    assert '<script>window.secret=1</script>' not in html
    assert 'Déficit: 2' in html
    assert html.count('class="stock-card ') == 8
    assert 'Datos ficticios' in html and 'no institucional' in html


@pytest.mark.parametrize('module', ['inventory', 'requests', 'network', 'donors', 'intelligence', 'audit'])
def test_navigation_functional_modules(client, module):
    response = client.get('/dashboard/' + module)
    assert response.status_code == 200
    assert 'INTERFAZ PENDIENTE' not in response.text
    assert 'aria-current="page"' in response.text
    assert 'No se simulan operaciones' not in response.text


@pytest.mark.parametrize('name,content_type', [('logo.svg', 'image/svg+xml'),
                                            ('dashboard.css', 'text/css'),
                                            ('dashboard.js', 'javascript')])
def test_local_static_files(client, name, content_type):
    response = client.get('/dashboard-static/' + name)
    assert response.status_code == 200
    assert content_type in response.headers['content-type']
    assert len(response.content) > 100
    if name.endswith('.js'):
        assert 'innerHTML' not in response.text


def test_institutional_custody_and_explicit_zero(client):
    with Session() as db:
        a = executive_summary(db, 'DASH-A')
        b = executive_summary(db, 'DASH-B')
        assert a['total'] == 5 and b['total'] == 1
        a_card, b_card = a['cards'][0], b['cards'][0]
        assert a_card['stock'] == b_card['stock'] == 1
        assert a_card['effective_threshold'] == 3 and a_card['deficit'] == 2
        assert b_card['effective_threshold'] == 0 and b_card['deficit'] == 0
        assert a_card['threshold_source'] == b_card['threshold_source'] == 'INSTITUTIONAL'
    assert client.get('/dashboard?institution_code=SYN-HOSP-01').status_code == 404


def test_empty_inventory_and_unknown_modules(client):
    response = client.get('/dashboard?institution_code=DASH-EMPTY')
    assert response.status_code == 200
    assert 'todavía no tiene unidades registradas' in response.text
    assert client.get('/dashboard/nonexistent').status_code == 404


def test_database_error_renders_safe_page(client):
    def missing_tables():
        with Session() as db:
            db.execute(text('SET search_path TO pg_catalog'))
            yield db
    app.dependency_overrides[dashboard_session] = missing_tables
    response = client.get('/dashboard')
    assert response.status_code == 503
    assert 'No pudimos consultar el inventario' in response.text
    assert 'UndefinedTable' not in response.text and 'postgresql://' not in response.text


def test_dashboard_queries_are_read_only_and_no_state_changes(client):
    with Session() as db:
        before = db.execute(text("SELECT unit_id,state FROM blood_units ORDER BY unit_id")).all()
        audit_before = db.execute(text('SELECT count(*) FROM audit_events')).scalar()
    statements = []
    def record(_conn, _cursor, statement, _parameters, _context, _many):
        statements.append(statement.strip().upper())
    event.listen(engine, 'before_cursor_execute', record)
    try:
        assert client.get('/dashboard?institution_code=DASH-A').status_code == 200
    finally:
        event.remove(engine, 'before_cursor_execute', record)
    assert statements and 'SET TRANSACTION READ ONLY' in statements
    assert all(statement.startswith(('SELECT', 'SET')) for statement in statements)
    with Session() as db:
        assert db.execute(text("SELECT unit_id,state FROM blood_units ORDER BY unit_id")).all() == before
        assert db.execute(text('SELECT count(*) FROM audit_events')).scalar() == audit_before


def test_existing_routes_and_root_preserved(client):
    assert client.get('/').status_code == 404
    for route in ('/health', '/docs', '/openapi.json', '/intelligence/status'):
        assert client.get(route).status_code == 200
    assert client.post('/dashboard').status_code == 405
