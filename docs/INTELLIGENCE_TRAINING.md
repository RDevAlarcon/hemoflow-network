# Gate 5B.2 — entrenamiento offline experimental

Actualización de integración Gate 5B.3: el experimento y ganador siguen congelados.
La fórmula ahora es una función compartida pura en baseline.py, reutilizada por
el runner y la inferencia sin reentrenar ni ajustar hiperparámetros. Se verificó
su coincidencia con las 2.640 predicciones históricas (tolerancia absoluta 1e-12
por redondeo binario). API, manejo de artefactos y 25 pruebas nuevas en
INTELLIGENCE_API.md. Suite completa con PostgreSQL: 269 PASS; las referencias
posteriores a 5B.3 pendiente son el registro histórico del gate de entrenamiento.

No modifica el backend clínico, las recomendaciones oficiales ni las bases de
datos. No inicia Docker. El resultado es investigación sobre datos sintéticos,
sin evidencia de validez clínica ni de generalización a hospitales reales.

## Instalación y ejecución

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-ml.txt
.\.venv\Scripts\python.exe -m app.intelligence.training
# Para reproducir sin sobrescribir resultados anteriores:
.\.venv\Scripts\python.exe -m app.intelligence.training --output data/synthetic/gate5b2-reproduction
.\.venv\Scripts\python.exe -m pytest tests/test_intelligence_synthetic.py tests/test_intelligence_training.py -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pip check
```

Dependencias opcionales separadas en `pyproject.toml [project.optional-dependencies].ml`
y transitivas fijadas en `requirements-ml.txt`. Wheels CPython 3.13 Windows x64
verificados durante la instalación. NumPy 2.2.6, Pandas 2.3.3, Scikit-learn 1.7.2,
SciPy 1.15.3, Joblib 1.5.2 y Threadpoolctl 3.6.0. No se actualizaron dependencias
del backend. El conftest general requiere lectura de `.env`, aunque estas pruebas
no establecen conexiones. No ejecutar la suite PostgreSQL hasta el gate autorizado.

## Datos y objetivo

El runner exige el SHA-256 aprobado del CSV, valida CSV y lotes y compara las
14.600 filas con una nueva generación semilla 42. No altera el dataset.
Al cierre del día t, objetivo = suma de **units_requested** entre t+1 y t+7.
Se excluyen los siete días finales sin horizonte completo y los primeros 28 días
sin historia completa. Demanda atendida no sustituye demanda solicitada.

24 características: demanda conocida de t; lags 1/7/14/28; media y desviación
poblacional móvil 7/14/28, incluyendo t; día de semana y mes; seno/coseno del día
anual (período 365,25) y semanal; closing_stock, units_unfulfilled, units_received,
units_expired y safety_stock de t; institución y grupo como categorías. Toda
operación histórica se agrupa por institución, grupo y componente (RBC constante).
No se usan columnas futuras, objetivos como features, totales anuales, demanda
atendida, trazas futuras de lotes ni shocks latentes. Reposición y déficit de t
solo se conocen al cierre; el modelo no sirve para predicción antes de ese cierre.

## Separación cronológica y validación

Corte 80/20 por las **365 fechas brutas**, no por filas: desarrollo 01-01 a
19-10-2025 y test 20-10 a 31-12. Después de lags/horizonte y purga: desarrollo
29-01 a 12-10, 10.280 filas; purga 13-10 a 19-10, 280 filas; test 20-10 a 24-12,
2.640 filas (66 fechas, 40 series). 1.120 filas iniciales sin lags y 280 finales
sin objetivo. Total con features/objetivo completo: 13.200 filas.

Expanding Window `TimeSeriesSplit(n_splits=5, test_size=28, gap=7)` se aplica a
fechas únicas del desarrollo purgado y se convierte a filas. Las 40 series
comparten fechas; se verifica `última_fecha_train + 7 < primera_fecha_validación`.
Los mismos folds se reutilizan en todas las búsquedas y comparaciones.

| Fold | Entrenamiento desde 29-01 hasta | Validación | Filas train / validación |
|---|---|---|---:|
| 1 | 18-05 | 26-05 a 22-06 | 4.400 / 1.120 |
| 2 | 15-06 | 23-06 a 20-07 | 5.520 / 1.120 |
| 3 | 13-07 | 21-07 a 17-08 | 6.640 / 1.120 |
| 4 | 10-08 | 18-08 a 14-09 | 7.760 / 1.120 |
| 5 | 07-09 | 15-09 a 12-10 | 8.880 / 1.120 |

Todas las fechas son de 2025. Hay siete fechas omitidas entre train y validación;
el primer origen de validación está ocho días después del último origen train.
Los objetivos de entrenamiento terminan antes de validación. También se purgan
objetivos del desarrollo que alcancen el test. Historia del pasado disponible en
test se usa en rolling-origin sin reentrenamiento ni lectura de resultados futuros.

## Candidatos, preprocesamiento y selección

Baselines: 7 × media diaria móvil de 7/14/28 días. LinearRegression sin búsqueda.
Ridge: siete alpha (0.01/0.1/1/10/100/1000/10000). RandomForest y
HistGradientBoosting: exactamente diez configuraciones por RandomizedSearchCV,
semilla 42, en los espacios autorizados. RF usa 50/100/150 árboles, profundidad
4/8/12/None, hoja mínima 2/5/10 y max_features .5/.75/1. HGB usa learning_rate
.03/.05/.1, 50/100/150 iteraciones, 15/31 hojas, mínimo 10/20/40 y L2 0/.1/1/10.
HGB tiene `early_stopping=False`, sin particiones internas aleatorias.

Pipelines: OneHotEncoder con categorías desconocidas ignoradas; StandardScaler
para numéricas en modelos lineales, passthrough para árboles. Cada fit, incluyendo
preprocesamiento, ocurre solo con train de su fold. Búsquedas sin refit automático;
se reevalúan sus mejores configuraciones en los mismos folds para métricas,
tiempos e interpretabilidad. No son búsquedas adicionales de hiperparámetros.

Regla fijada antes del test: menor MAE medio; el mejor modelo aprendido solo
sustituye al mejor baseline si mejora al menos 2% y gana en al menos 4/5 folds.
En otro caso se conserva el baseline. Empates se resuelven por nombre estable.
Modelo, parámetros y clipping se guardan en `frozen_selection.json` **antes** de
evaluar test. No se cambia el ganador ni se optimiza después del test.

Predicciones no negativas por clipping en búsqueda, métricas y evaluación final.
MAE es principal; RMSE complementaria; WAPE = suma de errores absolutos / suma
real, `null` si denominador cero. Bias = media(predicción − real): positivo es
sobreestimación. Se informan errores train/validación y dispersión poblacional
entre cinco folds; no son intervalos de confianza independientes, porque los
horizontes rolling de siete días se superponen.

## Recursos, artefactos e interpretación

Solo CPU. n_jobs=1 y pre_dispatch=1; variables OMP/OpenBLAS/MKL/NumExpr/BLIS/
vecLib se fijan a dos antes de importar librerías y threadpoolctl limita a dos.
Supervisor separado consulta memoria disponible cada 0,5 s. Por debajo de 1 GiB
o al alcanzar 20 minutos solicita parada mediante STOP; permite cinco segundos
para finalizar la operación y termina exclusivamente su worker si no responde.
Se preservan checkpoints y se informa PARTIAL, sin afectar servicios compartidos.

`data/synthetic/gate5b2/`, ignorado por Git: configuración y versiones, folds,
cross_validation.json, tres CSV de búsquedas, selección congelada, métricas y
predicciones test, modelo Joblib si se selecciona uno entrenado, importancia de
variables o fórmula baseline, recursos, log y hashes. Nunca cargar un Joblib de
origen externo/no confiable. Los tiempos y memoria son mediciones locales,
no garantías de capacidad; no serán idénticos al reproducir.

La importancia por permutación, si gana un modelo entrenado, usa 800 filas del
último fold de validación, tres repeticiones y semilla 42, con un modelo entrenado
solo en el train de ese fold. No usa test. Es aumento de MAE, no causalidad.
Si gana el baseline, se documenta su fórmula en lugar de atribuir importancia a
variables que no utiliza. CSV/JSON permiten reproducir comparaciones, errores
por fold/grupo y predicciones frente a demanda sin añadir dependencias de gráficos.

## Limitaciones

Simulación de un año, cinco hospitales ficticios y una semilla; posible aprendizaje
de patrones del generador. No hay evidencia externa, clínica, epidemiológica ni
de generalización a hospitales reales. El déficit y stock se generan con una
política de reposición simplificada; pueden inducir asociaciones artificiales.
No extrapolar resultados a grupos raros o emergencias reales. La selección entre
familias sobre los mismos folds también introduce sesgo de selección. Test
independiente reduce ese riesgo, no elimina la falta de validación externa.
Supervisión humana obligatoria. Ningún modelo puede modificar compatibilidad,
reservas, transfusiones, descartes o inventario. Gate 5B.3 permanece pendiente.

## Resultados observados (2026-12-20)

**Ganador congelado antes del test: moving_28**, fórmula `7 * mean_28` con clipping
a cero. No tiene parámetros aprendidos ni requiere un archivo Joblib. Linear fue
el mejor aprendido, pero empeoró MAE medio un **0,382%** respecto al baseline y
solo ganó 3/5 folds. No se eligió un modelo más complejo por apariencia.
La mejora del ganador frente al mejor baseline es 0%, porque son el mismo método.

| Método | MAE train medio | MAE validación medio | Desv. entre folds | Mejora vs baseline |
|---|---:|---:|---:|---:|
| Media 7 | 8,1756 | 7,6159 | 0,3692 | -24,90% |
| Media 14 | 7,0506 | 6,5149 | 0,3999 | -6,84% |
| Media 28 | 6,3737 | **6,0976** | 0,3503 | 0,00% |
| Linear | 6,0102 | 6,1209 | 0,4478 | -0,38% |
| Ridge | 6,0101 | 6,1209 | 0,4479 | -0,38% |
| Random Forest | 3,5643 | 6,2966 | 0,5039 | -3,26% |
| HistGradientBoosting | 4,4218 | 6,3421 | 0,4612 | -4,01% |

La separación train/validación de los árboles es evidencia de sobreajuste en
estos datos; no se ocultó ni se amplió la búsqueda tras ver el resultado.

| Método | Fold 1 | Fold 2 | Fold 3 | Fold 4 | Fold 5 |
|---|---:|---:|---:|---:|---:|
| Media 7 | 8,0411 | 7,2741 | 7,1607 | 8,0339 | 7,5696 |
| Media 14 | 7,1201 | 6,3554 | 5,9321 | 6,4121 | 6,7549 |
| Media 28 | 6,5739 | 6,1134 | 5,6123 | 5,8196 | 6,3688 |
| Linear | 6,8030 | 6,0386 | 5,4440 | 5,9731 | 6,3457 |
| Ridge | 6,8032 | 6,0387 | 5,4439 | 5,9729 | 6,3457 |
| Random Forest | 6,6324 | 6,7719 | 5,4914 | 5,9178 | 6,6696 |
| HistGradientBoosting | 6,9110 | 6,6775 | 5,6457 | 5,9925 | 6,4839 |

Mejores parámetros **por validación**, no seleccionados para test:

- Ridge: alpha=0.01.
- RF: n_estimators=150, max_depth=12, min_samples_leaf=10, max_features=0.5.
- HGB: learning_rate=0.05, max_iter=150, max_leaf_nodes=15,
  min_samples_leaf=20, l2_regularization=1, early_stopping=False.

Validación del ganador (promedio de métricas de cinco folds): MAE 6,0976,
RMSE 9,6731, WAPE 16,676% y Bias +0,3056. Los valores completos de cada métrica
y tiempo de cada fold están en cross_validation.json. El WAPE promedio de folds
no se presenta como WAPE agregado de todas las filas.

Test rolling-origin: **MAE 6,4676, RMSE 10,6283, WAPE 15,073%, Bias −1,8089**.
El bias negativo indica subestimación. Ganador y baseline tienen idénticas métricas.

| Grupo | Filas | MAE | RMSE | WAPE | Bias |
|---|---:|---:|---:|---:|---:|
| A+ | 330 | 12,3652 | 17,5607 | 12,52% | -4,5197 |
| A- | 330 | 3,9462 | 5,1057 | 17,08% | -0,6205 |
| AB+ | 330 | 3,2636 | 4,2579 | 19,69% | -0,4606 |
| AB- | 330 | 2,5356 | 3,2042 | 34,84% | -0,1750 |
| B+ | 330 | 6,3902 | 8,0996 | 16,82% | -1,7250 |
| B- | 330 | 2,7992 | 3,7591 | 27,25% | -0,2008 |
| O+ | 330 | 14,1432 | 19,7646 | 11,92% | -5,4326 |
| **O-** | **330** | **6,2977** | **8,3948** | **20,59%** | **-1,3371** |

| Establecimiento ficticio | Filas | MAE | RMSE | WAPE | Bias |
|---|---:|---:|---:|---:|---:|
| SYN-HOSP-01 | 528 | 3,3764 | 4,5947 | 22,45% | -0,6084 |
| SYN-HOSP-02 | 528 | 5,9962 | 9,1704 | 23,90% | -1,5805 |
| SYN-HOSP-03 | 528 | 5,6127 | 8,1358 | 15,28% | -0,5956 |
| SYN-HOSP-04 | 528 | 6,4749 | 9,0828 | 11,84% | -3,2325 |
| SYN-HOSP-05 | 528 | 10,8778 | 17,6327 | 13,11% | -3,0275 |

Tiempos locales: worker completo **152,78 s**, supervisor **163,10 s** incluyendo
arranque/importación. Búsqueda más reevaluación RF 131,17 s; HGB 19,41 s;
Ridge 0,89 s. El baseline no se entrena; su inferencia sobre 2.640 filas tomó
0,0002663 s con features ya construidas (no es latencia de API extremo a extremo).

Memoria disponible del supervisor: inicial 7.852.777.472 bytes (7,31 GiB), mínimo
7.047.057.408 (6,56 GiB), final 7.486.877.696 (6,97 GiB). Es memoria disponible
del sistema, no pico de consumo exclusivo del proceso. No se activó parada por
recursos. OpenBLAS y OpenMP reportaron dos hilos internos en el worker.

Interpretación del ganador: únicamente `7 * mean_28`; no se aplica permutación
de un modelo multivariable entrenado porque no se seleccionó uno. No se fabrica
un ranking de importancia para features que el baseline no utiliza. Esa rama de
permutación está preparada para futuros ganadores aprendidos pero no fue
ejecutada en esta selección. Cualquier asociación predictiva futura no implicará
causalidad.

Pruebas de Intelligence: **48 aprobadas, cero fallidas/omitidas en 3,62 s**:
26 casos sintéticos y 22 de entrenamiento, sin PostgreSQL. Ruff, pip check y
git diff --check PASS. Se comprueban target, lags, perturbación de datos
futuros, aislamiento de series, purga, cinco folds, preprocesamiento entrenado
solo dentro de folds, métricas, clipping, selección conservadora, reproducción,
parada y hashes. La suite de backend queda expresamente diferida a Gate 5B.3.

Verificación posterior: once archivos coinciden con sus hashes, incluidos log
cerrado y recursos; el manifiesto no se incluye a sí mismo. Reconciliación
independiente desde el CSV bruto de los 2.640 objetivos y predicciones baseline:
PASS. La diferencia máxima entre `7 * media_28` y la suma de 28 días dividida por
cuatro fue 2,85e-14, redondeo binario, bajo tolerancia absoluta 1e-12. Se
comprobaron 7/10/10 configuraciones Ridge/RF/HGB y creación de la selección
congelada antes de las métricas test. Ninguna predicción ni resultado fue alterado.
