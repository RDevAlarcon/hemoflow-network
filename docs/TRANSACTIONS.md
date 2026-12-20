# Diseño transaccional para Gate 2

- `request_id` tendrá restricción única y la huella funcional excluirá `fecha_hora` de reenvío.
- El mismo `request_id` con huella distinta devolverá HTTP 409.
- Las unidades candidatas se seleccionarán en orden determinista (`expiration_date`, `unit_id`) con `SELECT FOR UPDATE`.
- La disponibilidad insuficiente rechazará toda la solicitud; no habrá reservas parciales.
- La limpieza de vencidas ocurrirá en una transacción independiente y confirmable antes de evaluar la reserva, por lo que persistirá aunque la solicitud sea rechazada.
- Reservas históricas pueden tener `reservation_at=NULL` y `reservation_date_known=false`; no se liberarán automáticamente.

