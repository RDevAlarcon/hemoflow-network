# Gate 6.2.1 — correcciones y revalidación limpia

Estado final: **PASS**. Se verificaron el comando unificado de preparación y la importación del plugin desde otro directorio. Se eliminaron contenedor, volumen, red, dos APIs, copia, .venv y archivos privados temporales. Conteos/hashes de las tres bases principales, once artefactos y servicios íntegros; SinglePlanet detenido. Ruff, pip check, diff check y fsck finales satisfactorios. Commit local autorizado; sin fetch, push o inicio de Gate 6.3.

Se preservó la corrección LF. Causas comunes del intento anterior: 19 fallos y tres errores por artefactos/evidencias generados ausentes; trece errores por configuración demo sin preparar y referencias de puertos fijas; un fallo porque requirements no instala el propio paquete para importar el plugin fuera de la raíz. El HTTP 500 de donantes sin dataset era un bloqueo adicional de presentación.

Correcciones: donantes muestra estado vacío y no genera recomendaciones cuando falta historial; puertos DEMO_DATABASE_ALLOWED_PORT/DEMO_API_PORT explícitos (predeterminados 55430/8032), base/rol/host/origen/CSRF e identidad efectiva preservados; inicializador deriva el PostgreSQL local de DATABASE_URL y fixtures usan configuración privada explícita. Se instaló el paquete con pip install -e . dentro del entorno temporal. No se instalaron paquetes globalmente ni se tocaron credenciales principales.

Preparación reproducible verificada: instalar requirements-dev.txt y requirements-ml.txt, instalar el paquete editable, crear/migrar bases y preparar hemoflow_test; configurar DEMO_API_PORT=8033 en .env temporal y ejecutar scripts/demo_environment.py setup/start. Después importar opcionalmente el dataset autorizado dos veces. Para la suite completa, regenerar explícitamente dataset y entrenamiento y ejecutar scripts/capture_network_demo.py --independent; scripts/prepare_reproducibility.py --train reúne estos pasos sin inventar evidencia ni entrenar al arrancar. El paquete oficial sigue siendo un prerrequisito externo de las pruebas de aceptación, nunca se redistribuye.

Validación real: PostgreSQL vacío en 55431, APIs 8031/8033, migración 0004, donantes sin dataset HTTP 200 y flujo HTTP 30/12/18 completo PASS; segunda importación sin duplicados nuevos y reconciliación 200/80/1/8/398/40, cero JSONL ejecutados. Se regeneraron los once artefactos mediante el entrenamiento existente: 183,39 s, mínimo de RAM disponible 2.608.545.792 bytes, selección moving_28 y métricas independientes iguales a las documentadas. No se copiaron artefactos principales. Suite completa: **355 aprobadas, cero fallidas y cero omitidas, 45,78 s**; seis regresiones nuevas. Ruff y pip check independientes PASS. R1–R8, CA1–CA7, bonus, concurrencia, auditoría y escenario 30/12/18 incluidos sin relajar expectativas. Linux/macOS no se probaron.

La evidencia histórica siguiente corresponde al intento anterior y sus bloqueos ya corregidos; no representa el resultado de 6.2.1.

# Histórico Gate 6.2 — instalación independiente: PARTIAL

Validación Windows PowerShell con Python 3.13, PostgreSQL 17.2 y Docker Compose existente. Se exportó exclusivamente HEAD aa3aa7cd5a41ecf5f25ad86903e57a89131b8286 mediante git archive; no se copiaron .env, credenciales, .venv, bases, datasets o artefactos al iniciar. Se creó un entorno virtual nuevo y se instalaron wheels de requirements-dev.txt y requirements-ml.txt. Los secretos nuevos fueron generados en memoria, sin imprimirlos.

## Comandos y pasos ejecutados

1. `git archive --format=zip HEAD`, extracción segura en un directorio temporal nuevo.
2. `python -m venv .venv`; `.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt -r requirements-ml.txt`.
3. Configuración privada temporal con contraseñas independientes; DATABASE_URL para hemoflow_app/hemoflow, TEST_DATABASE_URL para hemoflow_test_app/hemoflow_test y TEST_DATABASE_ALLOWED_PORT=55431. MIGRATION_DATABASE_URL administrativa exclusiva del PostgreSQL temporal.
4. Override local: proyecto hemoflow-gate62, contenedor hemoflow-gate62-postgres, puerto 55431, volumen hemoflow_gate62_pgdata y red hemoflow_gate62_network. Se verificó `config --format json` en memoria antes de iniciar. Se seleccionó una subred sin solapamiento con redes Docker existentes, sin modificar pools globales. Se invocó el ejecutable Compose ya instalado porque el entorno mínimo no descubría el plugin por `docker compose`.
5. `docker compose -p hemoflow-gate62 -f compose.yaml -f gate62.compose.private.yaml up -d --wait --wait-timeout 90` (ejecutable Compose equivalente); Alembic upgrade head para ambas bases y scripts/prepare_test_database.py sobre la base temporal de pruebas.
6. `python -m uvicorn app.main:app --host 127.0.0.1 --port 8031`; consultas HTTP sin datos oficiales.
7. Solo después se copió temporalmente el dataset oficial autorizado y se ejecutó import_official dos veces. Reconciliación: 200/80/1/8/398/40, cero solicitudes ejecutadas. Segunda importación: cero unidades/donantes nuevos, 200/80 duplicados; catálogos y umbrales conservados.
8. `python -m pytest -q`: 313 aprobadas, 20 fallidas y 16 errores de preparación; cero skips/xfail introducidos. Ruff y pip check del entorno independiente: PASS.
9. `python -m app.intelligence.synthetic --seed 42 --start 2025-01-01 --days 365` y `--validate-only`: PASS. CSV regenerado con SHA-256 efd17bfdb3d97ede0e466dc62553e59fad68e20b7f57b7dee8448bfb7d4accb3. Se verificó `python -m app.intelligence.training --help`; no se entrenaron modelos ni se regeneraron artefactos de evaluación. Las evidencias de entrenamiento de Gate 5B no se atribuyen a este gate.

## Resultados y bloqueos

- El primer PostgreSQL vacío falló porque los scripts shell exportados contenían CRLF. Se normalizaron únicamente docker/*.sh a LF y se añadió .gitattributes para conservar LF. Tras esta corrección mínima, se repitió la inicialización sobre un volumen temporal vacío: PASS, migraciones hasta 0004.
- Sin dataset: /health, /docs, /openapi.json, /dashboard, inventario, solicitudes y auditoría HTTP 200. Intelligence informó unavailable con instrucciones y el núcleo arrancó sin artefactos.
- Gestión de donantes devolvió HTTP 500 sin solicitudes.jsonl: la presentación invoca planificación semanal dependiente del archivo oficial. Sigue pendiente separar el estado sin historial de un error de servidor, sin inventar demanda.
- Demo exige 55430 y origen HTTP 8032 mediante guardas explícitas; rechaza correctamente 55431 con HTTP 403. scripts/demo_environment.py y sus fixtures tienen referencias rígidas adicionales. No se ejecutó ese inicializador contra el servidor principal ni se debilitó el guard. No se levantó demo en 8033 ni se declaró validado el flujo interactivo limpio.
- La suite depende de .env.demo, artefactos Intelligence y evidencia de red excluidos de Git. Los fallos y errores del entorno limpio se conservaron; no se modificaron expectativas ni ocultaron fallos. La generación sintética posterior no equivale a entrenar ni a aprobar de nuevo la suite completa.
- La prueba de redacción que ejecuta Pytest desde otro directorio falló al importar app.pytest_security: instalar solo requirements no instala el proyecto como paquete. No hubo exposición de secretos en esa prueba; no alcanzó la excepción deliberada esperada. Instalar el propio paquete además de sus dependencias es una corrección de procedimiento pendiente de verificar, no un comando ejecutado en este gate.

Verificación focalizada posterior: **39 pruebas aprobadas**, cero fallidas u omitidas, en 6,40 s sobre tests/test_gate2c_integration.py, test_gate3.py, test_gate3_official.py, test_gate5a_network_demo.py, test_gate5a_concurrency.py, test_gate5a_traceability.py y test_institutional_thresholds.py. No se suma este número al resultado de la suite completa porque repite pruebas.

## Instrucciones y límites para evaluadores

Usar los requisitos fijados, credenciales propias y un proyecto/volumen/red sin colisiones; comprobar configuración efectiva sin imprimir secretos. No usar scripts/validate_rotation.py en una instalación independiente: está documentado como histórico y apunta al entorno principal. La demo en puertos alternativos y la suite completa desde repositorio únicamente siguen bloqueadas; estas instrucciones no se presentan como una receta integral aprobada.

El dataset oficial es opcional para arrancar el núcleo, pero requerido por sus importaciones y pruebas oficiales. Nunca redistribuirlo por asumir autorización. Los tests de Intelligence que consumen artefactos requieren regeneración explícita; el backend no debe entrenar al arrancar. Los comandos Linux/macOS no se ejecutaron en este gate; adaptar .venv/bin/python y comprobar permisos ejecutables/LF constituye una tarea pendiente, no evidencia validada.

Limpieza limitada a los procesos, contenedor, red, volumen y directorio temporal de hemoflow-gate62; sin prune ni cambios de recursos ajenos. El estado previo de las tres bases principales se compara por conteos y hashes. No se autoriza Gate 6.3 ni el commit condicionado mientras persistan los bloqueos.

Limpieza ejecutada y verificada: contenedor, volumen, red, API 8031, directorio temporal, .venv y configuración privada eliminados; puertos 55431/8031/8033 cerrados. Conteos y hashes de todas las tablas públicas de las tres bases principales iguales a la línea base; once artefactos principales intactos; PostgreSQL principal healthy, APIs 8030/8032 HTTP 200 y SinglePlanet detenido. Ruff, pip check, git diff --check y git fsck finales: PASS. Se conserva evidencia privada saneada fuera del contenido incorporable a Git. HEAD permanece aa3aa7cd5a41ecf5f25ad86903e57a89131b8286; no se creó commit.
