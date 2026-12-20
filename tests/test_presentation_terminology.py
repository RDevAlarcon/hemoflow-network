"""Nomenclatura visible y valores de contrato preservados, sin reglas nuevas."""
from datetime import date, datetime, timezone, timedelta
from html.parser import HTMLParser
import json
from pathlib import Path

import pytest

from test_dashboard import client as client_fixture, prepared as setup_fixture
from app.presentation.terminology import (
    NAVIGATION, hospital_label, date_cl, decimal_cl, scenario_diagram,
)


@pytest.fixture
def prepared():
    yield from setup_fixture.__wrapped__()


@pytest.fixture
def client(prepared):
    yield from client_fixture.__wrapped__(prepared)


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


@pytest.mark.parametrize('code,label', [
    ('GLOBAL','Política general de stock'), ('INSTITUTIONAL','Política del establecimiento'),
    ('globulos_rojos','Glóbulos rojos'), ('plaquetas','Plaquetas'), ('plasma','Plasma'),
    ('disponible','Disponible'), ('reservada','Reservada'), ('transfundida','Transfundida'),
    ('descartada','Descartada'), ('SOLICITADA','Solicitada'), ('EN_TRANSITO','En tránsito'),
    ('RECIBIDA','Recibida'), ('CANCELADA','Cancelada'), ('EXPIRADA','Expirada'),
    ('initial','Inventario inicial'), ('rejected','Solicitud rechazada por stock insuficiente'),
    ('clinical_reserved','Reserva transfusional completada'),
    ('moving_28','Media móvil de 28 días'),
])
def test_dictionary_only_changes_display(code,label):
    assert hospital_label(code) == label
    assert hospital_label('UNKNOWN') == 'UNKNOWN'


def test_dates_timezone_and_numeric_format():
    assert date_cl(date(2026,12,16)) == '16-12-2026'
    assert date_cl('2025-12-24') == '24-12-2025'
    stamp = datetime(2026,12,16,9,30,tzinfo=timezone(timedelta(hours=-3)))
    assert date_cl(stamp) == '16-12-2026 12:30:00 UTC'
    assert decimal_cl(1234.56789,4) == '1.234,5679'


def test_final_days_and_audit_attribute_applicability():
    from app.presentation.terminology import days_cl,audit_attribute
    assert days_cl(1)=='1 día' and days_cl(2)=='2 días' and days_cl(0)=='0 días'
    assert audit_attribute({'source':'demo.seed'},'name')=='No aplica'
    assert audit_attribute({'source':'core'},'origin')=='No aplica'
    assert audit_attribute({'source':'demo.donation'},'correlation')=='No aplica'
    assert audit_attribute({'source':'network.lifecycle'},'origin')=='No registrado'
    assert audit_attribute({'source':'core'},'name')=='No registrado'
    assert audit_attribute({'source':'network','origin':'Hospital B'},'origin')=='Hospital B'


def test_official_request_message_and_audit_table(client):
    html=client.get('/dashboard/requests?institution_code=DASH-A').text
    assert 'Para registrar solicitudes, utilice el entorno demostrativo interactivo' in html
    assert 'Consulta operativa de solo lectura' in html
    audit=client.get('/dashboard/audit').text
    assert 'class="audit-table"' in audit


def test_all_navigation_names_are_visible_without_url_changes(client):
    for route,title,_icon in NAVIGATION:
        response = client.get('/dashboard'+('/'+route if route else ''),
                              params={'institution_code':'DASH-A'})
        assert response.status_code == 200
        assert '<h1>'+title+'</h1>' in response.text
        assert '<title>'+title+' · HemoFlow Network</title>' in response.text
        assert 'GESTIÓN OPERATIVA' in response.text
        assert 'Gestión de bancos de sangre' in response.text
        assert 'aria-current="page"' in response.text


def test_inventory_preserves_option_codes_and_localizes_visible_data(client):
    response=client.get('/dashboard/inventory?institution_code=DASH-A')
    assert 'value="globulos_rojos"' in response.text
    assert 'value="disponible"' in response.text
    assert '16-12-2026' in response.text
    assert 'class="date-cell"' in response.text
    parser=VisibleText()
    parser.feed(response.text)
    text=' '.join(parser.parts)
    assert 'Glóbulos rojos' in text and 'Disponible' in text
    assert 'Política del establecimiento' in text
    assert 'globulos_rojos' not in text and 'INSTITUTIONAL' not in text
    assert '2026-12-16' not in text


def test_diagram_is_derived_from_recorded_evidence_not_fixed_counts(client):
    path=Path('data/demo/network_evidence.json')
    evidence=json.loads(path.read_text())
    values=scenario_diagram(evidence)
    assert values['initial_deficit']==18 and values['final_deficit']==0
    assert values['total']==50 and values['a_available']==30
    assert values['b_transfer']==10 and values['c_transfer']==8
    changed=json.loads(path.read_text())
    changed['stages'][0]['available']['DEMO-B']+=3
    assert scenario_diagram(changed)['b_initial']==23
    assert scenario_diagram(changed)['b_transfer']==13
    response=client.get('/dashboard/network?institution_code=DASH-A')
    assert 'aria-labelledby="network-demo-title network-demo-description"' in response.text
    assert 'Total conservado: 50 unidades' in response.text
    assert 'Inventario inicial' in response.text and 'Reserva transfusional completada' in response.text
    assert 'No corresponde a una ejecución en vivo' in response.text


def test_intelligence_precise_sorted_comparison_and_unchanged_forecast(client):
    script=client.get('/dashboard-static/intelligence.js').text
    assert '[...models.candidates].sort((a, b) => a.mean_mae - b.mean_mae)' in script
    assert 'minimumFractionDigits: 4' in script and 'maximumFractionDigits: 4' in script
    assert 'JSON.stringify(model.best_parameters)' not in script
    assert 'stroke-dasharray' in script and 'legend-line' in script
    page=client.get('/dashboard/intelligence').text
    assert 'HemoFlow Intelligence' in page
    assert 'Detalles de evaluación técnica' in page
    assert '2025-12-24' in page  # ISO in native input, not a changed contract.
    result=client.get('/intelligence/forecast',params={'institution_code':'SYN-HOSP-01',
              'blood_group':'O-','reference_date':'2025-12-24'})
    assert result.json()['weekly_prediction']==10.75
    assert result.json()['model_id']=='moving_28'


def test_dashboard_labels_and_readonly_operations_stay_in_place(client):
    response=client.get('/dashboard?institution_code=DASH-A')
    for label in ('Grupos con stock insuficiente','Unidades disponibles vigentes',
                  'Donantes elegibles según reglas del desafío','Alertas prioritarias',
                  'Unidades registradas por componente','unidades registradas'):
        assert label in response.text
    assert 'limitada visualmente al 100 %' in response.text
    assert client.post('/dashboard/requests').status_code==405
    assert client.post('/dashboard/network').status_code==405
