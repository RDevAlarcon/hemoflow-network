# Gate 4 — Auditoría técnica

## Concurrencia

Pruebas reales en PostgreSQL (`hemoflow_test`) con conexiones independientes:

- 10 request_id distintos contra una unidad: 1 reserva, 9 rechazos.
- 10 reenvíos concurrentes del mismo request_id equivalente: 1 reserva y un único evento de auditoría.
- Mismo request_id con payload diferente: una operación prevalece y la otra recibe conflicto.
- Defensa 30 O- con 12 disponibles: rechazo atómico, disponibilidad 12, déficit 18, reservas 0.

Se usa `pg_advisory_xact_lock(hashtextextended(request_id, 0))` para serializar el request_id dentro de la transacción, además de `FOR UPDATE` sobre unidades.

## Auditoría

Reserva, transfusión, descarte manual y mantenimiento registran eventos persistentes. Las consultas de lectura no escriben inventario. El sistema no implementa inmutabilidad criptográfica ni autenticación de usuarios.

## U-1091

La evidencia disponible mostró que U-1091 estaba `reservada` sin una fila asociada de solicitud. No fue posible reconstruir una solicitud original. La reserva correspondía a una prueba API temporal de Gate 2B y fue restaurada a `disponible` mediante una limpieza exacta; no se eliminaron eventos históricos. La prevención actual incluye pruebas destructivas aisladas en `hemoflow_test` y la protección de fixtures por `current_database() == 'hemoflow_test'`.

## Importación

Primera ejecución en pruebas: 200 unidades, 80 donantes, 1 establecimiento, 8 umbrales y 398 catálogos. Segunda ejecución: 200/80 duplicados, sin nuevos registros. Las 40 solicitudes JSONL solo se cuentan como entradas analíticas y no se ejecutan.

## Rendimiento local

30 ciclos de alertas, donantes y recomendaciones: mediana 4.633 ms, p95 9.553 ms, total 193.807 ms. Estas cifras son locales y no representan capacidad productiva certificada.

## Seguridad focalizada

Las consultas SQL usan parámetros; las conexiones y API se limitan a localhost; el rol `hemoflow_app` no es superusuario; secretos reales quedan fuera de Git. La API no tiene autenticación y no debe exponerse a Internet ni utilizarse como sistema clínico productivo.

