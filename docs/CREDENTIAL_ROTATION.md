# Gate 5A-D3.2B

## Actualización vigente al cierre D4.2

El texto posterior registra históricamente D3.2B. Después se saneó el historial y se sustituyó manualmente el .git activo, y en D3.2F se recreó únicamente el contenedor principal conservando el volumen. El contenedor activo utiliza las credenciales actuales y healthcheck TCP autenticado; no conserva los metadatos de contraseñas invalidadas del contenedor anterior. El historial activo saneado y los archivos destinados al commit no contienen las credenciales antiguas ni actuales según el escaneo final. Los respaldos externos cifrados se conservan; fueron verificados estructuralmente, sin restauración efectiva. No se accedió a la cuarentena durante D4.2.

La prueba de base permite un puerto alternativo solo mediante TEST_DATABASE_ALLOWED_PORT, manteniendo validaciones de host local, nombre exacto, rol exclusivo y current_database/current_user. La autenticación PostgreSQL SCRAM no sustituye autenticación/autorización de usuarios de la API, fuera del alcance oficial del prototipo.

## Registro histórico D3.2B

Tres secretos nuevos e independientes generados mediante `secrets.token_urlsafe(36)`; conservados solamente en `.env` privado con ACL restringida. No se publican valores. El respaldo DPAPI original no fue modificado. Las dos contraseñas anteriores son rechazadas en conexiones TCP con SCRAM; se verificaron las tres nuevas.

Roles: postgres administra; hemoflow_app conecta solo a hemoflow con DML y uso de secuencias; hemoflow_test_app conecta solo a hemoflow_test, con DDL limitado a la base de pruebas para fixtures transaccionales. CONNECT de PUBLIC revocado en ambas bases. Tablas de desarrollo propiedad de postgres; tablas de pruebas propiedad de hemoflow_test_app. Esquema public propiedad administrativa y sin CREATE para roles normales. Sin membresías adicionales ni privilegios administrativos para aplicación/pruebas.

Todas las reglas activas de pg_hba.conf utilizan SCRAM-SHA-256, incluidos socket y loopback. Se corrigió el propietario del archivo HBA preparado (inicialmente root con modo 600) a postgres antes de completar su recarga y verificar acceso. No hubo pérdida de la vía administrativa. Las credenciales del contenedor existente en Docker Config.Env son las anteriores, ya inválidas; actualizarlas requiere recreación del contenedor, expresamente excluida de esta etapa. Compose define secretos externos y healthcheck SQL autenticado para instalaciones nuevas; el contenedor actual conserva su readiness original. Se verificó además conexión autenticada y HTTP /health real en 127.0.0.1:8030.

Regresión en esquema temporal de hemoflow_test para no eliminar registros públicos preexistentes; se compara conteo de todas las tablas y hash de contenido de los donantes antes/después. La configuración exige TEST_DATABASE_URL, hemoflow_test, rol hemoflow_test_app y puerto local 55430; cada conexión verifica current_database() antes de fixtures.

Origen de los 85 donantes: 80 identificadores con formato oficial D-1 a D-80 y cinco identificadores coincidentes con los fixtures históricos de Gate 3 (D89, D90, DOLD, DDIFF, OTHER). Esto explica su composición con evidencia de código y lectura actual, pero sin auditoría histórica de importación no demuestra el instante ni ejecutor exacto de cada inserción. No se eliminaron ni alteraron esos registros.

No se reescribió historial: los secretos antiguos permanecen en los commits originales y el respaldo cifrado. Las contraseñas antiguas están invalidadas; el saneamiento del historial sigue pendiente de autorización. La revisión del working tree no encontró coincidencias con contraseñas antiguas ni nuevas entre archivos destinados a versionamiento. No hubo commit, fetch ni push.

Las instalaciones desde un volumen vacío se prepararon mediante docker/init-db.sh y Compose, pero no se levantó otro PostgreSQL ni se ejecutó una instalación desde cero en esta etapa.
