# Gate 6.1 — seguridad previa a publicación

## Alcance y autorización

Punto de partida: deffe257c59ddf21d591779858476c3654fe14b5, diez commits y árbol limpio. Se preparó el respaldo antes de solicitar confirmación. El responsable humano confirmó expresamente rotar únicamente hemoflow_app. No se publicaron recursos ni se hizo fetch/push.

Se generó una contraseña independiente mediante secrets.token_urlsafe(36), usando el generador seguro del sistema. Se construyó un verificador SCRAM mediante libpq y se actualizó únicamente ese rol. En .env privado cambiaron DATABASE_URL y HEMOFLOW_APP_PASSWORD. Las credenciales de postgres, pruebas, demo y CSRF permanecieron intactas; se comprobó la igualdad de los otros verificadores y del archivo privado demo.

## Respaldo y recuperación

Paquete externo cifrado con Windows DPAPI CurrentUser: tres dumps CUSTOM independientes, roles/propietarios/permisos, configuración privada, línea base de conteos/hashes e instrucciones de reversión. Ubicación exacta, tamaños y SHA-256 están en el manifiesto privado excluido de Git. Se verificaron pg_restore --list, integridad SHA-256, descifrado con la identidad autorizada y estructura ZIP. No hubo archivos temporales en texto plano ni restauración efectiva de bases. El sandbox no pudo descifrar el material creado por la identidad autorizada; no se modificaron ACL.

Reversión preparada, no ejecutada: descifrar con la misma identidad, verificar el hash, recuperar únicamente la definición capturada de hemoflow_app y su configuración privada correspondiente mediante postgres autenticado, recargar solo la API oficial y comprobar autenticación, permisos y línea base. No reproducir indiscriminadamente todas las definiciones de roles. Restaurar dumps sobre bases existentes exige una autorización independiente.

## Resultados ejecutados

| Comprobación | Resultado |
|---|---|
| Nueva contraseña hemoflow_app mediante TCP | Aceptada |
| Contraseña anterior conocida mediante TCP | Rechazada |
| Sesiones previas a la rotación | Cero; se cerró una sesión antigua inactiva |
| Roles de aplicación/pruebas/demo | Sin privilegios administrativos; cada uno accede solo a su base |
| Accesos cruzados reales | Seis conexiones rechazadas |
| Autenticación | SCRAM; ninguna regla trust |
| Regresión | 349 aprobadas, cero fallidas/omitidas; 35,07 s |
| Ruff / pip check / diff check / fsck estricto | Satisfactorios |
| Tres bases | Conteos y hashes de todas las tablas públicas iguales a la línea base previa |
| Reconciliación oficial | 200/80/1/8/398/40; archivos y ZIP íntegros |
| Intelligence | Once artefactos verificados contra su manifiesto SHA-256 |
| Infraestructura | PostgreSQL healthy, migración 0004 vigente, ambas APIs/Swagger/Dashboard HTTP 200 |
| SinglePlanet | Ambos contenedores permanecen detenidos |
| Esquemas desechables | Eliminados; sin residuos |

La API oficial fue el único proceso recargado. No se reinicializó el escenario demo, ejecutó mantenimiento funcional, alteró datos públicos, rotó otros secretos o accedió a cuarentenas históricas.

## Auditoría Git y límites

Se inspeccionaron los 255 objetos Git anteriores al commit documental, una referencia local, diez commits, ocho entradas de reflog, 125 archivos publicables y logs disponibles. Cero coincidencias de las credenciales conocidas anterior/actual u otros secretos actuales, claves privadas o tokens reconocidos. Las URLs detectadas corresponden a placeholders y centinelas ficticios de pruebas. No hay alternates. Se verificaron exclusiones de .env, DPAPI, manifiestos privados, respaldos, datasets, ZIP y .venv. .env.example contiene valores sensibles vacíos.

No se afirma ausencia universal de secretos desconocidos ni se recuperaron credenciales históricas desde cuarentenas. La rotación invalida la contraseña anterior comprobada, pero no elimina retrospectivamente una posible exposición. El registro completo del incidente original sigue indisponible.

El contenedor conserva en metadatos el valor anterior ya invalidado, usado solo por la inicialización; el healthcheck usa postgres. Esta limitación fue informada al solicitar la confirmación y aceptada por el responsable. No se recreó el contenedor; su retirada exige autorización posterior. Los metadatos no se incorporan a Git.

Uso local, sin autenticación hospitalaria y sin validación clínica/productiva. Advertencia externa no bloqueante Starlette/AnyIO. No se inicia Gate 6.2; se requiere autorización humana expresa.
