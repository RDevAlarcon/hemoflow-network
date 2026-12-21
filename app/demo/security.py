import hashlib
import hmac
import secrets
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

LOCK = 771246512
COOKIE = 'hemoflow_demo_csrf'
SECURITY_BLOCK=Path(__file__).resolve().parents[2]/'.demo-security-block.private'


def check_demo_configuration(settings):
    validation_schema=settings.demo_validation_schema
    if validation_schema and (not validation_schema.startswith('hemoflow_demo_validation_')
                              or not validation_schema.replace('_','').isalnum()):
        raise HTTPException(403,'Esquema desechable no autorizado')
    if SECURITY_BLOCK.exists() and not validation_schema:
        raise HTTPException(403,'Entorno demostrativo bloqueado: requiere revisión de seguridad')
    if not settings.demo_mode:
        raise HTTPException(403, 'Modo demostrativo no habilitado')
    try:
        url = make_url(settings.database_url)
    except (ArgumentError,ValueError,TypeError):
        raise HTTPException(403,'URL demostrativa no válida; valor omitido') from None
    if (url.drivername!='postgresql+psycopg' or url.query
            or url.host not in ('127.0.0.1','localhost','::1') or url.port != settings.demo_database_allowed_port
            or url.database != 'hemoflow_demo' or url.username != 'hemoflow_demo_app'
            or not url.password or not settings.demo_csrf_secret
            or len(settings.demo_csrf_secret) < 32):
        raise HTTPException(403, 'Configuración demostrativa no autorizada')


def verify_demo(db, settings):
    check_demo_configuration(settings)
    if tuple(db.execute(text('SELECT current_database(),current_user')).one()) != (
            'hemoflow_demo','hemoflow_demo_app'):
        raise HTTPException(403, 'Identidad PostgreSQL no autorizada para demostración')
    if settings.demo_validation_schema:
        if db.execute(text('SELECT current_schema()')).scalar()!=settings.demo_validation_schema:
            raise HTTPException(403,'La conexión no corresponde al esquema desechable autorizado')


@lru_cache
def demo_engine(url):
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


@contextmanager
def write_session(settings, exclusive=False):
    check_demo_configuration(settings)
    # Pinned connection retains the session lock across commits in existing services.
    with demo_engine(settings.database_url).connect() as connection:
        with Session(bind=connection) as db:
            verify_demo(db, settings)
            function = 'pg_try_advisory_lock' if exclusive else 'pg_advisory_lock_shared'
            acquired = db.execute(text(f'SELECT {function}(:key)'), {'key':LOCK}).scalar()
            db.commit()
            if exclusive and not acquired:
                raise HTTPException(409, 'Hay operaciones demostrativas activas; no se reinició')
            try:
                yield db
            finally:
                db.rollback()
                unlock = 'pg_advisory_unlock' if exclusive else 'pg_advisory_unlock_shared'
                db.execute(text(f'SELECT {unlock}(:key)'), {'key':LOCK})
                db.commit()


def valid_token(token, settings):
    if not settings.demo_csrf_secret or not token or '.' not in token:
        return False
    nonce, signature = token.split('.',1)
    expected = hmac.new(settings.demo_csrf_secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()
    return len(nonce) <= 100 and secrets.compare_digest(signature, expected)


def csrf_token(request, settings):
    current = request.cookies.get(COOKIE, '')
    if valid_token(current, settings):
        return current
    nonce = secrets.token_urlsafe(24)
    signature = hmac.new(settings.demo_csrf_secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()
    return nonce + '.' + signature


def verify_origin(request,settings=None):
    if settings is None:
        from app.config import get_settings
        settings=get_settings()
    host = request.headers.get('host','')
    if host not in (f'127.0.0.1:{settings.demo_api_port}',f'localhost:{settings.demo_api_port}'):
        raise HTTPException(403, 'Host demostrativo no autorizado')
    if request.headers.get('origin') != 'http://' + host:
        raise HTTPException(403, 'Origen no autorizado')
    if request.headers.get('sec-fetch-site') == 'cross-site':
        raise HTTPException(403, 'Solicitud cruzada bloqueada')


class DemoBoundaryMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings):
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request, call_next):
        if self.settings.demo_mode:
            if SECURITY_BLOCK.exists() and not self.settings.demo_validation_schema:
                return JSONResponse({'detail':'Demostración bloqueada hasta revisión de seguridad'},503)
            if not self.settings.demo_csrf_secret or len(self.settings.demo_csrf_secret)<32:
                return JSONResponse({'detail':'Configuración demostrativa incompleta; escrituras bloqueadas'},503)
            if request.method not in ('GET','HEAD','OPTIONS') and not request.url.path.startswith('/demo/actions/'):
                return JSONResponse({'detail':'En demo se escribe exclusivamente mediante acciones protegidas'},403)
            token = csrf_token(request,self.settings)
            request.state.demo_csrf = token
            response = await call_next(request)
            response.set_cookie(COOKIE,token,httponly=True,samesite='strict',path='/',max_age=7200)
            response.headers['Cache-Control']='no-store'
            return response
        return await call_next(request)
