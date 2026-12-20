# Portabilidad segura e instalación limpia

Estado posterior a la validación histórica D3.2E: el contenedor principal se recreó controladamente en D3.2F con el mismo volumen y hoy usa el healthcheck TCP autenticado. El cierre D4.2 valida 196 pruebas y migración 0004; las cifras de 150 pruebas y migración 0003 que aparecen en la evidencia histórica de esta página corresponden a aquella etapa. No se afirma una restauración efectiva de los respaldos ni validación clínica/productiva.

## Variables y protecciones

`DATABASE_URL`: aplicación, base hemoflow, rol hemoflow_app. `TEST_DATABASE_URL`: base exacta hemoflow_test y rol exclusivo hemoflow_test_app. `MIGRATION_DATABASE_URL`: administración; cambiar explícitamente su base cuando se migra hemoflow_test. Ninguna URL tiene contraseña predeterminada.

`TEST_DATABASE_ALLOWED_PORT` autoriza un puerto explícito (predeterminado 55430); para la validación independiente usar 55431. No desactiva ninguna protección: se exige host local, controlador PostgreSQL/Psycopg, contraseña explícita, base y rol exactos, ausencia de query overrides y separación de la base de aplicación. En cada conexión se verifican current_database() y current_user antes de cualquier fixture destructiva. Los valores inválidos fallan sin mostrar URLs ni secretos.

## Preparación en una terminal PowerShell exclusiva

Usar las dependencias fijadas del proyecto dentro de .venv. Para una nueva copia, crear .venv con Python 3.13 e instalar requirements-dev.txt. No ejecutar estos comandos para reemplazar un PostgreSQL existente. El proyecto limpio exige que no existan su contenedor, volumen ni red; comprobar también que 55431 y 8031 estén libres.

```powershell
$env:POSTGRES_PASSWORD = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(36))"
$env:HEMOFLOW_APP_PASSWORD = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(36))"
$env:HEMOFLOW_TEST_PASSWORD = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(36))"
$env:DATABASE_URL = "postgresql+psycopg://hemoflow_app:$($env:HEMOFLOW_APP_PASSWORD)@127.0.0.1:55431/hemoflow"
$env:TEST_DATABASE_URL = "postgresql+psycopg://hemoflow_test_app:$($env:HEMOFLOW_TEST_PASSWORD)@127.0.0.1:55431/hemoflow_test"
$env:MIGRATION_DATABASE_URL = "postgresql+psycopg://postgres:$($env:POSTGRES_PASSWORD)@127.0.0.1:55431/hemoflow"
$env:TEST_DATABASE_ALLOWED_PORT = "55431"
$validationCompose = @("-p", "hemoflow-clean-validation", "-f", "compose.yaml", "-f", "compose.clean.yaml")
```

Las asignaciones capturan la salida de generación sin imprimir contraseñas. No imprimir variables ni la configuración Compose completa: la configuración interpolada contiene secretos. Los archivos privados se excluyen mediante .gitignore; esta receta mantiene los secretos temporales solo en memoria y en el contenedor temporal.

## Red opcional

En el equipo de desarrollo Docker informó `all predefined address pools have been fully subnetted`. No es necesario borrar redes ni modificar pools globales. Elegir una subred que no solape ninguna red Docker ni ruta local y usar el override opcional:

```powershell
$env:HEMOFLOW_NETWORK_SUBNET = "<subred-libre-verificada>"
$validationCompose += @("-f", "compose.subnet.yaml")
```

La subred 198.18.0.32/28 fue libre y se usó solo durante la validación local; no es un valor impuesto a evaluadores. Sin el override, Docker asigna la subred normalmente.

## Inicialización, migraciones e importación

```powershell
docker compose @validationCompose config --quiet
docker compose @validationCompose up -d --wait
.\.venv\Scripts\python.exe -m alembic upgrade head
$developmentMigration = $env:MIGRATION_DATABASE_URL
$env:MIGRATION_DATABASE_URL = $developmentMigration -replace '/hemoflow$', '/hemoflow_test'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts/prepare_test_database.py
$env:MIGRATION_DATABASE_URL = $developmentMigration
.\.venv\Scripts\python.exe -c "from pathlib import Path; from app.db import SessionLocal; from app.importers.official import import_official; s=SessionLocal(); print(import_official(s,Path('data/official'))); s.close()"
```

Antes de levantar, verificar que la configuración efectiva resuelve a hemoflow-clean-validation-postgres, volumen hemoflow_clean_validation_pgdata, red hemoflow_clean_validation_network y puerto 55431. El override `!override` de puertos requiere Docker Compose compatible (validado con la instalación local). Los recursos principales no deben aparecer como destinos efectivos. El paquete oficial debe estar extraído en data/official y permanece excluido de Git.

El inicializador usa tres secretos distintos, crea roles sin privilegios administrativos, revoca CONNECT de PUBLIC y separa ambas bases. El healthcheck ejecuta psql sobre TCP 127.0.0.1:5432 con contraseña en el entorno y SELECT 1 real. El servidor provisional del inicializador solo escucha por socket y debe fallar este healthcheck. No basta pg_isready ni una consulta por socket.

El paso de preparación de fixtures verifica base hemoflow_test, conexión administrativa local y puerto autorizado antes de transferir propiedad de sus tablas, secuencias y enums al rol de pruebas. No toca desarrollo ni concede superusuario. Las migraciones normales siguen siendo administrativas.

## Validación y limpieza

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pip check
git diff --check
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8031
```

Comprobar /health, /docs y /openapi.json en localhost:8031. Detener la API creada para la prueba. En esta instalación independiente las fixtures pueden borrar datos de hemoflow_test temporal, nunca los de hemoflow. No ejecutar scripts/validate_rotation.py: es histórico, apunta a hemoflow-postgres/55430 y no es un runner portable ni vuelve a rotar credenciales.

```powershell
docker compose @validationCompose down --volumes
```

Eliminar solo archivos privados temporales creados para la validación y cerrar la terminal exclusiva para retirar sus variables temporales. Confirmar ausencia del contenedor, volumen y red limpios y que los recursos principales mantienen ID, volumen, salud y datos. No utilizar prune ni modificar recursos de otros proyectos.

Prototipo con datos ficticios; esta validación acredita reproducibilidad técnica, no aptitud clínica ni capacidad productiva.

## Evidencia ejecutada Gate 5A-D3.2E

Validación completa sobre proyecto hemoflow-clean-validation, puerto PostgreSQL 55431 y API 8031, volumen vacío e imagen local postgres:17.2-alpine. Antes de iniciar se comprobó la configuración efectiva y ausencia de colisiones. Por agotamiento de pools automáticos se utilizó el override de subred opcional, sin modificar redes existentes.

Ambas bases se comprobaron vacías antes de migrar hasta 0003_logistics_audit. Roles separados, reglas SCRAM y rechazos cruzados comprobados. Un inicializador temporal adicional invocó el healthcheck mientras solo existía el servidor provisional por socket: el healthcheck falló correctamente. Después el servidor TCP autenticado quedó healthy. No se imprimieron credenciales.

Importación real: 200 unidades, 80 donantes, un establecimiento, ocho umbrales, 398 entradas N231 y 40 solicitudes JSONL disponibles, cero ejecutadas. /health, /docs y /openapi.json devolvieron HTTP 200.

Resultado final: 150 pruebas aprobadas (124 anteriores y 26 casos nuevos de configuración/identidad), cero fallidas u omitidas, 4,44 segundos. Ruff, pip check y git diff --check satisfactorios. Una advertencia externa de deprecación Starlette/AnyIO. Se reutilizó el entorno virtual HemoFlow existente; no se reinstalaron dependencias.

Limpieza comprobada: API, contenedor, red, volumen y archivos temporales eliminados exclusivamente para este proyecto temporal. ID, arranque, volumen, conteos y salud del PostgreSQL principal preservados; SinglePlanet mantuvo identificadores, estado detenido y contador de reinicios. El contenedor principal no fue recreado y conserva su healthcheck anterior hasta una autorización independiente.
