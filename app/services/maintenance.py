from datetime import date, datetime, timedelta, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session


def maintain(session: Session, reference: date, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    expired = (
        session.execute(
            text(
                "UPDATE blood_units SET state='descartada' WHERE state IN ('disponible','reservada') AND expiration_date <= :ref RETURNING unit_id"
            ),
            {"ref": reference},
        )
        .scalars()
        .all()
    )
    released = (
        session.execute(
            text(
                "UPDATE blood_units u SET state='disponible', reservation_at=NULL FROM reservations r WHERE r.unit_id=u.id AND u.state='reservada' AND r.reserved_at IS NOT NULL AND r.reserved_at <= :cutoff AND u.expiration_date > :ref RETURNING u.unit_id"
            ),
            {"cutoff": now - timedelta(hours=24), "ref": reference},
        )
        .scalars()
        .all()
    )
    session.commit()
    return {"discarded_unit_ids": list(expired), "released_unit_ids": list(released)}
