# Gate 5C.1 — dashboard ejecutivo

## Actualización vigente Gate 5C.3 — lenguaje hospitalario

Estado técnico: nomenclatura y refinamientos implementados y probados. **PARTIAL
por comprobación visual nueva pendiente**, host de navegador CUA indisponible.
La aprobación humana de escritorio del diseño 5C.2 se conserva como evidencia
aportada por el propietario; no se atribuye a una inspección realizada por Codex.

Navegación aprobada, sin cambiar URLs: **Panel de control**, **Inventario sanguíneo**,
**Solicitudes transfusionales**, **Red hospitalaria**, **Gestión de donantes**,
**Proyección de demanda**, **Trazabilidad y auditoría**. Menú GESTIÓN OPERATIVA,
subtítulo Gestión de bancos de sangre, marca HemoFlow Network conservada.
HemoFlow Intelligence permanece como marca secundaria del experimento 2025.

### Centralización y preservación de contratos

terminology.py contiene NAVIGATION, LABELS, PARAMETERS y filtros Jinja `hospital`,
`date_cl`, `decimal_cl`. Un JSON de vocabulario de presentación, escapado mediante
tojson y sin datos privados, permite reutilizar las mismas etiquetas desde JS.
No es otro endpoint ni contrato de negocio. Se cambian textos/etiquetas, nunca
valores de option, nombres de campos, URLs, estados PostgreSQL o identificadores.
Ejemplo: «Glóbulos rojos» envía globulos_rojos; «Disponible» envía disponible;
Política del establecimiento representa INSTITUTIONAL. No hubo sustituciones
globales sobre código clínico ni datasets; los reemplazos se limitaron a fragmentos
concretos de plantillas.

Fechas visibles DD-MM-AAAA. Inputs date, parámetros y APIs conservan ISO 8601.
Timestamps visibles se convierten a UTC y muestran explícitamente esa zona; un
timestamp sin zona se identifica como tal, sin inventársela. Números es-CL, cuatro
decimales en comparación MAE/std/bloques; se conservan fracciones en proyecciones.

### Refinamientos sin rediseño

- Panel: etiquetas hospitalarias, unidades registradas (incluye todos los estados),
  indicadores/enlaces conservados, explicación de barras respecto al stock mínimo
  aplicable con límite visual 100%, sin constantes de conteos.
- Inventario: componentes y estados legibles, etiquetas con texto/color, fechas y
  componentes sin partirse, cabeceras de 12 px, scroll dentro de la tabla.
  Preserva filtros, orden, páginas y establecimiento responsable.
- Solicitudes: «N.º de solicitud», identificador del paciente ficticio y formulario
  de solicitud transfusional. Explicación natural de prioridades y vencimiento más
  próximo; rechazo completo por insuficiencia. Escrituras siguen deshabilitadas.
- Red: diagrama SVG accesible con title/desc, variantes de línea y tabla de respaldo.
  scenario_diagram deriva todos sus números de los snapshots existentes; no
  registra transferencias ni incorpora otra fuente numérica. Muestra déficit
  inicial/postrecepción, aportes, retenciones, nueva reserva y total conservado.
  Incluye «Evidencia de escenario validado. No corresponde a una ejecución en vivo».
- Donantes: coordinación de la red y planificación semanal de abastecimiento del
  escenario 2026, explicada como extrapolación de solicitudes; separada del
  experimento sintético. Identificadores ficticios/fechas/orden conservados.
- Proyección: métodos traducidos y ordenados por MAE real ascendente, ganador
  destacado, métricas desarrolladas y sesgo explicado. Fórmula e identificadores
  técnicos, bloques, desviación e hiperparámetros legibles dentro de «Detalles de
  evaluación técnica». No se cambia selección, datos ni métricas.
- Gráficos: ejes/etiquetas de 15–17 px, unidades, fechas DD-MM-AAAA, leyendas con
  muestras y líneas continuas/discontinuas/punteadas. SVG locales con scroll interno
  en pantallas estrechas. No se inventan intervalos ni importancias.
- Trazabilidad: registro afectado, cambio de estado, tipo de evento e identificador
  de seguimiento; fecha/hora UTC explícita y vacío explicativo sin crear registros.

### Evidencias reales

323 pruebas aprobadas, cero fallidas/omitidas, **27,08 s**, con PostgreSQL real:
299 previas y 24 nuevas. Pruebas de textos existentes se adaptaron a las etiquetas
aprobadas, conservando verificaciones de datos, filtros, contratos y seguridad.
Los nuevos casos comprueban vocabulario, códigos internos, formatos, siete títulos,
derivación del diagrama (incluida variación de un snapshot en memoria), orden MAE,
precisión de comparación, forecast 10,75 y escrituras HTTP rechazadas.
Ruff, pip check y diff check PASS. Continúa la advertencia externa no bloqueante
de Starlette/AnyIO sin cambios de dependencias.

Siete páginas HTTP 200 tras recargar solo el proceso API propio identificado por
PID/ejecutable/argumentos. /health, Swagger y OpenAPI 200. PostgreSQL healthy,
Alembic 0004 y SinglePlanet detenido. Reconciliación oficial 200/80/1/8/398/40,
ZIP y doce archivos intactos; conteos públicos y contenido de donantes previos
preservados. Artefactos Intelligence se contrastan con sus hashes, sin reentrenar.
No hay nuevas migraciones, servicios, dependencias, escrituras UI o cambios API.

### Revisión manual pendiente

CUA devuelve `The browser access host is unavailable` y canal nativo inexistente
(`os error 2`). No se afirma validación de overflow, contraste perceptual o ejecución
JS en navegador por haber pasado HTTP/tests estáticos. Revisar en 1440/1024/390 px:

1. Sidebar: siete nombres completos, foco y menú móvil/Escape.
2. /dashboard: indicadores enlazados, barras y acceso a todas las alertas.
3. /dashboard/inventory: fechas/componentes sin cortar y scroll solo de tabla.
4. /dashboard/network#demo: flechas, cifras y tabla accesible de evidencia grabada.
5. /dashboard/intelligence: orden MAE, cuatro decimales, desplegable, leyendas y
   SYN-HOSP-01 / O- / 24-12-2025 = 10,75.
6. /dashboard/audit: vacío legítimo y UTC; sin acciones de edición.

URL base: http://127.0.0.1:8030/dashboard. Sin commit/fetch/push; Gate 5C.4 no iniciado.

## Registro histórico hasta Gate 5C.2

## Actualización vigente Gate 5C.2

Resultado final: **PARTIAL por verificación de navegador pendiente**. Suite final
299 aprobadas, cero fallidas/omitidas, 29,39 s; Ruff, pip check y diff check PASS.
Red/solicitudes/inventario/donantes/auditoría funcionan en modo consulta probado.
Intelligence tiene contratos y frontend implementados, pero su ejecución gráfica
JavaScript no se verificó en navegador. Escrituras permanecen deshabilitadas por
la alternativa segura expresamente permitida en el alcance. Reconciliación final
200/80/1/8/398/40, ZIP y 12 archivos íntegros, conteos públicos intactos, Alembic
0004, API /health 200 y SinglePlanet detenido. Nueve commits preservados.

Se preservan identidad, sidebar, logo, paleta y layout aprobados manualmente por
el responsable humano en escritorio. Se sustituyeron las seis páginas pendientes
por vistas de consulta real. El registro posterior de 5C.1 es histórico.

| Módulo | Funcionalidad actual |
|---|---|
| Red | Establecimientos, stock compatible y transferible del servicio existente, protección de todos los umbrales donantes, solicitante/grupo/cantidad, transferencias y estados persistidos |
| Solicitudes | Consulta real por request_id, resultado idempotente, reservas y caducidad, preparación de formulario sin envío habilitado |
| Intelligence | Cinco GET existentes, métricas, siete candidatos, MAE/std/folds/parámetros, gráficos SVG de test/historia/errores, predicción interactiva |
| Inventario | Custodio, grupo, componente, estado, búsqueda y proximidad; estado registrado separado de disponibilidad efectiva; orden y páginas de 20; umbrales efectivos/origen |
| Donantes | Registrados/elegibles globales, grupos, candidatos priorizados y recomendaciones deterministas oficiales por institución |
| Auditoría | Eventos clínicos/logísticos, fuente, entidad, fechas, estados/correlación, páginas de 20; sin payloads completos ni edición |

Rutas: /dashboard/network, /requests, /intelligence, /inventory, /donors y /audit,
todas bajo el prefijo /dashboard. Además /dashboard/alerts muestra todas las
alertas del custodio, accesible desde el resumen. El resumen añade enlaces con
filtros, barras respecto al umbral y texto secundario más legible sin rediseño.
Swagger ordena los diez tags solicitados; se conservan nombres y operaciones API.

Arquitectura adicional: modules.py (agregación de consultas), modules.html y
components/modules.html (tablas, formularios y paginación), modules.css e
intelligence.js (gráficos SVG seguros y consumo de contratos). No se añadieron
dependencias, migraciones, frameworks, servidores o recursos externos en 5C.2.
JavaScript usa createElement/textContent/createElementNS, nunca innerHTML.

### Escrituras e idempotencia

**Todas las escrituras de presentación están deshabilitadas** y no existen POST
de dashboard. No hay un entorno persistente aislado de demostración aprobado.
No se usa hemoflow_test como ambiente persistente para usuarios. Los botones
orientativos de transferencias dependen del estado mostrado, permanecen disabled
y no constituyen otra máquina de estados como autoridad de negocio. Consultas
de solicitud solo leen el resultado persistido; no ejecutan reserve ni cambian
request_id. Campo de paciente ficticio deshabilitado, no se muestran pacientes
reales almacenados. Si se habilitaran escrituras en otro gate, necesitarían entorno
aislado, validación backend, origen/CSRF y confirmación explícita. No hay login ficticio.

Todas las consultas clínicas de presentación usan READ ONLY. Intelligence se
renderiza sin consultar PostgreSQL y sus datos vienen de la API experimental.
Historia/targets sintéticos retrospectivos no se utilizan como features futuras.
Fecha experimental 2025 se indica en encabezado, distinta de la referencia oficial
16-12-2026 usada por el resto. Forecast fijo a siete días, sin ML nuevo ni cambios
de selección. Ejemplo SYN-HOSP-01, O-, 2025-12-24 = 10,75. WAPE es error, no
exactitud; se muestran advertencias de subestimación/O- y ausencia de validación
clínica. Sin artefactos, status ofrece instrucciones y el resto de vistas continúa.

Auditoría selecciona solo campos públicos; nunca retorna logistics completo ni
pacientes. Motivos con patrones de credenciales/paciente/URL se reemplazan por
un texto de omisión y el resto se limita a 160 caracteres. Es una defensa local,
no una certificación de anonimización o seguridad productiva. Todos los valores
dinámicos del servidor se autoescapan.

### Reproducción 30/12/18, no ejecución en vivo

```powershell
.\.venv\Scripts\python.exe scripts/capture_network_demo.py
```

El comando explícito ejecuta la prueba existente en un esquema temporal protegido
de hemoflow_test, verifica conteos públicos, elimina el esquema y extrae su salida
real `DEMO_EVIDENCE`. Guarda data/demo/network_evidence.json (ignorado por Git).
La web **solo reproduce ese archivo**; no dispara el comando ni crea hospitales.
Sin archivo se muestra su ausencia e instrucción, no una tabla fabricada.

Evidencia capturada en este gate:

| Etapa | A disponible | B disponible | C disponible | Total conservado |
|---|---:|---:|---:|---:|
| Inicial | 12 | 20 | 18 | 50 |
| Rechazo de solicitud original | 12 | 20 | 18 | 50 |
| En tránsito | 12 | 10 | 10 | 50 |
| Recepción | 30 | 10 | 10 | 50 |
| Nueva solicitud clínica reservada | 0 | 10 | 10 | 50 |

La misma prueba verifica rechazo inicial/deficit18, reserva30 nueva, conservación,
no duplicados y respuesta histórica inicial intacta. Dos transferencias son
transacciones independientes; no se promete atomicidad global.

### Validación y límites

Se conservan los 284 casos previos; seis pruebas de navegación se actualizaron
de comprobar placeholders a comprobar su sustitución funcional, manteniendo
los seis accesos y estados activos. Quince casos nuevos prueban filtros/páginas,
custodia, resultados reales de reserva y relectura sin duplicación, auditoría real
redactada, evidencia grabada, scripts locales, ausencia de artefactos, forecast
10,75, orden Swagger y solo SELECT/SET en los GET. Primera suite: 299 aprobadas,
sin fallidas/omitidas; Ruff detectó el alias de fixture y se corrigió sin cambiar
expectativas. El resultado de la repetición final se registra al cierre.

La API local fue reiniciada exclusivamente tras verificar PID, ejecutable y
argumentos propios; PostgreSQL y SinglePlanet no se reiniciaron. Siete módulos
y alertas responden HTTP 200, así como inteligencia.js. El host de navegador CUA
sigue indisponible: no se ejecutaron los gráficos JS en navegador ni se verificó
visualmente el resultado nuevo. La aprobación humana de diseño 5C.1 no equivale
a esa verificación. Revisar manualmente los gráficos en /dashboard/intelligence
y filtros/red en /dashboard/network. No se declaran funcionalidades de escritura
habilitadas ni validación clínica. Sin commit/fetch/push; Gate 5C.3 no iniciado.

## Registro histórico Gate 5C.1

Estado de cierre: **PARTIAL por inspección visual bloqueada**. Implementación,
HTTP, aislamiento y pruebas aprobados; revisión real de escritorio/móvil pendiente.
Tras los últimos ajustes de navegación/plantilla se repitieron los 15 casos nuevos:
15 PASS en 2,03 s; Ruff, pip check y diff check PASS.

Capa de presentación propia complementaria al desafío, sin interfaz clínica
certificada. FastAPI + **Jinja2 3.1.6**, HTML semántico, CSS local, JavaScript
modular y SVG originales. Sin Node, frameworks JS, CDN, fuentes remotas ni nuevos
servicios. Funciona offline tras instalar dependencias. Plantillas y estáticos
incluidos como package-data para instalaciones reproducibles.

## Ejecución y rutas

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8030
```

URL: http://127.0.0.1:8030/dashboard. Se conservan raíz 404, /health, /docs,
/openapi.json y todos los endpoints previos. No se crea una portada ficticia ni
se reemplaza Swagger.

| Ruta | Estado de interfaz |
|---|---|
| /dashboard | Resumen ejecutivo conectado a PostgreSQL |
| /dashboard/inventory | Navegación operativa, interfaz pendiente |
| /dashboard/requests | Navegación operativa, interfaz pendiente |
| /dashboard/network | Navegación operativa, interfaz pendiente |
| /dashboard/donors | Navegación operativa, interfaz pendiente |
| /dashboard/intelligence | Navegación operativa, interfaz pendiente |
| /dashboard/audit | Navegación operativa, interfaz pendiente |

Las vistas pendientes lo declaran y enlazan a Swagger; no se simulan operaciones.
CSS, JS y logo locales bajo /dashboard-static. Los GET de presentación no añaden
operaciones al contrato de negocio OpenAPI. Toda autenticación/autorización de
usuarios productivos está fuera del alcance oficial y sería obligatoria antes
de cualquier exposición. Mantener únicamente localhost.

## Organización e identidad

- app/presentation/routes.py: navegación, contexto, plantillas y sesión de lectura.
- app/presentation/data.py: view model de agregación; reutiliza reglas de caducidad,
  alertas, elegibilidad y resolución jerárquica, sin duplicarlas en JavaScript.
- templates/base.html y components/icons.html: layout y símbolos SVG consistentes.
- templates/overview.html y pending.html: resumen y estados pendientes.
- static/dashboard.css, dashboard.js y logo.svg: recursos autocontenidos.

HemoFlow Network — Gestión inteligente de la red sanguínea. Azul #12283F, rojo
#D64050, verde #16845A, ámbar #D97706 y fondo #F4F7FA. Logo SVG original de gota y
pulso, sin marcas UC CHRISTUS. Paneles blancos, bordes discretos y tipografía de
sistema. Sidebar adaptativa, foco visible, enlace para saltar al contenido, menú
con aria-expanded, cierre Escape e inert en navegación móvil oculta. Etiquetas
textuales acompañan el color. Número chileno mediante filtro de miles con punto.
Indicador DEMO permanente en encabezado móvil y contexto demostrativo en sidebar,
banner y footer. Los breakpoints definidos son 760, 1100 y 1550 px.

## Datos y semántica

Referencia **fija 16-12-2026**, no fecha actual. Selector poblado desde institutions,
solo establecimientos realmente persistidos; por defecto el primero ordenado por
nombre/código. Cada consulta filtra por custodio actual. No mezcla los códigos
sintéticos SYN-HOSP con establecimientos del inventario clínico. No se crean
instituciones, datos o personalizaciones al visualizar.

Disponibles: estado disponible y expiration_date > referencia. Reservadas:
estado reservado registrado, clínicas/logísticas/históricas, sin inventar fechas.
Total y distribución por componente incluyen todos los estados. Ocho tarjetas
RBC usan stock vigente y jerarquía institucional/global existente, incluido cero
explícito. Sin umbral se indica configuración pendiente; no se inventa un valor.
Alertas provienen de stock_alerts y expiry_alerts; las últimas se filtran por las
unidades del custodio. Prioridad crítica antes de advertencia; máximo ocho alertas
visibles con total informado. Las vencidas se distinguen de próximas a vencer.

Donantes elegibles: conteo global de red, **no institucional**, porque el modelo
no establece custodia de donantes. La tarjeta lo declara expresamente. Solo se
publica el total; no se muestran identificadores de pacientes o donantes.

Indicadores observados en desarrollo al cierre: 200 registradas, 110 disponibles,
14 reservadas, 6 grupos bajo umbral, 7 próximas a vencer, 46 donantes elegibles.
Son resultados de consultas, nunca constantes del HTML/JS. No se muestran
tendencias o gráficos de historia inexistente. Componentes usan barras meter
con conteos reales; la iconografía es SVG.

La conexión se comprueba con GET /health cada 30 s y timeout de cinco segundos;
el indicador comienza en estado de comprobación y no asume disponibilidad.
Formularios GET muestran estado de carga, con alternativa de envío sin lógica
clínica JavaScript. Hay vistas vacías y un error de datos 503 sin detalles SQL.

## Seguridad y validación

Sesiones del dashboard usan SET TRANSACTION READ ONLY antes de consultar y se
cierran sin commit. No invocan mantenimiento, reservas, importación o transiciones.
Jinja autoescapa contenido HTML; no hay innerHTML ni recursos externos. Parámetro
institucional SQL parametrizado y longitud acotada; institución desconocida 404.
No se exponen variables privadas, cadenas de conexión ni autenticación ficticia.

Suite completa: **284 aprobadas, cero fallidas/omitidas, 23,84 s**: 269 previas y
15 nuevas de presentación. Pruebas PostgreSQL reales sobre esquema aislado de
hemoflow_test, guardado por current_database/current_user; nunca preparación en
desarrollo. Se cubren siete páginas, estáticos, métricas reales, caducidad exacta,
fecha fija, custodia/umbral cero, vacío, excepción SQL real controlada, escape,
solo SELECT/SET, auditoría/estados intactos y rutas previas. Ruff/pip/diff PASS.
Advertencia externa Starlette/AnyIO no bloqueante, sin actualizar dependencias.

Conteos públicos de ambas bases y contenido de donantes de pruebas preservados.
PostgreSQL healthy y Alembic 0004; SinglePlanet detenido. HTTP real: siete páginas,
tres recursos y /health devuelven 200, sin enlaces de recursos externos.

## Limitaciones de verificación visual

La herramienta CUA reportó: `The browser access host is unavailable` y canal
nativo no disponible (`os error 2`). Por ello **no se inspeccionó visualmente**
escritorio/tablet/móvil ni se ejecutó JavaScript en navegador. No se certifican
ausencia de overflow, solapamientos, cortes, errores de consola o accesibilidad
completa únicamente por los tests HTTP. No se instaló otro navegador ni herramientas
globales. Revisar manualmente la URL local a 1440/1024/390 px y comprobar menú,
Escape, foco, conexión y ausencia de scroll horizontal. CSS responsivo y JS se
revisaron estáticamente; la inspección visual continúa pendiente.

No hay UI de operaciones, exportación, paginación o autenticación. Las otras seis
pantallas son placeholders honestos. Gate 5C.2 no iniciado; no se crea commit.
# Correcciones finales acotadas de Gate 5C

- Cada traslado tiene una sola confirmación compartida y botones explícitos por operación. El diálogo nombra la acción seleccionada; cancelar usa un estilo diferenciado. El escenario oficial conserva sus escrituras bloqueadas.
- Las unidades asociadas se agrupan en tarjetas dentro de un panel acotado. Se muestran vencimiento y vigencia respecto del 16-12-2026.
- El formulario usa «Establecimiento de origen» y deshabilita el mismo establecimiento como destino. El servidor conserva su validación independiente.
- La disponibilidad separa cantidad consultada, stock local compatible vigente, recepciones acumuladas y unidades en tránsito. Con una solicitud identificada muestra resultado histórico y déficit de disponibilidad actual. Las recepciones no se suman otra vez al stock. En solicitudes rechazadas sin vinculación institucional persistida, el establecimiento/grupo son contexto de consulta explícito.
- El solicitante no aparece como proveedor propio. Las unidades en tránsito siguen excluidas por los servicios existentes.
- La inicialización futura contiene tres vencimientos O negativo distintos para demostrar FEFO dentro de la prioridad de compatibilidad. No se reinicializó el escenario persistente validado; las nuevas fechas se comprobaron en esquemas desechables.
- Auditoría distingue eventos por unidad y por traslado, traduce los motivos conocidos y muestra origen/destino y seguimiento registrados. Una recepción genérica solo se enlaza cuando existe un único evento logístico con la misma unidad y fecha; el enlace es de presentación y no reescribe historia. Los eventos globales pueden carecer legítimamente de establecimiento o solicitud.
- La fecha/hora registrada se muestra en UTC. Algunos eventos del motor usan el reloj controlado del escenario y otros el reloj de persistencia: no existe una fecha real independiente para todos los eventos históricos y no se inventa. La fecha de evaluación se muestra separadamente cuando fue registrada.

Validación de este bloque: 346 pruebas aprobadas, cero fallidas u omitidas; Ruff, pip check y diff check satisfactorios. El ejecutor comparó conteos y hashes de todas las tablas públicas de las tres bases antes/después sin diferencias. Advertencia externa no bloqueante: alias BlockingPortal de Starlette/AnyIO obsoleto. La inspección visual de estos últimos cambios queda para revisión manual local.

# Cierre formal de presentación

Los módulos con acciones demo muestran «Gestión operativa sobre datos ficticios aislados»; el resto mantiene consulta de solo lectura. Vencimientos usan día/días. La auditoría reserva «No aplica» para atributos ajenos al tipo y «No registrado» para información histórica ausente, sin inventar datos. Confirmaciones HTML específicas por operación, con retorno al módulo y trazabilidad; recepción separa disponibles/descartadas y despacho advierte indisponibilidad clínica. Los contratos JSON no cambian. Matriz y límites en GATE5C.md.

Cierre Gate 5C: 349 pruebas aprobadas, cero fallidas/omitidas; Ruff, pip check, diff check y fsck satisfactorios. Tres bases preservadas mediante conteos y hashes. Detalles y limitaciones en docs/GATE5C.md.
