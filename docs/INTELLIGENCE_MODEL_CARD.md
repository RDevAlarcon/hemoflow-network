# Model Card experimental — HemoFlow Intelligence, Gate 5B.2

## Identificación y uso

Método seleccionado: **moving_28**, semilla del experimento 42, horizonte siete
días, política `max(0, 7 * mean_28)` al cierre de cada fecha por institución/grupo
RBC. No es un modelo clínicamente validado ni un producto listo para producción.
Integrado en API experimental de solo lectura, sin autoridad sobre inventario, compatibilidad,
reservas, transfusiones, descartes o transferencias. Supervisión humana obligatoria.

Uso previsto: baseline de investigación y comparación offline de demanda
solicitada sintética. Usos no permitidos por la evidencia disponible: decisiones
clínicas, despliegue hospitalario, promesas de disponibilidad o predicción de
demanda real. No hay evidencia de generalización a hospitales reales.

## Datos y metodología

14.600 filas ficticias de 2025, cinco instituciones, ocho grupos, sin pacientes ni
donantes reales. SHA-256:
`efd17bfdb3d97ede0e466dc62553e59fad68e20b7f57b7dee8448bfb7d4accb3`.
Generador `synthetic-rbc-v1`, semilla 42, estadística y reposición simuladas.
Datos oficiales separados y sin alteración. No se utiliza demanda atendida como
sustituto de demanda solicitada.

Objetivo: suma de units_requested en t+1..t+7. Cierre t como punto de información.
Desarrollo permitido 10.280 filas (29-01 a 12-10); test 2.640 filas (20-10 a
24-12); siete días purgados antes del test y lag máximo 28. Cinco folds expanding
de 28 días con gap siete, compartidos por todas las series/modelos. Scalers y
codificadores se ajustan únicamente en cada train. Test rolling-origin con
historia observada al cierre, sin volver a seleccionar ni ajustar hiperparámetros.

Se evaluaron medias 7/14/28, Linear, siete Ridge y diez configuraciones RF/HGB
por familia. Selección por MAE de validación; umbral previo de 2% de mejora y
victoria en 4/5 folds. Linear fue el mejor aprendido pero empeoró 0,382% y ganó
solo 3/5 folds. Por eso se conserva el baseline; no hay modelo Joblib final.
Los parámetros completos y folds constan en INTELLIGENCE_TRAINING.md y artefactos.

## Resultados

| Conjunto | MAE | RMSE | WAPE | Bias |
|---|---:|---:|---:|---:|
| Validación, media de cinco folds | 6,0976 | 9,6731 | 16,676% | +0,3056 |
| Test independiente, agregado | 6,4676 | 10,6283 | 15,073% | -1,8089 |
| Test O negativo | 6,2977 | 8,3948 | 20,59% | -1,3371 |

Bias = predicción menos realidad. Mejora test frente al baseline elegido: 0%
porque es el mismo método. No se afirma superioridad de ML. Test completo por
institución y grupo en test_metrics.json y tablas de INTELLIGENCE_TRAINING.md.
AB- tiene WAPE 34,84%, señal de limitación importante en una serie de bajo volumen.
No se calculan intervalos de confianza ni garantía de cobertura para emergencias.

## Interpretación, sesgos y límites

El resultado depende directamente de la media histórica de 28 días. No existe
importancia multivariable por permutación para un ganador aprendido en esta
ejecución; se conserva la fórmula explicable. Importancia predictiva no sería
causalidad. La estacionalidad, distribución ABO y shocks son supuestos, no
epidemiología. Una sola semilla/año puede favorecer el baseline o permitir que
árboles aprendan artefactos; se observó separación train/validación en árboles.
Los horizontes superpuestos crean errores correlacionados. Faltan evaluación
externa, escenarios sintéticos no vistos y validación clínica/prospectiva.

No hay autenticación ni autorización de usuarios, despliegue clínico o automatización de
abastecimiento. La API experimental de Gate 5B.3 no escribe en tablas clínicas.
Cambios de distribución, bajas cantidades, fallos de
registro o políticas distintas de reposición pueden invalidar estos resultados.
No reutilizar estos scores como evidencia de seguridad clínica.

## Reproducción y gobernanza

Python 3.13.10 y requirements-ml.txt fijado; comando:
`python -m app.intelligence.training --output data/synthetic/otro-experimento`,
utilizando siempre el ejecutable `.venv` indicado en la guía. CPU, n_jobs=1,
pre_dispatch=1, hilos nativos máximo dos; supervisor de memoria/tiempo.
Artefactos bajo data/synthetic/gate5b2, ignorados por Git y con hashes locales.
No cargar serializaciones Joblib de fuentes no confiables. No se realizó una
segunda búsqueda después de observar test. La evaluación completa de regresión
backend se completó en Gate 5B.3: 269 pruebas aprobadas, cero fallidas/omitidas.
Contrato, comportamiento sin artefactos y aislamiento en INTELLIGENCE_API.md.
Cualquier siguiente integración requiere autorización humana; Gate 5C no iniciado.

Implementación, entrenamiento y pruebas asistidos por Codex bajo autorización
humana. Aprobación clínica, normativa o productiva: **inexistente**.
# Actualización de reproducción independiente

Gate 6.2.1 regeneró dataset y entrenamiento en una copia independiente, sin copiar los artefactos principales. Volvió a seleccionar moving_28 y reprodujo MAE 6,4676, RMSE 10,6283, WAPE 15,073 % y sesgo −1,8089; duración real 183,39 s. No se modificó el modelo original usando el test. Esta reproducción sintética no aporta validación clínica o evidencia de generalización hospitalaria. [Guía de evaluación](EVALUATOR_GUIDE.md) y [evidencia](GATE6_2_REPRODUCIBILITY.md). Las cifras por Gate que siguen se conservan como contexto histórico.
