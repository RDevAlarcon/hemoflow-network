# Gate 5A - Red colaborativa interhospitalaria

Extensión propia del prototipo, separada del núcleo oficial. Permite listar instituciones, consultar disponibilidad compatible y gestionar transferencias logísticas con estados independientes de la sangre.

La política de protección es conservadora: `transferible = max(0, disponible - umbral)`. Sin umbral no se transfieren unidades. Las unidades reservadas para traslado dejan de estar disponibles para otras reservas.

Endpoints: `GET /network/institutions`, `GET /network/availability`, `POST /network/transfers`, `GET /network/transfers/{id}` y acciones `reserve`, `dispatch`, `receive` y `cancel`.

La recepción actualiza la custodia y descarta unidades vencidas durante el traslado; la cancelación libera las no vencidas y descarta las vencidas. La expiración automática y el escenario demostrativo completo 30/12/18 quedan fuera de este MVP. No existe integración hospitalaria real, autenticación ni gestión de transporte o cadena de frío.
