from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.requests import Request
import pytest

from app.config import Settings
from app.demo.security import check_demo_configuration,verify_origin
from app.presentation import modules
from app.testing import test_engine as guarded_engine


def demo_settings(**changes):
    return Settings(_env_file=None,database_url=changes.pop('database_url',
        'postgresql+psycopg://hemoflow_demo_app:fictitious@127.0.0.1:55431/hemoflow_demo'),
        demo_mode=True,demo_csrf_secret='fictitious_csrf_value_long_enough_for_tests',
        demo_database_allowed_port=55431,demo_api_port=8033,**changes)


def test_explicit_alternate_demo_ports_preserve_origin_checks():
    settings=demo_settings()
    check_demo_configuration(settings)
    request=Request({'type':'http','headers':[(b'host',b'127.0.0.1:8033'),
        (b'origin',b'http://127.0.0.1:8033')]})
    verify_origin(request,settings)
    with pytest.raises(HTTPException):
        verify_origin(Request({'type':'http','headers':[(b'host',b'127.0.0.1:8032'),
            (b'origin',b'http://127.0.0.1:8032')]}),settings)


@pytest.mark.parametrize('url',[
    'postgresql+psycopg://hemoflow_demo_app:fictitious@127.0.0.1:55431/hemoflow',
    'postgresql+psycopg://hemoflow_app:fictitious@127.0.0.1:55431/hemoflow_demo',
    'postgresql+psycopg://hemoflow_demo_app:fictitious@remote.invalid:55431/hemoflow_demo',
    'postgresql+psycopg://hemoflow_demo_app:fictitious@127.0.0.1:55430/hemoflow_demo',
])
def test_alternate_port_does_not_authorize_other_database_role_or_host(url):
    with pytest.raises(HTTPException):
        check_demo_configuration(demo_settings(database_url=url))


def test_donors_empty_database_without_official_history(monkeypatch,tmp_path):
    engine=guarded_engine()
    with engine.connect() as connection:
        transaction=connection.begin()
        db=Session(bind=connection)
        try:
            assert db.execute(text('SELECT current_database(),current_user')).one()==('hemoflow_test','hemoflow_test_app')
            # Transactional truncation is rolled back, including pre-existing fixtures.
            db.execute(text('TRUNCATE institutions,donors,thresholds CASCADE'))
            monkeypatch.setattr(modules,'ROOT',tmp_path)
            result=modules.donors_data(db,None,None)
            assert result['institutions']==[] and result['registered']==0
            assert result['eligible_total']==0 and result['donors']==[]
            assert result['recommendations']==[] and not result['history_available']
        finally:
            db.close()
            transaction.rollback()
    engine.dispose()
