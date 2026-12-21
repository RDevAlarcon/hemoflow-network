# Matriz de evaluación vigente

Resultado de referencia: Gate 6.2.1, 355 pruebas aprobadas, cero fallidas/omitidas; instalación independiente y PostgreSQL real. Esta matriz resume evidencias existentes, no una nueva ejecución en el gate documental.

| Obligatorio | Implementación | Prueba/evidencia |
|---|---|---|
| R1 · Vencimiento | [reglas](../app/domain/rules.py) | [test_rules](../tests/test_rules.py), [CA4](../tests/test_gate3_official.py) |
| R2 · Estados | [estados](STATE_MACHINE.md), [transfusiones](../app/services/transfusions.py) | [transiciones](../tests/test_state_machine_gate2b.py), [límites](../tests/test_gate2c_integration.py) |
| R3 · ABO/Rh | [compatible](../app/domain/rules.py) | [64 combinaciones independientes](../tests/test_acceptance_gate2b.py) |
| R4 · Grupo idéntico, protección O− y FEFO | [core](../app/services/core.py) | [CA1–CA3](../tests/test_acceptance_gate2b.py), [FEFO real](../tests/test_interactive_demo.py) |
| R5 · Vencidas no utilizables | [mantenimiento](../app/services/maintenance.py), [transfusión](../app/services/transfusions.py) | [CA6](../tests/test_gate2c_integration.py), [regresiones D4.1](../tests/test_gate5a_d41_corrections.py) |
| R6 · Idempotencia | [core](../app/services/core.py) | [CA5](../tests/test_gate2c_integration.py), [solicitudes concurrentes](../tests/test_gate4_concurrency.py) |
| R7 · Alertas | [alerts](../app/services/alerts.py) | [umbrales, vigencia y estados](../tests/test_gate3.py), [regresiones](../tests/test_gate5a_d41_corrections.py) |
| R8 · Elegibilidad | [eligible_donors](../app/services/alerts.py) | [90 días, diferimiento y orden](../tests/test_gate3.py), [CA7](../tests/test_gate3_official.py) |

| Aceptación | Expectativa oficial | Archivo y prueba |
|---|---|---|
| CA1 | U-102 antes de U-101 | [test_acceptance_gate2b](../tests/test_acceptance_gate2b.py), test_ca1_vencimiento_determinista |
| CA2 | U-302 preservando O− | [test_acceptance_gate2b](../tests/test_acceptance_gate2b.py), test_ca2_protege_o_negativo |
| CA3 | A− rechazado ante incompatibles | [test_acceptance_gate2b](../tests/test_acceptance_gate2b.py), test_ca3_incompatibilidad |
| CA4 | Extracciones 05-11 y 12-12-2026; vencen 17-12; alertan el 16-12 | [test_ca4_official_dates_and_alert_windows](../tests/test_gate3_official.py), [ventanas](../tests/test_gate3.py) |
| CA5 | Un solo efecto ante request_id repetido | [test_ca5_repeated_request_creates_one_reservation](../tests/test_gate2c_integration.py) |
| CA6 | Rechazo de vencida y descarte persistente | [test_ca6_expired_unit_is_rejected_and_discard_persists](../tests/test_gate2c_integration.py) |
| CA7 | D10 elegible y D11 no elegible con condiciones oficiales | [test_ca7_official_donors](../tests/test_gate3_official.py), [servicio de elegibilidad](../tests/test_gate3.py) |

## Bonificaciones del desafío

| Bonus | Evidencia |
|---|---|
| Auditoría de cambios efectivos, con rollback | [test_gate5a_traceability](../tests/test_gate5a_traceability.py), [transacciones](TRANSACTIONS.md) |
| Concurrencia PostgreSQL real | [Gate 4](../tests/test_gate4_concurrency.py), [resiliencia](../tests/test_gate4b_resilience.py), [escenarios A–H](../tests/test_gate5a_concurrency.py) |
| Planificación semanal explicable | [test_gate3](../tests/test_gate3.py), [cantidades deduplicadas y regresiones](../tests/test_gate5a_d41_corrections.py) |

La planificación oficial extrapola un historial limitado y utiliza umbrales como seguridad; no es el experimento predictivo sintético ni una predicción clínica validada.

## Catálogos N231

Se importan 398 entradas con identidad de catálogo/código/etiqueta desde archivos entregados. La reconciliación contrasta referencias de región, comuna, servicio de salud y tipo de identificador del escenario. [Importador](../app/importers/official.py), [idempotencia institucional](../tests/test_gate5a_traceability.py) y [evidencia reconciliada](GATE6_2_REPRODUCIBILITY.md). No se afirma validación universal de códigos externos, integración en vivo, cumplimiento clínico integral o certificación normativa.

## Extensiones propias

- Red y custodia: [30/12/18](../tests/test_gate5a_network_demo.py), [auditoría logística](../tests/test_gate5a_traceability.py).
- Umbrales jerárquicos: [test_institutional_thresholds](../tests/test_institutional_thresholds.py); cero válido, global como fallback y carrera de actualización/reserva.
- Interfaz/demo: [test_dashboard](../tests/test_dashboard.py), [test_interactive_demo](../tests/test_interactive_demo.py), [portabilidad y estado vacío](../tests/test_reproducibility.py).
- Intelligence: [dataset](../tests/test_intelligence_synthetic.py), [evaluación temporal](../tests/test_intelligence_training.py), [API experimental](../tests/test_intelligence_api.py).

Los [informes históricos](TRACEABILITY_GATE2B.md) conservan las cifras y estados de cada etapa; se interpretan junto al cierre actual. No se sustituyen evidencias por certificación clínica.
