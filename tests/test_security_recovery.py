import io
import logging
import subprocess
import sys

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.demo.security import check_demo_configuration
from app.security_output import controlled_environment,redact,private_values

SENTINEL='FICTITIOUS_SECRET_SENTINEL_794612'
URL='postgresql+psycopg://fictitious:'+SENTINEL+'@invalid.example/no_database'


def test_settings_all_representations_and_serialization_are_safe():
    settings=Settings(_env_file=None,database_url=URL,demo_csrf_secret=SENTINEL)
    stream=io.StringIO()
    handler=logging.StreamHandler(stream)
    logger=logging.getLogger('security.sentinel')
    logger.addHandler(handler)
    try:
        logger.warning('%s %r %s',settings,settings,settings.model_dump())
    finally:
        logger.removeHandler(handler)
    output=repr(settings)+str(settings)+settings.model_dump_json()+stream.getvalue()
    assert SENTINEL not in output and URL not in output


def test_validation_errors_never_retain_sensitive_input():
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None,database_url=[SENTINEL],demo_csrf_secret=[SENTINEL])
    output=str(caught.value)+repr(caught.value)+caught.value.json()+str(caught.value.errors())
    assert SENTINEL not in output and 'database_url' in output


@pytest.mark.parametrize('message',[
    URL, URL[:66]+'...', 'password="'+SENTINEL+'"', 'demo_csrf_secret=\''+SENTINEL+'\'',
    'trace: '+SENTINEL[:12]+'...',
])
def test_redaction_covers_full_truncated_urls_and_secret_fragments(message):
    output=redact(message,[SENTINEL])
    assert SENTINEL not in output and SENTINEL[:8] not in output
    assert 'postgresql+psycopg://' not in output


def test_environment_allowlist_drops_inherited_private_configuration(monkeypatch):
    monkeypatch.setenv('DATABASE_URL',URL)
    monkeypatch.setenv('POSTGRES_PASSWORD',SENTINEL)
    monkeypatch.setenv('DEMO_MODE','true')
    result=controlled_environment({'DATABASE_URL':'controlled-value'})
    assert result['DATABASE_URL']=='controlled-value'
    assert 'POSTGRES_PASSWORD' not in result and 'DEMO_MODE' not in result


def test_redactor_discovery_tolerates_invalid_connection_configuration(monkeypatch):
    monkeypatch.setenv('TEST_DATABASE_URL','not-a-url-'+SENTINEL)
    assert 'not-a-url-'+SENTINEL in private_values()


def test_invalid_demo_configuration_exception_is_safe():
    settings=Settings(_env_file=None,database_url=URL,demo_mode=True,demo_csrf_secret=SENTINEL)
    with pytest.raises(Exception) as caught:
        check_demo_configuration(settings)
    assert SENTINEL not in str(caught.value)+repr(caught.value)
    malformed=settings.model_copy(update={'database_url':'invalid '+SENTINEL,
        'demo_validation_schema':'hemoflow_demo_validation_security_probe'})
    with pytest.raises(Exception) as invalid:
        check_demo_configuration(malformed)
    assert SENTINEL not in str(invalid.value)+repr(invalid.value)


def test_real_pytest_failure_report_stdout_stderr_and_logs_are_redacted(tmp_path):
    sample=tmp_path/'test_fictitious_failure.py'
    sample.write_text('''import os,sys,logging
def test_expected_failure():
    secret=os.environ['SENTINEL_PASSWORD']
    url=os.environ['DATABASE_URL']
    print('password='+repr(secret))
    print(url,file=sys.stderr)
    logging.error('demo_csrf_secret=%r',secret)
    raise RuntimeError('configuration failed: '+url)
''',encoding='utf-8')
    result=subprocess.run([sys.executable,'-m','pytest',str(sample),'-q','--tb=short',
                           '-p','app.pytest_security'],cwd=tmp_path,
        env=controlled_environment({'SENTINEL_PASSWORD':SENTINEL,'DATABASE_URL':URL}),
        capture_output=True,text=True)
    output=result.stdout+result.stderr
    assert result.returncode==1  # A real failure stays a failure, not hidden or skipped.
    assert SENTINEL not in output and SENTINEL[:8] not in output and URL not in output
    assert 'RuntimeError' in output and 'test_expected_failure' in output
