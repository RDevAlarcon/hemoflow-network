import hashlib
import json
from datetime import date, datetime, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.domain.rules import compatible, priority
from app.schemas import ReservationRequest
from app.services.state_changes import discard_expired


def fingerprint(request: ReservationRequest) -> str:
    data = request.model_dump(mode="json", exclude={"requested_at"})
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def reserve(session: Session, request: ReservationRequest, reference: date, now: datetime | None = None) -> dict:
    fp = fingerprint(request)
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('instante de evaluacion sin zona horaria')
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:request_id, 0))"),
        {"request_id": request.request_id},
    )
    existing = (
        session.execute(
            text(
                "SELECT functional_fingerprint, response_body FROM idempotency_keys WHERE request_id=:id FOR UPDATE"
            ),
            {"id": request.request_id},
        )
        .mappings()
        .first()
    )
    if existing:
        if existing["functional_fingerprint"] != fp:
            raise ValueError("request_id ya existe con contenido funcional diferente")
        return json.loads(existing["response_body"])
    try:
        discard_expired(session, reference, now, 'core.expiry', request.request_id)
        session.commit()
    except Exception:
        session.rollback()
        raise
    # Cleanup is a separate, committed transaction. Reacquire request protection
    # and re-read its result before allocation, since COMMIT releases advisory locks.
    session.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:id,0))'), {'id': request.request_id})
    repeated = session.execute(text('SELECT functional_fingerprint,response_body FROM idempotency_keys WHERE request_id=:id FOR UPDATE'), {'id': request.request_id}).mappings().first()
    if repeated:
        if repeated['functional_fingerprint'] != fp:
            raise ValueError('request_id ya existe con contenido funcional diferente')
        return json.loads(repeated['response_body'])
    candidates = (
        session.execute(
            text(
                """SELECT id, unit_id, blood_group, expiration_date, state FROM blood_units WHERE owner_institution_id=(SELECT id FROM institutions WHERE code=:custodian) AND component=:component AND state='disponible' AND expiration_date > :ref ORDER BY id FOR UPDATE"""
            ),
            {"component": request.component, "ref": reference, "custodian": request.requesting_institution_code},
        )
        .mappings()
        .all()
    )
    compatible_rows = [
        r
        for r in candidates
        if compatible(r["blood_group"], request.recipient_group, request.component)
    ]
    compatible_rows.sort(
        key=lambda r: (
            priority(r["blood_group"], request.recipient_group),
            r["expiration_date"],
            r["unit_id"],
        )
    )
    if len(compatible_rows) < request.quantity:
        result = {
            "request_id": request.request_id,
            "status": "rejected",
            "reserved_unit_ids": [],
            "requested_quantity": request.quantity,
            "compatible_available": len(compatible_rows),
            "deficit": request.quantity - len(compatible_rows),
            "reason": "stock compatible insuficiente",
        }
        session.execute(
            text(
                "INSERT INTO idempotency_keys(request_id,functional_fingerprint,response_status,response_body) VALUES (:id,:fp,409,:body)"
            ),
            {"id": request.request_id, "fp": fp, "body": json.dumps(result)},
        )
        session.commit()
        return result
    institution = session.execute(
        text("SELECT id FROM institutions WHERE code=:code"),
        {"code": request.requesting_institution_code},
    ).scalar()
    if institution is None:
        session.execute(
            text(
                "INSERT INTO institutions(code,name) VALUES (:code,:name) ON CONFLICT (code) DO NOTHING"
            ),
            {"code": request.requesting_institution_code, "name": "Institución ficticia"},
        )
        institution = session.execute(
            text("SELECT id FROM institutions WHERE code=:code"),
            {"code": request.requesting_institution_code},
        ).scalar()
    session.execute(
        text(
            "INSERT INTO blood_requests(request_id,requesting_institution_id,patient_id,identifier_type,recipient_group,component,quantity,functional_fingerprint,requested_at) VALUES (:rid,:inst,:patient,:itype,:group,:component,:qty,:fp,:at)"
        ),
        {
            "rid": request.request_id,
            "inst": institution,
            "patient": request.patient_id,
            "itype": request.identifier_type,
            "group": request.recipient_group,
            "component": request.component,
            "qty": request.quantity,
            "fp": fp,
            "at": request.requested_at or now,
        },
    )
    ids = []
    for row in compatible_rows[: request.quantity]:
        session.execute(
            text(
                "UPDATE blood_units SET state='reservada', reservation_at=:at, reservation_date_known=true WHERE id=:id"
            ),
            {"at": now, "id": row["id"]},
        )
        req_pk = session.execute(
            text("SELECT id FROM blood_requests WHERE request_id=:rid"), {"rid": request.request_id}
        ).scalar()
        session.execute(
            text("INSERT INTO reservations(request_id,unit_id,reserved_at) VALUES (:rid,:uid,:at)"),
            {"rid": req_pk, "uid": row["id"], "at": now},
        )
        session.execute(
            text(
                "INSERT INTO audit_events(unit_id,previous_state,new_state,reason,request_id,institution_id,source) VALUES (:uid,'disponible','reservada','reserva por solicitud',:rid,:inst,'core')"
            ),
            {"uid": row["id"], "rid": request.request_id, "inst": institution},
        )
        ids.append(row["unit_id"])
    result = {
        "request_id": request.request_id,
        "status": "reserved",
        "reserved_unit_ids": ids,
        "requested_quantity": request.quantity,
        "compatible_available": len(compatible_rows),
        "deficit": 0,
        "reason": None,
    }
    session.execute(
        text(
            "INSERT INTO idempotency_keys(request_id,functional_fingerprint,response_status,response_body) VALUES (:id,:fp,201,:body)"
        ),
        {"id": request.request_id, "fp": fp, "body": json.dumps(result)},
    )
    session.commit()
    return result
