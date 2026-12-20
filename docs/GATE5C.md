# Cierre de Gate 5C

Interfaz local FastAPI/Jinja2, siete módulos, recursos estáticos propios y terminología hospitalaria. Escenario oficial de solo lectura en 8030; operaciones demostrativas protegidas en 8032 con base/rol exclusivos, CSRF, origen y comprobación efectiva de identidad PostgreSQL. No hay autenticación hospitalaria ni validación clínica.

## Matriz de verificación

| Alcance | Evidencia automatizada | Estado |
|---|---|---|
| R1–R8 y CA1–CA7 | Suite completa; test_gate2c_integration, test_gate3, test_gate3_official y regresiones D4.1 | Conservados |
| Compatibilidad y FEFO | 64 combinaciones y test_varied_seed_dates_and_clinical_fefo | Aprobados |
| Bonus: auditoría, concurrencia y planificación semanal | test_gate5a_traceability, test_gate4*, recomendaciones y rollback PostgreSQL | Aprobados en alcance documentado |
| Red 30/12/18 | test_gate5a_network_demo y test_interactive_demo | Aprobada; transferencias independientes |
| Custodia y umbrales institucionales | test_institutional_thresholds e integración por establecimiento | Aprobados |
| Aislamiento demo y seguridad de salida | test_interactive_demo, test_security_recovery | Aprobados |
| Presentación y confirmaciones | test_dashboard*, test_presentation_terminology y test_contextual_html_confirmations_use_real_results | Aprobados |

Los subtítulos distinguen gestión demostrativa y consultas. Se muestra día/días correctamente, confirmaciones específicas y navegación contextual. Auditoría distingue «No aplica» de «No registrado», con tabla desplazable y sin alterar eventos históricos. La recepción informa cantidades disponibles y descartadas desde datos persistidos, sin modificar contratos JSON.

La validación final compara conteos y hashes de contenido de todas las tablas públicas de hemoflow, hemoflow_test y hemoflow_demo; los tests trabajan en esquemas desechables. No se reinicializa la sesión demostrativa validada. Reconciliación oficial: 200 unidades, 80 donantes, 1 establecimiento, 8 umbrales, 398 entradas N231 y 40 solicitudes JSONL no ejecutadas automáticamente.

## Límites vigentes

Uso local y supervisión humana. Sin certificación clínica o productiva, autenticación/RBAC, transporte real o cadena de frío. Reservas históricas sin fecha requieren regularización explícita. No existe scheduler autónomo. Las marcas históricas pueden usar reloj controlado sin otra marca real independiente. Los respaldos anteriores tienen verificación estructural, no una restauración efectiva. Intelligence usa datos sintéticos y no demuestra generalización clínica.

El incidente anterior mantiene incertidumbre sobre la exposición parcial original: la rotación preventiva de hemoflow_app requiere autorización antes de publicación; no se rotaron credenciales en este cierre. No se accedió a la cuarentena. Advertencia externa no bloqueante Starlette/AnyIO. Inspección visual de los últimos ajustes pendiente del propietario. No se inicia Gate 6.

## Resultado final ejecutado

349 pruebas aprobadas, cero fallidas y cero omitidas (45,20 s). Ruff, pip check, diff check y fsck estricto satisfactorios. Conteos y hashes de todas las tablas públicas de las tres bases sin diferencias. PostgreSQL healthy, Alembic 0004 vigente, APIs oficial y demo HTTP 200, SinglePlanet detenido. Escaneo de 194 objetos previos y archivos incorporables sin secretos actuales; URLs históricas clasificadas como placeholders. La recarga de código de las aplicaciones no reinicializó escenarios ni datos. Se preservó el trabajo pendiente aprobado y se autorizó un único commit local de cierre.
