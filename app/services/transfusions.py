"""Clinical transfusion with explicit date/instant and unit-first locking."""

from datetime import timedelta

from sqlalchemy import text

from app.domain.rules import is_expired
from app.services.state_changes import change_state


class TransfusionRejected(ValueError):
    pass


def transfuse_clinical(session, reservation_id, reference, now):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("un instante consciente de zona horaria es obligatorio")
    # Initial lookup is deliberately not a reservation lock: all writers acquire
    # unit locks before reservation locks, matching maintenance and manual discard.
    unit_id = session.execute(
        text("SELECT unit_id FROM reservations WHERE id=:id"), {"id": reservation_id}
    ).scalar()
    if unit_id is None:
        raise TransfusionRejected("reserva inexistente")
    unit = (
        session.execute(text("SELECT * FROM blood_units WHERE id=:id FOR UPDATE"), {"id": unit_id})
        .mappings()
        .one()
    )
    reservation = (
        session.execute(
            text("SELECT * FROM reservations WHERE id=:id FOR UPDATE"), {"id": reservation_id}
        )
        .mappings()
        .one()
    )
    request_id = session.execute(
        text("SELECT request_id FROM blood_requests WHERE id=:id"),
        {"id": reservation["request_id"]},
    ).scalar_one()
    if unit["state"] not in ("disponible", "reservada"):
        raise TransfusionRejected("unidad en estado terminal")
    if is_expired(unit["expiration_date"], reference):
        change_state(
            session,
            unit,
            "descartada",
            "descarte por vencimiento antes de transfusion",
            "transfusion.expiry",
            reference,
            now,
            request_id,
        )
        session.execute(
            text("UPDATE reservations SET released_at=:now WHERE id=:id AND released_at IS NULL"),
            {"now": now, "id": reservation_id},
        )
        session.commit()  # Mandatory discard and audit survive the HTTP rejection.
        raise TransfusionRejected("unidad vencida; descarte confirmado")
    if unit["state"] != "reservada" or reservation["released_at"] is not None:
        raise TransfusionRejected("reserva no vigente")
    logistic = session.execute(
        text("""SELECT 1 FROM network_transfer_units tu JOIN network_transfers t ON t.id=tu.transfer_id
        WHERE tu.unit_id=:id AND t.state IN ('RESERVADA','EN_TRANSITO') LIMIT 1"""),
        {"id": unit_id},
    ).scalar()
    if logistic:
        raise TransfusionRejected("unidad asignada a una transferencia logistica")
    if reservation["reserved_at"] is None or not unit["reservation_date_known"]:
        raise TransfusionRejected(
            "reserva historica sin fecha verificable; requiere regularizacion explicita"
        )
    if reservation["reserved_at"] > now:
        raise TransfusionRejected("fecha de reserva posterior al instante de evaluacion")
    if now - reservation["reserved_at"] >= timedelta(hours=24):
        change_state(
            session,
            unit,
            "disponible",
            "liberacion por reserva clinica caducada",
            "transfusion.release",
            reference,
            now,
            request_id,
        )
        session.execute(
            text("UPDATE reservations SET released_at=:now WHERE id=:id"),
            {"now": now, "id": reservation_id},
        )
        session.commit()
        raise TransfusionRejected("reserva caducada; liberacion confirmada")
    change_state(
        session,
        unit,
        "transfundida",
        "transfusion clinica vigente",
        "transfusion",
        reference,
        now,
        request_id,
    )
    session.execute(
        text("INSERT INTO transfusions(reservation_id,transfused_at) VALUES (:id,:now)"),
        {"id": reservation_id, "now": now},
    )
    session.commit()
    return {"reservation_id": reservation_id, "status": "transfused"}
