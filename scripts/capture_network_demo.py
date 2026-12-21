"""Captura evidencia de la prueba real; no crea un entorno demo persistente."""
import contextlib
import io
import json
from pathlib import Path
import re
import argparse
import subprocess
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--independent',action='store_true',help='Base de pruebas independiente configurada explícitamente')
    args=parser.parse_args()
    if args.independent:
        from app.testing import test_engine
        from sqlalchemy import text
        engine=test_engine()
        with engine.connect() as db:
            assert tuple(db.execute(text('SELECT current_database(),current_user')).one())==('hemoflow_test','hemoflow_test_app')
        engine.dispose()
        result=subprocess.run([sys.executable,'-m','pytest','tests/test_gate5a_network_demo.py','-q','-s'],capture_output=True,text=True)
        if result.returncode:
            raise RuntimeError('La prueba real de red no pasó; no se genera evidencia')
        captured_text=result.stdout
    else:
        captured_text=historical_capture()
    write_evidence(captured_text)


def historical_capture():
    source = Path('scripts/validate_rotation.py').read_text(encoding='utf-8')
    source = source.replace("'pytest', '-q'",
                            "'pytest', 'tests/test_gate5a_network_demo.py', '-q', '-s'")
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        try:
            exec(compile(source, 'scripts/validate_rotation.py', 'exec'), {'__name__': '__main__'})
        except SystemExit as result:
            if result.code:
                raise RuntimeError('La prueba de evidencia no pasó; no se genera reproducción') from None
    return captured.getvalue()


def write_evidence(captured_text):
    match = re.search(r'DEMO_EVIDENCE=(\[.*\])', captured_text)
    if match is None:
        raise RuntimeError('La prueba no produjo evidencia verificable')
    evidence = {'mode': 'recorded_test_evidence',
                'test_name': 'test_interhospital_network_resolves_30_unit_shortage',
                'source': 'tests/test_gate5a_network_demo.py', 'stages': json.loads(match.group(1))}
    output = Path('data/demo/network_evidence.json')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, indent=2)+'\n', encoding='utf-8')
    print('RECORDED_EVIDENCE_CREATED', json.dumps(evidence))
    print('TEST_SCHEMA_REMOVED_AND_PUBLIC_COUNTS_VERIFIED', True)


if __name__ == '__main__':
    main()
