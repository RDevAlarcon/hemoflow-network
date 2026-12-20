"""Explicit test connection guard; no development fallback."""
import os

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def test_database_url():
    value = os.environ.get('TEST_DATABASE_URL')
    if not value:
        raise RuntimeError('TEST_DATABASE_URL is required')
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise RuntimeError('Invalid TEST_DATABASE_URL') from None
    if url.database != 'hemoflow_test' or url.username != 'hemoflow_test_app':
        raise RuntimeError('Tests require hemoflow_test and hemoflow_test_app')
    port_value = os.environ.get('TEST_DATABASE_ALLOWED_PORT', '55430')
    if not port_value.isascii() or not port_value.isdecimal() or not 1 <= int(port_value) <= 65535:
        raise RuntimeError('Invalid TEST_DATABASE_ALLOWED_PORT')
    if url.host not in ('127.0.0.1', 'localhost', '::1') or url.port != int(port_value):
        raise RuntimeError('Test database must use a local host and the explicitly allowed port')
    if url.drivername != 'postgresql+psycopg' or url.query:
        raise RuntimeError('Tests require Psycopg PostgreSQL without URL query overrides')
    if not url.password:
        raise RuntimeError('Explicit test credentials are required')
    production = os.environ.get('DATABASE_URL')
    if not production:
        raise RuntimeError('DATABASE_URL is required to verify database separation')
    try:
        normal = make_url(production)
    except (ArgumentError, ValueError):
        raise RuntimeError('Invalid DATABASE_URL') from None
    # The test database name must never also be the application's configured database.
    if normal.database == url.database:
        raise RuntimeError('DATABASE_URL and TEST_DATABASE_URL must use separate databases')
    return value


def test_engine(**kwargs):
    engine = create_engine(test_database_url(), hide_parameters=True, **kwargs)

    @event.listens_for(engine, 'connect')
    def validate_database(connection, _):
        with connection.cursor() as cursor:
            cursor.execute('SELECT current_database(), current_user')
            if cursor.fetchone() != ('hemoflow_test', 'hemoflow_test_app'):
                raise RuntimeError('Destructive fixture blocked: unexpected database or current_user')
            schema = os.environ.get('TEST_DATABASE_SCHEMA')
            if schema:
                if not schema.startswith('hemoflow_validation_') or not schema.replace('_', '').isalnum():
                    raise RuntimeError('Unsafe test schema')
                cursor.execute("SELECT set_config('search_path', %s, false)", (schema,))
        connection.commit()

    return engine
