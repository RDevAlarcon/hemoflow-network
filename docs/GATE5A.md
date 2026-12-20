# Gate 5A - Red colaborativa interhospitalaria

## Cierre vigente D4.2: PASS técnico

Validación final ejecutada: **196 aprobadas, cero fallidas/omitidas, 9,07 segundos**. Ruff, pip check, git diff --check y git fsck --full --strict satisfactorios. PostgreSQL healthy con healthcheck TCP autenticado; /health, /docs y /openapi.json HTTP 200; ambas bases en 0004_institutional_thresholds. Datos públicos y 85 donantes preexistentes de pruebas preservados mediante validación en esquema aislado, luego eliminado. SinglePlanet detenido.

Seguridad previa al commit: 110 objetos Git y 69 archivos publicables revisados, índice inspeccionado, cero coincidencias de credenciales antiguas/actuales, cero archivos privados destinados a versionamiento y ninguna referencia a almacenes externos contaminados. Se utilizó el respaldo DPAPI solo para contraste en memoria, sin acceder a la cuarentena. La comprobación se repite sobre el índice y el nuevo commit después de consolidar. No hay fetch ni push.

| Alcance de cierre | Evidencia |
|---|---|
| R1–R8 | Vida útil, estados, 64 combinaciones ABO/Rh, prioridad, vencimiento, idempotencia, alertas y donantes en la suite |
| CA1–CA7 | Casos oficiales de aceptación y regresiones temporales |
| Bonus: auditoría | Cambios atómicos; rollback de auditoría y descarte persistente ante fallo posterior |
| Bonus: concurrencia | Conexiones PostgreSQL independientes, barreras y escenarios clínicos/logísticos A–H |
| Bonus: recomendación semanal | Cantidades solicitadas deduplicadas y políticas v2.0; cálculo independiente confirmado |
| N231 | 398 códigos/etiquetas idénticos al paquete y referencias administrativas verificadas |
| Red 30/12/18 | Cincuenta unidades conservadas; A recibe 18, B/C preservan diez y nueva solicitud reserva treinta |
| Umbrales jerárquicos | INSTITUTIONAL sobre GLOBAL, cero explícito, configuración incompleta y carrera real de actualización/reserva |

Arquitectura vigente: monolito modular, custodia física institucional, estados logísticos separados, reserva todo o nada y transferencias independientes sin atomicidad global. Las unidades en tránsito no son inventario disponible. Recomendación oficial vigente: A+=145, A-=16, AB+=37, AB-=9, B+=40, B-=59, O+=74, O-=37.

Limitaciones del cierre: prototipo no validado clínicamente ni preparado para producción; autenticación/autorización de usuarios fuera del alcance oficial; reservas históricas sin fecha requieren regularización explícita y no se liberan automáticamente; respaldos DPAPI verificados estructuralmente, sin restauración efectiva; extrapolación determinista de un día de demanda, no pronóstico validado. Transporte real, cadena de frío e integración hospitalaria no están implementados. Las garantías se limitan a las transacciones y escenarios probados, no a una ausencia universal de deadlocks.

Se autoriza exclusivamente el commit local de consolidación indicado para D4.2. SHA y cantidad de commits se verifican mediante Git; no se incluye un SHA autorreferente dentro de sus propios archivos. La ejecución de Gate 5B exige autorización humana independiente.

## Registro de correcciones D4.1

La auditoría D4 encontró cinco defectos; D4.1 los corrigió conservando sus pruebas sin cambios. Resultado actual: 196 aprobadas, cero fallidas/omitidas; incluye 27 casos adicionales y las cinco regresiones originales. Servicios de transfusión y cambio de estado usan reloj explícito, locks unidad→reserva y auditoría atómica. La limpieza de vencidas se confirma antes de la transacción de asignación, recuperando después la protección idempotente. La demanda semanal suma cantidades únicas por request_id; la tabla anterior quedó corregida. Evidencias y comparación en [GATE5A_D4_AUDIT.md](GATE5A_D4_AUDIT.md). No se creó commit de cierre ni se inició otro gate.

## Cierre D3 y arquitectura

Estado D3: PARTIAL. Revisión de secretos detectó URLs PostgreSQL con credenciales en archivos ya versionados (`app/config.py`, `alembic.ini`, ejemplos y pruebas anteriores), coincidentes con las conexiones locales utilizadas durante las verificaciones. No se imprimen valores. Publicación bloqueada; no se realizó commit de cierre, rotación ni reescritura de historial. Se requiere regularización autorizada de credenciales antes del cierre. Ningún .env real, ZIP oficial o entorno virtual figura entre archivos versionados.

Monolito modular FastAPI/SQLAlchemy/PostgreSQL. `blood_units.owner_institution_id` representa la custodia física. El solicitante clínico solo puede reservar unidades bajo su custodia. Las transferencias son transacciones independientes; no hay atomicidad global entre proveedores.

Estados logísticos: SOLICITADA → RESERVADA → EN_TRANSITO → RECIBIDA; antes del despacho se permite CANCELADA y a las 24 horas de reserva se permite EXPIRADA. Las unidades en tránsito permanecen reservadas e indisponibles. El mantenimiento se activa mediante `POST /network/maintenance/expire`; no existe scheduler autónomo. El despacho revalida las 24 horas.

Al cierre histórico D3 los umbrales eran únicamente globales. Esa limitación se resolvió en D3.3 mediante la jerarquía institucional descrita a continuación, con protección separada por grupo donante y rechazo conservador cuando falta configuración.

## Umbrales institucionales jerarquicos: Gate 5A-D3.3

Migración 0004_institutional_thresholds, sobre 0003: tabla institutional_thresholds con FK a institución existente, grupo ENUM validado, entero no negativo, unicidad por institución/grupo y timestamps timezone-aware de creación/actualización. La migración no copia umbrales globales. El downgrade elimina solo las personalizaciones y se verificó exclusivamente en esquema aislado de hemoflow_test; no debe ejecutarse en desarrollo para probar reversibilidad.

El servicio app/services/thresholds.py es la única resolución de política: INSTITUTIONAL si existe personalización (incluido cero), GLOBAL en su ausencia y configured=false/effective_threshold=null si tampoco existe global. Alertas, disponibilidad, reservas logísticas, recomendaciones e inventario institucional utilizan ese servicio. Las consultas sin institución conservan la política global y la vista agregada. Una recomendación sin umbral se marca incompleta y no inventa una cantidad recomendada.

Para cada grupo donante compatible, transferible=max(0, disponibles vigentes del grupo-umbral efectivo). Se prioriza grupo idéntico, protección O negativo y FEFO mediante el motor existente; los presupuestos por grupo impiden compensar indebidamente la reserva de seguridad de un grupo con otro. Unidades sin umbral no se seleccionan y se informa configuración incompleta. La selección se revalida en la transacción de reserva. Los umbrales no prohíben reservas clínicas locales.

Orden de locks: transferencia (cuando corresponde), institución con FOR NO KEY UPDATE, filas globales en orden fijo de grupos con FOR SHARE, unidades ordenadas por ID con FOR UPDATE. La fila institucional serializa personalizaciones y reservas del proveedor, incluso cuando aún no existe una personalización. Se corrigió un deadlock detectado por la regresión clínica/logística: FOR UPDATE sobre institución bloqueaba KEY SHARE de claves foráneas clínicas; NO KEY UPDATE conserva la exclusión requerida y es compatible con esas verificaciones.

Una actualización humana puede elevar el umbral por encima del stock remanente después de una reserva ya confirmada; genera déficit y alerta, no revierte retroactivamente la reserva. La carrera se interpreta según el orden serial efectivo: actualización primero implica revalidar el nuevo umbral y rechazar si es insuficiente; reserva primero utiliza y audita el umbral anterior. No se promete stock siempre superior a una configuración elevada posteriormente.

### Contrato API

- GET /institutions/{code}/thresholds: ocho resoluciones, cada una con blood_group, component, effective_threshold, threshold_source y configured.
- PUT /institutions/{code}/thresholds/{group}: JSON mínimo {"minimum_stock":0}; entero estricto no negativo. Devuelve la resolución efectiva.
- DELETE /institutions/{code}/thresholds/{group}: elimina únicamente la personalización y devuelve GLOBAL o configuración incompleta.
- GET /inventory?institution_code=...: inventario del custodio con política efectiva por grupo de glóbulos rojos.
- GET /alerts/stock?institution_code=... y /recommendations/weekly?institution_code=...: política e inventario locales.

GET/PUT/DELETE exitosos devuelven HTTP 200; establecimiento inexistente 404; grupo o valor inválido 422. El rechazo de reserva logística por configuración incompleta se informa como 409. Swagger/OpenAPI documentan grupos y payload. Autenticación/autorización de usuarios no está implementada y sería obligatoria en producción; API exclusivamente local.

Los eventos source=thresholds guardan institución, grupo, override anterior/nuevo, valores efectivos y orígenes anterior/nuevo en audit_events.logistics; occurred_at registra fecha/hora. No representan una transición sanguínea: unit_id es nulo y new_state es auxiliar por compatibilidad con el esquema existente. El evento se confirma junto con el cambio. Repeticiones sin cambio no crean eventos adicionales. Las reservas logísticas guardan el snapshot de políticas utilizadas en la auditoría de cada unidad. Se preservan los eventos históricos.

### Evidencias ejecutadas

tests/test_institutional_thresholds.py: 14 casos nuevos, incluidos validación HTTP y DB, herencia, cero explícito, eliminación, alertas/recomendaciones, bloqueo conservador por configuración ausente, reserva clínica legítima y auditoría. La prueba test_concurrent_threshold_update_and_logistic_reservation usa conexiones independientes, Barrier y pg_locks para comprobar que ambos trabajadores están bloqueados antes de liberar el proveedor; verifica los resultados seriales admisibles sin reservas parciales.

Resultado final completo: 164 aprobadas, cero fallidas/omitidas, 6,52 segundos; Ruff, pip check y git diff --check PASS. Incluye CA1–CA7, 64 combinaciones ABO/Rh, ocho escenarios A–H y demostración 30/12/18 sin personalizaciones (herencia GLOBAL). Una advertencia externa de deprecación Starlette/AnyIO.

Upgrade/downgrade/upgrade comprobado en esquema temporal hemoflow_test; ocho umbrales globales y datos oficiales preservados. Migración pública en pruebas y desarrollo aplicada solo después de aprobar la suite. Ambas bases quedaron en 0004; cero filas institucionales creadas automáticamente. Conteos y hashes de contenido de las tablas existentes, excluyendo la actualización esperada de alembic_version, coinciden antes/después. Esquema temporal eliminado.

Ejemplo real de desarrollo: establecimiento 999003, O+, umbral efectivo 25, origen GLOBAL. Ejemplo probado de personalización ficticia: SRC-B/O+ con global 10 pasa a INSTITUTIONAL 0 y vuelve a GLOBAL 10 al eliminarla. No se configuraron personalizaciones de demostración en desarrollo.

## Auditoría

Migración 0003: metadatos JSONB `audit_events.logistics` y unidad nullable para operaciones de transferencia completas. Preserva eventos históricos. Incluye transferencia, origen, destino, operación, estados logísticos y correlación; `occurred_at` registra hora. Eventos explícitos: create, reserve (por unidad), dispatch, receive (por unidad), cancel, expire. Cada evento se confirma junto con su operación. Los estados sanguíneos de eventos sin unidad son auxiliares; los estados logísticos válidos están en JSONB. La recepción mantiene también el evento sanguíneo existente.

La prueba `test_logistics_audit_failure_rolls_back_reservation` utiliza una restricción PostgreSQL transaccional que falla al auditar la segunda unidad: verifica rollback de la primera asignación, de las relaciones y de la auditoría. No utiliza mocks. El downgrade de 0003 aborta si eliminaría eventos sin unidad.

## Evidencias reproducibles

Ejecutar `./.venv/Scripts/python.exe -m pytest -q -s tests/test_gate5a_traceability.py tests/test_gate5a_network_demo.py tests/test_gate5a_concurrency.py`.

| Escenario | Prueba (archivo test_gate5a_concurrency.py) | Resultado |
|---|---|---|
| A | test_concurrent_clinical_and_network_reservation | PASS |
| B | test_concurrent_network_reservations_single_unit | PASS |
| C | test_concurrent_network_reservations_preserve_safety_stock | PASS |
| D | test_concurrent_network_reservations_are_atomic | PASS |
| E | test_concurrent_network_receipt_is_idempotent | PASS |
| F | test_concurrent_network_cancel_and_dispatch | PASS |
| G | test_concurrent_network_expiration_and_dispatch | PASS |
| H | test_concurrent_maintenance_preserves_in_transit_units | PASS |

Recepción repetida: el servicio rechaza el estado RECIBIDA mediante ValueError; la API lo transforma en HTTP 409, sin nueva custodia ni eventos. No devuelve nuevamente HTTP 200.

Demostración real: inicio A=12/B=20/C=18; rechazo local 30/12/18; traslado A=12/B=10/C=10; recepción A=30/B=10/C=10; reserva clínica final A=30 reservadas/B=10 disponibles/C=10 disponibles. Siempre 50 unidades. La solicitud inicial conserva su rechazo idempotente. Auditoría: 2 creaciones, 18 reservas logísticas, 2 despachos, 18 recepciones logísticas, 18 eventos sanguíneos de recepción y 30 reservas clínicas.

## Tabla semanal histórica D3, sustituida por D4.1

La tabla siguiente se conserva como evidencia histórica del cálculo incorrecto por conteo de solicitudes. Los valores vigentes suman cantidades y están en GATE5A_D4_AUDIT.md: A+=145, A-=16, AB+=37, AB-=9, B+=40, B-=59, O+=74 y O-=37 unidades recomendadas. No utilizar los valores históricos para decisiones.

Recalculada tras importar el paquete en hemoflow_test, sin ejecutar JSONL. Política conservadora: excluye vencimientos durante siete días. Extrapolación de un único día, no predicción estadística validada. Entradas confirmadas: cero.

| Grupo | Demanda proyectada | Inventario utilizable | Seguridad | Recomendación |
|---|---:|---:|---:|---:|
| A+ | 77 | 22 | 20 | 75 |
| A- | 14 | 6 | 8 | 16 |
| AB+ | 21 | 2 | 4 | 23 |
| AB- | 7 | 0 | 2 | 9 |
| B+ | 21 | 5 | 10 | 26 |
| B- | 21 | 1 | 4 | 24 |
| O+ | 63 | 28 | 25 | 60 |
| O- | 21 | 8 | 10 | 23 |

Reconciliación ejecutada: 200 unidades, 80 donantes, 1 establecimiento, 8 umbrales, 398 entradas N231, 40 líneas JSONL, cero solicitudes ejecutadas. Segunda importación: establecimiento sin cambios y cero unidades nuevas.

## Integración y limitaciones

Alertas de stock y recomendaciones aceptan `institution_code`; omitirlo conserva la vista agregada de red. Ambas excluyen unidades reservadas/en tránsito. Datos ficticios, sin validación clínica, normativa, transporte, cadena de frío ni autenticación. API exclusivamente local.

Validación D3 ejecutada: 121 pruebas aprobadas, cero fallidas/omitidas, Ruff y pip check PASS. Advertencia externa de deprecación Starlette/AnyIO. La suite no acredita todas las combinaciones de errores ni producción clínica. Defecto corregido previamente: selección clínica sin filtro por custodio. Defectos D3: ausencia de eventos logísticos explícitos y ausencia de filtro institucional analítico.

Extensión propia del prototipo, separada del núcleo oficial. Permite listar instituciones, consultar disponibilidad compatible y gestionar transferencias logísticas con estados independientes de la sangre.

La política de protección es conservadora: `transferible = max(0, disponible - umbral)`. Sin umbral no se transfieren unidades. Las unidades reservadas para traslado dejan de estar disponibles para otras reservas.

Endpoints: `GET /network/institutions`, `GET /network/availability`, `POST /network/transfers`, `GET /network/transfers/{id}` y acciones `reserve`, `dispatch`, `receive` y `cancel`.

La recepción actualiza la custodia y descarta unidades vencidas durante el traslado; la cancelación libera las no vencidas y descarta las vencidas. La expiración automática y el escenario demostrativo completo 30/12/18 quedan fuera de este MVP. No existe integración hospitalaria real, autenticación ni gestión de transporte o cadena de frío.
