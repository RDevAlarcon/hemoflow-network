# HemoFlow Intelligence — datos sintéticos (Gate 5B.1)

Módulo experimental independiente, sin conexión a las bases clínicas y sin
modificaciones al motor, endpoints, recomendaciones oficiales ni red. Todo es
ficticio: no contiene personas ni información clínica real y no está validado
para uso clínico. No se entrenan modelos en este subgate.

## Ejecución y reproducción

Desde la raíz, con Python 3.13 del entorno existente, sin instalar paquetes:

```powershell
.\.venv\Scripts\python.exe -m app.intelligence.synthetic --seed 42 --start 2025-01-01 --days 365
.\.venv\Scripts\python.exe -m app.intelligence.synthetic --validate-only
.\.venv\Scripts\python.exe -m app.intelligence.synthetic --output data/synthetic/gate5b1-reproduction
.\.venv\Scripts\python.exe -m pytest tests/test_intelligence_synthetic.py -q
```

La carga de `.env` del conftest existente puede requerir el permiso de lectura
privado habitual; el generador y sus validaciones no usan PostgreSQL ni secretos.
Los destinos deben ser directorios dedicados dentro de `data/synthetic/`; se
rechazan destinos oficiales, externos o artefactos existentes (sin sobrescribir).
Para otra ejecución elegir un directorio nuevo. No se importan registros a DB.
`data/synthetic/*` ya está excluido de Git y los artefactos se regeneran desde código.

Salida: `daily.csv`, `batches.jsonl`, `summary.json` y `metadata.json`.
El CSV usa UTF-8, columnas ordenadas y LF explícito. Metadatos registran semilla,
fechas, política `synthetic-rbc-v1`, vida útil y SHA-256 de los otros tres archivos.
Se omite un timestamp de ejecución variable para que los cuatro archivos sean
idénticos entre ejecuciones. Reproducibilidad de bytes verificada en Python
3.13.10; no se promete estabilidad entre cambios futuros de política o Python.
Los hashes detectan alteraciones accidentales; no son firma ni autenticidad.

## Supuestos de simulación

365 días del 01-01-2025 al 31-12-2025, cinco establecimientos `SYN-HOSP-01` a
`SYN-HOSP-05`, ocho grupos ABO/Rh y únicamente RBC: 40 series y 14.600 filas.
Se permiten otras fechas y horizontes de 1 a 3.660 días mediante configuración
explícita; no cambian las cinco instituciones ni los ocho grupos.

Todos los parámetros siguientes son supuestos arbitrarios, **no estadísticas
epidemiológicas**. Tamaños relativos diarios: 18, 29, 43, 62 y 85. Pesos por grupo
en orden O+, O−, A+, A−, B+, B−, AB+, AB−: .34/.09/.29/.07/.11/.03/.05/.02.
La demanda solicitada sigue conteos Poisson con factores por día de semana,
variación sinusoidal anual de amplitud .18 y fase propia por hospital, ruido
multiplicativo uniforme .7–1.3 y shock de demanda con probabilidad .025 por
hospital/día (factor 1.8–3.2). Los shocks no son columnas predictoras conocidas.

La reposición agregada de donaciones/adquisiciones puede faltar con probabilidad
.17; cuando ocurre, su media fluctúa entre .65 y 1.45 de la demanda base. Se
añade reposición correctiva estocástica si el stock baja del mínimo simulado.
No se identifican donantes ni se afirma procedencia real. Stock de seguridad:
`max(1, round(tamaño * peso * 2))`, independiente de umbrales oficiales. Stock
inicial: dos veces ese mínimo, distribuido en lotes de edad 0–41 días. Entradas
diarias: lotes de edad 0–14 días. El mínimo no prohíbe atender demanda local.

Orden diario: observar apertura; descartar lotes vencidos; recibir lotes; generar
y atender demanda por FEFO; registrar cierre. La demanda no atendida se registra
sin crear inventario ni arrastrarla automáticamente como demanda del día siguiente.
No hay sustituciones ABO, transferencias, reservas clínicas ni cadena de frío.
Cada serie representa demanda del grupo exacto, no un nuevo motor clínico.

## Diccionario de datos (CSV)

Clave única: `(date, institution_code, blood_group)`. Todas las cantidades son
enteros no negativos, en unidades RBC, y se conocen al cierre del día.

| Campo | Significado |
|---|---|
| date | Fecha ISO del día simulado |
| institution_code | Código de establecimiento completamente ficticio |
| blood_group | Uno de O+, O-, A+, A-, B+, B-, AB+, AB- |
| component | Constante RBC |
| opening_stock | Cierre anterior; en el primer día es stock inicial simulado |
| units_received | Entradas efectivamente recibidas ese día |
| units_requested | Demanda solicitada, atendida o no |
| units_fulfilled | Unidades vigentes efectivamente consumidas |
| units_expired | Unidades descartadas por vencimiento ese día |
| units_unfulfilled | Demanda no satisfecha por falta de inventario vigente |
| closing_stock | Inventario vigente restante al cierre |
| safety_stock | Umbral fijo simulado de esa serie, no el umbral oficial |

Invariantes verificadas fila por fila y por serie:

```text
units_requested = units_fulfilled + units_unfulfilled
closing_stock = opening_stock + units_received - units_fulfilled - units_expired
opening_stock[t] = closing_stock[t-1]
```

`batches.jsonl` registra por clave las listas opening/received/expired/fulfilled/
closing como pares `[fecha_extracción, cantidad]`. Los lotes de igual extracción
se agregan, suficiente para FEFO. Vencimiento = extracción + 42 días; desde esa
fecha inclusive no se consumen. El validador reproduce independientemente la
caducidad, la prioridad FEFO y los cierres desde las trazas, además de verificar
identidades, cantidades, continuidad, balances y hashes de los archivos escritos.

`summary.json` incluye 40 resúmenes institución/grupo: total de demanda atendida
y no atendida, recibidas, vencidas, mínimo/máximo/media de demanda, media del
cierre y aperturas/cierres extremos. Las sumas de opening_stock, closing_stock y
safety_stock son **unidades-día**, no inventario físico acumulado. Para balance
físico global usar exclusivamente initial_stock/final_stock y los flujos.

## Preparación futura de ML y prevención de fuga

Fecha de predicción: **cierre del día t**. Objetivo futuro por institución/grupo:
`sum(units_requested[t+1:t+8])`, siete días completos posteriores, no incluye t.
Nunca sustituir por units_fulfilled, que subestima la demanda cuando hay escasez.
El generador no añade todavía columnas objetivo ni entrena/elige modelos.
Los últimos siete días de cada serie no tienen horizonte completo y no deben
rellenarse con ceros ni utilizarse como objetivos completos.

Al cierre t se conocen todos los campos CSV hasta t, stock de seguridad y calendario
futuro determinista. No se conocen entradas, shocks, demanda, cierres, déficit ni
vencimientos observados posteriores a t. La traza técnica de lotes no es una
licencia para usar lotes futuros como features; únicamente lotes ya recibidos
permitirían derivar vencimientos esperados. Metadatos y totales anuales tampoco
son predictores disponibles al inicio del año.

En etapas futuras, separar cronológicamente entrenamiento/validación/prueba,
ajustar transformaciones exclusivamente en entrenamiento y purgar al menos
siete días entre cortes de objetivos para evitar horizontes solapados. No dividir
filas aleatoriamente ni usar el futuro de otras instituciones como información
contemporánea. Comparar con baseline determinista, sin autoridad sobre decisiones
clínicas ni cambios de inventario.

## Evidencia real de generación (semilla 42)

CSV SHA-256: `efd17bfdb3d97ede0e466dc62553e59fad68e20b7f57b7dee8448bfb7d4accb3`.
Una segunda ejecución produjo el mismo CSV y hashes de trazas/resumen.

| Institución | Solicitadas | Atendidas | No atendidas | Vencidas | Apertura inicial | Cierre final |
|---|---:|---:|---:|---:|---:|---:|
| SYN-HOSP-01 | 6.641 | 6.485 | 156 | 3 | 72 | 105 |
| SYN-HOSP-02 | 10.463 | 10.287 | 176 | 3 | 116 | 149 |
| SYN-HOSP-03 | 15.492 | 15.308 | 184 | 22 | 172 | 237 |
| SYN-HOSP-04 | 22.620 | 22.486 | 134 | 1 | 248 | 154 |
| SYN-HOSP-05 | 31.175 | 30.581 | 594 | 0 | 338 | 205 |
| Total | 86.391 | 85.147 | 1.244 | 29 | 946 | 850 |

| Grupo | Solicitadas | Atendidas | No atendidas | Vencidas |
|---|---:|---:|---:|---:|
| A+ | 25.031 | 24.776 | 255 | 0 |
| A- | 6.039 | 5.905 | 134 | 0 |
| AB+ | 4.120 | 4.041 | 79 | 0 |
| AB- | 1.765 | 1.657 | 108 | 4 |
| B+ | 9.464 | 9.315 | 149 | 22 |
| B- | 2.606 | 2.519 | 87 | 3 |
| O+ | 29.712 | 29.377 | 335 | 0 |
| O- | 7.654 | 7.557 | 97 | 0 |

Conservación anual: **946 + 85.080 = 85.147 + 29 + 850 = 86.026**.
No significa que 86.026 unidades estuvieran simultáneamente disponibles.

Validación ejecutada: **222 pruebas aprobadas, cero fallidas y cero omitidas en
11,43 s** (196 regresiones existentes + 26 casos sintéticos). Ruff, pip check y
git diff --check: PASS. Advertencia externa no bloqueante de Starlette/AnyIO;
no se actualizaron dependencias. Las pruebas verifican dimensiones, claves,
cantidades, balances, continuidad, FEFO con reproducción independiente de lotes,
reproducibilidad, variación institucional, configuraciones inválidas, protección
de destinos, lectura de artefactos escritos y detección de alteraciones.

La suite PostgreSQL se ejecutó en un esquema temporal controlado exclusivamente
en hemoflow_test y lo eliminó al finalizar. Conteos públicos de ambas bases y
contenido de los 85 donantes preexistentes de pruebas preservados. El generador
no importó ninguna fila sintética. ZIP oficial y 12 archivos extraídos íntegros;
los cuatro artefactos de las dos generaciones son idénticos byte a byte y están
excluidos de Git. Alembic continúa en 0004. No se crea commit ni se inicia 5B.2.

## Limitaciones y sesgo sintético

Un solo año y semilla no validan estacionalidad ni comportamiento hospitalario
real. Algunos grupos no presentan vencimientos; escasez y sobrestock dependen
del diseño de reposición. Un modelo podría aprender el generador y fallar fuera
de estos supuestos. No hay causalidad clínica, perfiles de pacientes, emergencias
reales ni validación externa. Las métricas futuras sobre estos datos no demostrarán
utilidad clínica. Los parámetros/versiones deben conservarse para comparar
escenarios sintéticos no vistos en gates posteriores autorizados.
