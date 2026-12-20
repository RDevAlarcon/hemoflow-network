# Gate 5C.4 — entorno demostrativo interactivo

Estado de cierre Gate 5C: correcciones de recuperación preservadas y confirmaciones HTML específicas verificadas sobre resultados reales en esquemas desechables. El escenario persistente no se reinicializó. Las cifras de ejecuciones anteriores que siguen son históricas; la evidencia final se consolida en GATE5C.md. La incertidumbre residual y autorización pendiente de rotación preventiva antes de publicación permanecen vigentes.

## Estado vigente — Gate 5C.4.1: PASS de recuperación técnica

Once regresiones de seguridad con valores ficticios aprobadas antes de ejecutar
la suite completa. Suite final **344 aprobadas, cero fallidas/omitidas, 43,77 s**.
Ruff, pip check, diff check y fsck estricto PASS. Los fallos deliberados anidados
con centinelas siguen devolviendo código de fallo; su informe se redacta sin
ocultar clase de excepción, nombre de prueba o diagnóstico funcional.

El fallo y los ocho errores anteriores compartían una causa: DATABASE_URL oficial
heredada tenía precedencia sobre _env_file demo. Las fixtures ahora inyectan
valores demo explícitos y el subproceso de migración usa un entorno controlado.
Runner/conftest no propagan indiscriminadamente el entorno o todos los valores
privados: solo las variables necesarias; la credencial de migración se entrega
exclusivamente al comando Alembic que la requiere.

Protección en profundidad: campos sensibles fuera de repr/str, serialización de
Settings redactada y errores de validación reconstruidos sin inputs/contextos
sensibles. Plugin Pytest protege informes/colección y stdout/stderr capturados;
el runner aplica otra redacción de URLs completas/truncadas, claves y fragmentos
conocidos antes de imprimir. Se probaron representación, validación, configuración
inválida, logs y un fallo Pytest real con stdout/stderr/logging centinela.
Un primer ensayo detectó que el recolector de secretos no toleraba una URL inválida
usada por las pruebas de configuración; se corrigió y añadió regresión. No se
ocultó el error interno ni se declaró PASS antes de la repetición completa.

El bloqueo del incidente permaneció para public/demo durante las pruebas. Solo
los esquemas desechables hemoflow_demo_validation_* creados administrativamente
son autorizados para tests, exigiendo identidad PostgreSQL y current_schema exacto.
No es un interruptor para desactivar guardas: un nombre de esquema sin conexión
efectiva coincidente no permite operaciones. Se conservaron modo, host, base, rol,
CSRF, origen, confirmación y locks. Los esquemas temporales se eliminaron.

Conteos y hashes de contenido público de **hemoflow, hemoflow_test y hemoflow_demo**
idénticos antes/después. Demo sigue en 56 unidades, seis donantes, tres centros,
ocho umbrales y un evento de seed, sin solicitudes/transferencias. Las pruebas
automatizadas del flujo se limitaron a su esquema temporal; no se ejecutó el
escenario interactivo sobre la sesión persistente ni se inicia 5C.4.2.

Tras aprobar todo se comprobó modo y conexión efectiva hemoflow_demo /
hemoflow_demo_app, ausencia de privilegios administrativos y cuatro accesos
cruzados denegados. El bloqueo temporal se archivó como evidencia privada, no
se eliminó. Se inició solo 127.0.0.1:8032: **/health y /dashboard 200**. Oficial
8030 mantiene /health 200. No se tocaron contraseñas PostgreSQL ni se rehizo seed.

Revisión: 194 objetos Git, 123 archivos versionables y dos logs; cero coincidencias
de secretos actuales comprobados. Sin alternates/cuarentenas o recuperación de
secretos históricos. Once artefactos Intelligence íntegros. El alcance original
de exposición de hemoflow_app permanece indeterminado: queda pendiente de
autorización su **rotación preventiva exclusiva antes de publicación**. No se
afirma inocuidad definitiva de esa credencial. Otras contraseñas intactas.

Código adicional: app/security_output.py, app/pytest_security.py y regresiones en
tests/test_security_recovery.py. Evidencias/decisiones anteriores se conservan a
continuación como histórico; sus avisos de bloqueo describen el estado anterior.

## Actualización de contención autorizada

Se reemplazó exclusivamente DEMO_CSRF_SECRET en .env.demo mediante generación
criptográficamente segura. Un token de muestra firmado con la clave anterior
fue rechazado y uno de la nueva clave aceptado. Se verificó que todas las demás
variables de .env.demo y el archivo .env oficial permanecieron iguales. No hubo
rotación de contraseñas PostgreSQL, conexiones de escritura o nuevas operaciones
demostrativas. El bloqueo privado permanece sin cambios y 8032 sigue cerrado.
No se autoriza ni se ejecuta aquí la reanudación de Gate 5C.4.

La investigación confirmó la procedencia de la URL: DATABASE_URL del runner
oficial prevalecía sobre _env_file=.env.demo, por lo que Settings contenía la
conexión de hemoflow_app a hemoflow. El guard la rechazó antes de escribir. La
salida observada incluyó un fragmento de esa URL; no se confirma exposición de
la contraseña PostgreSQL completa. El registro íntegro original de la herramienta
no está disponible como log local independiente, por lo que no puede descartarse
una exposición mayor con la evidencia actual. No se declara inocuidad de esa
credencial ni se modifica sin autorización.

Se inspeccionaron los dos logs locales (dashboard-server.log y demo-server.log)
y 120 archivos destinados a versionamiento sin coincidencias completas de los
secretos comprobados. Settings ya oculta URL/clave CSRF en repr. La redacción del
runner original solo sustituía contraseñas completas conocidas: no cubría el
secreto CSRF demo ni los fragmentos truncados de repr. El refuerzo de ese runner
y su prueba de errores controlados permanece pendiente antes de reanudar tests.
El informe detallado, sin valores secretos, queda en un manifiesto privado ignorado
por Git. El incidente anterior y los resultados parciales se conservan abajo.

**PARTIAL / BLOQUEADO POR SEGURIDAD. No iniciar hasta revisión humana.**
La infraestructura está creada, pero no se declara validación de los cinco
flujos ni del escenario interhospitalario interactivo. La aplicación demo fue
detenida; la aplicación oficial permanece saludable y de solo lectura desde UI.

## Incidente y contención

El primer ensayo mostró en la salida de Pytest la clave CSRF demostrativa mediante
la representación de Settings y un fragmento de URL privada. No se reproducen
valores. La fixture había heredado DATABASE_URL oficial desde el entorno del
runner, aun leyendo .env.demo; la protección rechazó la configuración antes de
escribir. No se modificaron los datos públicos de hemoflow o hemoflow_test.

La clave CSRF demo debe tratarse como expuesta y no reutilizarse. No se rotaron
credenciales PostgreSQL existentes ni se reescribió Git. Se detuvo exclusivamente
el proceso demo propio y se verificó cerrado el puerto 8032. La API oficial 8030
continúa /health 200. Se ocultaron database_url y demo_csrf_secret en repr de
Settings y se deshabilitó la inclusión de inputs en errores de Settings.

El archivo privado .demo-security-block.private bloquea nuevos arranques,
inicialización/reinicio y acciones demostrativas. Middleware y guardas también
lo verifican. No retirar el bloqueo sin autorización y reemplazo seguro de la
clave CSRF demo. Las credenciales privadas y la base demo se preservan para revisión.

## Arquitectura implementada, pendiente de validación final

- Mismo servidor PostgreSQL, base independiente hemoflow_demo y rol
  hemoflow_demo_app sin superusuario, CREATEDB, CREATEROLE, REPLICATION o BYPASSRLS.
- Migraciones existentes 0001–0004 aplicadas; no hay nueva migración.
- PUBLIC sin CONNECT en demo. Verificados rechazos efectivos demo→hemoflow,
  demo→hemoflow_test, hemoflow_app→demo y hemoflow_test_app→demo.
- SCRAM y credenciales nuevas exclusivamente en .env.demo, ignorado por Git.
  Se revocan cambios de alembic_version al rol demo; migración es administrativa.
- Instancia propia prevista en 127.0.0.1:8032; oficial continúa 127.0.0.1:8030 con
  su conexión existente. El proceso demo respondió 200 en salud y seis módulos
  antes de detenerse por el incidente; ahora está intencionalmente apagado.
- Modo DEMO_MODE explícito y verificación de URL local, base/rol exactos y
  current_database/current_user antes de escrituras. No acepta query overrides.
- Origen/Host exactos de 8032, cookie HttpOnly/SameSite Strict, token HMAC de doble
  envío y confirmación explícita. Formulario urlencoded acotado, sin campos
  duplicados. El demo bloquea POST/PUT/DELETE heredados fuera de sus acciones.
- Un lock compartido por operación conserva la conexión a través de commits de
  servicios; reinicio requiere lock exclusivo no bloqueante. No puede reiniciar
  mientras una operación demostrativa protegida esté activa.

## Datos e inicialización

Inicializador determinista app/demo/seed.py: Hospital A/B/C ficticios (DEMO-A/B/C),
12/20/18 O negativo vigentes, umbral O negativo 10. Exactamente 50 O negativo y
seis unidades adicionales: A+ con dos vencimientos, B+, A- vencida, plaquetas
próximas y plasma. Seis donantes ficticios, sin nombres, RUT, teléfonos o contactos;
incluye 89/90/180 días, diferimiento y grupos distintos.

Fecha de referencia 16-12-2026 e instante controlado al mediodía UTC. La inyección
opcional de reloj logístico conserva los valores predeterminados de los servicios
originales; no se cambian duraciones ni reglas. Las consultas siguen siendo READ
ONLY. No hay planificador periódico. La planificación de demo usa un historial
analítico vacío propio, no solicitudes oficiales ni datos sintéticos Intelligence.

La segunda inicialización devolvió already_initialized; no reinicia operaciones
existentes. El reinicio explícito elimina exclusivamente datos y auditoría demo
mediante una lista fija de tablas y transacción, preservando Alembic. No otorga
privilegios administrativos al rol de aplicación.

## Comandos previstos (actualmente bloqueados)

Ejecutar únicamente después de autorización, saneamiento CSRF y levantamiento
controlado del bloqueo. No editar credenciales a mano ni usar otras bases:

```powershell
.\.venv\Scripts\python.exe scripts/demo_environment.py setup
.\.venv\Scripts\python.exe scripts/demo_environment.py initialize
.\.venv\Scripts\python.exe scripts/demo_environment.py start
.\.venv\Scripts\python.exe scripts/demo_environment.py check
.\.venv\Scripts\python.exe scripts/demo_environment.py stop
# Destruye operaciones y auditoría de la sesión demostrativa únicamente:
.\.venv\Scripts\python.exe scripts/demo_environment.py reset --confirm-reset
```

check y stop siguen permitidos durante el bloqueo. Los demás comandos se niegan.
El script usa administración existente solo para crear/migrar/configurar demo,
no para ejecutar acciones normales ni elevar permisos del rol de aplicación.

## Flujos preparados, no acreditados de extremo a extremo

| Historia | Implementación preparada | Estado final |
|---|---|---|
| 1. Registrar donación | Formulario + registro compartido y R1 + auditoría atómica demo | Pendiente de ejecución validada |
| 2. Solicitar glóbulos rojos | Servicio reserve real, mismo número al reintentar, resultado/unidades/deficit y enlace a red | Pendiente |
| 3. Vencimientos | maintain y expire_transfers reales con fecha/instante controlados | Pendiente |
| 4. Alertas | Panel/alertas sobre la conexión demo y enlace al grupo de donantes | GET 200 observado; actualización tras escrituras pendiente |
| 5. Donantes | Servicio R8, grupo/deficit, priorización sin contactos | GET 200 observado; flujo desde alerta pendiente |
| Red 30/12/18 | Creación/reserva/despacho/recepción/cancelación por servicios reales | Pendiente interactivo; evidencia grabada anterior no equivale a ejecución nueva |

El registro de unidades se extrajo a app/services/units.py para reutilizar la
misma implementación; API oficial conserva su contrato. Auditoría de registro se
activa solo para demo. Las nuevas acciones están en /demo/actions y requieren
modo, identidad, origen, token y confirmación. No se devuelven errores SQL completos.

## Ensayo y pendientes

La primera suite ampliada falló: el guard bloqueó fixtures con DATABASE_URL
heredada incorrectamente. Las 323 pruebas anteriores pasaron; las pruebas demo
no se declaran aprobadas. Se corrigió la configuración explícita de la fixture,
pero no se reejecutó después del incidente de seguridad. No hay skips o xfail
introducidos. Un nuevo caso de transfusión de vencida quedó sin ejecutar.
Los esquemas desechables de pruebas se eliminan en finally, sin usar public demo
como entorno persistente de tests.

Para reanudar: autorizar reemplazo exclusivamente del secreto CSRF demo, revisar
la salida expuesta y la redacción, verificar guardas, retirar controladamente el
bloqueo y ejecutar toda la suite más pruebas HTTP reales de los cinco flujos y
30/12/18. Comparar conteos/hashes oficiales y de artefactos, comprobar reinicio y
dejar claramente documentado el estado de la sesión demo. No se considera PASS
por inspección estática. Observaciones visuales opcionales se difieren a 5C.5.

Prototipo ficticio no validado clínicamente. Sin autenticación o RBAC hospitalario;
CSRF/origen no sustituyen autenticación. Uso local exclusivamente. No se creó
commit ni se hizo fetch/push. No se inicia Gate 5C.5.
