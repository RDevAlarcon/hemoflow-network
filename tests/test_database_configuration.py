import pytest
import secrets
from sqlalchemy import text
from sqlalchemy.engine import URL

from app.testing import test_database_url as guarded_test_url
from app.testing import test_engine as guarded_test_engine


def test_test_database_configuration_is_required(monkeypatch):
    monkeypatch.delenv('TEST_DATABASE_URL', raising=False)
    with pytest.raises(RuntimeError, match='required'):
        guarded_test_url()


def test_test_database_configuration_rejects_development(monkeypatch):
    monkeypatch.setenv('TEST_DATABASE_URL', 'postgresql+psycopg://hemoflow_test_app@127.0.0.1:55430/hemoflow')
    with pytest.raises(RuntimeError, match='hemoflow_test'):
        guarded_test_url()


def test_test_database_configuration_rejects_application_role(monkeypatch):
    monkeypatch.setenv('TEST_DATABASE_URL', 'postgresql+psycopg://hemoflow_app@127.0.0.1:55430/hemoflow_test')
    with pytest.raises(RuntimeError, match='hemoflow_test_app'):
        guarded_test_url()


@pytest.fixture
def safe_configuration(monkeypatch):
    url = URL.create('postgresql+psycopg', username='hemoflow_test_app',
                     password=secrets.token_urlsafe(24), host='127.0.0.1',
                     port=55431, database='hemoflow_test')
    monkeypatch.setenv('DATABASE_URL', 'postgresql+psycopg://hemoflow_app@127.0.0.1:55431/hemoflow')
    monkeypatch.setenv('TEST_DATABASE_ALLOWED_PORT', '55431')
    monkeypatch.setenv('TEST_DATABASE_URL', url.render_as_string(hide_password=False))
    return url


def test_alternate_test_port_is_explicitly_authorized(safe_configuration):
    assert guarded_test_url() == safe_configuration.render_as_string(hide_password=False)


def test_default_port_remains_55430(safe_configuration, monkeypatch):
    monkeypatch.delenv('TEST_DATABASE_ALLOWED_PORT')
    monkeypatch.setenv('TEST_DATABASE_URL', safe_configuration.set(port=55430).render_as_string(hide_password=False))
    assert guarded_test_url()


@pytest.mark.parametrize('changes', [
    {'host': 'remote.example'}, {'host': None}, {'port': 55432}, {'port': None},
    {'database': 'hemoflow'}, {'database': 'production'}, {'database': 'hemoflow_test_extra'},
    {'username': 'postgres'}, {'username': 'hemoflow_app'}, {'password': ''},
    {'drivername': 'postgresql+psycopg2'}, {'query': {'host': 'remote.example'}},
    {'query': {'options': '-c role=postgres'}},
])
def test_authorized_port_does_not_bypass_other_guards(safe_configuration, monkeypatch, changes):
    monkeypatch.setenv('TEST_DATABASE_URL', safe_configuration._replace(**changes).render_as_string(hide_password=False))
    with pytest.raises(RuntimeError):
        guarded_test_url()


@pytest.mark.parametrize('port', ['', '0', '-1', '65536', 'invalid', ' 55431', '55431.0'])
def test_invalid_allowed_port_is_rejected(safe_configuration, monkeypatch, port):
    monkeypatch.setenv('TEST_DATABASE_ALLOWED_PORT', port)
    with pytest.raises(RuntimeError, match='Invalid TEST_DATABASE_ALLOWED_PORT'):
        guarded_test_url()


def test_same_application_database_is_rejected(safe_configuration, monkeypatch):
    monkeypatch.setenv('DATABASE_URL', safe_configuration.render_as_string(hide_password=False))
    with pytest.raises(RuntimeError, match='separate databases'):
        guarded_test_url()


def test_missing_application_url_is_rejected(safe_configuration, monkeypatch):
    monkeypatch.delenv('DATABASE_URL')
    with pytest.raises(RuntimeError, match='DATABASE_URL is required'):
        guarded_test_url()


def test_invalid_test_url_is_rejected(safe_configuration, monkeypatch):
    monkeypatch.setenv('TEST_DATABASE_URL', 'not-a-postgresql-url')
    with pytest.raises(RuntimeError, match='Invalid TEST_DATABASE_URL'):
        guarded_test_url()


def test_effective_postgresql_test_identity():
    engine = guarded_test_engine()
    try:
        with engine.connect() as connection:
            assert connection.execute(text('SELECT current_database(), current_user')).one() == ('hemoflow_test', 'hemoflow_test_app')
    finally:
        engine.dispose()
