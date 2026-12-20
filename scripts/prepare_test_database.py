"""Administrative fixture ownership setup, exclusively for hemoflow_test.

Run after migrating the empty test database, with MIGRATION_DATABASE_URL pointing
explicitly at that database. No application connection is granted admin rights.
"""
import os

from dotenv import load_dotenv
import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url


def main():
    load_dotenv()
    raw = os.environ.get('MIGRATION_DATABASE_URL')
    if not raw:
        raise RuntimeError('Explicit test MIGRATION_DATABASE_URL is required')
    url = make_url(raw)
    allowed = os.environ.get('TEST_DATABASE_ALLOWED_PORT', '55430')
    if not allowed.isascii() or not allowed.isdecimal() or not 1 <= int(allowed) <= 65535:
        raise RuntimeError('Invalid allowed test port')
    if (url.database != 'hemoflow_test' or url.username != 'postgres'
            or url.host not in ('127.0.0.1', 'localhost', '::1')
            or url.port != int(allowed) or url.query):
        raise RuntimeError('Fixture setup blocked outside the explicitly authorized test database')
    with psycopg.connect(host=url.host, port=url.port, dbname=url.database,
                         user=url.username, password=url.password) as connection:
        if connection.execute('SELECT current_database(),current_user').fetchone() != ('hemoflow_test', 'postgres'):
            raise RuntimeError('Unexpected administrative test connection')
        for kind, query in [
            ('TABLE', "SELECT tablename FROM pg_tables WHERE schemaname='public'"),
            ('SEQUENCE', "SELECT sequencename FROM pg_sequences WHERE schemaname='public'"),
            ('TYPE', "SELECT t.typname FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='public' AND t.typtype='e'"),
        ]:
            for (name,) in connection.execute(query).fetchall():
                connection.execute(sql.SQL('ALTER {} public.{} OWNER TO hemoflow_test_app').format(sql.SQL(kind), sql.Identifier(name)))
        connection.execute('GRANT USAGE ON SCHEMA public TO hemoflow_test_app')
    print('Test fixture ownership prepared; no development database modified')


if __name__ == '__main__':
    main()
