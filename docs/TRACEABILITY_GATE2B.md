# Trazabilidad R1–R8 y CA1–CA7

**Documento histórico:** las cifras/estados siguientes describen cada Gate. Para evaluación actual use [TRACEABILITY.md](TRACEABILITY.md) y [EVALUATOR_GUIDE.md](EVALUATOR_GUIDE.md): cierre Gate 6.2.1, 355 pruebas aprobadas y reproducción independiente. Los bloqueos de etapas anteriores no representan el estado vigente.

Gate 5C.4: integración interactiva **pendiente/bloqueada**, sin alterar el estado
de requisitos oficiales previamente aprobados. Infraestructura hemoflow_demo y
rol aislado verificados; cinco historias y 30/12/18 no acreditados en la nueva UI.
La primera ejecución de nuevas fixtures fue bloqueada por identidad/configuración
incorrecta; Pytest expuso un secreto CSRF mediante repr. Se detuvo demo y se
bloqueó su arranque. Ver INTERACTIVE_DEMO.md; no sustituir evidencias anteriores
por afirmaciones de ejecución nueva. No se debilitaron reglas ni se omitieron casos.

## Cierre vigente Gate 5B.3

Suite completa PostgreSQL: **269 aprobadas**, cero fallidas/omitidas, 29,92 s.
La matriz oficial R1–R8/CA1–CA7 inferior conserva su implementación y evidencias;
todos esos casos se reejecutaron sin cambios de expectativas. También pasan las
64 combinaciones, cinco regresiones, concurrencia, idempotencia, tres bonus,
30/12/18 y umbrales institucionales. Reconciliación 200/80/1/8/398/40; datos y
recomendaciones oficiales preservados. Alembic permanece en 0004.

| Extensión propia Intelligence | Implementación | Evidencia real | Estado |
|---|---|---|---|
| Dataset sintético separado, FEFO y balances | synthetic.py | test_intelligence_synthetic.py, 26 casos | Implementado/probado |
| Target, lags, purga y validación temporal | features.py, evaluation.py, training.py | test_intelligence_training.py, 22 casos | Implementado/probado |
| Baseline congelado, inferencia al cierre | baseline.py, inference.py | test_intelligence_api.py; coincidencia con 2.640 predicciones | Implementado/probado |
| Cinco GET y datos para dashboard sin interfaz | api.py, contracts.py | test_intelligence_api.py, 25 casos HTTP/servicio | Implementado/probado |
| Ausencia/corrupción de artefactos y arranque | servicio lazy, SHA-256 por petición | casos absent/corrupt/wrong_selection y caché | Implementado/probado |
| Aislamiento clínico y no alteración de archivos | sin dependencia de sesión clínica ni ML | rutas GET, hashes antes/después, conteos públicos idénticos | Implementado/probado |

48 pruebas Intelligence previas y 25 nuevas conservadas junto con las 196 del
backend. Las métricas son de simulación, no aprobación clínica. La rama de
permutación para un ganador aprendido no se ejecutó porque ganó el baseline.
No se integra al motor determinista oficial ni se inicia Gate 5C. Historial de
gates previos y sus limitaciones se conserva a continuación.

## Cierre vigente Gate 5A-D4.2

Suite ejecutada: 196 aprobadas, cero fallidas/omitidas; cinco regresiones originales y 27 casos nuevos de D4.1 conservados. Estado técnico: implementado/probado dentro del alcance documentado, no certificación clínica ni productiva. Tres bonus: auditoría atómica, concurrencia PostgreSQL y recomendaciones por cantidades deduplicadas. Integración N231 (398 códigos), red 30/12/18 y umbrales jerárquicos probados. Seguridad previa al commit satisfactoria; cierre mediante un único commit local autorizado, sin publicación. Ver GATE5A.md y GATE5A_D4_AUDIT.md para evidencias y límites. Las secciones posteriores conservan registros históricos por gate.

| Requisito | Implementación | Evidencia | Estado |
|---|---|---|---|
| R1 | `app/domain/rules.py` | CA4 y pruebas de vencimiento | Implementado/probado |
| R2 | `transition`, mantenimiento y servicio de transfusión | test_state_machine_gate2b.py; test_gate5a_final_audit.py; test_gate5a_d41_corrections.py | Probado D4.1: caducidad 24 h, liberación y estados terminales |
| R3 | `compatible` | 64 casos parametrizados | Implementado/probado |
| R4 | `priority` y selección transaccional | CA1, CA2 y prueba real | Implementado/probado |
| R5 | descarte previo a reserva y transfusión con auditoría atómica | CA6; test_gate5a_final_audit.py; test_gate5a_d41_corrections.py | Probado D4.1: rechazo, persistencia y rollback |
| R6 | fingerprint, unicidad y `FOR UPDATE` | idempotencia, conflicto y concurrencia real | Implementado/probado |
| R7 | alertas de stock/vencimiento y jerarquía institucional propia | test_gate3.py; test_institutional_thresholds.py; test_gate5a_final_audit.py; test_gate5a_d41_corrections.py | Probado D4.1: vencimiento exacto y ventanas 3/1 |
| R8 | donantes elegibles | tests/test_gate3.py y test_gate3_official.py | Implementado/probado; regresión D3.3 |
| CA1 | selección U-102 | prueba independiente y prueba real | Probado |
| CA2 | selección U-302 y protección O- | prueba independiente | Probado |
| CA3 | rechazo A- incompatible | prueba independiente | Probado |
| CA4 | vencimientos exactos y alertas | tests/test_gate3_official.py::test_ca4_official_dates_and_alert_windows | Probado en regresión D3.3 |
| CA5 | idempotencia | `tests/test_gate2c_integration.py::test_ca5_repeated_request_creates_one_reservation` | Probado |
| CA6 | descarte persistente | `tests/test_gate2c_integration.py::test_ca6_expired_unit_is_rejected_and_discard_persists` | Probado |
| CA7 | donantes oficiales | tests/test_gate3_official.py::test_ca7_official_donors | Probado en regresión D3.3 |

## Extensión propia D3.3

Actualización D4.1: 196 pruebas aprobadas, incluidas las cinco regresiones de D4 sin cambios y 27 casos nuevos. Bonus de auditoría, concurrencia PostgreSQL y recomendación por cantidades deduplicadas: probado en el alcance documentado. R1–R8, CA1–CA7, umbrales y escenario 30/12/18 sin regresiones. Matriz, tabla semanal corregida y causas en GATE5A_D4_AUDIT.md. Aprobación humana y commit de cierre pendientes; no se atribuyen a la IA.

Umbrales institucionales, resolución centralizada, auditoría y concurrencia: app/services/thresholds.py, migración 0004 y tests/test_institutional_thresholds.py (14 casos). Disponibilidad y reservas por grupo donante integradas en network.py; inventario, alertas y recomendaciones conservan separación institucional. Prueba de carrera con Barrier y locks PostgreSQL observados: PASS. Reversión/reaplicación aislada: PASS; ocho umbrales oficiales conservados. Suite completa: 164 aprobadas; R1–R8 y CA1–CA7 sin regresiones. Implementado y probado; aprobación humana de cierre pendiente.

## Gate 2C

- Límites 23:59:59, 24 h y 25 h: `test_reservation_time_boundaries`.
- Reserva vencida: `test_expired_reservation_is_discarded`.
- Reserva histórica sin fecha: `test_historical_reservation_without_date_is_not_released`.
- Suite final: 93 pruebas aprobadas; Ruff y `pip check` aprobados.

## Extensión 5A-D3

R1–R8 y CA1–CA7: regresión completa ejecutada dentro de 121 pruebas aprobadas. Extensión propia interhospitalaria: ocho escenarios A–H en `tests/test_gate5a_concurrency.py`; flujo completo en `tests/test_gate5a_network_demo.py`; rollback PostgreSQL, aislamiento analítico e idempotencia institucional en `tests/test_gate5a_traceability.py`. Resultado automatizado PASS; aprobación humana pendiente. Limitaciones y tabla semanal en GATE5A.md.
# Actualización de cierre Gate 5C

La suite completa conserva R1–R8, CA1–CA7, los bonus de auditoría/concurrencia/planificación y el escenario 30/12/18. Se agregan verificaciones de nomenclatura, día/días, atributos aplicables, confirmaciones HTML exitosas/rechazadas, cantidades reales y navegación contextual. Matriz consolidada y limitaciones: GATE5C.md. Los resultados previos de este documento son evidencia histórica, no el conteo final actual.

Cierre Gate 5C: 349 pruebas aprobadas, cero fallidas/omitidas; Ruff, pip check, diff check y fsck satisfactorios. Tres bases preservadas mediante conteos y hashes. Detalles y limitaciones en docs/GATE5C.md.
