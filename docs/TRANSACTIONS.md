# Diseño transaccional para Gate 2

## Implementación D4.1

La reserva adquiere advisory lock por request_id y verifica huella/resultados antes de mutar. La limpieza de vencidas bloquea unidades ordenadas por ID y confirma cada cambio junto con su auditoría en una transacción separada. Después del COMMIT se recupera advisory lock y se relee la idempotencia antes de bloquear/asignar candidatos: no se presupone que el lock sobreviva al commit. Así el descarte persiste incluso si la asignación posterior falla, mientras las reservas parciales se revierten.

Transfusión y mantenimiento: bloqueo de unidad antes de reserva, nunca a la inversa. La fecha de referencia y el instante UTC son entradas inyectables; el adaptador HTTP usa la referencia configurada y suministra el instante actual. is_expired define referencia>=vencimiento. Una reserva de 24 horas o más se libera si la unidad es vigente; si la unidad está vencida se descarta. Ambos casos confirman cambio y auditoría antes de devolver 409. Un fallo de auditoría revierte el cambio asociado y no produce una transfusión inválida. Una fecha histórica desconocida no se inventa ni se libera automáticamente: se mantiene reservada y exige regularización explícita para transfundir.

Las pruebas D4.1 mantienen las cinco regresiones originales y usan fallos de restricciones PostgreSQL, conexiones independientes y barreras. No requieren migración adicional: se reutilizan released_at y audit_events existentes.

- `request_id` tendrá restricción única y la huella funcional excluirá `fecha_hora` de reenvío.
- El mismo `request_id` con huella distinta devolverá HTTP 409.
- Las unidades candidatas se seleccionarán en orden determinista (`expiration_date`, `unit_id`) con `SELECT FOR UPDATE`.
- La disponibilidad insuficiente rechazará toda la solicitud; no habrá reservas parciales.
- La limpieza de vencidas ocurrirá en una transacción independiente y confirmable antes de evaluar la reserva, por lo que persistirá aunque la solicitud sea rechazada.
- Reservas históricas pueden tener `reservation_at=NULL` y `reservation_date_known=false`; no se liberarán automáticamente.

