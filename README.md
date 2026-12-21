# HemoFlow Network

**Gestión inteligente y colaborativa de inventario sanguíneo.**

Desarrollado para **UC CHRISTUS AI Build Day — Problema 2, Back-end e integraciones: «Banco de sangre, que no se venza ni falte»**.

**Autor: Ricardo Alexis Alarcón Castro.** Prototipo con datos ficticios, sin validación clínica ni uso hospitalario real acreditado.

HemoFlow aborda pérdidas por vencimiento, escasez de grupos sanguíneos, uso innecesario de O− y dificultades de coordinación. Ayuda a anticipar abastecimiento y priorizar donantes mediante tres pilares:

1. **Motor transfusional determinista y transaccional:** compatibilidad ABO/Rh de glóbulos rojos, prioridad de grupo idéntico, FEFO y reservas completas sin dobles asignaciones.
2. **Red colaborativa interhospitalaria:** disponibilidad compartida, protección del stock mínimo, reserva logística, despacho, recepción y custodia trazable.
3. **Proyección experimental de demanda:** evaluación temporal sobre datos sintéticos. Apoya la planificación; **no decide compatibilidad, reservas, transfusiones o descartes**.

**Evidencia técnica:** 355 pruebas aprobadas, cero fallidas y cero omitidas, en instalación independiente con PostgreSQL real. No equivale a validación clínica.

[Guía del evaluador](docs/EVALUATOR_GUIDE.md) · [Trazabilidad](docs/TRACEABILITY.md) · [Model Card](docs/INTELLIGENCE_MODEL_CARD.md)

## ¿Qué ocurre si se solicitan 30 unidades O− y solo hay 12?

La solicitud inicial se **rechaza atómicamente**: no hay reserva parcial ni stock negativo. Hospital A conserva sus 12 unidades y se informa un déficit de 18. Hospital B tiene 20 y Hospital C tiene 18; cada proveedor protege un mínimo de 10. Un coordinador puede solicitar dos traslados independientes: B aporta 10 y C aporta 8.

```mermaid
flowchart LR
    B["Hospital B: 20 iniciales; conserva 10"] -->|"Traslada 10"| A["Hospital A: 12 iniciales; 30 al recibir"]
    C["Hospital C: 18 iniciales; conserva 10"] -->|"Traslada 8"| A
    R["Solicitud inicial: rechazada; déficit 18"] -.->|"Acciones explícitas del coordinador"| A
    A --> N["Nueva solicitud: reserva 30 unidades"]
```

Cada traslado exige **crear → reservar → despachar → recibir**. Las unidades en tránsito no están disponibles clínicamente. Tras recibir, A dispone de 30 y B/C conservan 10 cada uno: **se conservan las 50 unidades O− originales**. Una nueva solicitud, con otro identificador, reserva las 30; la inicial conserva su rechazo histórico idempotente.

No hay traslados automáticos ni una transacción distribuida global entre proveedores. [Prueba real 30/12/18](tests/test_gate5a_network_demo.py) y [demostración HTTP independiente](docs/GATE6_2_REPRODUCIBILITY.md).

## Arquitectura y decisiones

```mermaid
flowchart TD
    UI["Interfaz local: Jinja2, HTML, CSS, JavaScript y SVG"] --> API["API FastAPI + Pydantic"]
    API --> CORE["Dominio: compatibilidad, FEFO, estados e idempotencia"]
    API --> NET["Red: custodia, stock mínimo y traslados"]
    API --> DON["Alertas y gestión de donantes"]
    CORE --> PG["PostgreSQL: transacciones, bloqueos e integridad"]
    NET --> PG
    DON --> PG
    PG --> AUD["Auditoría de cambios confirmados"]
    API --> INT["Intelligence: inferencia experimental de solo lectura"]
    FILES["CSV sintéticos y artefactos verificados: escenario 2025"] --> INT
```

El **monolito modular** mantiene reglas, transacciones y despliegue local comprensibles sin microservicios, colas o coordinación distribuida innecesaria. API y presentación reutilizan servicios; JavaScript no es autoridad clínica. PostgreSQL gestiona concurrencia con transacciones, bloqueos de filas, orden de adquisición, restricciones y bloqueo transaccional por identificador de solicitud.

```mermaid
flowchart LR
    OFF["Aplicación oficial: dashboard de consulta"] --> DB1["hemoflow / hemoflow_app"]
    DEMO["Demo: acciones protegidas sobre datos ficticios"] --> DB2["hemoflow_demo / hemoflow_demo_app"]
    TEST["Pytest: base temporal o esquemas desechables"] --> DB3["hemoflow_test / hemoflow_test_app"]
    INT["Intelligence sintético 2025"] --> ART["Archivos separados, sin escrituras clínicas"]
```

Se reutiliza PostgreSQL, no credenciales ni permisos entre bases. Custodia y umbrales se revalidan al reservar: prevalece el institucional sobre el global y cero es válido. Sin política aplicable no se permite una transferencia que dependa de ella. El umbral logístico no prohíbe reservas clínicas locales.

[Transacciones](docs/TRANSACTIONS.md) · [Estados](docs/STATE_MACHINE.md) · [Compatibilidad](docs/COMPATIBILITY.md) · [Red y decisiones técnicas](docs/GATE5A.md)

## Instalación rápida — Windows verificado

Requisitos: **Python 3.13**, Docker Desktop con Engine/Compose y puertos locales disponibles. Se verificaron Python 3.13.10, PostgreSQL 17.2 y una instalación independiente en 55431/8031/8033. Los predeterminados de desarrollo siguen siendo 55430/8030/8032. **Linux/macOS no se verificaron**.

El repositorio público de HemoFlow Network está disponible en [GitHub](https://github.com/RDevAlarcon/hemoflow-network). Su integridad fue verificada mediante una clonación independiente, confirmando la coincidencia del historial y del contenido versionado con la versión local auditada.

Para comenzar la instalación, ejecute los siguientes comandos en una terminal PowerShell nueva:

```powershell
git clone https://github.com/RDevAlarcon/hemoflow-network.git
Set-Location hemoflow-network
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e .
```

La **instalación independiente de Gate 6.2.1** partió de una exportación local de Git y verificó dependencias, bases nuevas, migraciones, demostración y 355 pruebas. Posteriormente, **Gate 6.5 verificó una clonación independiente desde GitHub**: coincidieron HEAD y árbol Git con la copia local, con 14 commits y 133 archivos en aquel cierre; la integridad y la auditoría de seguridad fueron satisfactorias. Esa clonación no repitió la instalación ni las pruebas funcionales. Las cifras corresponden a esa versión, no al número de commits posterior. No omita instalar el paquete: permite cargar el plugin Pytest desde otro directorio.

Continúe con los [comandos de configuración privada, Compose, migraciones y arranque](docs/EVALUATOR_GUIDE.md). No hay credenciales predeterminadas. Nunca imprima `.env` ni la configuración Compose interpolada.

| Modalidad | Uso | Prerrequisitos |
|---|---|---|
| **A. Sin dataset oficial** | API, Swagger, dashboard con estados vacíos y demo ficticia interactiva | Dependencias, secretos propios, bases migradas e inicialización demo explícita |
| **B. Dataset UC CHRISTUS** | Importación, reconciliación y aceptación oficial | Paquete obtenido por canal autorizado, excluido de Git |
| **C. Intelligence** | Comparación experimental, evaluación y proyección | Dependencias ML opcionales y artefactos regenerados explícitamente |

La guía usa http://127.0.0.1:8031/docs, http://127.0.0.1:8031/dashboard y http://127.0.0.1:8033/dashboard. Sin artefactos, Intelligence informa indisponibilidad e instrucciones; el núcleo inicia normalmente y no entrena automáticamente.

## Cumplimiento del desafío

| Obligatorio | Implementación y pruebas |
|---|---|
| R1 · Vencimientos | [rules.py](app/domain/rules.py), [pruebas](tests/test_rules.py): glóbulos rojos 42 días, plaquetas 5, plasma 365 |
| R2 · Estados | [máquina de estados](docs/STATE_MACHINE.md), [transiciones](tests/test_state_machine_gate2b.py) |
| R3 · ABO/Rh | [reglas](app/domain/rules.py), [matriz independiente de 64 combinaciones](tests/test_acceptance_gate2b.py) |
| R4 · Prioridad y FEFO | [core.py](app/services/core.py), [CA1–CA3](tests/test_acceptance_gate2b.py), [fechas diferenciadas](tests/test_interactive_demo.py) |
| R5 · Vencidas excluidas y descartadas | [mantenimiento](app/services/maintenance.py), [CA6](tests/test_gate2c_integration.py), [regresiones](tests/test_gate5a_d41_corrections.py) |
| R6 · Idempotencia | [motor](app/services/core.py), [CA5](tests/test_gate2c_integration.py), [concurrencia](tests/test_gate4_concurrency.py) |
| R7 · Alertas | [alerts.py](app/services/alerts.py), [límites y exclusiones](tests/test_gate3.py) |
| R8 · Donantes elegibles | [servicio](app/services/alerts.py), [90 días y orden](tests/test_gate3.py), [CA7](tests/test_gate3_official.py) |

**CA1–CA7:** U-102 por FEFO; U-302 preservando O−; rechazo A− incompatible; vencimientos y alertas oficiales; una reserva ante reintento; descarte persistente; D10 elegible y D11 no elegible. Nombres exactos y evidencia en la [matriz completa](docs/TRACEABILITY.md).

**Tres bonificaciones:** [auditoría y rollback](tests/test_gate5a_traceability.py), [concurrencia real](tests/test_gate5a_concurrency.py) y [recomendación semanal determinista](tests/test_gate3.py). Red, umbrales institucionales, Intelligence y dashboard son extensiones propias, no requisitos obligatorios.

**N231:** importación y trazabilidad de 398 entradas; referencias de región, comuna, servicio de salud y tipo de identificador contrastadas con los archivos proporcionados. No es integración institucional en vivo ni certificación normativa. [Importador](app/importers/official.py) y [alcance de trazabilidad](docs/TRACEABILITY.md).

## Calidad reproducible

Gate 6.2.1 ejecutó **355 pruebas, cero fallidas y cero omitidas**, en 45,78 s. Incluyen PostgreSQL real, conexiones concurrentes independientes, idempotencia, rollback, auditoría, conservación de inventario, separación institucional y 30/12/18. Ruff, pip check y Git fsck satisfactorios.

Con las bases temporales y los [prerrequisitos de pruebas](docs/EVALUATOR_GUIDE.md) preparados:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pip check
git diff --check
git fsck --full --strict
```

No ejecutar pruebas destructivas contra datos que desee conservar. Se exige base `hemoflow_test`, rol exclusivo, host local, puerto autorizado e identidad efectiva; la demo utiliza esquemas desechables para sus pruebas. [Evidencia de instalación limpia](docs/GATE6_2_REPRODUCIBILITY.md).

## HemoFlow Intelligence

**14.600 registros diarios agregados** = 365 fechas de 2025 × cinco establecimientos ficticios × ocho grupos, componente RBC, semilla 42. No son 14.600 días por hospital. Objetivo: suma de unidades **solicitadas** de t+1 a t+7, no demanda atendida.

Se compararon medias móviles de 7/14/28 días, regresión lineal, Ridge, Random Forest e HistGradientBoosting. Partición cronológica 80/20 por fechas, cinco ventanas expansivas, separación de siete días, purga de objetivos y preprocesamiento dentro de cada fold. El test quedó reservado para la selección congelada.

Ganador: **`moving_28`**, siete veces la demanda diaria media de los últimos 28 días, limitada a valores no negativos. Con historial limitado, un método sencillo puede evitar variabilidad y sobreajuste de modelos más complejos; aquí la selección dependió de validación, no de complejidad.

| Test independiente sintético · horizonte siete días | Resultado |
|---|---:|
| Error absoluto medio (MAE) | 6,4676 unidades |
| Raíz del error cuadrático medio (RMSE) | 10,6283 unidades |
| Error porcentual ponderado (WAPE) | 15,073 % |
| Sesgo: predicción menos demanda observada | −1,8089 unidades |
| WAPE de O− | 20,59 % |

El sesgo negativo indica subestimación; WAPE **no es exactitud**. La regeneración independiente de Gate 6.2.1 entrenó nuevamente los candidatos, seleccionó `moving_28` y reprodujo estas métricas en 183,39 s. No se ajustó el ganador usando el test.

Resultados exclusivos de simulación: **no demuestran rendimiento hospitalario real ni validez clínica**. No se inventan intervalos de confianza ni causalidad. La inferencia baseline no carga modelos Joblib.

[Dataset](docs/INTELLIGENCE_DATASET.md) · [Metodología y búsquedas](docs/INTELLIGENCE_TRAINING.md) · [Model Card](docs/INTELLIGENCE_MODEL_CARD.md) · [API y regeneración](docs/INTELLIGENCE_API.md)

## Seguridad implementada y límites

Transacciones, bloqueos, restricciones y claves foráneas protegen cambios confirmados. El descarte obligatorio y su auditoría persisten aunque se rechace la solicitud. Las consultas no ejecutan mantenimiento ni alteran inventario. La logística protege mínimos y custodia; recibir no crea unidades nuevas.

Roles PostgreSQL separados, SCRAM, acceso local y secretos privados excluidos de Git. La escritura demo exige modo explícito, identidad de base/rol, origen, CSRF y confirmación humana. Se auditan operaciones efectivas, sin afirmar inmutabilidad criptográfica.

**No hay autenticación ni autorización de usuarios finales** en el alcance del desafío. CSRF y aislamiento no las sustituyen: no exponer la API a Internet. La publicación del código no implica que el sistema esté preparado para producción. Las verificaciones de seguridad, sus límites y las evidencias históricas se conservan en el [informe completo](docs/GATE6_1_SECURITY.md).

## Uso transparente de inteligencia artificial

- **ChatGPT:** análisis del desafío, arquitectura, planificación por Gates, diseño de pruebas, revisión de informes y auditoría conceptual.
- **Codex:** implementación asistida, generación de código y pruebas, depuración, documentación y correcciones.
- **Ricardo Alexis Alarcón Castro:** dirección técnica, decisiones arquitectónicas, autorizaciones, supervisión, verificaciones manuales y validación de resultados.

No se atribuye escritura manual de todo el código ni se presenta la IA como sustituto de supervisión humana. [Bitácora de IA](docs/AI_LOG.md).

## Limitaciones y evolución posible

Prototipo sin validación clínica; reglas simplificadas y compatibilidad limitada a glóbulos rojos. Datos oficiales ficticios y proyecciones sintéticas, sin integración hospitalaria real. Las reservas históricas sin fecha requieren regularización explícita; no se inventan fechas. No hay scheduler autónomo de mantenimiento.

Respaldos verificados estructuralmente y por descifrado, **sin restauración real validada**. Advertencia externa Starlette/AnyIO pendiente; Linux/macOS no verificados. Producción exigiría autenticación/RBAC, evaluación de seguridad, validación clínica, interoperabilidad, transporte, cadena de frío y controles normativos adicionales.

Integraciones y modelos con datos reales autorizados son posibilidades futuras, no capacidades existentes. No se concede aquí licencia ni autorización para redistribuir material del desafío.

## Documentación para evaluación

| Necesidad | Referencia |
|---|---|
| Instalar y evaluar en orden | [Guía del evaluador](docs/EVALUATOR_GUIDE.md) |
| Requisitos, aceptación y bonus | [Trazabilidad actual](docs/TRACEABILITY.md) |
| Arquitectura y decisiones | [Red y custodia](docs/GATE5A.md), [transacciones](docs/TRANSACTIONS.md), [estados](docs/STATE_MACHINE.md) |
| Interfaz y demo | [Dashboard](docs/DASHBOARD.md), [demo interactiva](docs/INTERACTIVE_DEMO.md) |
| Evidencias técnicas | [Instalación independiente](docs/GATE6_2_REPRODUCIBILITY.md), [seguridad](docs/GATE6_1_SECURITY.md) |
| Participación de IA | [AI_LOG](docs/AI_LOG.md) |

Los informes por Gate y README anteriores se conservan en documentos históricos y Git. Sus cifras describen cada etapa; la referencia técnica vigente es Gate 6.2.1.

## Autoría y propiedad intelectual

Copyright © 2026 Ricardo Alexis Alarcón Castro.

Todos los derechos reservados.

HemoFlow Network fue desarrollado bajo la dirección técnica de Ricardo Alexis Alarcón Castro, con asistencia de herramientas de inteligencia artificial, para UC CHRISTUS AI Build Day 2026.

El código fuente se proporciona para fines de evaluación del desafío. No se concede una licencia general de código abierto ni de explotación comercial.

Los materiales de terceros y las dependencias conservan sus respectivas licencias y condiciones. Este aviso está sujeto a las bases aplicables del desafío y a la legislación vigente.
