from datetime import date, datetime, timedelta, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session


def maintain(session: Session, reference: date, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    expired_rows = (
        session.execute(
            text(
                "SELECT id,unit_id,state FROM blood_units WHERE state IN ('disponible','reservada') AND expiration_date <= :ref FOR UPDATE"
            ),
            {"ref": reference},
        )
        .mappings()
        .all()
    )
    expired = [row["unit_id"] for row in expired_rows]
    if expired_rows:
        session.execute(
            text("UPDATE blood_units SET state='descartada' WHERE id = ANY(:ids)"),
            {"ids": [row["id"] for row in expired_rows]},
        )
        for row in expired_rows:
            session.execute(
                text(
                    "INSERT INTO audit_events(unit_id,previous_state,new_state,reason,source) VALUES (:id,:old,'descartada','mantenimiento por vencimiento','maintenance')"
                ),
                {"id": row["id"], "old": row["state"]},
            )
    released_rows = (
        session.execute(
            text(
                "SELECT u.id,u.unit_id FROM blood_units u JOIN reservations r ON r.unit_id=u.id WHERE u.state='reservada' AND r.reserved_at IS NOT NULL AND r.reserved_at <= :cutoff AND u.expiration_date > :ref FOR UPDATE OF u"
            ),
            {"cutoff": now - timedelta(hours=24), "ref": reference},
        )
        .mappings()
        .all()
    )
    released = [row["unit_id"] for row in released_rows]
    if released_rows:
        session.execute(
            text(
                "UPDATE blood_units SET state='disponible', reservation_at=NULL WHERE id = ANY(:ids)"
            ),
            {"ids": [row["id"] for row in released_rows]},
        )
        for row in released_rows:
            session.execute(
                text(
                    "INSERT INTO audit_events(unit_id,previous_state,new_state,reason,source) VALUES (:id,'reservada','disponible','liberación por reserva expirada','maintenance')"
                ),
                {"id": row["id"]},
            )
    session.commit()
    return {"discarded_unit_ids": list(expired), "released_unit_ids": list(released)}
