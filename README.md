# HemoFlow Network

Prototipo técnico para UC CHRISTUS AI Build Day, Problema 2: inventario de banco de sangre. Usa datos ficticios y no es un sistema clínico certificado.

## Gate 1

Este gate crea foundations: entorno reproducible, PostgreSQL aislado, migración inicial, API mínima y documentación arquitectónica. Gate 2 permanece bloqueado. Las reglas R1-R8 y CA1-CA7 están planificadas, pero no implementadas ni aprobadas en Gate 1.

## Instalación

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
docker compose up -d postgres
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8030
```

Swagger: `http://127.0.0.1:8030/docs`.

## Verificación

```powershell
.\.venv\Scripts\python.exe -m pip check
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

