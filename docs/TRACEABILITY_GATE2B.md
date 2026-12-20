# Trazabilidad Gate 2B

| Requisito | Implementación | Evidencia | Estado |
|---|---|---|---|
| R1 | `app/domain/rules.py` | CA4 y pruebas de vencimiento | Implementado/probado |
| R2 | `transition`, mantenimiento y endpoints | `test_state_machine_gate2b.py` | Implementado/probado |
| R3 | `compatible` | 64 casos parametrizados | Implementado/probado |
| R4 | `priority` y selección transaccional | CA1, CA2 y prueba real | Implementado/probado |
| R5 | descarte previo a reserva | CA6 real en `hemoflow_test` | Implementado/probado |
| R6 | fingerprint, unicidad y `FOR UPDATE` | idempotencia, conflicto y concurrencia real | Implementado/probado |
| R7 | alertas de stock/vencimiento | no implementado | Pendiente Gate 3 |
| R8 | donantes elegibles | no implementado | Pendiente Gate 3 |
| CA1 | selección U-102 | prueba independiente y prueba real | Probado |
| CA2 | selección U-302 y protección O- | prueba independiente | Probado |
| CA3 | rechazo A- incompatible | prueba independiente | Probado |
| CA4 | vencimientos exactos | prueba independiente | Parcial: alertas Gate 3 |
| CA5 | idempotencia | `tests/test_gate2c_integration.py::test_ca5_repeated_request_creates_one_reservation` | Probado |
| CA6 | descarte persistente | `tests/test_gate2c_integration.py::test_ca6_expired_unit_is_rejected_and_discard_persists` | Probado |
| CA7 | donantes | no implementado | Pendiente Gate 3 |

## Gate 2C

- Límites 23:59:59, 24 h y 25 h: `test_reservation_time_boundaries`.
- Reserva vencida: `test_expired_reservation_is_discarded`.
- Reserva histórica sin fecha: `test_historical_reservation_without_date_is_not_released`.
- Suite final: 93 pruebas aprobadas; Ruff y `pip check` aprobados.

