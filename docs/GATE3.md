# Gate 3 — Alertas, donantes y abastecimiento

## Servicios

- `GET /alerts/expiry?reference=2026-12-16`: alertas de vencimiento, separando vencidas y próximas a vencer.
- `GET /alerts/stock?reference=2026-12-16`: déficit estricto bajo umbral oficial.
- `GET /donors/{group}/eligible?reference=2026-12-16`: donantes elegibles por grupo.
- `GET /recommendations/weekly?reference=2026-12-16`: baseline determinista semanal.

Las consultas son de solo lectura y no modifican inventario.

## Método de recomendación

Se deduplican solicitudes JSONL por contenido funcional, sin ejecutarlas. La demanda semanal se extrapola como solicitudes observadas por grupo multiplicadas por siete. El inventario utilizable del horizonte excluye unidades que vencen entre la fecha de evaluación y el final de los siete días. La recomendación es `max(0, demanda proyectada + umbral oficial - inventario utilizable durante el horizonte)`, sin entradas confirmadas. Es una extrapolación conservadora, no una predicción estadística validada: el archivo oficial cubre una sola fecha y no permite inferir estacionalidad.

## Limitaciones

R7/R8 usan las simplificaciones del desafío y no constituyen criterios clínicos. No se envían comunicaciones reales. HemoFlow Intelligence, ML y la red interhospitalaria siguen fuera del alcance.
