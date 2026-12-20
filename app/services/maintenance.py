from datetime import date, datetime, timedelta, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.services.state_changes import discard_expired, change_state


def maintain(session: Session, reference: date, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    expired = discard_expired(session, reference, now, 'maintenance')
    released_rows = (
        session.execute(
            text(
                "SELECT u.*,r.id AS reservation_id,b.request_id AS clinical_request_id FROM blood_units u JOIN reservations r ON r.unit_id=u.id JOIN blood_requests b ON b.id=r.request_id WHERE u.state='reservada' AND u.reservation_date_known=true AND r.released_at IS NULL AND r.reserved_at IS NOT NULL AND r.reserved_at <= :cutoff AND u.expiration_date > :ref ORDER BY u.id FOR UPDATE OF u"
            ),
            {"cutoff": now - timedelta(hours=24), "ref": reference},
        )
        .mappings()
        .all()
    )
    released = []
    for row in released_rows:
        reservation = session.execute(text('SELECT released_at FROM reservations WHERE id=:id FOR UPDATE'), {'id': row['reservation_id']}).mappings().one()
        if reservation['released_at'] is not None:
            continue
        change_state(session, row, 'disponible', 'liberacion por reserva expirada', 'maintenance', reference, now, row['clinical_request_id'])
        session.execute(text('UPDATE reservations SET released_at=:now WHERE id=:id'), {'id': row['reservation_id'], 'now': now})
        released.append(row['unit_id'])
    session.commit()
    return {"discarded_unit_ids": list(expired), "released_unit_ids": list(released)}
