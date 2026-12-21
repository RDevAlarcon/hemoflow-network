# HemoFlow Network

Estado vigente 5C.4.1: recuperación técnica PASS, 344 pruebas aprobadas. Demo
rehabilitada en http://127.0.0.1:8032/dashboard tras comprobar seguridad/aislamiento;
su sesión persistente permanece inicial e intacta. Bloqueo anterior archivado, no
eliminado; guardas permanentes activas. Alcance de exposición histórica aún
indeterminado; rotación preventiva de hemoflow_app pendiente de autorización
antes de publicar. Los avisos inferiores de bloqueo son registro histórico.
No se inicia 5C.4.2; ver INTERACTIVE_DEMO.md para evidencia vigente.

Contención de 5C.4: secreto CSRF demostrativo reemplazado bajo autorización;
contraseñas PostgreSQL intactas. Demo continúa detenido y bloqueado. La URL
observada corresponde a la conexión de aplicación oficial heredada por el runner;
su exposición completa no puede determinarse sin el registro original íntegro.
No reanudar hasta revisión de seguridad; ver INTERACTIVE_DEMO.md.

Estado Gate 5C.4: **PARTIAL / bloqueo de seguridad demostrativo**. Base y rol demo
aislados creados, pero la instancia 8032 está detenida por exposición de la clave
CSRF demo en salida de pruebas. No reiniciar hasta autorización y reemplazo del
secreto nuevo. La aplicación oficial 8030 sigue operativa; no se modificaron sus
credenciales ni datos. Implementación parcial y recuperación en
[INTERACTIVE_DEMO.md](docs/INTERACTIVE_DEMO.md). No se declara validación de los
cinco flujos interactivos ni del 30/12/18 en este nuevo entorno.

## Dashboard funcional — Gate 5C.2

Conserva el diseño aprobado y ofrece seis módulos reales de consulta: red,
solicitudes, Intelligence, inventario, donantes y auditoría. Acceso local:
http://127.0.0.1:8030/dashboard. Inventario/auditoría incluyen filtros y páginas;
Intelligence consume los cinco GET congelados con SVG y forecast 10,75 verificable.
**Escrituras deshabilitadas**: sin entorno persistente de demostración aislado no
se permite afectar datos oficiales desde la UI. Red 30/12/18 reproduce evidencia
real grabada de una prueba aislada, explícitamente no es ejecución en vivo.
Generarla con `.\.venv\Scripts\python.exe scripts/capture_network_demo.py`.
Sin modelos/artefactos, se muestran instrucciones y el resto de vistas continúa.
Contratos, restricciones y verificación visual pendiente en
[DASHBOARD.md](docs/DASHBOARD.md). No hay autenticación ficticia, recursos CDN o
autoridad clínica del navegador. Gate 5C.3 no iniciado.

## Cierre vigente Gate 5B.3

**PASS técnico: 269 pruebas aprobadas**, cero fallidas/omitidas, suite completa
incluyendo PostgreSQL real. Se preservan R1–R8, CA1–CA7, tres bonus oficiales,
30/12/18, umbrales institucionales y cinco regresiones. Intelligence es una
extensión experimental de solo lectura, independiente del inventario clínico.
Ganador congelado: **media móvil de 28 días**, `max(0, 7 * media_28)`; no se
cambió la selección ni se reentrenó con test. Linear, Ridge, Random Forest y HGB
no superaron consistentemente al baseline en la validación temporal.

Test sintético: MAE 6,4676, RMSE 10,6283, WAPE 15,073%, Bias −1,8089; O negativo
WAPE 20,59%. Hay subestimación y no existe evidencia de generalización clínica.

Cinco GET: `/intelligence/status`, `/intelligence/models`, `/intelligence/forecast`,
`/intelligence/evaluation`, `/intelligence/dataset/summary`. Sin escrituras SQL ni
carga Joblib. Sin artefactos la API principal inicia normalmente: status informa
unavailable; las consultas que los requieren devuelven 503 e instrucciones.
No se genera ni entrena durante arranque o peticiones. Ver contratos y comandos en
[INTELLIGENCE_API.md](docs/INTELLIGENCE_API.md), metodología y resultados en
[INTELLIGENCE_TRAINING.md](docs/INTELLIGENCE_TRAINING.md),
[Model Card](docs/INTELLIGENCE_MODEL_CARD.md) y
[dataset](docs/INTELLIGENCE_DATASET.md). Instalación ML opcional:
`.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-ml.txt`.

Los datos sintéticos y artefactos se regeneran y están excluidos de Git. El backend
no depende de paquetes ML para servir la inferencia baseline. Prototipo no validado
clínicamente; autenticación/autorización fuera del alcance oficial y obligatorias
antes de uso productivo. Supervisión humana requerida. Gate 5C no iniciado.

## Registro histórico del cierre Gate 5A

Cierre técnico Gate 5A-D4.2: **PASS**, 196 pruebas aprobadas. R1–R8, CA1–CA7, los tres bonus, el escenario interhospitalario 30/12/18 y los umbrales institucionales cuentan con evidencia en el alcance del prototipo. Las cinco regresiones originales se conservan y pasan. Resultado final, causas corregidas y tabla semanal en [GATE5A_D4_AUDIT.md](docs/GATE5A_D4_AUDIT.md); arquitectura y matriz en [GATE5A.md](docs/GATE5A.md). El cierre se registra mediante un único commit local de consolidación, consultable con `git log -1`; Gate 5B no está autorizado.

Limitaciones explícitas: prototipo no validado clínicamente; autenticación/autorización de usuarios fuera del alcance oficial y obligatorias antes de producción; reservas históricas sin fecha requieren regularización explícita; respaldos verificados estructuralmente sin restauración efectiva; recomendaciones deterministas basadas en un único día observado, sin validación predictiva clínica. No exponer la API públicamente.

Gate 5A-D3.3: umbrales institucionales jerárquicos en migración `0004_institutional_thresholds`. La personalización por establecimiento/grupo prevalece sobre el global oficial; cero es válido. Sin ninguno, las unidades afectadas no son transferibles. Consultar el contrato y las evidencias en [GATE5A.md](docs/GATE5A.md#umbrales-institucionales-jerarquicos-gate-5a-d33). Los endpoints de configuración carecen de autenticación en este prototipo y requieren autenticación/autorización antes de cualquier uso productivo.

Procedimiento vigente de instalación desde cero y validación aislada: [PORTABILITY.md](docs/PORTABILITY.md). Incluye puertos alternativos autorizados, healthcheck TCP autenticado, preparación de fixtures y subred opcional. Complementa las instrucciones históricas de los gates anteriores.

Prototipo técnico para UC CHRISTUS AI Build Day, Problema 2: inventario de banco de sangre. Usa datos ficticios y no es un sistema clínico certificado.

## Gate 1 y Gate 2

Gate 1 creó el entorno reproducible, PostgreSQL aislado, migración inicial y API mínima. Gate 2 implementa el núcleo determinista: cálculo de vencimiento, compatibilidad ABO/Rh para glóbulos rojos, priorización, reservas completas, idempotencia, descarte de vencidas, auditoría básica y mantenimiento de reservas.

## Instalación histórica

El procedimiento vigente con variables obligatorias, roles separados, healthcheck TCP y validación aislada está en [PORTABILITY.md](docs/PORTABILITY.md). Los comandos siguientes registran el arranque inicial y no sustituyen ese procedimiento completo.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
docker compose up -d postgres
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8030
```

Swagger: `http://127.0.0.1:8030/docs`.

Endpoints Gate 2: `POST /units`, `GET /inventory`, `POST /reservations`, `POST /reservations/{id}/transfuse`, `POST /units/{unit_id}/discard` y `POST /maintenance`.

## Verificación histórica

Para preservar datos preexistentes de pruebas, la verificación actual utiliza `./.venv/Scripts/python.exe scripts/validate_rotation.py`, exclusivamente sobre el entorno principal autorizado y un esquema temporal de hemoflow_test. Las cinco regresiones originales de D4 ya pasan tras D4.1; no eliminarlas ni omitirlas.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
```

PostgreSQL escucha solo en localhost:55430, con volumen y red exclusivos. La API escucha solo en 127.0.0.1:8030. HemoFlow Intelligence y la red interhospitalaria quedan fuera de Gate 1.

## Trazabilidad de Gate 1

| Requisito | Estado en Gate 1 |
|---|---|
| R1-R8 y CA1-CA7 | Planificado; no implementado ni aprobado |
| Persistencia base, instituciones y auditoría | Implementado y migrado; pendiente de pruebas de negocio |
| Idempotencia y concurrencia | Esquema y diseño documentados; motor pendiente de Gate 2 |
| Datos oficiales | Extraídos de forma segura; no importados a tablas de negocio |
| API `/health`, `/docs`, OpenAPI | Implementado y verificado |
| PostgreSQL y separación de bases | Implementado y verificado |

## HemoFlow Intelligence — planificación

Gate 5B queda condicionado a la aprobación humana. Se propone generar posteriormente un dataset sintético reproducible de 365 días, cinco instituciones y ocho grupos, separado de `data/official/`. La variable objetivo será la demanda de glóbulos rojos a siete días. Se comparará una media móvil contra modelos simples mediante validación cronológica, MAE, RMSE y WAPE, sin fuga temporal. Si no supera la línea base, se conservará el estimador estadístico. No se instalaron dependencias ML ni se generaron datasets en Gate 1.

## Red interhospitalaria — planificación

Gate 5A queda fuera de este gate. La evolución futura separará inventario propietario, inventario solicitante, disponibilidad, stock protegido, transferencia logística y reserva transfusional, con autorización y auditoría institucional. No se implementaron integraciones reales.

## Bitácora de IA

Codex asistió en diagnóstico, scaffolding y revisión de consistencia. Las decisiones funcionales, autorizaciones de gates y validación final corresponden al responsable humano.

# Red interhospitalaria

Configuración privada: copiar `.env.example` a `.env` y completar `DATABASE_URL`, `TEST_DATABASE_URL` y `MIGRATION_DATABASE_URL` con credenciales independientes. No hay contraseña predeterminada. Desarrollo usa `hemoflow_app` sobre `hemoflow`; pruebas usan `hemoflow_test_app` sobre `hemoflow_test`; migraciones usan la conexión administrativa. Generar tres contraseñas URL-safe independientes para las variables de Compose. No ejecutar `docker compose up` para aplicar secretos a un contenedor existente: requiere un procedimiento explícito separado.

Las pruebas requieren `TEST_DATABASE_URL` local y base `hemoflow_test`, usuario `hemoflow_test_app` y un puerto que coincida con `TEST_DATABASE_ALLOWED_PORT` (55430 por defecto). Cada conexión verifica `current_database()` y `current_user`; la base configurada en `DATABASE_URL` debe ser diferente. No se permiten sobreescrituras mediante query string. El verificador `scripts/validate_rotation.py` es histórico y exclusivo del entorno principal hemoflow-postgres/55430: no debe ejecutarse para una instalación limpia independiente.

El inicializador Docker solo actúa sobre volúmenes nuevos; para las migraciones iniciales usar `MIGRATION_DATABASE_URL`. La instalación nueva y su healthcheck autenticado están configurados para SCRAM. El contenedor preexistente conserva su healthcheck de readiness hasta una recreación expresamente autorizada; se verifica adicionalmente una consulta autenticada.

Extensión propia: consultar [Gate 5A](docs/GATE5A.md) para contratos, matriz A–H, demostración 30/12/18 y tabla semanal. Migraciones: `./.venv/Scripts/python.exe -m alembic upgrade head`. Consultas analíticas admiten `institution_code`; sin filtro entregan una vista agregada. Recepción repetida devuelve HTTP 409 sin cambios adicionales. Prototipo ficticio sin validación clínica; transferencias transaccionales independientes.
# Cierre de presentación Gate 5C

## Instalación y prerrequisitos reproducibles

En un entorno virtual Python 3.13 independiente: `python -m pip install --only-binary=:all: -r requirements-dev.txt -r requirements-ml.txt` y **`python -m pip install -e .`**. El segundo comando instala el propio paquete y permite cargar el plugin de seguridad desde otros directorios; requirements por sí solo no lo instala.

Para puertos alternativos, configurar TEST_DATABASE_ALLOWED_PORT y las URLs privadas del PostgreSQL local independiente. `scripts/demo_environment.py setup` deriva el puerto PostgreSQL de DATABASE_URL y registra DEMO_DATABASE_ALLOWED_PORT en la configuración demo privada. DEMO_API_PORT controla el puerto HTTP autorizado, predeterminado 8032; para la validación se utilizó 8033. Se mantienen base/rol exactos, host local, origen, CSRF y comprobación PostgreSQL.

La suite completa requiere el paquete oficial autorizado extraído localmente, las bases migradas y separadas, la demo preparada y artefactos/evidencias regenerados explícitamente. En una instalación temporal configurada, ejecutar `python scripts/prepare_reproducibility.py --train` para generar dataset, entrenamiento y evidencia desde la prueba real 30/12/18. No se copian artefactos del entorno principal ni se entrena al arrancar. El modo `--independent` de captura está destinado a la base temporal de pruebas configurada; no usar el runner histórico de rotación en instalaciones limpias. Consulte docs/GATE6_2_REPRODUCIBILITY.md para resultados y límites.

Dashboard oficial: http://127.0.0.1:8030/dashboard (solo lectura). Entorno interactivo aislado: http://127.0.0.1:8032/dashboard. Confirmaciones específicas de cada operación, navegación contextual, cantidades reales y auditoría legible. Los cambios de presentación conservan contratos y reglas clínicas. Evidencias y límites actuales en [GATE5C](docs/GATE5C.md), [Dashboard](docs/DASHBOARD.md) y [demo](docs/INTERACTIVE_DEMO.md). No está autorizado iniciar Gate 6 ni publicar.
