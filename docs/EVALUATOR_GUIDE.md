# Guía rápida del evaluador

## 1. Comprender la propuesta

Lea la introducción y el escenario 30/12/18 del [README](../README.md). El motor oficial es determinista; la red es una extensión colaborativa y la proyección es un experimento sintético. Ninguna proyección modifica decisiones transfusionales.

Windows PowerShell y Python 3.13.10 verificados, Docker Desktop con PostgreSQL 17.2. Linux/macOS no verificados. Los comandos siguientes agrupan las mismas operaciones ejecutadas en Gate 6.2.1; no se repitieron durante este ajuste documental. El repositorio está disponible públicamente en [GitHub](https://github.com/RDevAlarcon/hemoflow-network).

**Dos verificaciones diferentes:** Gate 6.2.1 validó la instalación independiente desde una exportación local de Git, con bases nuevas, regeneración de artefactos y 355 pruebas aprobadas. Gate 6.5 validó después una clonación independiente desde GitHub: mismo HEAD y árbol que la copia local, 14 commits y 133 archivos en aquella versión, fsck satisfactorio y ausencia de secretos conocidos o archivos prohibidos. Ambas copias estaban limpias y la clonación temporal se eliminó. No se repitieron instalación, entrenamiento o pruebas funcionales durante esa clonación; las cifras históricas no se presentan como un conteo actualizado del repositorio.

## 2. Instalar en un entorno local independiente

En una terminal PowerShell nueva y un directorio exclusivo:

```powershell
git clone https://github.com/RDevAlarcon/hemoflow-network.git
Set-Location hemoflow-network
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e .
```

Instalar el paquete editable permite importar app.pytest_security desde otro directorio. El núcleo no requiere dependencias ML; se incorporan más adelante para el experimento y la suite completa.

Compruebe que 55431/8031/8033 estén libres y que los recursos hemoflow-gate62 no existan. No reutilice un volumen o una base de otro entorno. Los valores de ejemplo son puertos, no credenciales.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 55431,8031,8033 -ErrorAction SilentlyContinue
docker ps -a --format "{{.Names}}"
docker volume ls --format "{{.Name}}"
docker network ls --format "{{.Name}}"
```

Genere configuración privada sin imprimir secretos. Este bloque se niega a sobrescribir un .env existente:

```powershell
@'
from pathlib import Path
import secrets
from sqlalchemy.engine import URL
p=Path('.env')
if p.exists(): raise SystemExit('Ya existe .env; no se sobrescribe')
admin,app,test=[secrets.token_urlsafe(36) for _ in range(3)]
def url(role,password,database):
    return URL.create('postgresql+psycopg',username=role,password=password,host='127.0.0.1',port=55431,database=database).render_as_string(hide_password=False)
values={'POSTGRES_PASSWORD':admin,'HEMOFLOW_APP_PASSWORD':app,'HEMOFLOW_TEST_PASSWORD':test,
        'DATABASE_URL':url('hemoflow_app',app,'hemoflow'),
        'TEST_DATABASE_URL':url('hemoflow_test_app',test,'hemoflow_test'),
        'MIGRATION_DATABASE_URL':url('postgres',admin,'hemoflow'),
        'TEST_DATABASE_ALLOWED_PORT':'55431','DEMO_API_PORT':'8033'}
p.write_text(''.join(k+'='+v+'\n' for k,v in values.items()),encoding='utf-8')
print('Configuración privada creada; no imprimir su contenido.')
'@ | .\.venv\Scripts\python.exe -
```

Cree el override privado con los mismos nombres/puertos de la validación independiente:

```powershell
@'
services:
  postgres:
    container_name: hemoflow-gate62-postgres
    ports: !override ["127.0.0.1:55431:5432"]
volumes:
  hemoflow_pgdata:
    name: hemoflow_gate62_pgdata
networks:
  hemoflow_network:
    name: hemoflow_gate62_network
'@ | Set-Content compose.gate62.private -Encoding utf8
$compose = @('-p','hemoflow-gate62','-f','compose.yaml','-f','compose.gate62.private')
docker compose @compose config --quiet
docker compose @compose up -d --wait
```

Compose debe admitir !override. Si Docker informa agotamiento de pools, elija una subred libre comprobada y agregue compose.subnet.yaml mediante HEMOFLOW_NETWORK_SUBNET; no borre redes ajenas ni cambie pools globales. Véase [portabilidad](PORTABILITY.md). En la validación se usó una subred local comprobada; no se impone un CIDR universal. No imprima config interpolado: contiene secretos. Si el plugin Compose no se descubre en una terminal reducida, use la terminal de Docker Desktop o su ejecutable instalado, sin instalar herramientas globales.

Migre las bases de esta instalación nueva y prepare solo la propiedad del esquema de pruebas:

```powershell
@'
import subprocess,sys
from dotenv import dotenv_values
from sqlalchemy.engine import make_url
from app.security_output import controlled_environment
private=dotenv_values('.env')
for database in ('hemoflow','hemoflow_test'):
    migration=make_url(private['MIGRATION_DATABASE_URL']).set(database=database).render_as_string(hide_password=False)
    env=controlled_environment({**private,'MIGRATION_DATABASE_URL':migration})
    subprocess.run([sys.executable,'-m','alembic','upgrade','head'],env=env,check=True)
    if database=='hemoflow_test':
        subprocess.run([sys.executable,'scripts/prepare_test_database.py'],env=env,check=True)
'@ | .\.venv\Scripts\python.exe -
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8031
```

Mantenga esa terminal abierta. Desde otra terminal en el mismo directorio visite http://127.0.0.1:8031/health, http://127.0.0.1:8031/docs, http://127.0.0.1:8031/openapi.json y http://127.0.0.1:8031/dashboard. Sin datos oficiales se muestran estados vacíos; donantes no inventa recomendaciones y Intelligence informa unavailable.

## 3. Iniciar la demo ficticia sin dataset oficial

```powershell
.\.venv\Scripts\python.exe scripts/demo_environment.py setup
.\.venv\Scripts\python.exe scripts/demo_environment.py start
```

Setup crea hemoflow_demo y su rol exclusivo con nueva credencial, migra y prepara datos ficticios de forma explícita e idempotente. Deriva PostgreSQL de DATABASE_URL y usa DEMO_API_PORT=8033, almacenando los puertos autorizados en .env.demo privado. No requiere copiar archivos oficiales ni credenciales de otra instalación.

Abra http://127.0.0.1:8033/dashboard. El banner distingue demo interactiva de consulta oficial. No hay autenticación hospitalaria; uso local exclusivamente. La demo contiene 50 unidades O− del escenario, unidades adicionales para otros flujos y seis donantes ficticios sin contactos personales. Los donantes elegibles no son inventario.

En Inventario registre una unidad con identificador nuevo: el servidor calcula vencimiento. Solicitudes permite reserva real o rechazo completo, mantenimiento regulariza vencidas, las alertas reflejan inventario y donantes aplica 90 días/no diferido/grupo y prioridad. Las cinco historias y límites están en [demo interactiva](INTERACTIVE_DEMO.md).

## 4. Demostrar la colaboración 30/12/18

En una demo recién inicializada, seleccione Hospital A y fecha 16-12-2026:

1. Solicite 30 O− con identificador nuevo: rechazo, disponibles 12, déficit 18, cero reserva parcial.
2. Consulte Red hospitalaria: B tiene 20 con 10 transferibles; C tiene 18 con 8 transferibles. Mínimo protegido 10 por proveedor.
3. Cree dos traslados independientes B→A de 10 y C→A de 8; reserve y confirme cada despacho explícitamente.
4. Antes de recibir, A sigue con 12 disponibles; las 18 en tránsito no pueden reservarse clínicamente. B/C conservan 10 disponibles.
5. Confirme ambas recepciones: A=30, B=10, C=10; se conservan las 50 O− del escenario.
6. Con otro número de solicitud reserve las 30 de A. Consulte la solicitud original: sigue rechazada. Revise estados y eventos en Trazabilidad y auditoría.

Los traslados son transacciones independientes, no atomicidad distribuida. No reinicie una sesión validada para hacer coincidir cifras. Si necesita volver al inicio en su instalación propia, el comando disponible es `scripts/demo_environment.py reset --confirm-reset`: elimina solo operaciones/auditoría demo y requiere controles de identidad/exclusión. Nunca se ejecuta automáticamente por visualizar una página.

## 5. Incorporar opcionalmente el paquete UC CHRISTUS

Obtenga el paquete por canal autorizado y extráigalo localmente de manera que exista data/official/02_banco_sangre/unidades.csv. No se incluye en Git ni se presume derecho a redistribuirlo. El procedimiento no ejecuta las solicitudes JSONL.

```powershell
@'
from pathlib import Path
from app.db import SessionLocal
from app.importers.official import import_official
with SessionLocal() as db:
    print(import_official(db,Path('data/official')))
    print(import_official(db,Path('data/official')))
'@ | .\.venv\Scripts\python.exe -
```

Esperado: 200 unidades, 80 donantes, un establecimiento, ocho umbrales, 398 entradas N231 y 40 solicitudes disponibles; cero ejecutadas. Segunda importación: cero unidades/donantes nuevos, 200/80 duplicados. El servicio conserva reservas históricas sin inventar su fecha y normaliza vencidas según las reglas. La demo no se mezcla con esos datos.

## 6. Regenerar y evaluar Intelligence

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-ml.txt
.\.venv\Scripts\python.exe -m app.intelligence.synthetic
.\.venv\Scripts\python.exe -m app.intelligence.synthetic --validate-only
.\.venv\Scripts\python.exe -m app.intelligence.training
```

No sobrescribir resultados existentes; los módulos admiten --output para una reproducción independiente. La API usa los directorios predeterminados. La regeneración completa verificada tardó 183,39 s en el equipo de validación; no es garantía de tiempo en otro hardware. Requiere al menos 1 GiB disponible y limita hilos/recursos. Datos, modelos y resultados generados están excluidos de Git.

Consulte Proyección de demanda o los cinco GET documentados en [INTELLIGENCE_API](INTELLIGENCE_API.md). Ejemplo: /intelligence/forecast?institution_code=SYN-HOSP-01&blood_group=O%2D&reference_date=2025-12-24 devuelve 10,75 unidades semanales. El escenario sintético es 2025 y el oficial es 2026. [Model Card](INTELLIGENCE_MODEL_CARD.md) y [metodología](INTELLIGENCE_TRAINING.md).

## 7. Ejecutar las pruebas

**Solo en la instalación independiente cuya base de pruebas puede modificarse.** La suite de aceptación completa requiere paquete oficial, bases migradas, demo configurada y artefactos/evidencia real. Preparación explícita:

```powershell
.\.venv\Scripts\python.exe scripts/prepare_reproducibility.py --train
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pip check
git diff --check
git fsck --full --strict
```

El preparador genera el dataset si falta, valida, entrena solo si falta su manifiesto y --train fue autorizado, y captura el escenario desde la prueba PostgreSQL real. No importa automáticamente el paquete oficial. El paquete editable permite que la prueba de redacción cargue el plugin desde otro directorio.

Resultado vigente: 355 aprobadas, cero fallidas/omitidas; 45,78 s. No se repetirá ese resultado si faltan prerrequisitos. R1–R8/CA1–CA7 y las tres bonificaciones se localizan en [trazabilidad](TRACEABILITY.md). Las pruebas puras de generación pueden ejecutarse con `python -m pytest tests/test_intelligence_synthetic.py -q` sin PostgreSQL ni dataset oficial; conftest/configuración explícita siguen siendo parte del proyecto. Las pruebas de evaluación consumen artefactos reales, no archivos simulados.

## 8. Detener y resolver problemas

Detenga la API oficial con Ctrl+C en su terminal y la demo con `python scripts/demo_environment.py stop`. Para retirar únicamente los recursos nuevos de esta guía, desde la terminal que conserva $compose y después de comprobar identidad del proyecto, use `docker compose @compose down --volumes`. Este comando elimina los datos temporales de hemoflow-gate62; no usar sobre instalaciones que deban conservarse. No ejecutar prune.

| Síntoma | Revisión |
|---|---|
| Inicializador shell no ejecutable | Conservar LF de .gitattributes; no convertir docker/*.sh a CRLF |
| Puerto ocupado | No reutilizar otro entorno; revisar overrides y puertos autorizados |
| Demo HTTP 403 | DEMO_API_PORT, origen exacto, CSRF y confirmación; no desactivar guardas |
| Plugin no importable | Instalar el paquete con pip install -e . en ese mismo .venv |
| Artefactos ausentes/corruptos | Regenerar por comandos explícitos; no editar hashes ni métricas |
| Falta paquete oficial | Evaluar núcleo/demo sin él; no declarar aceptación oficial completa |
| Advertencia Starlette/AnyIO | Deprecación externa conocida, no un fallo clínico ni motivo para ocultar pruebas |

No se ofrece licencia para material del desafío ni se acredita uso clínico/productivo. Autenticación/RBAC, interoperabilidad, cadena de frío, transporte y restauración real de respaldos quedan fuera de lo validado.
