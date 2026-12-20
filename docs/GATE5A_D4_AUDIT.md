# Gate 5A-D4 y D4.1: auditoría y correcciones

## Cierre final D4.2

**PASS técnico**: ejecución nueva de la suite completa con 196 aprobadas, cero fallidas/omitidas, 9,07 s. Las cinco regresiones originales permanecen intactas y aprobadas; se conservan las 27 pruebas adicionales de D4.1. R1–R8, CA1–CA7, bonus de auditoría/concurrencia/recomendaciones, escenario 30/12/18 y umbrales jerárquicos cuentan con evidencia reproducible. Ruff, pip check, diff check y fsck satisfactorios; Alembic 0004 en ambas bases, PostgreSQL healthy, tres rutas de salud/documentación HTTP 200.

Se contrastó de nuevo la tabla v2.0 con la suma independiente de cantidades oficiales, sus ocho umbrales y las unidades disponibles utilizables hasta el horizonte: 35 solicitudes únicas, 58 unidades, cinco reintentos y cero conflictos. Reconciliación: 200 unidades, 80 donantes, un establecimiento, ocho umbrales, 398 catálogos y 40 líneas JSONL; cero solicitudes oficiales ejecutadas en desarrollo. Los doce archivos extraídos coinciden con el ZIP original intacto.

Revisión previa al commit: 110 objetos, 69 archivos publicables y contenido del índice, cero coincidencias de credenciales antiguas/actuales ni marcadores de claves/tokens revisados. Exclusiones verificadas de .env, ZIP, datos oficiales, respaldos, DPAPI, manifiestos privados, entornos y cachés. No se accedió a cuarentena ni se modificaron credenciales/ACL. La revisión del índice y del historial se repite después del commit local autorizado; no se realiza publicación remota.

El cierre es técnico y limitado al prototipo: sin validación clínica, sin autenticación/autorización de usuarios, con regularización histórica pendiente donde faltan fechas, respaldos verificados solo estructuralmente y recomendaciones deterministas de información limitada. No se afirma certificación, capacidad productiva ni restauración real. El resto del documento conserva el historial de defectos y sus correcciones, no fallos actuales.

## Estado vigente D4.1: PASS de las correcciones

Se preservaron intactas las cinco regresiones originales. Ejecución específica: cinco regresiones y 27 casos nuevos, **32 aprobados**, 3,78 segundos. Suite completa: **196 aprobadas, cero fallidas/omitidas**, 8,90 segundos. Ruff, pip check y git diff --check PASS; PostgreSQL healthy, API /health HTTP 200 y ambas bases en 0004_institutional_thresholds. No se requirió migración adicional. No se creó commit, fetch ni push; el cierre formal queda pendiente de la autorización correspondiente.

La reanudación conservó los cambios existentes, sin recrear implementaciones. No quedaron procesos Python de la actividad anterior, conexiones de HemoFlow ni esquemas temporales residuales. La validación nueva ejecutó todo en un esquema temporal de hemoflow_test y lo eliminó; preservó los conteos públicos y el hash del contenido de los 85 donantes preexistentes.

### Causas y correcciones

| Defecto de D4 | Causa raíz | Corrección D4.1 |
|---|---|---|
| Transfusión vencida | Endpoint solo verificaba estado | services/transfusions.py bloquea unidad y reserva; usa fecha e instante explícitos y la regla is_expired; descarta y audita antes del rechazo 409 |
| Reserva de 24 horas o más | No se consultaban reserved_at/released_at | Valida vigencia; libera unidad vigente y reserva, o descarta vencida, con auditoría confirmada antes de 409 |
| Alerta en fecha exacta | Comparación days<0 | Reutiliza is_expired: referencia igual o posterior implica expired; ventanas 3/1 preservadas |
| Descarte sin auditoría | UPDATE directo en reserve | services/state_changes.py confirma descarte y evento juntos, en fase de limpieza independiente; después se recupera lock e idempotencia antes de asignar |
| Solicitudes contadas como unidades | Counter por registro | Suma quantity; deduplica request_id con la misma huella funcional del núcleo, excluyendo metadata temporal |

Los rechazos HTTP no revierten los descartes/liberaciones ya confirmados. Los fallos de auditoría revierten su cambio de estado asociado y no crean transfusiones ni auditorías ficticias. No se inventan fechas históricas: si la vigencia es desconocida, la reserva vigente de la unidad se conserva y la transfusión se rechaza hasta regularización explícita. Una unidad vencida se descarta aunque su reserva tenga fecha desconocida.

### Límites, concurrencia y rollback

tests/test_gate5a_d41_corrections.py añade 27 casos: fechas antes/igual/después del vencimiento; 23:59:59, 24:00:00 y 25 horas; vencimiento simultáneo de unidad/reserva; reserva histórica; ventanas de los tres componentes sin clasificación doble; duplicados, conflictos, segmentación e historial vacío de demanda.

Carreras PostgreSQL reales con conexiones independientes, Barrier y timeout: doble transfusión, transfusión/mantenimiento de reserva caducada, transfusión/descarte por vencimiento y transfusión/descarte manual. Una sola transición efectiva y su auditoría, sin doble transfusión ni liberación de estados terminales. Orden: unidad por ID antes de reserva; consultas iniciales a solicitudes/reservas no introducen un lock inverso. El mantenimiento y descarte utilizan el mismo orden. La fila institucional conserva NO KEY UPDATE en logística.

Fallos controlados mediante restricciones PostgreSQL: auditoría de descarte fallida deja unidad y auditoría sin cambios; una repetición posterior genera exactamente un evento; auditoría de transfusión fallida revierte la transición y no crea registro de transfusión; un fallo posterior de asignación no deshace el descarte y su auditoría confirmados en la fase anterior. Las cinco pruebas originales no fueron relajadas. Una aserción nueva se acotó al identificador de unidad y transición reservada→disponible para no contar eventos logísticos auxiliares sin unidad como liberaciones clínicas.

### Tabla semanal corregida, 2026-12-16

Política v2.0: 40 líneas originales, 35 solicitudes válidas únicas, cinco reintentos equivalentes, cero conflictos y cero observaciones inválidas. Demanda observada total: 58 unidades. Un conflicto posterior del mismo request_id no agrega demanda; se informa en conflicting_retries. La primera solicitud funcional válida prevalece, como en idempotencia clínica. Primero se deduplica globalmente y después se segmenta por institución, grupo y componente.

Los datos representan una fecha observada. Proyección=unidades solicitadas×7, escenario determinista de información limitada; no predicción estadística ni clínica validada. Entradas confirmadas utilizables=0, sin inferir donaciones o traslados futuros. Unidades que vencen dentro del horizonte siguen excluidas de inventario utilizable.

| Grupo | Unidades observadas | Proyección anterior incorrecta | Proyección corregida | Inventario utilizable | Seguridad | Recomendación anterior | Recomendación corregida |
|---|---:|---:|---:|---:|---:|---:|---:|
| A+ | 21 | 77 | 147 | 22 | 20 | 75 | 145 |
| A- | 2 | 14 | 14 | 6 | 8 | 16 | 16 |
| AB+ | 5 | 21 | 35 | 2 | 4 | 23 | 37 |
| AB- | 1 | 7 | 7 | 0 | 2 | 9 | 9 |
| B+ | 5 | 21 | 35 | 5 | 10 | 26 | 40 |
| B- | 8 | 21 | 56 | 1 | 4 | 24 | 59 |
| O+ | 11 | 63 | 77 | 28 | 25 | 60 | 74 |
| O- | 5 | 21 | 35 | 8 | 10 | 23 | 37 |

Fórmula: max(0, proyección + umbral efectivo - inventario utilizable - entradas confirmadas utilizables). Sin configuración aplicable, no se inventa umbral ni recomendación. Sin historial, proyección cero y recomendación conservadora por déficit actual. Las consultas no ejecutan solicitudes JSONL ni cambian inventario.

### Matriz actualizada de evidencia

R1–R8 y CA1–CA7: pruebas existentes y regresiones adicionales aprobadas dentro de 196 casos. Escenario 30/12/18, 64 combinaciones ABO/Rh, ocho carreras A–H y umbrales jerárquicos siguen aprobados. Los tres bonus cuentan con evidencia en el alcance del prototipo: auditoría atómica, concurrencia PostgreSQL y recomendación semanal determinista corregida. No se afirma ausencia universal de deadlocks ni validación para producción.

Reconciliación de solo lectura: 200 unidades, 80 donantes, ocho umbrales y 398 catálogos en desarrollo; 35 solicitudes únicas analizadas, ninguna ejecutada automáticamente. Cero solicitudes/transferencias demostrativas en desarrollo. Doce archivos oficiales y SHA-256 del ZIP intactos. Sin nuevos esquemas residuales y SinglePlanet detenido. No se modificaron credenciales, ACL, cuarentena ni compatibilidad sanguínea.

## Registro histórico de D4 (antes de las correcciones)

Estado histórico D4: PARTIAL. En esa auditoría no se autorizó técnicamente el commit de cierre mientras persistieran los cinco fallos comprobados. Su evidencia se conserva debajo; el estado posterior de las correcciones se documenta arriba.

## Reproducción

Ejecutar `./.venv/Scripts/python.exe scripts/validate_rotation.py`. El verificador crea un esquema temporal dentro de hemoflow_test, comprueba identidad efectiva, ejecuta la suite y elimina únicamente su esquema. Los datos públicos de ambas bases y los 85 donantes preexistentes se comparan antes/después. No ejecutar las fixtures directamente sobre desarrollo.

La suite de referencia de 164 pruebas pasó completa. Las cinco comprobaciones adicionales se ejecutaron con PostgreSQL real y solicitudes HTTP mediante TestClient contra conexiones independientes del esquema aislado; se conservaron como tests/test_gate5a_final_audit.py. Ninguna es skip ni xfail. Los resultados favorables anteriores no acreditaban estos casos.

Ejecución final de la suite ampliada: **164 aprobadas, cinco fallidas, cero omitidas, 7,42 segundos**. Ruff y pip check PASS, git diff --check sin errores, git fsck --full --strict PASS. Una advertencia externa de deprecación Starlette/AnyIO. El esquema temporal se eliminó y los conteos públicos de desarrollo/pruebas y el hash del contenido de sus 85 donantes preexistentes quedaron preservados.

Escaneo final: 110 objetos Git y 66 archivos versionables actuales inspeccionados, cero coincidencias de contraseñas antiguas/actuales (incluidas variantes URL/Base64), cero archivos sensibles prohibidos versionados y cero referencias a almacenes externos contaminados. Se verificaron exclusiones de .env, ZIP, datos oficiales, DPAPI, manifiestos privados, dumps y cachés. No se afirma ausencia universal de toda clase de secreto desconocido.

N231: 398 entradas y etiquetas coinciden exactamente con las cuatro listas oficiales locales; se verificaron las referencias de región/comuna/servicio del establecimiento y tipos de identificador de las solicitudes. Los doce archivos extraídos coinciden por hash con el ZIP original; el SHA-256 del ZIP sigue siendo el esperado. Los códigos DEIS del desafío son ficticios; este uso de catálogos no demuestra cumplimiento normativo sanitario completo.

Infraestructura: PostgreSQL principal healthy, ambas bases en 0004_institutional_thresholds, HTTP /health=200, cero transferencias demostrativas en desarrollo y ambos PostgreSQL SinglePlanet detenidos. HEAD permanece 1f37ec39a4c53dd4f57f2b7239cf889ce9f5a5a9, siete commits. Sin commit de cierre, fetch ni push; working tree preservado con cambios pendientes.

## Bloqueos demostrados

| Caso | Esperado | Observado | Prueba |
|---|---|---|---|
| Unidad en fecha exacta de vencimiento, reserva clínica existente | Rechazo y descarte persistente | HTTP 200, unidad transfundida | test_final_audit_rejects_transfusion_of_expired_unit |
| Reserva clínica de más de 24 horas | Rechazo sin transfusión | HTTP 200, unidad transfundida | test_final_audit_rejects_transfusion_of_expired_reservation |
| Alerta en fecha exacta de vencimiento | expired | expiry | test_final_audit_exact_expiration_date_is_expired_alert |
| Descarte al rechazar reserva por vencimiento | Un evento de cambio de estado confirmado | Descarte persistido pero cero eventos | test_final_audit_rejected_reservation_discard_has_state_audit |
| Demanda semanal en unidades | Sumar cantidad de solicitudes válidas deduplicadas | Cuenta registros de solicitud | test_final_audit_weekly_demand_sums_requested_units |

Causas localizadas: main.transfuse solo consulta estado; core.reserve descarta mediante UPDATE sin INSERT de auditoría; alerts.expiry_alerts clasifica vencido con days<0 en vez del límite aprobado; recommendations.weekly_recommendations usa Counter de grupos sin sumar cantidad. No se modificaron las expectativas oficiales ni se implementaron correcciones en este gate de auditoría.

Ejemplo reproducido con archivos oficiales: A+ suma 21 unidades solicitadas deduplicadas. La extrapolación diaria por siete utilizada por la política implicaría 147 unidades, pero el servicio devuelve 77 (once solicitudes por siete). O+ suma once unidades y correspondería a 77 frente a 63 observadas. Corregir esta dimensionalidad no convierte la extrapolación en una predicción estadística validada.

## Matriz de cierre

| Requisito | Estado de auditoría |
|---|---|
| R1: vida útil | Probado por suite de referencia |
| R2: estados y reservas | PARTIAL: transfusión de reserva expirada aceptada |
| R3: ABO/Rh | 64 combinaciones aprobadas |
| R4: prioridades y FEFO | Casos existentes aprobados |
| R5: vencimiento | PARTIAL: transfusión de unidad vencida aceptada |
| R6: idempotencia/concurrencia clínica | Escenarios existentes aprobados; no constituye prueba de ausencia universal de deadlocks |
| R7: alertas | PARTIAL: clasificación errónea en la fecha exacta de vencimiento |
| R8: elegibilidad simplificada | Pruebas existentes aprobadas |
| CA1–CA7 | Suite de referencia aprobada; no sustituye casos adicionales de seguridad temporal |
| Bonus 1: auditoría de cambios | PARTIAL: falta evento de descarte ejecutado por reserva |
| Bonus 2: concurrencia | Pruebas PostgreSQL existentes aprobadas |
| Bonus 3: recomendación semanal | PARTIAL: solicitudes contadas como unidades |
| Extensión 30/12/18 | Prueba completa existente aprobada, 50 unidades conservadas |
| Umbrales institucionales | Pruebas de jerarquía, cero y carrera existentes aprobadas |

## Arquitectura y límites

La extensión sigue siendo un módulo del monolito PostgreSQL/FastAPI. Custodia física por institución, estados logísticos separados, reservas todo o nada, locks PostgreSQL y snapshots de políticas en auditoría. Transferencias independientes, sin atomicidad global entre proveedores. Los umbrales institucionales prevalecen sobre ocho globales oficiales sin copias automáticas.

Las consultas analíticas excluyen unidades reservadas/en tránsito. Autenticación de usuarios, cadena de frío, transporte físico y validación clínica/normativa están fuera del prototipo. No hay certificación ni garantía productiva. La corrección previa NO KEY UPDATE se conserva; la auditoría D4 no acredita garantías temporales que las nuevas pruebas contradicen.

Seguridad y portabilidad se documentan en PORTABILITY.md y CREDENTIAL_ROTATION.md. Las credenciales activas no se incorporan a Git, la configuración es privada y las bases tienen roles separados. El historial saneado conserva siete commits; el octavo commit de cierre queda condicionado a resolver los bloqueos y repetir verificaciones. No se debe crear un commit vacío o presentar working tree limpio descartando cambios.
