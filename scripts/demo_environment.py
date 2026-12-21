"""Administración local explícita: nunca imprime credenciales ni URLs privadas."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys

import psycopg
from psycopg import sql
from dotenv import dotenv_values
from sqlalchemy.engine import URL, make_url

ROOT=Path(__file__).resolve().parents[1]
PRIVATE=ROOT/'.env.demo'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['setup','initialize','reset','start','stop','check'])
    parser.add_argument('--confirm-reset',action='store_true')
    args=parser.parse_args()
    if (ROOT/'.demo-security-block.private').exists() and args.action not in ('check','stop'):
        raise RuntimeError('Bloqueo de seguridad demo: requiere revisión humana antes de reanudar')
    os.chdir(ROOT)
    admin=dotenv_values('.env')
    main_url=make_url(admin['DATABASE_URL'])
    if main_url.host not in ('127.0.0.1','localhost','::1') or main_url.database!='hemoflow' or main_url.username!='hemoflow_app':
        raise RuntimeError('Configuracion administrativa local no autorizada')
    database_port=main_url.port
    api_port=int(os.environ.get('DEMO_API_PORT',admin.get('DEMO_API_PORT','8032')))
    if not database_port or not 1<=api_port<=65535:
        raise RuntimeError('Puerto no valido')
    connection=dict(host=main_url.host,port=database_port,user='postgres',password=admin['POSTGRES_PASSWORD'])
    if args.action=='setup':
        with socket.socket() as s:
            if s.connect_ex(('127.0.0.1',api_port))==0:
                raise RuntimeError('Puerto 8032 ocupado; no se modifica infraestructura')
        with psycopg.connect(**connection,dbname='postgres',autocommit=True) as db:
            role=db.execute("SELECT 1 FROM pg_roles WHERE rolname='hemoflow_demo_app'").fetchone()
            database=db.execute("SELECT 1 FROM pg_database WHERE datname='hemoflow_demo'").fetchone()
            if (role or database) and not PRIVATE.exists():
                raise RuntimeError('Colisión de rol/base sin configuración privada conocida')
            if not PRIVATE.exists():
                password=secrets.token_urlsafe(36)
                url=URL.create('postgresql+psycopg',username='hemoflow_demo_app',password=password,
                               host='127.0.0.1',port=database_port,database='hemoflow_demo')
                PRIVATE.write_text('DEMO_MODE=true\nAPP_ENV=demo\nDATABASE_URL='+url.render_as_string(hide_password=False)
                    +'\nDEMO_CSRF_SECRET='+secrets.token_urlsafe(48)
                    +f'\nREFERENCE_DATE=2026-12-16\nDEMO_PUBLIC_URL=http://127.0.0.1:{api_port}\nDEMO_API_PORT={api_port}\nDEMO_DATABASE_ALLOWED_PORT={database_port}\n',encoding='utf-8')
            demo=dotenv_values(PRIVATE)
            if not role:
                password=make_url(demo['DATABASE_URL']).password
                db.execute("SET password_encryption='scram-sha-256'")
                db.execute(sql.SQL('CREATE ROLE hemoflow_demo_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD {}').format(sql.Literal(password)))
            if not database:
                db.execute('CREATE DATABASE hemoflow_demo TEMPLATE template0')
            db.execute('REVOKE ALL ON DATABASE hemoflow_demo FROM PUBLIC')
            db.execute('GRANT CONNECT ON DATABASE hemoflow_demo TO hemoflow_demo_app')
        env={**os.environ,**demo}
        env['MIGRATION_DATABASE_URL']=URL.create('postgresql+psycopg',username='postgres',
            password=admin['POSTGRES_PASSWORD'],host='127.0.0.1',port=database_port,
            database='hemoflow_demo').render_as_string(hide_password=False)
        outcome=subprocess.run([sys.executable,'-m','alembic','upgrade','head'],env=env,capture_output=True)
        if outcome.returncode:
            raise RuntimeError('Migración demo falló; salida privada no expuesta')
        with psycopg.connect(**connection,dbname='hemoflow_demo') as db:
            db.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
            db.execute('GRANT USAGE ON SCHEMA public TO hemoflow_demo_app')
            db.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO hemoflow_demo_app')
            db.execute('GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO hemoflow_demo_app')
            db.execute('REVOKE INSERT,UPDATE,DELETE ON alembic_version FROM hemoflow_demo_app')
            db.execute('REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC')
            assert db.execute('SELECT version_num FROM alembic_version').fetchone()[0]=='0004_institutional_thresholds'
        print('DEMO_SETUP_COMPLETE','SCRAM','0004_institutional_thresholds')
    if not PRIVATE.exists():
        raise RuntimeError('Falta configuración privada; ejecutar setup')
    env={**os.environ,**dotenv_values(PRIVATE)}
    if args.action in ('setup','initialize','reset'):
        demand=ROOT/'data/demo/02_banco_sangre/solicitudes.jsonl'
        demand.parent.mkdir(parents=True,exist_ok=True)
        if not demand.exists():
            demand.write_text('',encoding='utf-8')
        if args.action=='reset' and not args.confirm_reset:
            raise RuntimeError('reset exige --confirm-reset; elimina solo operaciones/auditoría demo')
        from app.config import Settings
        from app.demo.security import write_session
        from app.demo.seed import initialize
        settings=Settings(_env_file=PRIVATE)
        with write_session(settings,exclusive=True) as db:
            print('DEMO_INITIALIZATION',json.dumps(initialize(db,settings,reset=args.action=='reset')))
    if args.action=='start':
        with socket.socket() as s:
            if s.connect_ex(('127.0.0.1',api_port))==0:
                raise RuntimeError('Puerto 8032 ocupado; no se inicia otro proceso')
        log=(ROOT/'demo-server.log').open('ab')
        process=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1',
                                  '--port',str(api_port)],env=env,stdout=log,stderr=log,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        (ROOT/'demo-server.private').write_text(str(process.pid))
        print('DEMO_STARTED_PID',process.pid)
    if args.action=='stop':
        pid=int((ROOT/'demo-server.private').read_text())
        result=subprocess.run(['powershell','-NoProfile','-Command',f'Get-CimInstance Win32_Process -Filter "ProcessId={pid}" | Select-Object ExecutablePath,CommandLine | ConvertTo-Json -Compress'],capture_output=True,text=True,check=True)
        identity=json.loads(result.stdout)
        assert identity['ExecutablePath'].lower()==str(Path(sys.executable).resolve()).lower()
        assert all(s in identity['CommandLine'] for s in ('uvicorn','app.main:app',str(api_port)))
        subprocess.run(['taskkill','/PID',str(pid),'/T','/F'],capture_output=True,check=True)
        print('DEMO_STOPPED_OWN_PROCESS',pid)
    with psycopg.connect(**connection,dbname='hemoflow_demo') as db:
        permissions={f'{role}->{database}':db.execute('SELECT has_database_privilege(%s,%s,\'CONNECT\')',
            (role,database)).fetchone()[0] for role,database in [
                ('hemoflow_demo_app','hemoflow'),('hemoflow_demo_app','hemoflow_test'),
                ('hemoflow_app','hemoflow_demo'),('hemoflow_test_app','hemoflow_demo')]}
        assert not any(permissions.values())
        flags=db.execute("SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname='hemoflow_demo_app'").fetchone()
        assert not any(flags)
        assert db.execute("SELECT rolpassword LIKE 'SCRAM-SHA-256$%' FROM pg_authid WHERE rolname='hemoflow_demo_app'").fetchone()[0]
        print('CROSS_DATABASE_CONNECT_DENIED',json.dumps(permissions))
        print('DEMO_ROLE_NON_ADMINISTRATIVE',True)


if __name__=='__main__':
    try:
        main()
    except Exception as error:
        print('DEMO_OPERATION_BLOCKED',type(error).__name__)
        raise SystemExit(1) from None
