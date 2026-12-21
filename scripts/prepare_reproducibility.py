"""Preparación explícita de artefactos: no se ejecuta al arrancar la aplicación."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--train',action='store_true',help='Autoriza regenerar entrenamiento si falta')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    def run(*arguments):
        subprocess.run([sys.executable,*arguments],cwd=root,check=True)
    if not (root/'data/synthetic/gate5b1/daily.csv').exists():
        run('-m','app.intelligence.synthetic')
    run('-m','app.intelligence.synthetic','--validate-only')
    if not (root/'data/synthetic/gate5b2/artifact_hashes.json').exists():
        if not args.train:
            parser.error('Falta entrenamiento: ejecutar con --train o el comando documentado; no se omiten pruebas')
        run('-m','app.intelligence.training')
    run('scripts/capture_network_demo.py','--independent')
    print('Preparación reproducible completada; no se importaron datos oficiales automáticamente.')


if __name__=='__main__':
    main()
