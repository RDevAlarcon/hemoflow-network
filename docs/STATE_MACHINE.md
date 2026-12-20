# Máquina de estados

Transiciones implementadas en Gate 2:

```text
disponible -> reservada -> transfundida
     |             |
     v             v
 descartada    disponible (reserva >= 24 h y no vencida)
```

Una unidad vencida se descarta cuando se evalúa y nunca vuelve a disponible. Las reservas históricas se conservan con fecha desconocida y no se liberan automáticamente.

