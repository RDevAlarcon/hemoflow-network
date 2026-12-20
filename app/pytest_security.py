"""Protege informes antes de su publicación; conserva errores y códigos de salida."""
import pytest
from app.security_output import private_values,redact


@pytest.hookimpl(hookwrapper=True,tryfirst=True)
def pytest_runtest_makereport(item,call):
    outcome=yield
    report=outcome.get_result()
    values=private_values()
    if report.longrepr:
        report.longrepr=redact(str(report.longrepr),values)
    report.sections=[(name,redact(content,values)) for name,content in report.sections]


@pytest.hookimpl(tryfirst=True)
def pytest_collectreport(report):
    if report.longrepr:
        report.longrepr=redact(str(report.longrepr),private_values())
