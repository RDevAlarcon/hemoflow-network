"""Historical main-environment rotation verifier (not a clean-install runner).

Intentionally targets hemoflow-postgres/55430. Use the documented clean Compose
project and TEST_DATABASE_ALLOWED_PORT for independent installations. This
script does not rotate credentials, and must not be used against clean staging.
"""
import json
import subprocess
import sys
import time

from dotenv import dotenv_values
import psycopg
from psycopg import sql
from app.security_output import controlled_environment,private_values,redact


def main():
    private=dotenv_values('.env')
    env = controlled_environment({key:private[key] for key in
        ('DATABASE_URL','TEST_DATABASE_URL','TEST_DATABASE_ALLOWED_PORT') if private.get(key)})
    admin = dict(host='127.0.0.1', port=55430, user='postgres', password=private['POSTGRES_PASSWORD'])
    snapshot = {}
    content_snapshot={}
    for database in ['hemoflow', 'hemoflow_test','hemoflow_demo']:
        with psycopg.connect(**admin, dbname=database, autocommit=True) as c:
            assert c.execute('SELECT current_database()').fetchone()[0] == database
            snapshot[database] = {}
            content_snapshot[database]={}
            for (table,) in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").fetchall():
                snapshot[database][table] = c.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table))).fetchone()[0]
                content_snapshot[database][table]=c.execute(sql.SQL("SELECT md5(string_agg(row_to_json(t)::text,'' ORDER BY row_to_json(t)::text)) FROM public.{} t").format(sql.Identifier(table))).fetchone()[0]
            if database=='hemoflow_test':
                donor_hash = c.execute("SELECT md5(string_agg(row_to_json(d)::text,',' ORDER BY donor_id)) FROM public.donors d").fetchone()[0]
    # Password transmitted via stdin; no credentials in process arguments.
    dump = subprocess.run(['docker', 'exec', '-i', 'hemoflow-postgres', 'sh', '-c',
        'read -r PGPASSWORD; export PGPASSWORD; exec pg_dump -U postgres -d hemoflow_test --schema=public --schema-only --no-owner --no-acl'],
        input=(private['POSTGRES_PASSWORD']+'\n').encode(), capture_output=True, check=True).stdout.decode()
    schema = 'hemoflow_validation_' + str(time.time_ns())
    import re
    dump = '\n'.join(line for line in dump.splitlines() if not line.startswith('\\'))
    dump = re.sub(r'\bpublic\b', schema, dump)
    dump = re.sub(r'CREATE SCHEMA '+schema+r';', 'CREATE SCHEMA '+schema+';', dump)
    with psycopg.connect(**admin, dbname='hemoflow_test', autocommit=True) as c:
        assert c.execute('SELECT current_database()').fetchone()[0] == 'hemoflow_test'
        c.execute(dump, prepare=False)
        c.execute(sql.SQL('ALTER SCHEMA {} OWNER TO hemoflow_test_app').format(sql.Identifier(schema)))
        for (table,) in c.execute('SELECT tablename FROM pg_tables WHERE schemaname=%s', (schema,)).fetchall():
            c.execute(sql.SQL('ALTER TABLE {}.{} OWNER TO hemoflow_test_app').format(sql.Identifier(schema), sql.Identifier(table)))
        for (sequence,) in c.execute('SELECT sequencename FROM pg_sequences WHERE schemaname=%s', (schema,)).fetchall():
            c.execute(sql.SQL('ALTER SEQUENCE {}.{} OWNER TO hemoflow_test_app').format(sql.Identifier(schema), sql.Identifier(sequence)))
    outcomes = {}
    try:
        env['TEST_DATABASE_SCHEMA'] = schema
        commands = {
            'pytest': [sys.executable, '-m', 'pytest', '-q'],
            'ruff': [sys.executable, '-m', 'ruff', 'check', '.'],
            'pip_check': [sys.executable, '-m', 'pip', 'check'],
            'alembic': [sys.executable, '-m', 'alembic', 'current'],
            'diff_check': ['git', '-c', 'safe.directory=C:/Proyectos/hemoflow-network', 'diff', '--check'],
        }
        for name, command in commands.items():
            command_env=dict(env)
            if name=='alembic':
                command_env['MIGRATION_DATABASE_URL']=private['MIGRATION_DATABASE_URL']
            result = subprocess.run(command, env=command_env, capture_output=True, text=True)
            # Scrub every generated credential even if a dependency includes it in an error.
            output = result.stdout + result.stderr
            output=redact(output,private_values())
            print(name, 'EXIT', result.returncode, output)
            outcomes[name] = result.returncode
    finally:
        with psycopg.connect(**admin, dbname='hemoflow_test', autocommit=True) as c:
            assert c.execute('SELECT current_database()').fetchone()[0] == 'hemoflow_test'
            c.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
            assert c.execute("SELECT md5(string_agg(row_to_json(d)::text,',' ORDER BY donor_id)) FROM public.donors d").fetchone()[0] == donor_hash
    for database in ['hemoflow', 'hemoflow_test','hemoflow_demo']:
        with psycopg.connect(**admin, dbname=database) as c:
            for table, count in snapshot[database].items():
                assert c.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table))).fetchone()[0] == count
                assert c.execute(sql.SQL("SELECT md5(string_agg(row_to_json(t)::text,'' ORDER BY row_to_json(t)::text)) FROM public.{} t").format(sql.Identifier(table))).fetchone()[0]==content_snapshot[database][table]
    print('PUBLIC_COUNTS_UNCHANGED', json.dumps(snapshot))
    print('PREEXISTING_DONOR_CONTENT_UNCHANGED', True)
    print('ALL_THREE_PUBLIC_DATABASE_CONTENT_HASHES_UNCHANGED',True)
    raise SystemExit(0 if all(code == 0 for code in outcomes.values()) else 1)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        import traceback
        print(redact(traceback.format_exc(),private_values()))
        raise SystemExit(1) from None
