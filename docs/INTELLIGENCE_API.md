# Gate 5B.3 — integración experimental de solo lectura

Estado técnico: **PASS**. Baseline `moving_28` congelado antes del test, sin nuevo
entrenamiento ni selección. Fórmula pura compartida en baseline.py:
`max(0, 7 * media(units_requested de t-27 a t))`. Predice demanda de t+1..t+7.
El punto de información es el cierre del día t, no su apertura. Horizonte fijo.

Rutas bajo el monolito existente, router independiente; no importan SQLAlchemy,
sesiones clínicas, Pandas, NumPy, sklearn ni Joblib. El motor clínico y las
recomendaciones oficiales no se modifican. No hay migraciones adicionales.
Autenticación y autorización están fuera del alcance oficial; no exponer en Internet.

## Contratos HTTP

Todas las respuestas identifican `experimental: true`, `data_origin: synthetic`,
`model_id: moving_28` y advertencias. Esquemas Pydantic publicados en Swagger.

| GET | Contenido | Códigos |
|---|---|---|
| /intelligence/status | Estado available/unavailable/corrupt, horizonte, historia e instrucciones | 200 incluso si faltan artefactos |
| /intelligence/models | Siete candidatos, MAE/std, resultados train/validación por fold, tiempos, parámetros y selección | 200 / 503 |
| /intelligence/forecast | Parámetros institution_code, blood_group, reference_date; horizon_days opcional, solo 7 | 200 / 404 / 422 / 503 |
| /intelligence/evaluation | Métricas independientes, segmentos por institución/grupo y 2.640 pares predicción/objetivo sintético | 200 / 503 |
| /intelligence/dataset/summary | Totales, resumen por serie e historia diaria; filtros opcionales institution_code/blood_group | 200 / 404 / 422 / 503 |

Los filtros institucionales solo admiten SYN-HOSP-01 a SYN-HOSP-05; ninguna
institución oficial se mezcla. Grupo ABO/Rh validado. Fechas de referencia:
01-01 a 31-12-2025. Los últimos siete días sí permiten inferencia aunque no
dispongan de target observado completo para evaluación. No se devuelve demanda
futura como parte de forecast. Evaluation y summary son evidencia retrospectiva
sintética para dashboard, no features del pronóstico ni datos clínicos reales.
El cliente debe usar el cierre correspondiente y no confundir un gráfico anual
con información disponible al inicio del año.

Historial menor a 28 días consecutivos: HTTP 200 con `status: insufficient_data`,
predicción y media `null`, días reales disponibles y explicación. No se rellena
con ceros ni se toma historia de otras series. En 28-01 existe ya historia para
inferir; los lags de entrenamiento necesitaron hasta 29-01 por su lag máximo 28.
Horizon distinto de 7 y fechas/grupos inválidos: 422. Institución sintética
desconocida: 404. Institución oficial o ruta como identificador: 422.

Ejemplo reproducible:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8030
curl.exe "http://127.0.0.1:8030/intelligence/forecast?institution_code=SYN-HOSP-01&blood_group=O%2D&reference_date=2025-12-24"
```

Campos observados (la respuesta completa incluye advertencias):

```json
{
  "model_id": "moving_28",
  "experimental": true,
  "data_origin": "synthetic",
  "status": "ok",
  "institution_code": "SYN-HOSP-01",
  "blood_group": "O-",
  "component": "RBC",
  "reference_date": "2025-12-24",
  "history_start": "2025-11-27",
  "history_end": "2025-12-24",
  "history_days": 28,
  "historical_mean_daily": 1.5357142857142858,
  "weekly_prediction": 10.75,
  "horizon_days": 7,
  "target_start": "2025-12-25",
  "target_end": "2025-12-31"
}
```

Fracciones son estimaciones de demanda, no una orden de reservar unidades ni
una recomendación clínica. No se fabrican intervalos de confianza o importancias.

## Artefactos, instalación opcional y fallo seguro

La API puede iniciar sin datos sintéticos, modelos ni paquetes ML: el servicio
se construye perezosamente y la inferencia es biblioteca estándar. El estado se
consulta al recibir peticiones; no genera datos, entrena ni carga Joblib.
Ubicaciones predeterminadas: data/synthetic/gate5b1 y data/synthetic/gate5b2.
Todo permanece excluido de Git. Instalación limpia del repositorio:

```powershell
.\.venv\Scripts\python.exe -m app.intelligence.synthetic
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-ml.txt
.\.venv\Scripts\python.exe -m app.intelligence.training
```

Estos comandos son explícitos, no se ejecutan por HTTP ni en arranque. Rechazan
sobrescribir artefactos existentes. Si hay corrupción, conservar evidencia y
reproducir a directorios nuevos para comparar; recuperar únicamente artefactos
locales verificados en las ubicaciones esperadas. No cambiar el ganador ni usar
archivos/modelos externos. Los comandos de reproducción de 5B.2 son un registro
del experimento; este gate no los volvió a ejecutar ni utilizó test para ajustar.

Por petición se relee y calcula SHA-256 de los cuatro archivos del dataset y los
doce del experimento (incluido manifiesto). Se exige el SHA aprobado del CSV,
manifestación de once nombres permitidos sin rutas arbitrarias, seed/config
aprobadas y selección moving_28 congelada. Un snapshot solo reutiliza validación
de lotes/contratos si todos los contenidos siguen idénticos. La corrupción
posterior a una lectura correcta también bloquea inferencia. No se carga ningún
archivo serializado. Faltantes dan unavailable; integridad o selección inválida,
corrupt. Endpoints dependientes devuelven 503 con instrucciones y mensajes seguros,
sin traceback ni rutas privadas. Documentación/OpenAPI continúan funcionando.

SHA-256 ofrece detección de alteración accidental; no es firma/autenticación
criptográfica de la procedencia. No hay protección frente a un administrador
local malicioso que reescriba coherentemente todos los archivos/manifiestos.
Los permisos y validación de fuentes siguen siendo responsabilidad del operador.

## Evidencias de cierre

- 25 nuevas pruebas HTTP/servicio, sin mocks de transacciones; 269 pruebas totales
  aprobadas, cero fallidas/omitidas, 29,92 s, incluyendo PostgreSQL real.
- Cinco GET y /health, /docs, /openapi.json: 200 en servidor localhost real.
- Forecast 10,75 validado HTTP; fórmula compartida contrastada con 2.640
  predicciones congeladas y con historia bruta independiente.
- Casos 1/27/28 días, final del dataset, fechas/grupos/instituciones/horizonte
  inválidos; artefactos ausentes/corruptos y cambio no autorizado del ganador.
- API inicia en TestClient sin artefactos, conserva docs/OpenAPI y devuelve 503
  únicamente para consultas dependientes. La caché detecta corrupción posterior.
- Hashes de archivos de datos y experimento idénticos antes/después de consultas.
- Sin dependencia de sesiones clínicas; todos los endpoints son GET. Conteos
  públicos y donantes preexistentes de ambas DB preservados tras suite completa.
- PostgreSQL healthy, volumen hemoflow_pgdata original, puerto localhost:55430;
  Alembic 0004. SinglePlanet detenido, sin modificaciones.
- Reconciliación oficial 200 unidades, 80 donantes, 1 establecimiento, 8 umbrales,
  398 catálogos, 40 JSONL; ZIP y 12 archivos originales íntegros. JSONL no ejecutado.
- R1–R8, CA1–CA7, 64 combinaciones, tres bonus, cinco regresiones, 30/12/18,
  umbrales y concurrencia/idempotencia sin regresiones.
- Ruff, pip check y diff check PASS; advertencia externa no bloqueante
  Starlette/AnyIO conservada sin actualizar dependencias del backend.

## Límites

Dataset de un solo año/semilla; ningún hospital real. Baseline seleccionado por
MAE temporal frente a Linear/Ridge/RF/HGB, no por superioridad clínica. Test MAE
6,4676, RMSE 10,6283, WAPE 15,073%, Bias −1,8089: subestima en promedio. O negativo
WAPE 20,59%, AB negativo 34,84%. Supervisión humana obligatoria. Las observaciones
rolling de siete días se superponen; no son muestras independientes para intervalos.
Las consultas leen todos los artefactos para validar integridad, coste adecuado
para este prototipo local y no certificado como capacidad productiva. Dataset
summary sin filtros devuelve 14.600 filas; todavía no hay paginación ni dashboard.
No se modifica la recomendación determinista oficial. Gate 5C no iniciado.
